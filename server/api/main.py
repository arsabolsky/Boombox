"""Boombox API: one API for the clients and the dashboard. This file only puts the pieces together.

  ingest/routes.py       client:     POST /api/v1/clients, GET /api/v1/poll/queries, POST /api/v1/results
  remediation/routes.py  client:     GET /api/v1/poll/remediations
  dashboard/routes.py    dashboard:  clients, fix script review, extra queries (see that file)

Everything uses the same PostgreSQL database (server/database).

Run it:   uv run uvicorn main:app --reload --port 8080     then open http://localhost:8080/docs
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse

from dashboard.routes import router as dashboard_router
from ingest.queries import add_missing_default_queries
from ingest.routes import router as client_router
from platform_config import configuration, router as platform_settings_router
from remediation.routes import router as remediation_router
from schemas import Health
from storage.database import database_ok, ensure_schema


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()  # tables added after the first schema.sql (judge, settings, AI costs)
    # Clients registered before queries moved into the database get their defaults once.
    add_missing_default_queries()
    if not configuration().configured("DISCORD_WEBHOOK_URL"):
        logging.getLogger("uvicorn.error").info(
            "Discord notifications are inactive: the optional DISCORD_WEBHOOK_URL is not configured."
        )
    yield


app = FastAPI(title="Boombox API", description=__doc__, lifespan=lifespan)
app.include_router(client_router)
app.include_router(remediation_router)
app.include_router(dashboard_router)
app.include_router(platform_settings_router)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health", response_model=Health, tags=["health"], responses={503: {"model": Health}})
def health():
    """Is the API up, and can it reach the database? 503 if the database is down."""
    if database_ok():
        return Health(status="ok", database="ok")
    return JSONResponse(status_code=503, content=Health(status="degraded", database="unreachable").model_dump())
