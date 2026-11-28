from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from app.api import (
    analytics,
    auth,
    automations,
    campaigns,
    contacts,
    lists,
    logs,
    settings as settings_router,
    templates,
    webhooks,
)
from app.config import get_settings
from app.database.connection import init_db
from app.utils.logging_config import configure_logging

configure_logging()
app_settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title=app_settings.APP_NAME,
    version=app_settings.VERSION,
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(campaigns.router)
app.include_router(contacts.router)
app.include_router(lists.router)
app.include_router(templates.router)
app.include_router(automations.router)
app.include_router(analytics.router)
app.include_router(webhooks.router)
app.include_router(logs.router)
app.include_router(settings_router.router)


@app.get("/health")
@app.get("/api/health")
async def health():
    return {"status": "ok", "version": app_settings.VERSION}
