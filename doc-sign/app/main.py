import logging

from fastapi import FastAPI, Request
from starlette.staticfiles import StaticFiles
from starlette.responses import Response

from app.api.documents import router as document_router
from app.api.fields import router as fields_router
from app.api.auth import router as auth_router
from app.api.organizations import router as organizations_router
from app.api.sessions import router as sessions_router
from app.api.signatures import router as signatures_router
from app.api.health import router as health_router
from app.api.pages import router as pages_router
from app.api.users import router as users_router
from app.core.config import settings
from app.core.constants import THUMBNAILS_DIR
from app.core.kafka_producer import shutdown_producer
from app.database.base import Base
from app.models import *  # noqa: F401, F403 — ensures all models register with Base.metadata

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)

app = FastAPI(
    title="DocSign API",
    version="0.2.0",
    description="Commercial-grade document signing platform — Sprint 6",
)


@app.on_event("shutdown")
async def _shutdown_kafka() -> None:
    await shutdown_producer()


# ── CORS (development) ────────────────────────────────────────────────────────

@app.middleware("http")
async def cors_handler(request: Request, call_next):
    if request.method == "OPTIONS":
        return Response(
            status_code=200,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, PATCH",
                "Access-Control-Allow-Headers": "*",
                "Access-Control-Max-Age": "86400",
            },
        )
    response = await call_next(request)
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response


# ── Static files — thumbnail images ──────────────────────────────────────────

_thumbnails_dir = settings.STORAGE_ROOT / THUMBNAILS_DIR
_thumbnails_dir.mkdir(parents=True, exist_ok=True)

app.mount(
    "/thumbnails",
    StaticFiles(directory=str(_thumbnails_dir)),
    name="thumbnails",
)


# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(health_router)

app.include_router(
    users_router,
    prefix="/users",
    tags=["Users"],
)

app.include_router(
    document_router,
    prefix="/documents",
    tags=["Documents"],
)

app.include_router(
    pages_router,
    prefix="/documents-view",
    tags=["Pages"],
)

app.include_router(fields_router)
app.include_router(signatures_router)
app.include_router(sessions_router)
app.include_router(auth_router)
app.include_router(organizations_router)
