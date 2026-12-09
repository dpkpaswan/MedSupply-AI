"""Plain-language alert explanation service powered by Gemini API with 5s timeout & guaranteed fallback."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

from backend.models import AlertItem, ExplanationResponse

logger = logging.getLogger(__name__)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_TIMEOUT_SECONDS = 5.0


def _build_fallback_explanation(context: dict[str, Any]) -> ExplanationResponse:
    """Deterministic template-based explanation using exact engine numbers."""
    alert: AlertItem = context["alert"]
    catchment: str = context.get("catchment") or "local patients served by this facility"
    transfers = context.get("transfers", [])
    expiry = context.get("expiry", [])
    order = context.get("order")

    trend_word = "rising" if alert.trend == "up" else "declining"
    trend_detail = (
        f" Demand is {trend_word} ({alert.trend_pct:+.1f}% vs. the previous 14-day window)."
        if alert.trend_pct != 0
        else ""
    )

    if alert.risk == "ok":
        why = (
            f"{alert.facility_short_name} holds {alert.current_stock} {alert.unit} of "
            f"{alert.medicine_name}, providing {alert.days_left} days of cover at the "
            f"14-day average consumption of {alert.avg_daily_use} {alert.unit}/day."
            f"{trend_detail}"
        )
        if expiry:
            top_exp = expiry[0]
            why += (
                f" However, batch {top_exp.batch_id} ({top_exp.qty} {alert.unit}) expires in "
                f"{top_exp.days_to_expiry} days, leaving {top_exp.unusable_units} {alert.unit} "
                f"unused at current burn rate."
            )
    else:
        why = (
            f"{alert.facility_short_name} has only {alert.current_stock} {alert.unit} of "
            f"{alert.medicine_name} remaining. At the 14-day average burn rate of "
            f"{alert.avg_daily_use} {alert.unit}/day, stock will deplete in {alert.days_left} days, "
            f"which is {'below' if alert.days_left < alert.lead_time_days else 'close to'} "
            f"the {alert.lead_time_days}-day supplier lead time.{trend_detail}"
        )

    who = (
        f"Patients at {alert.facility_name} ({catchment}) who rely on "
        f"{alert.medicine_name} ({alert.category.lower()} therapy) face treatment delays "
        f"if buffer stock falls below the {alert.lead_time_days + 7}-day safety level "
        f"({alert.safety_stock} {alert.unit})."
    )

    incoming = [t for t in transfers if t.to_facility_id == alert.facility_id]
    outgoing = [t for t in transfers if t.from_facility_id == alert.facility_id]
    actions: list[str] = []

    pending_in = [t for t in incoming if t.status == "pending"]
    approved_in = [t for t in incoming if t.status == "approved"]

    for t in pending_in:
        actions.append(
            f"Approve pending transfer {t.id} for {t.qty} {alert.unit} from "
            f"{t.from_short_name} ({t.distance_km} km away, {t.transit_days}d transit)."
        )
    for t in approved_in:
        actions.append(
            f"Track approved transfer {t.id} ({t.qty} {alert.unit} from {t.from_short_name}, "
            f"arriving in {t.transit_days}d)."
        )
    if order is not None:
        actions.append(
            f"Place a supplier purchase order for {order.order_qty} {alert.unit} by "
            f"{order.order_by_date} (lead time {order.lead_time_days} days)."
        )
    for e in expiry:
        if not e.can_redistribute:
            actions.append(
                f"Prioritize immediate local dispensing or clinical audit for batch {e.batch_id} "
                f"({e.qty} {alert.unit} expiring in {e.days_to_expiry} days — too short to transfer)."
            )
    if outgoing and not pending_in and not approved_in:
        t = outgoing[0]
        actions.append(
            f"Surplus stock is available to support {t.to_short_name} via transfer {t.id} "
            f"({t.qty} {alert.unit}, {t.status})."
        )
    if not actions:
        actions.append(
            f"Continue routine daily stock monitoring; next reorder threshold is "
            f"{alert.safety_stock} {alert.unit}."
        )

    return ExplanationResponse(
        alert_id=alert.alert_id,
        why_it_will_happen=why,
        who_is_affected=who,
        what_to_do=" ".join(actions),
        source="fallback",
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


def _build_prompt_payload(context: dict[str, Any]) -> str:
    alert: AlertItem = context["alert"]
    transfers = context.get("transfers", [])
    expiry = context.get("expiry", [])
    order = context.get("order")

    payload = {
        "facility": alert.facility_name,
        "catchment": context.get("catchment", ""),
        "medicine": f"{alert.medicine_name} ({alert.category})",
        "unit": alert.unit,
        "current_stock": alert.current_stock,
        "avg_daily_use_14d": alert.avg_daily_use,
        "days_left": alert.days_left,
        "risk_level": alert.risk,
        "consumption_trend": alert.trend,
        "trend_pct_vs_prior_14d": alert.trend_pct,
        "supplier_lead_time_days": alert.lead_time_days,
        "safety_stock_target": alert.safety_stock,
        "transfers": [
            {
                "id": t.id,
                "from": t.from_short_name,
                "to": t.to_short_name,
                "qty": t.qty,
                "distance_km": t.distance_km,
                "status": t.status,
            }
            for t in transfers
        ],
        "expiring_batches_here": [
            {
                "batch_id": e.batch_id,
                "qty": e.qty,
                "days_to_expiry": e.days_to_expiry,
                "unusable_units": e.unusable_units,
                "can_redistribute": e.can_redistribute,
            }
            for e in expiry
        ],
        "procurement_order": (
            {
                "order_qty": order.order_qty,
                "order_by_date": order.order_by_date,
                "urgency": order.urgency,
            }
            if order is not None
            else None
        ),
    }

    return (
        "You are MedSupply AI explaining an inventory alert to a healthcare supply coordinator.\n"
        "Use ONLY the exact numbers provided in the JSON below. Do not invent numbers or clinical facts.\n"
        "Return a JSON object with exactly 3 concise plain-language string keys (1-2 sentences each):\n"
        '- "why_it_will_happen"\n'
        '- "who_is_affected"\n'
        '- "what_to_do"\n\n'
        f"ALERT_DATA:\n{json.dumps(payload, indent=2)}"
    )


async def _call_gemini(prompt: str, api_key: str) -> dict[str, str]:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=int(GEMINI_TIMEOUT_SECONDS * 1000)),
    )
    response = await client.aio.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            max_output_tokens=350,
        ),
    )
    text = (response.text or "").strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini response JSON is not an object")

    why = str(parsed.get("why_it_will_happen", "")).strip()
    who = str(parsed.get("who_is_affected", "")).strip()
    what = str(parsed.get("what_to_do", "")).strip()
    if not (why and who and what):
        raise ValueError("Gemini response missing required keys")

    return {
        "why_it_will_happen": why,
        "who_is_affected": who,
        "what_to_do": what,
    }


async def explain_alert(context: dict[str, Any]) -> ExplanationResponse:
    """Explain an alert using Gemini API with a hard 5s timeout and safe fallback."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _build_fallback_explanation(context)

    prompt = _build_prompt_payload(context)
    try:
        parts = await asyncio.wait_for(
            _call_gemini(prompt=prompt, api_key=api_key),
            timeout=GEMINI_TIMEOUT_SECONDS,
        )
        return ExplanationResponse(
            alert_id=context["alert"].alert_id,
            why_it_will_happen=parts["why_it_will_happen"],
            who_is_affected=parts["who_is_affected"],
            what_to_do=parts["what_to_do"],
            source="gemini",
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
    except Exception as exc:
        logger.warning("Gemini explanation fallback triggered: %s", exc)
        return _build_fallback_explanation(context)
