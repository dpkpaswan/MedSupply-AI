"""Generate deterministic hackathon demo data for MedSupply AI into /data/*.json."""

from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"


FACILITIES_META = [
    {
        "id": "FAC-A",
        "short_name": "Facility A",
        "name": "Facility A — Metro General Hospital",
        "type": "Tertiary Acute Hospital",
        "lat": 28.6139,
        "lng": 77.2090,
        "catchment": "High-volume urban ER & inpatient wards (~14,000 visits/mo)",
    },
    {
        "id": "FAC-B",
        "short_name": "Facility B",
        "name": "Facility B — Eastside Regional Medical",
        "type": "Regional Referral Center",
        "lat": 28.6350,
        "lng": 77.3100,
        "catchment": "Regional specialty & surgical hub (~9,500 visits/mo)",
    },
    {
        "id": "FAC-C",
        "short_name": "Facility C",
        "name": "Facility C — Northgate Community Clinic",
        "type": "Community Outpatient Clinic",
        "lat": 28.7041,
        "lng": 77.1025,
        "catchment": "Dense residential outpatient care (~6,200 visits/mo)",
    },
    {
        "id": "FAC-D",
        "short_name": "Facility D",
        "name": "Facility D — Southview District Hospital",
        "type": "District Hospital",
        "lat": 28.5245,
        "lng": 77.2066,
        "catchment": "District maternal & trauma wards (~8,000 visits/mo)",
    },
    {
        "id": "FAC-E",
        "short_name": "Facility E",
        "name": "Facility E — Westpark Rural Health Center",
        "type": "Rural Primary Health Hub",
        "lat": 28.5820,
        "lng": 77.0500,
        "catchment": "Peri-urban & rural catchment (~4,800 visits/mo)",
    },
]

MEDICINES_META = [
    {
        "id": "MED-01",
        "name": "Amoxicillin 500mg",
        "alias": "Medicine X",
        "category": "Antibiotic",
        "unit": "packs",
        "lead_time_days": 5,
    },
    {
        "id": "MED-02",
        "name": "Ceftriaxone 1g IV",
        "alias": "Medicine Y",
        "category": "Antibiotic",
        "unit": "vials",
        "lead_time_days": 5,
    },
    {
        "id": "MED-03",
        "name": "Insulin Glargine 100U",
        "alias": "Long-Acting Insulin",
        "category": "Endocrine",
        "unit": "pens",
        "lead_time_days": 6,
    },
    {
        "id": "MED-04",
        "name": "Oxytocin 10 IU",
        "alias": "Maternal Oxytocin",
        "category": "Maternal Care",
        "unit": "ampoules",
        "lead_time_days": 4,
    },
    {
        "id": "MED-05",
        "name": "Epinephrine 1mg/mL",
        "alias": "Adrenaline",
        "category": "Emergency",
        "unit": "ampoules",
        "lead_time_days": 3,
    },
    {
        "id": "MED-06",
        "name": "Paracetamol 500mg",
        "alias": "Acetaminophen",
        "category": "Analgesic",
        "unit": "strips",
        "lead_time_days": 2,
    },
    {
        "id": "MED-07",
        "name": "ORS Sachets",
        "alias": "Oral Rehydration",
        "category": "Rehydration",
        "unit": "boxes",
        "lead_time_days": 3,
    },
    {
        "id": "MED-08",
        "name": "Salbutamol Inhaler",
        "alias": "Albuterol MDI",
        "category": "Respiratory",
        "unit": "inhalers",
        "lead_time_days": 6,
    },
    {
        "id": "MED-09",
        "name": "Metformin 500mg",
        "alias": "Glycemic Control",
        "category": "Chronic Care",
        "unit": "packs",
        "lead_time_days": 4,
    },
    {
        "id": "MED-10",
        "name": "Azithromycin 250mg",
        "alias": "Macrolide Pack",
        "category": "Antibiotic",
        "unit": "packs",
        "lead_time_days": 7,
    },
]


def haversine_road_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Estimate road distance (km) between coordinates using Haversine * 1.25."""
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(radius_km * c * 1.25, 1)


def generate_consumption_series(
    rng: random.Random,
    end_date: date,
    target_last14_avg: float,
    trend: str,
) -> list[dict[str, Any]]:
    """Generate 60 days of realistic integer/decimal daily consumption ending on end_date.

    We guarantee the last 14 days match `target_last14_avg` closely while earlier
    46 days follow an upward, downward, or steady trajectory.
    """
    if trend == "up":
        start_rate = max(0.25, target_last14_avg * 0.62)
    elif trend == "down":
        start_rate = target_last14_avg * 1.55
    else:
        start_rate = target_last14_avg

    history: list[dict[str, Any]] = []

    # Days 0..45 (first 46 days)
    for idx in range(46):
        progress = idx / 45.0
        base = start_rate + (target_last14_avg - start_rate) * progress
        noise = rng.uniform(-0.22, 0.22) * max(base, 0.5)
        qty = max(0, int(round(base + noise)))
        day = end_date - timedelta(days=59 - idx)
        history.append({"date": day.isoformat(), "qty": qty})

    # Days 46..59 (last 14 days) calibrated to hit target_last14_avg closely
    desired_total_14 = max(1, int(round(target_last14_avg * 14)))
    raw_weights = [max(0.2, 1.0 + rng.uniform(-0.35, 0.35)) for _ in range(14)]
    weight_sum = sum(raw_weights)
    counts = [int(math.floor(desired_total_14 * w / weight_sum)) for w in raw_weights]
    remainder = desired_total_14 - sum(counts)
    indices = list(range(14))
    rng.shuffle(indices)
    for i in range(remainder):
        counts[indices[i % 14]] += 1

    # Add subtle monotonic tilt in last 14 days consistent with trend
    if trend == "up":
        counts.sort()
        # Keep slight variation while generally rising
        for idx in range(0, 12, 3):
            if rng.random() < 0.45:
                counts[idx], counts[idx + 1] = counts[idx + 1], counts[idx]
    elif trend == "down":
        counts.sort(reverse=True)
        for idx in range(0, 12, 3):
            if rng.random() < 0.45:
                counts[idx], counts[idx + 1] = counts[idx + 1], counts[idx]

    for j, qty in enumerate(counts):
        day = end_date - timedelta(days=13 - j)
        history.append({"date": day.isoformat(), "qty": qty})

    return history


def build_planted_overrides() -> dict[tuple[str, str], dict[str, Any]]:
    """Return exact planted test cases and interesting realistic network states."""
    return {
        # Case 1: Facility A, Medicine X (MED-01): 5 units, ~1.2/day -> ~4 days left (critical)
        ("FAC-A", "MED-01"): {
            "avg_use": 1.21,  # 17 units / 14 days = 1.214/day -> 5 / 1.214 = 4.1 days
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 5, "days_to_expiry": 95},
            ],
        },
        # Case 2: Facility B, Medicine X (MED-01): 100 units, low use, 30 units expire in ~20 days
        ("FAC-B", "MED-01"): {
            "avg_use": 0.43,  # 6 units / 14 days = 0.429/day
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 30, "days_to_expiry": 20},
                {"suffix": "02", "qty": 70, "days_to_expiry": 165},
            ],
        },
        # Case 3: Facility C, Medicine Y (MED-02) low; Facility A has extra Y
        ("FAC-C", "MED-02"): {
            "avg_use": 1.43,  # 20 / 14 = 1.43/day -> 6 / 1.43 = 4.2 days (critical)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 6, "days_to_expiry": 85},
            ],
        },
        ("FAC-A", "MED-02"): {
            "avg_use": 0.93,  # 13 / 14 = 0.93/day -> surplus ~103 vials
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 35, "days_to_expiry": 32},
                {"suffix": "02", "qty": 80, "days_to_expiry": 175},
            ],
        },
        # Case 4: Batch already expiring in <10 days in another facility (FAC-E, MED-04)
        ("FAC-E", "MED-04"): {
            "avg_use": 0.57,  # 8 / 14 = 0.57/day -> 22 - 0.57*7 = 18 units wasted
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 22, "days_to_expiry": 7},
            ],
        },
        # Supporting warning for MED-04 at FAC-C; surplus at FAC-B (110d batch, valid >14d)
        ("FAC-C", "MED-04"): {
            "avg_use": 1.14,  # 16 / 14 = 1.14/day -> 8 / 1.14 = 7.0 days (warning)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 8, "days_to_expiry": 75},
            ],
        },
        ("FAC-B", "MED-04"): {
            "avg_use": 0.64,  # 9 / 14 = 0.64/day -> 45 stock, safety ~7 -> surplus 37
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 45, "days_to_expiry": 110},
            ],
        },
        # Extra realistic network shortages & transfers:
        # FAC-B short on MED-05 (Epinephrine); FAC-D has surplus
        ("FAC-B", "MED-05"): {
            "avg_use": 1.50,  # 21 / 14 -> 6 / 1.5 = 4.0 days (critical)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 6, "days_to_expiry": 100},
            ],
        },
        ("FAC-D", "MED-05"): {
            "avg_use": 0.71,  # 10 / 14 -> 65 stock, safety ~7 -> surplus 57
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 25, "days_to_expiry": 45},
                {"suffix": "02", "qty": 40, "days_to_expiry": 190},
            ],
        },
        # Critical shortage WITHOUT network surplus -> requires urgent supplier Procurement
        ("FAC-D", "MED-03"): {
            "avg_use": 2.00,  # 28 / 14 -> 9 / 2.0 = 4.5 days (critical)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 9, "days_to_expiry": 60},
            ],
        },
        ("FAC-E", "MED-08"): {
            "avg_use": 1.57,  # 22 / 14 -> 7 / 1.57 = 4.5 days (critical)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 7, "days_to_expiry": 90},
            ],
        },
        # Warning shortages WITHOUT network surplus -> planned Procurement
        ("FAC-E", "MED-06"): {
            "avg_use": 2.00,  # 28 / 14 -> 14 / 2.0 = 7.0 days (warning)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 14, "days_to_expiry": 120},
            ],
        },
        ("FAC-C", "MED-06"): {
            "avg_use": 0.93,  # 13 / 14 -> 32 strips, safety ~8.4 -> clean donor for FAC-E
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 32, "days_to_expiry": 105},
            ],
        },
        ("FAC-A", "MED-07"): {
            "avg_use": 2.43,  # 34 / 14 -> 18 / 2.43 = 7.4 days (warning)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 18, "days_to_expiry": 130},
            ],
        },
        ("FAC-D", "MED-10"): {
            "avg_use": 1.86,  # 26 / 14 -> 16 / 1.86 = 8.6 days (warning)
            "trend": "up",
            "batches": [
                {"suffix": "01", "qty": 16, "days_to_expiry": 115},
            ],
        },
        # Expiring batch in another facility with healthy network (FAC-C, MED-09)
        ("FAC-C", "MED-09"): {
            "avg_use": 1.07,  # 15 / 14 -> 55 - 1.07*24 = 29.3 units expiring
            "trend": "down",
            "batches": [
                {"suffix": "01", "qty": 55, "days_to_expiry": 24},
                {"suffix": "02", "qty": 60, "days_to_expiry": 180},
            ],
        },
    }


def seed_all(reference_date: date | None = None) -> None:
    """Create facilities.json, medicines.json, and inventory.json inside /data."""
    rng = random.Random(42)
    ref_date = reference_date or date.today()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Facilities with full pairwise distance matrix
    facilities: list[dict[str, Any]] = []
    for f in FACILITIES_META:
        distances_km: dict[str, float] = {}
        for other in FACILITIES_META:
            distances_km[other["id"]] = haversine_road_km(
                f["lat"], f["lng"], other["lat"], other["lng"]
            )
        facilities.append({**f, "distances_km": distances_km})

    # 2. Medicines
    medicines = list(MEDICINES_META)

    # 3. Inventory: 5 facilities x 10 medicines = 50 records
    overrides = build_planted_overrides()
    records: list[dict[str, Any]] = []

    for fac in facilities:
        for med in medicines:
            key = (fac["id"], med["id"])
            lead_time = med["lead_time_days"]

            if key in overrides:
                spec = overrides[key]
                avg_use = spec["avg_use"]
                trend = spec["trend"]
                batches = [
                    {
                        "batch_id": f"{fac['id']}-{med['id']}-B{b['suffix']}",
                        "qty": b["qty"],
                        "expiry_date": (
                            ref_date + timedelta(days=b["days_to_expiry"])
                        ).isoformat(),
                    }
                    for b in spec["batches"]
                ]
            else:
                # Healthy stock calibrated to exact last-14-day rate so status is 'ok' (>10d)
                # without leaking unintended surplus into procurement-only demos.
                trend = rng.choice(["up", "down"])
                if lead_time == 3:
                    # 10 / (13/14) = 10.8d (>10 ok) and floor(10 - 9.29) = 0 surplus
                    desired_14 = 13
                    actual_avg = desired_14 / 14.0
                    total_qty = 10
                elif lead_time <= 2:
                    desired_14 = rng.choice([7, 8, 9])
                    actual_avg = desired_14 / 14.0
                    total_qty = math.ceil(actual_avg * 10.6)
                else:
                    raw_target = rng.uniform(0.8, 2.2)
                    desired_14 = max(10, int(round(raw_target * 14)))
                    actual_avg = desired_14 / 14.0
                    total_qty = math.ceil(actual_avg * (lead_time + 7))

                avg_use = actual_avg
                split = max(2, int(round(total_qty * rng.uniform(0.32, 0.45))))
                rest = max(1, total_qty - split)
                b1_exp = rng.randint(95, 145)
                b2_exp = rng.randint(160, 260)
                batches = [
                    {
                        "batch_id": f"{fac['id']}-{med['id']}-B01",
                        "qty": split,
                        "expiry_date": (ref_date + timedelta(days=b1_exp)).isoformat(),
                    },
                    {
                        "batch_id": f"{fac['id']}-{med['id']}-B02",
                        "qty": rest,
                        "expiry_date": (ref_date + timedelta(days=b2_exp)).isoformat(),
                    },
                ]

            daily_consumption = generate_consumption_series(
                rng=rng,
                end_date=ref_date,
                target_last14_avg=avg_use,
                trend=trend,
            )
            records.append(
                {
                    "facility_id": fac["id"],
                    "medicine_id": med["id"],
                    "batches": batches,
                    "daily_consumption": daily_consumption,
                }
            )

    (DATA_DIR / "facilities.json").write_text(
        json.dumps(facilities, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "medicines.json").write_text(
        json.dumps(medicines, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "inventory.json").write_text(
        json.dumps(
            {
                "reference_date": ref_date.isoformat(),
                "records": records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        f"Seeded {len(facilities)} facilities, {len(medicines)} medicines, "
        f"{len(records)} inventory records into {DATA_DIR} (as of {ref_date.isoformat()})."
    )


if __name__ == "__main__":
    seed_all()
