"""Pydantic response schemas for MedSupply AI API."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel


RiskLevel = Literal["critical", "warning", "ok"]
TrendDirection = Literal["up", "down"]
TransferStatus = Literal["pending", "approved", "rejected"]


class BatchRef(BaseModel):
    batch_id: str
    qty: int
    expiry_date: str
    days_to_expiry: int


class DailyPoint(BaseModel):
    date: str
    qty: int


class ProjectedPoint(BaseModel):
    day: int
    date: str
    stock: float
    stock_with_transfer: float | None = None


class AlertItem(BaseModel):
    alert_id: str
    facility_id: str
    facility_name: str
    facility_short_name: str
    medicine_id: str
    medicine_name: str
    medicine_alias: str
    category: str
    unit: str
    lead_time_days: int
    current_stock: int
    avg_daily_use: float
    days_left: float
    risk: RiskLevel
    trend: TrendDirection
    trend_pct: float
    safety_stock: float
    pending_transfer_qty: int
    approved_transfer_qty: int
    incoming_transfer_qty: int
    recommended_order_qty: int
    history_30d: list[DailyPoint]
    projected_runout: list[ProjectedPoint]


class ExpiryItem(BaseModel):
    batch_id: str
    facility_id: str
    facility_name: str
    facility_short_name: str
    medicine_id: str
    medicine_name: str
    unit: str
    qty: int
    expiry_date: str
    days_to_expiry: int
    avg_daily_use: float
    unusable_units: float
    can_redistribute: bool
    urgency: Literal["urgent", "soon", "watch"]


class TransferProposal(BaseModel):
    id: str
    from_facility_id: str
    from_facility_name: str
    from_short_name: str
    to_facility_id: str
    to_facility_name: str
    to_short_name: str
    medicine_id: str
    medicine_name: str
    unit: str
    qty: int
    distance_km: float
    transit_days: int
    batches_used: list[BatchRef]
    reason: str
    status: TransferStatus


class ProcurementItem(BaseModel):
    facility_id: str
    facility_name: str
    facility_short_name: str
    medicine_id: str
    medicine_name: str
    unit: str
    lead_time_days: int
    current_stock: int
    avg_daily_use: float
    target_safety_stock: float
    incoming_transfers: int
    order_qty: int
    order_by_date: str
    days_until_order: int
    urgency: Literal["immediate", "soon", "planned"]


class SummaryResponse(BaseModel):
    reference_date: str
    critical_shortages: int
    warning_shortages: int
    expiring_batches: int
    expiring_units: float
    pending_transfers: int
    approved_transfers: int
    rejected_transfers: int
    procurement_orders: int
    procurement_total_units: int


class TransferActionResponse(BaseModel):
    transfer: TransferProposal
    summary: SummaryResponse


class ExplanationResponse(BaseModel):
    alert_id: str
    why_it_will_happen: str
    who_is_affected: str
    what_to_do: str
    source: Literal["gemini", "fallback"]
    generated_at: str
