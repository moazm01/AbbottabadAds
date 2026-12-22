from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from db import close_client, get_db
from routers import assets, issues, queries, simulator
from schemas.validators import ensure_collections_and_indexes
from services.change_streams import broadcaster
from services.simulator import sensor_engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = get_db()
    await ensure_collections_and_indexes(db)
    broadcaster.start()
    sensor_engine.start()
    try:
        yield
    finally:
        await sensor_engine.stop()
        await broadcaster.stop()
        await close_client()


app = FastAPI(
    title="AbbottabadAds Project — Urban Digital Twin API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(assets.router)
app.include_router(issues.router)
app.include_router(queries.router)
app.include_router(simulator.router)


@app.get("/api/health")
async def health_check():
    db = get_db()
    ping = await db.command("ping")
    return {
        "status": "ok",
        "mongo_ok": ping.get("ok") == 1,
        "database": db.name,
        "simulator_enabled": sensor_engine.enabled,
        "packets_sent": sensor_engine.packets_sent,
    }


@app.websocket("/ws/alerts")
async def alerts_websocket(ws: WebSocket):
    await broadcaster.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        broadcaster.disconnect(ws)
