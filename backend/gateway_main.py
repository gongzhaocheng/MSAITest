"""AppGateway standalone entry: uvicorn gateway_main:app --host 127.0.0.1 --port 8889 (single worker)."""

from fastapi import FastAPI

from app.gateway.agent_ws import router as agent_ws_router
from app.gateway.control_ws import router as control_ws_router
from app.gateway.internal_api import router as internal_api_router
from app.gateway.reports import router as reports_router

app = FastAPI(title="MSAITest AppGateway", version="0.1.0")

app.include_router(agent_ws_router)
app.include_router(control_ws_router)
app.include_router(internal_api_router)
app.include_router(reports_router)

