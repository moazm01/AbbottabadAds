from fastapi import APIRouter, Query

from db import get_db
from queries.pipelines import _sanitize_for_json

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("")
async def list_assets(
    corridor: str | None = Query(default=None),
    category: str | None = Query(default=None),
):
    db = get_db()
    filt: dict = {}
    if corridor and corridor != "All":
        filt["corridor"] = corridor
    if category:
        filt["category"] = category

    docs = await db["urban_assets"].find(
        filt, {"_id": 0, "buffer_75m_geometry": 0}
    ).to_list(length=200)

    features = [
        {
            "type": "Feature",
            "id": d["asset_id"],
            "geometry": d["geometry"],
            "properties": {
                "asset_id": d["asset_id"],
                "name": d["name"],
                "category": d["category"],
                "corridor": d["corridor"],
                "status": d["status"],
                "connected_asset_ids": d.get("connected_asset_ids", []),
                "attributes": d.get("attributes", {}),
            },
        }
        for d in docs
    ]
    return {"type": "FeatureCollection", "features": _sanitize_for_json(features)}


@router.get("/stations")
async def list_stations():
    db = get_db()
    stations = await db["monitoring_stations"].find({}, {"_id": 0}).to_list(length=30)
    for st in stations:
        latest = await (
            db["environment_readings"]
            .find({"metadata.station_id": st["station_id"]}, {"_id": 0})
            .sort("timestamp", -1)
            .limit(1)
            .to_list(length=1)
        )
        st["latest_reading"] = _sanitize_for_json(latest[0]) if latest else None
    return {"stations": _sanitize_for_json(stations)}
