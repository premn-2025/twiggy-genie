"""The web app: REST routes under /api, and the MCP server at /mcp."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from agent.routes import router as chat_router
from agent.voice import router as voice_router
from api import weather
from api.db import engine
from api.errors import ServiceError
from api.guard import Guard
from api.mcp_server import mcp, mcp_app
from api.routes import router
from api.table_routes import router as table_router


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():  # a mounted app's own startup does not run, so start it here
        yield


app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)
app.add_middleware(Guard)
app.include_router(router)
app.include_router(chat_router)
app.include_router(voice_router)
app.include_router(table_router)


@app.exception_handler(ServiceError)
def service_error(request, error: ServiceError):
    return JSONResponse({"code": error.code, "message": error.message}, status_code=error.status)


@app.exception_handler(RequestValidationError)
def invalid_request(request, error: RequestValidationError):
    """FastAPI's own answer repeats what was sent, which could be a password. This one gives only the place and the reason."""
    return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in error.errors()]}, status_code=422)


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
            "weather": weather.last_call,
        }


# Last, because it catches every other path. mcp_app already has /mcp in it; mounting at "/mcp" would make it /mcp/mcp.
app.mount("/", mcp_app)
