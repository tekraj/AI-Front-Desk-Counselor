"""Unversioned health endpoints for orchestrators (Docker, k8s, load balancers)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import __version__
from app.services.health import readiness

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness: process is up")
async def live() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/ready", summary="Readiness: database and Redis reachable")
async def ready() -> JSONResponse:
    services = await readiness()
    ok = all(s.status == "up" for s in services)
    return JSONResponse(
        {"status": "ok" if ok else "down", "services": [s.model_dump() for s in services]},
        status_code=200 if ok else 503,
    )
