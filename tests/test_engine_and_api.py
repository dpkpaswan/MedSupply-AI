"""Tests for MedSupply AI deterministic supply engine, API routes, and explainer fallback."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from backend import explainer
from backend.engine import SupplyEngine
from backend.main import create_app


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"


def test_planted_cases_in_engine() -> None:
    engine = SupplyEngine.from_data_dir(DATA_DIR)
    alerts = {a.alert_id: a for a in engine.get_alerts()}
    expiry = engine.get_expiry()
    transfers = engine.get_transfers()

    # Case 1: Facility A, Medicine X (MED-01): 5 units, ~1.2/day -> ~4 days left (critical)
    case1 = alerts["FAC-A__MED-01"]
    assert case1.current_stock == 5
    assert 1.1 <= case1.avg_daily_use <= 1.3
    assert 3.8 <= case1.days_left <= 4.5
    assert case1.risk == "critical"
    assert case1.trend == "up"

    # Case 2: Facility B, Medicine X: 100 units, low use, 30 units expire in ~20 days
    case2 = alerts["FAC-B__MED-01"]
    assert case2.current_stock == 100
    assert case2.avg_daily_use < 0.6
    b_exp = [e for e in expiry if e.facility_id == "FAC-B" and e.medicine_id == "MED-01"]
    assert len(b_exp) == 1
    assert b_exp[0].qty == 30
    assert b_exp[0].days_to_expiry == 20
    assert b_exp[0].unusable_units > 0

    # Transfer from B -> A uses near-expiry 20d batch
    b_to_a = [
        t
        for t in transfers
        if t.from_facility_id == "FAC-B"
        and t.to_facility_id == "FAC-A"
        and t.medicine_id == "MED-01"
    ]
    assert len(b_to_a) == 1
    assert b_to_a[0].batches_used[0].days_to_expiry == 20
    assert b_to_a[0].status == "pending"

    # Case 3: Facility C Medicine Y (MED-02) low, Facility A has extra Y -> transfer A -> C
    case3_c = alerts["FAC-C__MED-02"]
    assert case3_c.risk == "critical"
    a_to_c = [
        t
        for t in transfers
        if t.from_facility_id == "FAC-A"
        and t.to_facility_id == "FAC-C"
        and t.medicine_id == "MED-02"
    ]
    assert len(a_to_c) == 1
    assert a_to_c[0].qty > 0

    # Case 4: Batch already expiring in <10 days in another facility (FAC-E MED-04)
    case4 = [e for e in expiry if e.days_to_expiry < 10]
    assert len(case4) >= 1
    assert case4[0].facility_id == "FAC-E"
    assert case4[0].can_redistribute is False
    # Ensure no transfer ever ships a batch with <14d remaining post-arrival
    for trf in transfers:
        for batch in trf.batches_used:
            assert (batch.days_to_expiry - trf.transit_days) >= 14


def test_sender_never_below_safety_level() -> None:
    engine = SupplyEngine.from_data_dir(DATA_DIR)
    alerts = {a.alert_id: a for a in engine.get_alerts()}
    transfers = engine.get_transfers()

    sent_by_pair: dict[tuple[str, str], int] = {}
    for t in transfers:
        key = (t.from_facility_id, t.medicine_id)
        sent_by_pair[key] = sent_by_pair.get(key, 0) + t.qty

    for (fac_id, med_id), sent_qty in sent_by_pair.items():
        sender_alert = alerts[f"{fac_id}__{med_id}"]
        remaining = sender_alert.current_stock - sent_qty
        assert remaining >= sender_alert.safety_stock


def test_api_endpoints_and_transfer_recalculation() -> None:
    app = create_app(DATA_DIR)
    with TestClient(app) as client:
        # Health & SPA root
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["facilities"] == 5
        assert health.json()["medicines"] == 10

        root = client.get("/")
        assert root.status_code == 200
        assert "MedSupply AI" in root.text

        # Verify built JS/CSS assets linked in index.html are served with HTTP 200
        import re

        asset_paths = re.findall(r'/(assets/[^"\']+)', root.text)
        assert len(asset_paths) >= 2
        for asset_path in asset_paths:
            asset_resp = client.get(f"/{asset_path}")
            assert asset_resp.status_code == 200

        # Unknown alert/transfer returns 404 cleanly
        assert client.get("/api/explain/NO_SUCH_ALERT").status_code == 404
        assert client.post("/api/transfers/NO_SUCH_TRF/approve").status_code == 404

        # Summary, alerts, expiry, transfers, procurement
        summary_before = client.get("/api/summary").json()
        assert summary_before["critical_shortages"] >= 1
        assert summary_before["expiring_batches"] >= 1
        assert summary_before["pending_transfers"] >= 1

        alerts = client.get("/api/alerts").json()
        days_list = [a["days_left"] for a in alerts]
        assert days_list == sorted(days_list)

        transfers = client.get("/api/transfers").json()
        trf_b_a = next(
            t
            for t in transfers
            if t["from_facility_id"] == "FAC-B"
            and t["to_facility_id"] == "FAC-A"
            and t["medicine_id"] == "MED-01"
        )
        # Initially FAC-A MED-01 is covered by pending transfer -> not in procurement
        proc_before = client.get("/api/procurement").json()
        assert not any(
            p["facility_id"] == "FAC-A" and p["medicine_id"] == "MED-01"
            for p in proc_before
        )

        # Reject B -> A transfer: pending drops by 1 and procurement order is created!
        reject_resp = client.post(f"/api/transfers/{trf_b_a['id']}/reject")
        assert reject_resp.status_code == 200
        reject_data = reject_resp.json()
        assert reject_data["transfer"]["status"] == "rejected"
        assert (
            reject_data["summary"]["pending_transfers"]
            == summary_before["pending_transfers"] - 1
        )
        assert reject_data["summary"]["rejected_transfers"] == 1

        proc_after = client.get("/api/procurement").json()
        fac_a_order = [
            p
            for p in proc_after
            if p["facility_id"] == "FAC-A" and p["medicine_id"] == "MED-01"
        ]
        assert len(fac_a_order) == 1
        assert fac_a_order[0]["order_qty"] > 0

        # Approve another transfer
        trf_other = next(t for t in transfers if t["id"] != trf_b_a["id"])
        approve_resp = client.post(f"/api/transfers/{trf_other['id']}/approve")
        assert approve_resp.status_code == 200
        assert approve_resp.json()["transfer"]["status"] == "approved"
        assert approve_resp.json()["summary"]["approved_transfers"] == 1

        # Explain endpoint works even without GEMINI_API_KEY
        explain_resp = client.get("/api/explain/FAC-A__MED-01")
        assert explain_resp.status_code == 200
        exp_json = explain_resp.json()
        assert exp_json["alert_id"] == "FAC-A__MED-01"
        assert exp_json["why_it_will_happen"]
        assert exp_json["who_is_affected"]
        assert exp_json["what_to_do"]
        assert exp_json["source"] in ("gemini", "fallback")


def test_explain_fallback_on_timeout_or_error(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")

    async def fake_slow_call(*args, **kwargs):
        await asyncio.sleep(0.2)
        raise TimeoutError("Simulated Gemini timeout")

    monkeypatch.setattr(explainer, "_call_gemini", fake_slow_call)

    app = create_app(DATA_DIR)
    with TestClient(app) as client:
        resp = client.get("/api/explain/FAC-A__MED-01")
        assert resp.status_code == 200
        data = resp.json()
        assert data["source"] == "fallback"
        assert "5 packs" in data["why_it_will_happen"]
        assert "Facility A" in data["who_is_affected"]
        assert data["what_to_do"]
