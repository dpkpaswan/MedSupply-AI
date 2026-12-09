"""Pure Python supply intelligence engine for MedSupply AI (no AI for numbers)."""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from backend.models import (
    AlertItem,
    BatchRef,
    DailyPoint,
    ExpiryItem,
    ProcurementItem,
    ProjectedPoint,
    SummaryResponse,
    TransferProposal,
)


SAFETY_BUFFER_DAYS = 7
MIN_POST_ARRIVAL_SHELF_DAYS = 14
CRITICAL_DAYS_THRESHOLD = 5.0
WARNING_DAYS_THRESHOLD = 10.0


def _compute_transit_days(distance_km: float) -> int:
    """Regional courier transit time in whole days."""
    if distance_km <= 100.0:
        return 1
    return math.ceil(distance_km / 100.0)


def _compute_risk(days_left: float) -> str:
    if days_left <= CRITICAL_DAYS_THRESHOLD:
        return "critical"
    if days_left <= WARNING_DAYS_THRESHOLD:
        return "warning"
    return "ok"


def _build_projection(
    current_stock: int,
    raw_avg: float,
    incoming_qty: int,
    ref_date: date,
) -> list[ProjectedPoint]:
    """Project day-by-day remaining stock until runout (or 16-day horizon)."""
    if raw_avg <= 0:
        horizon = 14
    else:
        max_stock = current_stock + incoming_qty
        days_to_zero = math.ceil(max_stock / raw_avg) + 1
        horizon = max(12, min(25, days_to_zero))

    points: list[ProjectedPoint] = []
    for day in range(horizon + 1):
        proj_date = (ref_date + timedelta(days=day)).isoformat()
        stock_val = round(max(0.0, current_stock - raw_avg * day), 1)
        with_transfer: float | None = None
        if incoming_qty > 0:
            # Transfer arrives at day 1 (regional transit)
            if day == 0:
                with_transfer = float(current_stock)
            else:
                with_transfer = round(
                    max(0.0, current_stock + incoming_qty - raw_avg * day), 1
                )
        points.append(
            ProjectedPoint(
                day=day,
                date=proj_date,
                stock=stock_val,
                stock_with_transfer=with_transfer,
            )
        )
    return points


class SupplyEngine:
    """In-memory deterministic engine loaded from /data/*.json at startup."""

    def __init__(
        self,
        facilities: list[dict[str, Any]],
        medicines: list[dict[str, Any]],
        inventory_payload: dict[str, Any],
    ) -> None:
        self.facilities: dict[str, dict[str, Any]] = {f["id"]: f for f in facilities}
        self.medicines: dict[str, dict[str, Any]] = {m["id"]: m for m in medicines}
        ref_str = inventory_payload.get("reference_date")
        self.reference_date: date = (
            date.fromisoformat(ref_str) if ref_str else date.today()
        )
        self.records: list[dict[str, Any]] = list(inventory_payload.get("records", []))

        self._base_metrics: dict[tuple[str, str], dict[str, Any]] = {}
        self._expiry_items: list[ExpiryItem] = []
        self._transfers: list[TransferProposal] = []

        self._initialize()

    @classmethod
    def from_data_dir(cls, data_dir: Path) -> "SupplyEngine":
        """Load JSON files from disk without any database."""
        facilities = json.loads((data_dir / "facilities.json").read_text(encoding="utf-8"))
        medicines = json.loads((data_dir / "medicines.json").read_text(encoding="utf-8"))
        inventory = json.loads((data_dir / "inventory.json").read_text(encoding="utf-8"))
        return cls(facilities=facilities, medicines=medicines, inventory_payload=inventory)

    def _initialize(self) -> None:
        self._compute_base_metrics_and_expiry()
        self._compute_redistribution_proposals()

    def _compute_base_metrics_and_expiry(self) -> None:
        expiry_list: list[ExpiryItem] = []

        for rec in self.records:
            fac_id = rec["facility_id"]
            med_id = rec["medicine_id"]
            fac = self.facilities[fac_id]
            med = self.medicines[med_id]

            consumption = rec["daily_consumption"]
            last_14 = consumption[-14:]
            prev_14 = consumption[-28:-14]

            last_14_sum = sum(d["qty"] for d in last_14)
            prev_14_sum = sum(d["qty"] for d in prev_14)
            raw_avg = last_14_sum / 14.0 if last_14 else 0.0
            avg_daily_use = round(raw_avg, 2)

            trend = "up" if last_14_sum >= prev_14_sum else "down"
            if prev_14_sum > 0:
                trend_pct = round(((last_14_sum - prev_14_sum) / prev_14_sum) * 100.0, 1)
            else:
                trend_pct = 0.0

            valid_batches: list[dict[str, Any]] = []
            current_stock = 0

            for batch in rec["batches"]:
                exp_date = date.fromisoformat(batch["expiry_date"])
                days_to_expiry = (exp_date - self.reference_date).days
                qty = int(batch["qty"])
                if days_to_expiry >= 0:
                    current_stock += qty
                    valid_batches.append(
                        {
                            "batch_id": batch["batch_id"],
                            "qty": qty,
                            "expiry_date": batch["expiry_date"],
                            "days_to_expiry": days_to_expiry,
                        }
                    )

                unusable = qty - (raw_avg * max(0, days_to_expiry))
                if unusable > 0:
                    urgency = (
                        "urgent"
                        if days_to_expiry < 10
                        else ("soon" if days_to_expiry <= 30 else "watch")
                    )
                    expiry_list.append(
                        ExpiryItem(
                            batch_id=batch["batch_id"],
                            facility_id=fac_id,
                            facility_name=fac["name"],
                            facility_short_name=fac["short_name"],
                            medicine_id=med_id,
                            medicine_name=med["name"],
                            unit=med["unit"],
                            qty=qty,
                            expiry_date=batch["expiry_date"],
                            days_to_expiry=days_to_expiry,
                            avg_daily_use=avg_daily_use,
                            unusable_units=round(unusable, 1),
                            can_redistribute=(days_to_expiry - 1)
                            >= MIN_POST_ARRIVAL_SHELF_DAYS,
                            urgency=urgency,
                        )
                    )

            days_left = round(current_stock / raw_avg, 1) if raw_avg > 0 else 999.0
            risk = _compute_risk(days_left)
            safety_days = med["lead_time_days"] + SAFETY_BUFFER_DAYS
            safety_stock = round(raw_avg * safety_days, 1)

            self._base_metrics[(fac_id, med_id)] = {
                "alert_id": f"{fac_id}__{med_id}",
                "facility": fac,
                "medicine": med,
                "raw_avg": raw_avg,
                "avg_daily_use": avg_daily_use,
                "current_stock": current_stock,
                "days_left": days_left,
                "risk": risk,
                "trend": trend,
                "trend_pct": trend_pct,
                "safety_stock": safety_stock,
                "raw_safety_stock": raw_avg * safety_days,
                "valid_batches": sorted(
                    valid_batches, key=lambda b: b["days_to_expiry"]
                ),
                "history_30d": [
                    DailyPoint(date=d["date"], qty=d["qty"]) for d in consumption[-30:]
                ],
                "catchment": fac.get("catchment", ""),
            }

        expiry_list.sort(key=lambda item: (item.days_to_expiry, -item.unusable_units))
        self._expiry_items = expiry_list

    def _compute_redistribution_proposals(self) -> None:
        # Track remaining sendable qty per batch & per facility-medicine pair so
        # multiple transfers never double-spend the same surplus.
        remaining_batch_qty: dict[str, int] = {}
        remaining_fac_stock: dict[tuple[str, str], int] = {}
        for key, m in self._base_metrics.items():
            remaining_fac_stock[key] = m["current_stock"]
            for b in m["valid_batches"]:
                remaining_batch_qty[b["batch_id"]] = b["qty"]

        at_risk = [
            (key, m)
            for key, m in self._base_metrics.items()
            if m["risk"] in ("critical", "warning")
        ]
        # Most urgent shortages first
        at_risk.sort(key=lambda item: (item[1]["days_left"], item[0][0], item[0][1]))

        proposals: list[TransferProposal] = []
        seq = 1

        for (to_fac_id, med_id), target in at_risk:
            deficit = math.ceil(target["raw_safety_stock"] - target["current_stock"])
            if deficit <= 0:
                continue

            to_fac = target["facility"]
            med = target["medicine"]

            # Candidate donor facilities sorted nearest first
            candidates: list[tuple[float, str, dict[str, Any], int, int]] = []
            for (from_fac_id, cand_med_id), donor in self._base_metrics.items():
                if cand_med_id != med_id or from_fac_id == to_fac_id:
                    continue
                avail_stock = remaining_fac_stock[(from_fac_id, med_id)]
                surplus = math.floor(avail_stock - donor["raw_safety_stock"])
                if surplus <= 0:
                    continue

                distance_km = float(donor["facility"]["distances_km"][to_fac_id])
                transit_days = _compute_transit_days(distance_km)

                eligible_qty = sum(
                    remaining_batch_qty[b["batch_id"]]
                    for b in donor["valid_batches"]
                    if remaining_batch_qty[b["batch_id"]] > 0
                    and (b["days_to_expiry"] - transit_days)
                    >= MIN_POST_ARRIVAL_SHELF_DAYS
                )
                if eligible_qty <= 0:
                    continue
                candidates.append(
                    (distance_km, from_fac_id, donor, surplus, transit_days)
                )

            candidates.sort(key=lambda c: (c[0], c[1]))

            needed = deficit
            for distance_km, from_fac_id, donor, surplus, transit_days in candidates:
                if needed <= 0:
                    break
                # Recompute live surplus in case same donor already donated earlier
                live_surplus = math.floor(
                    remaining_fac_stock[(from_fac_id, med_id)]
                    - donor["raw_safety_stock"]
                )
                if live_surplus <= 0:
                    continue

                to_take = min(needed, live_surplus)
                batches_used: list[BatchRef] = []
                taken_total = 0

                # Valid batches already sorted closest-to-expiry first
                for b in donor["valid_batches"]:
                    if taken_total >= to_take:
                        break
                    b_avail = remaining_batch_qty[b["batch_id"]]
                    if b_avail <= 0:
                        continue
                    if (b["days_to_expiry"] - transit_days) < MIN_POST_ARRIVAL_SHELF_DAYS:
                        continue

                    take_b = min(to_take - taken_total, b_avail)
                    remaining_batch_qty[b["batch_id"]] -= take_b
                    taken_total += take_b
                    batches_used.append(
                        BatchRef(
                            batch_id=b["batch_id"],
                            qty=take_b,
                            expiry_date=b["expiry_date"],
                            days_to_expiry=b["days_to_expiry"],
                        )
                    )

                if taken_total <= 0:
                    continue

                remaining_fac_stock[(from_fac_id, med_id)] -= taken_total
                needed -= taken_total

                closest_exp = batches_used[0].days_to_expiry
                expiry_note = (
                    f"Prioritizes near-expiry batch ({closest_exp}d remaining, valid {closest_exp - transit_days}d after arrival)"
                    if closest_exp <= 45
                    else f"Uses batch valid {closest_exp}d ({closest_exp - transit_days}d after arrival)"
                )
                reason = (
                    f"{to_fac['short_name']} has {target['days_left']}d stock left "
                    f"({target['current_stock']} {med['unit']} at {target['avg_daily_use']}/day). "
                    f"Nearest surplus donor {donor['facility']['short_name']} ({distance_km} km away) "
                    f"keeps its {med['lead_time_days'] + SAFETY_BUFFER_DAYS}d safety stock intact. {expiry_note}."
                )

                proposals.append(
                    TransferProposal(
                        id=f"TRF-{seq:03d}",
                        from_facility_id=from_fac_id,
                        from_facility_name=donor["facility"]["name"],
                        from_short_name=donor["facility"]["short_name"],
                        to_facility_id=to_fac_id,
                        to_facility_name=to_fac["name"],
                        to_short_name=to_fac["short_name"],
                        medicine_id=med_id,
                        medicine_name=med["name"],
                        unit=med["unit"],
                        qty=taken_total,
                        distance_km=distance_km,
                        transit_days=transit_days,
                        batches_used=batches_used,
                        reason=reason,
                        status="pending",
                    )
                )
                seq += 1

        self._transfers = proposals

    def _incoming_by_pair(self) -> dict[tuple[str, str], dict[str, int]]:
        counts: dict[tuple[str, str], dict[str, int]] = {}
        for t in self._transfers:
            key = (t.to_facility_id, t.medicine_id)
            bucket = counts.setdefault(key, {"pending": 0, "approved": 0})
            if t.status == "pending":
                bucket["pending"] += t.qty
            elif t.status == "approved":
                bucket["approved"] += t.qty
        return counts

    def get_procurement(self) -> list[ProcurementItem]:
        """Compute live procurement orders accounting for non-rejected incoming transfers."""
        incoming_map = self._incoming_by_pair()
        orders: list[ProcurementItem] = []

        for (fac_id, med_id), m in self._base_metrics.items():
            fac = m["facility"]
            med = m["medicine"]
            raw_avg = m["raw_avg"]
            current_stock = m["current_stock"]
            inc = incoming_map.get((fac_id, med_id), {"pending": 0, "approved": 0})
            incoming_transfers = inc["pending"] + inc["approved"]

            raw_order_qty = m["raw_safety_stock"] - current_stock - incoming_transfers
            if raw_order_qty <= 0.01:
                continue

            order_qty = math.ceil(raw_order_qty)
            effective_days_left = (
                (current_stock + incoming_transfers) / raw_avg
                if raw_avg > 0
                else 999.0
            )
            days_until_order = max(
                0, math.floor(effective_days_left - med["lead_time_days"])
            )
            order_by_date = (
                self.reference_date + timedelta(days=days_until_order)
            ).isoformat()
            urgency = (
                "immediate"
                if days_until_order <= 1
                else ("soon" if days_until_order <= 4 else "planned")
            )

            orders.append(
                ProcurementItem(
                    facility_id=fac_id,
                    facility_name=fac["name"],
                    facility_short_name=fac["short_name"],
                    medicine_id=med_id,
                    medicine_name=med["name"],
                    unit=med["unit"],
                    lead_time_days=med["lead_time_days"],
                    current_stock=current_stock,
                    avg_daily_use=m["avg_daily_use"],
                    target_safety_stock=m["safety_stock"],
                    incoming_transfers=incoming_transfers,
                    order_qty=order_qty,
                    order_by_date=order_by_date,
                    days_until_order=days_until_order,
                    urgency=urgency,
                )
            )

        orders.sort(key=lambda o: (o.days_until_order, -o.order_qty, o.facility_id))
        return orders

    def get_alerts(self) -> list[AlertItem]:
        """Return all facility-medicine inventory alerts sorted by days_left ascending."""
        incoming_map = self._incoming_by_pair()
        order_map = {
            (o.facility_id, o.medicine_id): o.order_qty for o in self.get_procurement()
        }
        alerts: list[AlertItem] = []

        for (fac_id, med_id), m in self._base_metrics.items():
            fac = m["facility"]
            med = m["medicine"]
            inc = incoming_map.get((fac_id, med_id), {"pending": 0, "approved": 0})
            total_inc = inc["pending"] + inc["approved"]

            alerts.append(
                AlertItem(
                    alert_id=m["alert_id"],
                    facility_id=fac_id,
                    facility_name=fac["name"],
                    facility_short_name=fac["short_name"],
                    medicine_id=med_id,
                    medicine_name=med["name"],
                    medicine_alias=med["alias"],
                    category=med["category"],
                    unit=med["unit"],
                    lead_time_days=med["lead_time_days"],
                    current_stock=m["current_stock"],
                    avg_daily_use=m["avg_daily_use"],
                    days_left=m["days_left"],
                    risk=m["risk"],
                    trend=m["trend"],
                    trend_pct=m["trend_pct"],
                    safety_stock=m["safety_stock"],
                    pending_transfer_qty=inc["pending"],
                    approved_transfer_qty=inc["approved"],
                    incoming_transfer_qty=total_inc,
                    recommended_order_qty=order_map.get((fac_id, med_id), 0),
                    history_30d=m["history_30d"],
                    projected_runout=_build_projection(
                        current_stock=m["current_stock"],
                        raw_avg=m["raw_avg"],
                        incoming_qty=total_inc,
                        ref_date=self.reference_date,
                    ),
                )
            )

        alerts.sort(key=lambda a: (a.days_left, a.facility_id, a.medicine_id))
        return alerts

    def get_alert(self, alert_id: str) -> AlertItem | None:
        """Look up a single alert by alert_id (e.g. FAC-A__MED-01)."""
        for alert in self.get_alerts():
            if alert.alert_id == alert_id:
                return alert
        return None

    def get_alert_context(self, alert_id: str) -> dict[str, Any] | None:
        """Assemble rich deterministic numbers for the AI explanation layer."""
        alert = self.get_alert(alert_id)
        if alert is None:
            return None
        key = (alert.facility_id, alert.medicine_id)
        m = self._base_metrics[key]
        matching_transfers = [
            t
            for t in self._transfers
            if t.medicine_id == alert.medicine_id
            and (
                t.to_facility_id == alert.facility_id
                or t.from_facility_id == alert.facility_id
            )
        ]
        matching_expiry = [
            e
            for e in self._expiry_items
            if e.facility_id == alert.facility_id
            and e.medicine_id == alert.medicine_id
        ]
        matching_order = next(
            (
                o
                for o in self.get_procurement()
                if o.facility_id == alert.facility_id
                and o.medicine_id == alert.medicine_id
            ),
            None,
        )
        return {
            "alert": alert,
            "catchment": m["catchment"],
            "transfers": matching_transfers,
            "expiry": matching_expiry,
            "order": matching_order,
        }

    def get_expiry(self) -> list[ExpiryItem]:
        return list(self._expiry_items)

    def get_transfers(self) -> list[TransferProposal]:
        status_order = {"pending": 0, "approved": 1, "rejected": 2}
        return sorted(
            self._transfers,
            key=lambda t: (status_order.get(t.status, 9), t.id),
        )

    def update_transfer_status(
        self, transfer_id: str, new_status: str
    ) -> TransferProposal | None:
        for idx, t in enumerate(self._transfers):
            if t.id == transfer_id:
                updated = t.model_copy(update={"status": new_status})
                self._transfers[idx] = updated
                return updated
        return None

    def get_summary(self) -> SummaryResponse:
        critical = sum(1 for m in self._base_metrics.values() if m["risk"] == "critical")
        warning = sum(1 for m in self._base_metrics.values() if m["risk"] == "warning")
        pending = sum(1 for t in self._transfers if t.status == "pending")
        approved = sum(1 for t in self._transfers if t.status == "approved")
        rejected = sum(1 for t in self._transfers if t.status == "rejected")
        orders = self.get_procurement()
        return SummaryResponse(
            reference_date=self.reference_date.isoformat(),
            critical_shortages=critical,
            warning_shortages=warning,
            expiring_batches=len(self._expiry_items),
            expiring_units=round(sum(e.unusable_units for e in self._expiry_items), 1),
            pending_transfers=pending,
            approved_transfers=approved,
            rejected_transfers=rejected,
            procurement_orders=len(orders),
            procurement_total_units=sum(o.order_qty for o in orders),
        )
