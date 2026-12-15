"""FastAPI application entry point for RetainIQ."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api.routes.agent import router as agent_router
from app.api.routes.analyses import router as analyses_router
from app.api.routes.approvals import router as approvals_router
from app.api.routes.auth import router as auth_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.customers import router as customers_router
from app.api.routes.health import router as health_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.risk import router as risk_router
from app.api.routes.tickets import router as tickets_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.db.mongodb import mongo_manager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Connect to MongoDB on startup and cleanly close on shutdown."""
    settings = get_settings()
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)
    try:
        mongo_manager.connect(settings)
    except PyMongoError as exc:
        logger.warning(
            "MongoDB connection/index setup skipped on startup (%s). "
            "Check MONGODB_URI and database availability.",
            exc.__class__.__name__,
        )

    yield

    mongo_manager.close()
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the RetainIQ FastAPI application."""
    settings = get_settings()
    setup_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="RetainIQ REST API — Turn customer signals into retention actions.",
        lifespan=lifespan,
    )

    register_exception_handlers(application)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(customers_router, prefix="/api/v1")
    application.include_router(conversations_router, prefix="/api/v1")
    application.include_router(analyses_router, prefix="/api/v1")
    application.include_router(risk_router, prefix="/api/v1")
    application.include_router(knowledge_router, prefix="/api/v1")
    application.include_router(agent_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(tickets_router, prefix="/api/v1")
    application.include_router(approvals_router, prefix="/api/v1")

    @application.get("/", tags=["Root"], summary="API root info")
    def read_root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "health": "/health",
            "docs": "/docs",
        }

    return application


app = create_app()
