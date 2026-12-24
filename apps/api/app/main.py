"""FastAPI application entrypoint for Café Growth Analyser modular monolith."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.diagnosis.router import router as diagnosis_router
from app.modules.feedback.router import router as feedback_router
from app.modules.ingestion.router import router as ingestion_router
from app.modules.menu.router import router as menu_router
from app.modules.outlets.router import router as outlets_router
from app.modules.reports.router import router as reports_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Profit-first weekly decision engine and multi-tenant BI platform for independent cafes.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(outlets_router)
app.include_router(ingestion_router)
app.include_router(menu_router)
app.include_router(analytics_router)
app.include_router(feedback_router)
app.include_router(diagnosis_router)
app.include_router(reports_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}
