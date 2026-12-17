import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from gitsherlock.api.limiter import limiter
from gitsherlock.api.routes.auth import router as auth_router
from gitsherlock.api.routes.health import router as health_router
from gitsherlock.api.routes.investigations import (
    router as investigations_router,
)
from gitsherlock.api.routes.repositories import (
    router as repositories_router,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="GitSherlock API",
    description="Evidence-driven bug investigation and verification for developers.",
    version="0.1.0",
)

app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,
)
app.add_middleware(SlowAPIMiddleware)


@app.exception_handler(IntegrityError)
async def handle_integrity_error(
    request: Request,
    exc: IntegrityError,
) -> JSONResponse:
    """Handle unexpected database integrity violations."""

    logger.exception("Database integrity error while handling request.")

    return JSONResponse(
        status_code=500,
        content={"detail": "A database integrity error occurred."},
    )


@app.exception_handler(OperationalError)
async def handle_operational_error(
    request: Request,
    exc: OperationalError,
) -> JSONResponse:
    """Handle database availability and operational failures."""

    logger.exception("Database operational error while handling request.")

    return JSONResponse(
        status_code=503,
        content={"detail": "The database is temporarily unavailable."},
    )


@app.exception_handler(SQLAlchemyError)
async def handle_sqlalchemy_error(
    request: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    """Handle unexpected SQLAlchemy errors."""

    logger.exception("Unexpected database error while handling request.")

    return JSONResponse(
        status_code=500,
        content={"detail": "A database error occurred."},
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(repositories_router)
app.include_router(investigations_router)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "Welcome to GitSherlock API",
        "docs": "/docs",
    }
