# MedSupply AI

**MedSupply AI** is a healthcare medicine supply intelligence platform built as a hackathon demo. It predicts stockouts across healthcare facilities, flags stock at risk of expiring unused, proposes safe inter-facility redistribution transfers, plans supplier procurement, and uses Google Gemini strictly for plain-language explanations while keeping every calculation 100% deterministic in Python.

---

## Problem

Regional clinic and hospital networks frequently experience a paradox: **one hospital runs out of an essential antibiotic while a sister facility 13 km away has surplus stock sitting close to expiry**. Manual spreadsheets catch shortages too late—after supplier lead times have already been breached—causing preventable patient treatment delays and avoidable medicine spoilage.

## Approach

MedSupply AI separates **deterministic math** from **AI communication**:

1. **Deterministic Supply Engine (Pure Python, No AI for numbers):** Computes burn rates, days of cover, expiry waste, distance-aware redistribution proposals, and supplier order quantities directly from `/data/*.json` loaded at startup (zero database overhead).
2. **Gemini Plain-Language Explainer (Optional `GEMINI_API_KEY` with 5s timeout + fallback):** Translates the engine's exact calculated figures into three clear sections—*Why it will happen*, *Who is affected*, and *What to do*—with a guaranteed deterministic template fallback so the demo never fails even without network access or an API key.
3. **Single-Container Architecture:** FastAPI serves both the REST API and the production React + Vite bundle from one Dockerfile ready for Google Cloud Run.

---

## How the 5 Core Features Work & Formulas Used

### 1. Stockout Prediction (`GET /api/alerts`)
- **Average daily use:** Mean daily consumption over the **last 14 days** (`sum(last_14_days) / 14`).
- **Days left:** `current_stock / avg_daily_use`
- **Risk classification:**
  - `critical` if `days_left <= 5`
  - `warning` if `5 < days_left <= 10`
  - `ok` if `days_left > 10`
- **Trend (`up` / `down`):** Compares the last 14-day consumption total against the prior 14-day window (days -28 to -15) and reports percentage change.

### 2. Expiry & Spoilage Detection (`GET /api/expiry`)
- Evaluates every batch individually:
  $$\text{unusable\_units} = \text{qty} - (\text{avg\_daily\_use} \times \text{days\_to\_expiry})$$
- Any batch where $\text{unusable\_units} > 0$ is flagged as spoilage risk.
- Each flagged batch also indicates redistribution eligibility under the 14-day post-arrival shelf-life rule (`days_to_expiry - transit_days >= 14`).

### 3. Surplus Redistribution (`GET /api/transfers`, `POST /api/transfers/{id}/approve`, `POST /api/transfers/{id}/reject`)
- Targets every `critical` and `warning` facility-medicine pair (ordered by `days_left` ascending).
- **Sender safety stock:** $\text{safety\_stock} = \text{avg\_daily\_use} \times (\text{lead\_time\_days} + 7)$
- **Available surplus:** $\lfloor \text{sender\_stock} - \text{sender\_safety\_stock} \rfloor$ (never leaves the sender below its own safety stock).
- **Shelf-life guard:** Only selects batches where $(\text{days\_to\_expiry} - \text{transit\_days}) \ge 14$ days.
- **Selection priority:** Nearest eligible facility first (by road distance in km), and closest-to-expiry eligible batches first to prevent spoilage.
- Authorised personnel can **Approve** or **Reject** proposals in memory (resets on restart).

### 4. Supplier Procurement Planning (`GET /api/procurement`)
- Computes net order quantity for every facility-medicine pair:
  $$\text{order\_qty} = \lceil \text{avg\_daily\_use} \times (\text{lead\_time\_days} + 7) - \text{current\_stock} - \text{incoming\_transfers} \rceil$$
- Emits an order recommendation only when $\text{order\_qty} > 0$, counting `pending` and `approved` incoming transfers (so rejecting a transfer immediately updates the supplier order plan).
- **Order-by date:** `reference_date + max(0, floor((current_stock + incoming_transfers) / avg_daily_use - lead_time_days))`

### 5. Plain-Language AI Explanations (`GET /api/explain/{alert_id}`)
- Clicking any alert opens the **AI Explanation** side panel alongside a 14-day consumption & projected run-out chart.
- Sends the calculated numbers to Gemini (`gemini-2.5-flash` via `google-genai`) with a strict **5-second timeout** returning:
  1. **Why it will happen**
  2. **Who is affected**
  3. **What to do**
- If `GEMINI_API_KEY` is missing, invalid, or exceeds 5 seconds, returns a deterministic template explanation populated with the exact same numbers.

---

## Planted Demo Cases Included in `/data/*.json`

Generated deterministically by `scripts/seed_data.py` across **5 facilities** and **10 essential medicines** (lead times 2–7 days, 60-day consumption histories):
1. **Facility A — Amoxicillin 500mg (Medicine X):** 5 packs on hand, ~1.21 packs/day burn $\rightarrow$ ~4.1 days left (`critical`).
2. **Facility B — Amoxicillin 500mg (Medicine X):** 100 packs on hand, low burn (~0.43/day), 30 packs expiring in 20 days $\rightarrow$ flagged for expiry and automatically matched as the nearest donor to Facility A.
3. **Facility C — Ceftriaxone 1g IV (Medicine Y):** Low stock (~4.2 days left) while **Facility A** holds extra surplus $\rightarrow$ transfer proposed from Facility A to Facility C.
4. **Facility E — Oxytocin 10 IU:** 22 ampoules expiring in **7 days** (<10 days) $\rightarrow$ flagged urgent in Expiry and excluded from transfer proposals by the 14-day post-arrival validity guard.

---

## Project Structure

```text
├── backend/
│   ├── __init__.py
│   ├── engine.py          # Deterministic shortage, expiry, transfer, procurement logic
│   ├── explainer.py       # Gemini API integration (5s timeout) + template fallback
│   ├── main.py            # FastAPI routes + built React static hosting
│   └── models.py          # Pydantic schemas
├── data/
│   ├── facilities.json    # 5 healthcare facilities + pairwise road distances (km)
│   ├── inventory.json     # Batches & 60-day consumption histories
│   └── medicines.json     # 10 essential medicines with lead times (2-7 days)
├── frontend/              # React + Vite dashboard
├── scripts/
│   └── seed_data.py       # Deterministic generator for /data/*.json
├── tests/
│   └── test_engine_and_api.py
├── Dockerfile             # Multi-stage build (Vite build -> FastAPI runtime)
├── requirements.txt
└── README.md
```

---

## How to Run Locally

### 1. (Optional) Refresh seed data to today's date
```bash
python scripts/seed_data.py
```

### 2. Run Backend + Built Frontend (Single Server)
```bash
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..

# Optional: enable live Gemini explanations
export GEMINI_API_KEY="your-gemini-api-key"   # PowerShell: $env:GEMINI_API_KEY="your-key"

uvicorn backend.main:app --host 0.0.0.0 --port 8080
```
Open `http://localhost:8080` (Health check: `http://localhost:8080/health`).

### 3. Frontend Hot-Reload Dev Mode (2 terminals)
```bash
# Terminal 1 (API on :8000)
uvicorn backend.main:app --reload --port 8000

# Terminal 2 (Vite on :5173, proxies /api and /health to :8000)
cd frontend && npm run dev
```

### 4. Run Tests
```bash
pytest -v
```

---

## Docker & Google Cloud Run Deploy

### Build & Run Container Locally
```bash
docker build -t medsupply-ai .
docker run -p 8080:8080 -e GEMINI_API_KEY="your-gemini-api-key" medsupply-ai
```

### Deploy Directly to Google Cloud Run
```bash
gcloud run deploy medsupply-ai \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars GEMINI_API_KEY="your-gemini-api-key"
```

---

## Live Link

- **Production URL:** *Pending Cloud Run deployment (`gcloud run deploy medsupply-ai --source .`)*

## Screenshots

- **Dashboard Overview & Stockout Alerts:** *Add screenshot of summary cards + color-coded alerts list*
- **Transfer Proposals & Procurement Plan:** *Add screenshot showing Approve/Reject workflow recalculating supplier orders*
- **AI Explanation Side Panel & Run-Out Chart:** *Add screenshot showing 14-day consumption + projected run-out SVG chart and 3-part Gemini explanation*
