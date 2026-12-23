"""FastAPI application entrypoint for Twiggy Genie."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.agent import router as agent_router
from app.api.auth import router as auth_router
from app.api.commerce import router as commerce_router
from app.config import BASE_DIR, get_settings
from app.database import Base, engine
from app.mcp.server import create_mcp_asgi_app, mcp_server
from app.scripts.seed_data import seed_database
from app.simulator.order_simulator import order_simulator_loop

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_database()

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(order_simulator_loop(stop_event))
    async with mcp_server.session_manager.run():
        try:
            yield
        finally:
            stop_event.set()
            await sim_task


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth_router)
    application.include_router(commerce_router)
    application.include_router(agent_router)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name}

    if FRONTEND_DIST.exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @application.get("/", include_in_schema=False)
        def serve_spa() -> FileResponse:
            return FileResponse(str(FRONTEND_DIST / "index.html"))

    # Mount Streamable HTTP MCP server at /mcp
    application.mount("/", create_mcp_asgi_app())

    return application


app = create_app()
