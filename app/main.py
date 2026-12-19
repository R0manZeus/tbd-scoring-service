from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import events, scoring
from app.core import database
from app.core.config import get_settings
from app.core.logging_config import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    configure_logging(s.log_level)
    database.init_engine(s.database_url)
    yield
    await database.dispose_engine()


app = FastAPI(title="TradedByDesign Scoring & Analytics Service", version="1.0.0", lifespan=lifespan)
app.include_router(events.router)
app.include_router(scoring.router, prefix="/api/v1")


@app.get("/health/live", include_in_schema=False)
async def live():
    return {"status": "alive", "service": "scoring"}


@app.get("/health/ready", include_in_schema=False)
async def ready():
    try:
        async with database.get_session_factory()() as s:
            await s.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "database unavailable"}, status_code=503)
    return {"status": "ready", "service": "scoring"}
