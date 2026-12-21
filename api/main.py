"""The web app. The /mcp server will be added to this same app."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from api.db import engine
from api.errors import ServiceError
from api.routes import router

app = FastAPI(title="Twiggy Genie API")
app.include_router(router)


@app.exception_handler(ServiceError)
def service_error(request, error: ServiceError):
    return JSONResponse({"code": error.code, "message": error.message}, status_code=error.status)


@app.get("/health")
def health():
    """For the keep-alive ping. Does not touch the database, so Neon can still go to sleep."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """For checking a deployment by hand: proves the database is reachable and seeded."""
    with engine.connect() as conn:
        return {
            "restaurants": conn.scalar(text("SELECT count(*) FROM restaurants")),
            "dishes": conn.scalar(text("SELECT count(*) FROM dishes")),
        }
