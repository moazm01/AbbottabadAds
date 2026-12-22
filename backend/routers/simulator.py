import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pymongo.errors import WriteError

from db import get_db
from schemas.models import (
    RawJsonInsertRequest,
    SensorOverrideRequest,
    SimulatorSpeedRequest,
)
from services.change_streams import broadcaster
from services.simulator import sensor_engine

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


@router.get("/status")
async def simulator_status():
    return sensor_engine.status()


@router.post("/config")
async def simulator_config(payload: SimulatorSpeedRequest):
    sensor_engine.enabled = payload.enabled
    sensor_engine.interval_seconds = payload.interval_seconds
    return sensor_engine.status()


@router.post("/reading")
async def inject_manual_reading(payload: SensorOverrideRequest):
    db = get_db()
    station = await db["monitoring_stations"].find_one({"station_id": payload.station_id})
    if not station:
        raise HTTPException(status_code=404, detail=f"Station '{payload.station_id}' not found")

    now = datetime.now(timezone.utc)
    corridor = station["corridor"]

    env_doc = {
        "timestamp": now,
        "metadata": {
            "station_id": payload.station_id,
            "corridor": corridor,
            "source_id": "src_manual_demo",
        },
        "pm25": payload.pm25,
        "co_ppm": payload.co_ppm,
        "temp_c": payload.temp_c,
        "humidity": payload.humidity,
        "rainfall_mm": payload.rainfall_mm,
        "quality_flag": "suspect" if payload.pm25 > 150 else "valid",
    }
    await db["environment_readings"].insert_one(env_doc)

    # Also update road traffic in same corridor so correlation stays intact
    road = await db["urban_assets"].find_one({"category": "road", "corridor": corridor})
    if road:
        cap = road.get("attributes", {}).get("capacity", 140)
        congestion = min(0.99, round(payload.vehicle_count / max(cap * 1.1, 1), 3))
        await db["traffic_observations"].insert_one(
            {
                "timestamp": now,
                "road_meta": {
                    "asset_id": road["asset_id"],
                    "corridor": corridor,
                    "source_id": "src_manual_demo",
                },
                "vehicle_count": payload.vehicle_count,
                "avg_speed_kmh": payload.avg_speed_kmh,
                "congestion_index": congestion,
                "peak_flag": congestion > 0.7,
            }
        )

    if payload.pm25 > 150:
        await broadcaster.publish(
            {
                "id": f"manual_pm_{payload.station_id}_{int(now.timestamp())}",
                "kind": "pollution_spike",
                "source": "Manual Sensor Override",
                "title": f"Manual Air Spike ({payload.pm25} ug/m3) at {station['name']}",
                "corridor": corridor,
                "severity": 5,
                "timestamp": now.isoformat(),
            }
        )

    return {
        "inserted": True,
        "source_id": "src_manual_demo",
        "station_id": payload.station_id,
        "corridor": corridor,
        "alert_triggered": payload.pm25 > 150,
    }


@router.post("/raw-insert")
async def insert_raw_json(payload: RawJsonInsertRequest):
    """Direct schema-validated insertion endpoint so visitors/examiners can test $jsonSchema."""
    db = get_db()
    doc = dict(payload.document)
    if payload.collection == "issue_reports":
        now = datetime.now(timezone.utc)
        doc.setdefault("report_id", f"iss_raw_{uuid.uuid4().hex[:6]}")
        doc.setdefault("created_at", now)
        doc.setdefault("resolved_at", None)
        doc.setdefault("source_id", "src_manual_demo")
        if "status_history" not in doc and isinstance(doc.get("status"), str):
            doc["status_history"] = [
                {
                    "status": doc["status"],
                    "changed_by": "Quick JSON Injector",
                    "note": "Inserted via Control Room",
                    "timestamp": now,
                }
            ]
    else:
        doc.setdefault("timestamp", datetime.now(timezone.utc))

    try:
        await db[payload.collection].insert_one(doc)
    except WriteError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"MongoDB $jsonSchema validation failed: {exc.details.get('errmsg', str(exc)) if exc.details else str(exc)}",
        )

    return {"accepted": True, "collection": payload.collection}


@router.post("/scenario/{scenario_name}")
async def trigger_scenario(scenario_name: str):
    db = get_db()
    now = datetime.now(timezone.utc)

    if scenario_name == "monsoon_flood":
        await db["environment_readings"].insert_one(
            {
                "timestamp": now,
                "metadata": {
                    "station_id": "stn_supply_dhq",
                    "corridor": "Supply Bazaar",
                    "source_id": "src_manual_demo",
                },
                "pm25": 42.0,
                "co_ppm": 1.6,
                "temp_c": 18.0,
                "humidity": 96.0,
                "rainfall_mm": 38.5,
                "quality_flag": "valid",
            }
        )
        await db["traffic_observations"].insert_one(
            {
                "timestamp": now,
                "road_meta": {
                    "asset_id": "road_dhq_bypass",
                    "corridor": "Supply Bazaar",
                    "source_id": "src_manual_demo",
                },
                "vehicle_count": 148,
                "avg_speed_kmh": 8.5,
                "congestion_index": 0.94,
                "peak_flag": True,
            }
        )
        await db["urban_assets"].update_one(
            {"asset_id": "road_dhq_bypass"},
            {"$set": {"status": "blocked"}},
        )
        rid = f"iss_monsoon_{uuid.uuid4().hex[:6]}"
        await db["issue_reports"].insert_one(
            {
                "report_id": rid,
                "title": "Monsoon Flash Flood Blocking DHQ Ambulance Gate",
                "category": "blocked_drain",
                "severity": 5,
                "location": {"type": "Point", "coordinates": [73.2212, 34.1457]},
                "linked_asset_id": "road_dhq_bypass",
                "corridor": "Supply Bazaar",
                "estimated_repair_hours": 3.0,
                "created_at": now,
                "resolved_at": None,
                "status": "open",
                "source_id": "src_manual_demo",
                "status_history": [
                    {
                        "status": "open",
                        "changed_by": "Monsoon Scenario Trigger",
                        "note": "38.5mm/h storm surge detected",
                        "timestamp": now,
                    }
                ],
            }
        )
        return {
            "scenario": "monsoon_flood",
            "report_id": rid,
            "road_blocked": "road_dhq_bypass",
            "message": "Monsoon storm injected: 38.5mm rain + DHQ drain flood + road blocked.",
        }

    if scenario_name == "school_rush":
        for sid, corr in [("stn_mandian_ayub", "Mandian"), ("stn_kakul_burnhall", "Kakul Road")]:
            await db["environment_readings"].insert_one(
                {
                    "timestamp": now,
                    "metadata": {"station_id": sid, "corridor": corr, "source_id": "src_manual_demo"},
                    "pm25": 172.0,
                    "co_ppm": 4.9,
                    "temp_c": 23.0,
                    "humidity": 54.0,
                    "rainfall_mm": 0.0,
                    "quality_flag": "suspect",
                }
            )
        await db["urban_assets"].update_one(
            {"asset_id": "road_kakul_south"},
            {"$set": {"status": "congested"}},
        )
        rid = f"iss_rush_{uuid.uuid4().hex[:6]}"
        await db["issue_reports"].insert_one(
            {
                "report_id": rid,
                "title": "School Van Gridlock at Burn Hall Crossing",
                "category": "road_blockage",
                "severity": 4,
                "location": {"type": "Point", "coordinates": [73.2306, 34.1897]},
                "linked_asset_id": "road_mansehra_mid",
                "corridor": "Mansehra Road",
                "estimated_repair_hours": 1.5,
                "created_at": now,
                "resolved_at": None,
                "status": "open",
                "source_id": "src_manual_demo",
                "status_history": [
                    {
                        "status": "open",
                        "changed_by": "School Rush Trigger",
                        "note": "Morning congestion bottleneck",
                        "timestamp": now,
                    }
                ],
            }
        )
        await broadcaster.publish(
            {
                "id": f"rush_pm_{int(now.timestamp())}",
                "kind": "pollution_spike",
                "source": "School Rush Scenario",
                "title": "School-Zone Exhaust Spike (172 ug/m3) at Mandian & Kakul Rd",
                "corridor": "Mandian",
                "severity": 4,
                "timestamp": now.isoformat(),
            }
        )
        return {
            "scenario": "school_rush",
            "report_id": rid,
            "message": "School Rush injected: 172 ug/m3 PM2.5 + Burn Hall crossing bottleneck.",
        }

    raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_name}'")


@router.post("/reset")
async def reset_demo_overrides():
    """Removes manual demo overrides and live-stream test spikes, restoring baseline road states."""
    db = get_db()
    del_iss = await db["issue_reports"].delete_many({"source_id": "src_manual_demo"})
    # Restore baseline road statuses
    await db["urban_assets"].update_many({"category": "road"}, {"$set": {"status": "open"}})
    await db["urban_assets"].update_many(
        {"asset_id": {"$in": ["road_supply_main", "road_fawara_link", "road_mandian_south"]}},
        {"$set": {"status": "congested"}},
    )
    # Re-open any seeded open issues if they were resolved during demo
    await db["issue_reports"].update_many(
        {"report_id": {"$in": ["iss_001", "iss_002", "iss_005", "iss_010"]}},
        {"$set": {"status": "open", "resolved_at": None}},
    )
    return {
        "reset": True,
        "manual_issues_removed": del_iss.deleted_count,
        "message": "Demo restored to clean baseline.",
    }
