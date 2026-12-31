from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from frontdesk_db.models import User

from app.api.deps import DbSession, require
from app.core.permissions import Permission
from app.schemas.misc import DashboardSummary, HealthReport
from app.services.dashboard import DashboardService
from app.services.health import full_report

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
async def summary(
    session: DbSession,
    _: Annotated[User, Depends(require(Permission.DASHBOARD_READ))],
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> DashboardSummary:
    return await DashboardService(session).summary(days)


@router.get("/services", response_model=HealthReport, summary="Detailed service health")
async def services(_: Annotated[User, Depends(require(Permission.DASHBOARD_READ))]) -> HealthReport:
    return await full_report()
