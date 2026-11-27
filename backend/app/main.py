import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.doses import router as doses_router
from app.api.medicamentos import router as medicamentos_router
from app.api.notifications import router as notifications_router
from app.api.recetas import router as recetas_router
from app.api.treatments import router as treatments_router
from app.api.today import router as today_router
from app.api.push import router as push_router
from app.api.privacy import router as privacy_router
from app.api.chat import router as chat_router
from app.api.privacy_safety import install_privacy_safety
from app.services.cima_client import get_frontend_origins
from app.core.config import get_settings
from app.db.session import create_tables_for_development
from app.db.session import get_session_factory
from app.db.session import dispose_engine
from app.api.operations import RequestOperations, router as operations_router
from app.core.observability import configure_logging
from app.repositories.registry import get_prescription_repository
from app.services.prescription_retention import maintain_prescription_drafts
from app.services.account_retention import maintain_account_metadata
from app.core.security import validate_security_configuration


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if not settings.is_test:
        configure_logging()
    validate_security_configuration(settings, get_frontend_origins())
    if not settings.database_url and not settings.allow_in_memory_repository:
        raise RuntimeError(
            "DATABASE_URL es obligatorio. Consulta README.md para arrancar PostgreSQL con Docker Compose."
        )
    if settings.database_url and settings.auto_create_tables:
        await create_tables_for_development()
    retention = (
        asyncio.create_task(maintain_prescription_drafts(get_prescription_repository()))
        if settings.database_url and not settings.is_test
        else None
    )
    account_retention = (
        asyncio.create_task(maintain_account_metadata(get_session_factory()))
        if settings.database_url and not settings.is_test
        else None
    )
    try:
        yield
    finally:
        for task in (retention, account_retention):
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        await dispose_engine()


app = FastAPI(
    title="App Medica API",
    description="API para consultar informacion oficial de medicamentos desde CIMA/AEMPS.",
    version="1.0.0",
    lifespan=lifespan,
)
install_privacy_safety(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_frontend_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.url.path.startswith("/api/")
        and request.method not in ("GET", "HEAD", "OPTIONS")
        and (request.headers.get("sec-fetch-site") == "cross-site" or (origin and origin not in get_frontend_origins()))
    ):
        return JSONResponse(
            {"detail": "Origen de solicitud no permitido."}, status_code=403, headers={"Cache-Control": "no-store"}
        )
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.add_middleware(RequestOperations)
app.include_router(operations_router, prefix="/health", tags=["operations"])


app.include_router(medicamentos_router, prefix="/api/medicamentos", tags=["medicamentos"])
app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(recetas_router, prefix="/api/recetas", tags=["recetas"])
app.include_router(treatments_router, prefix="/api/treatments", tags=["treatments"])
app.include_router(doses_router, prefix="/api/doses", tags=["doses"])
app.include_router(notifications_router, prefix="/api/notifications", tags=["notifications"])
app.include_router(today_router, prefix="/api/today", tags=["today"])
app.include_router(push_router, prefix="/api/push", tags=["push"])
app.include_router(privacy_router, prefix="/api/privacy", tags=["privacy"])
app.include_router(chat_router, prefix="/api/chat", tags=["chat"])
