from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    calls,
    chat,
    dashboard,
    documents,
    internal,
    public_chat,
    realtime,
    speech,
    telephony,
    users,
)

api_router = APIRouter()
for module in (
    auth,
    users,
    documents,
    chat,
    public_chat,
    calls,
    telephony,
    speech,
    realtime,
    dashboard,
    internal,
):
    api_router.include_router(module.router)
