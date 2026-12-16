from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from gitsherlock.api.limiter import limiter
from gitsherlock.api.routes.auth import router as auth_router
from gitsherlock.api.routes.health import router as health_router
from gitsherlock.api.routes.investigations import (
    router as investigations_router,
)
from gitsherlock.api.routes.repositories import (
    router as repositories_router,
)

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
