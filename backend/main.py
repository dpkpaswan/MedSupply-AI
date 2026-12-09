"""FastAPI entry point for MedSupply AI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.engine import SupplyEngine
from backend.explainer import explain_alert
from backend.models import (
    AlertItem,
    ExplanationResponse,
    ExpiryItem,
    ProcurementItem,
    SummaryResponse,
    TransferActionResponse,
    TransferProposal,
)


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MEDSUPPLY_DATA_DIR", str(ROOT_DIR / "data")))
FRONTEND_DIST_DIR = Path(
    os.environ.get("MEDSUPPLY_FRONTEND_DIST", str(ROOT_DIR / "frontend" / "dist"))
)


def create_app(data_dir: Path | None = None) -> FastAPI:
    resolved_data_dir = data_dir or DATA_DIR

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = SupplyEngine.from_data_dir(resolved_data_dir)
        yield

    app = FastAPI(
        title="MedSupply AI",
        description="Medicine supply intelligence platform: shortages, expiry, transfers, procurement, and AI explanations.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _get_engine(request: Request) -> SupplyEngine:
        engine = getattr(request.app.state, "engine", None)
        if engine is None:
            engine = SupplyEngine.from_data_dir(resolved_data_dir)
            request.app.state.engine = engine
        return engine

    @app.get("/health")
    def health(request: Request) -> dict[str, object]:
        engine = _get_engine(request)
        return {
            "status": "ok",
            "facilities": len(engine.facilities),
            "medicines": len(engine.medicines),
            "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        }

    @app.get("/api/summary", response_model=SummaryResponse)
    def get_summary(request: Request) -> SummaryResponse:
        return _get_engine(request).get_summary()

    @app.get("/api/alerts", response_model=list[AlertItem])
    def get_alerts(request: Request) -> list[AlertItem]:
        return _get_engine(request).get_alerts()

    @app.get("/api/alerts/{alert_id}", response_model=AlertItem)
    def get_alert_detail(alert_id: str, request: Request) -> AlertItem:
        alert = _get_engine(request).get_alert(alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
        return alert

    @app.get("/api/expiry", response_model=list[ExpiryItem])
    def get_expiry(request: Request) -> list[ExpiryItem]:
        return _get_engine(request).get_expiry()

    @app.get("/api/transfers", response_model=list[TransferProposal])
    def get_transfers(request: Request) -> list[TransferProposal]:
        return _get_engine(request).get_transfers()

    @app.post("/api/transfers/{transfer_id}/approve", response_model=TransferActionResponse)
    def approve_transfer(transfer_id: str, request: Request) -> TransferActionResponse:
        engine = _get_engine(request)
        transfer = engine.update_transfer_status(transfer_id, "approved")
        if transfer is None:
            raise HTTPException(status_code=404, detail=f"Transfer '{transfer_id}' not found")
        return TransferActionResponse(transfer=transfer, summary=engine.get_summary())

    @app.post("/api/transfers/{transfer_id}/reject", response_model=TransferActionResponse)
    def reject_transfer(transfer_id: str, request: Request) -> TransferActionResponse:
        engine = _get_engine(request)
        transfer = engine.update_transfer_status(transfer_id, "rejected")
        if transfer is None:
            raise HTTPException(status_code=404, detail=f"Transfer '{transfer_id}' not found")
        return TransferActionResponse(transfer=transfer, summary=engine.get_summary())

    @app.get("/api/procurement", response_model=list[ProcurementItem])
    def get_procurement(request: Request) -> list[ProcurementItem]:
        return _get_engine(request).get_procurement()

    @app.get("/api/explain/{alert_id}", response_model=ExplanationResponse)
    async def explain(alert_id: str, request: Request) -> ExplanationResponse:
        context = _get_engine(request).get_alert_context(alert_id)
        if context is None:
            raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
        return await explain_alert(context)

    if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "index.html").exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="frontend-assets",
            )

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "health":
                raise HTTPException(status_code=404, detail="Not found")
            candidate = FRONTEND_DIST_DIR / full_path
            if candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

    return app


app = create_app()
