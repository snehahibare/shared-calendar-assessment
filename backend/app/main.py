"""FastAPI application entrypoint for the shared calendar backend."""

from __future__ import annotations

import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import ensure_indexes
from app.gcal import warm_credentials
from app.routes_events import router as events_router
from app.routes_mcp import router as mcp_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup warm check: verify MongoDB connectivity/indexes and warm Google OAuth."""
    ensure_indexes()
    warm_credentials()
    logger.info("Startup warm check passed: MongoDB and Google OAuth credentials ready.")
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(title="Shared Google Calendar API", lifespan=lifespan)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )

    @application.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Return a safe JSON 500 for unexpected errors without dropping connections."""
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        logger.error(
            "Unhandled exception on %s %s: %s\n%s",
            request.method,
            request.url.path,
            type(exc).__name__,
            tb,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "error": type(exc).__name__,
            },
        )

    application.include_router(events_router)
    application.include_router(mcp_router)
    return application


app = create_app()
