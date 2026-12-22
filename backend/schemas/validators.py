from typing import Any
from pymongo import ASCENDING, DESCENDING, GEOSPHERE
from pymongo.asynchronous.database import AsyncDatabase


URBAN_ASSETS_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["asset_id", "name", "category", "corridor", "geometry", "status"],
        "properties": {
            "asset_id": {"bsonType": "string", "minLength": 2},
            "name": {"bsonType": "string", "minLength": 2},
            "category": {
                "enum": ["road", "hospital", "school", "drain", "ward", "depot"]
            },
            "corridor": {"bsonType": "string"},
            "geometry": {
                "bsonType": "object",
                "required": ["type", "coordinates"],
                "properties": {
                    "type": {"enum": ["Point", "LineString", "Polygon"]},
                    "coordinates": {"bsonType": "array"},
                },
            },
            "connected_asset_ids": {
                "bsonType": "array",
                "items": {"bsonType": "string"},
            },
            "status": {"enum": ["open", "congested", "blocked", "active"]},
            "source_id": {"bsonType": "string"},
        },
    }
}

MONITORING_STATIONS_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["station_id", "name", "corridor", "zone_name", "location", "installed_sensors", "active"],
        "properties": {
            "station_id": {"bsonType": "string"},
            "name": {"bsonType": "string"},
            "corridor": {"bsonType": "string"},
            "zone_name": {"bsonType": "string"},
            "location": {
                "bsonType": "object",
                "required": ["type", "coordinates"],
                "properties": {
                    "type": {"enum": ["Point"]},
                    "coordinates": {"bsonType": "array", "minItems": 2, "maxItems": 2},
                },
            },
            "installed_sensors": {
                "bsonType": "array",
                "minItems": 1,
                "items": {
                    "bsonType": "object",
                    "required": ["type", "unit"],
                    "properties": {
                        "type": {"bsonType": "string"},
                        "unit": {"bsonType": "string"},
                        "calibration_date": {"bsonType": "string"},
                    },
                },
            },
            "active": {"bsonType": "bool"},
        },
    }
}

ISSUE_REPORTS_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "report_id",
            "title",
            "category",
            "severity",
            "location",
            "corridor",
            "created_at",
            "status",
            "source_id",
            "status_history",
        ],
        "properties": {
            "report_id": {"bsonType": "string", "minLength": 3},
            "title": {"bsonType": "string", "minLength": 3},
            "category": {
                "enum": ["pothole", "blocked_drain", "streetlight", "road_blockage"]
            },
            "severity": {"bsonType": ["int", "long"], "minimum": 1, "maximum": 5},
            "location": {
                "bsonType": "object",
                "required": ["type", "coordinates"],
                "properties": {
                    "type": {"enum": ["Point"]},
                    "coordinates": {"bsonType": "array", "minItems": 2, "maxItems": 2},
                },
            },
            "linked_asset_id": {"bsonType": ["string", "null"]},
            "corridor": {"bsonType": "string"},
            "estimated_repair_hours": {"bsonType": ["double", "int"], "minimum": 0.5, "maximum": 48},
            "status": {"enum": ["open", "in_progress", "resolved"]},
            "source_id": {"bsonType": "string"},
            "status_history": {
                "bsonType": "array",
                "minItems": 1,
                "items": {
                    "bsonType": "object",
                    "required": ["status", "changed_by", "timestamp"],
                    "properties": {
                        "status": {"enum": ["open", "in_progress", "resolved"]},
                        "changed_by": {"bsonType": "string"},
                        "note": {"bsonType": "string"},
                    },
                },
            },
        },
    }
}

USERS_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["user_id", "name", "email", "role"],
        "properties": {
            "user_id": {"bsonType": "string"},
            "name": {"bsonType": "string"},
            "email": {"bsonType": "string"},
            "role": {"enum": ["citizen", "operator", "admin"]},
            "assigned_zone": {"bsonType": "string"},
        },
    }
}

DATA_SOURCES_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["source_id", "name", "type"],
        "properties": {
            "source_id": {"bsonType": "string"},
            "name": {"bsonType": "string"},
            "type": {
                "enum": [
                    "osm_real",
                    "synthetic_historical",
                    "synthetic_live_stream",
                    "manual_demo_override",
                ]
            },
            "generation_notes": {"bsonType": "string"},
        },
    }
}

CORRIDOR_HEALTH_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["corridor", "health_score", "grade"],
        "properties": {
            "corridor": {"bsonType": "string"},
            "health_score": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 100},
            "grade": {"enum": ["A", "B", "C", "D", "F"]},
        },
    }
}


STANDARD_COLLECTIONS: dict[str, dict[str, Any]] = {
    "urban_assets": URBAN_ASSETS_SCHEMA,
    "monitoring_stations": MONITORING_STATIONS_SCHEMA,
    "issue_reports": ISSUE_REPORTS_SCHEMA,
    "users": USERS_SCHEMA,
    "data_sources": DATA_SOURCES_SCHEMA,
    "corridor_health_snapshots": CORRIDOR_HEALTH_SCHEMA,
}


async def ensure_collections_and_indexes(db: AsyncDatabase) -> None:
    existing = set(await db.list_collection_names())

    # 1. Native Time-Series Collections
    if "environment_readings" not in existing:
        await db.create_collection(
            "environment_readings",
            timeseries={
                "timeField": "timestamp",
                "metaField": "metadata",
                "granularity": "minutes",
            },
        )
    if "traffic_observations" not in existing:
        await db.create_collection(
            "traffic_observations",
            timeseries={
                "timeField": "timestamp",
                "metaField": "road_meta",
                "granularity": "minutes",
            },
        )

    # 2. Standard Collections with strict $jsonSchema validation
    for name, validator in STANDARD_COLLECTIONS.items():
        if name not in existing:
            await db.create_collection(
                name,
                validator=validator,
                validationLevel="strict",
                validationAction="error",
            )
        else:
            await db.command(
                {
                    "collMod": name,
                    "validator": validator,
                    "validationLevel": "strict",
                    "validationAction": "error",
                }
            )

    # 3. Indexes (idempotent)
    await db["urban_assets"].create_index([("asset_id", ASCENDING)], unique=True, name="uq_asset_id")
    await db["urban_assets"].create_index([("geometry", GEOSPHERE)], name="geo_asset_geometry")
    await db["urban_assets"].create_index(
        [("buffer_75m_geometry", GEOSPHERE)],
        sparse=True,
        name="geo_road_buffer_75m",
    )
    await db["urban_assets"].create_index(
        [("category", ASCENDING), ("corridor", ASCENDING)],
        name="idx_asset_cat_corridor",
    )

    await db["monitoring_stations"].create_index([("station_id", ASCENDING)], unique=True, name="uq_station_id")
    await db["monitoring_stations"].create_index([("location", GEOSPHERE)], name="geo_station_loc")

    await db["environment_readings"].create_index(
        [("metadata.station_id", ASCENDING), ("timestamp", DESCENDING)],
        name="esr_env_station_time",
    )
    await db["environment_readings"].create_index(
        [("metadata.corridor", ASCENDING), ("timestamp", DESCENDING)],
        name="esr_env_corridor_time",
    )

    await db["traffic_observations"].create_index(
        [("road_meta.asset_id", ASCENDING), ("timestamp", DESCENDING)],
        name="esr_traffic_asset_time",
    )
    await db["traffic_observations"].create_index(
        [("road_meta.corridor", ASCENDING), ("timestamp", DESCENDING)],
        name="esr_traffic_corridor_time",
    )

    await db["issue_reports"].create_index([("report_id", ASCENDING)], unique=True, name="uq_report_id")
    await db["issue_reports"].create_index([("location", GEOSPHERE)], name="geo_issue_loc")
    await db["issue_reports"].create_index(
        [("status", ASCENDING), ("severity", DESCENDING), ("created_at", ASCENDING)],
        partialFilterExpression={"status": "open"},
        name="idx_open_issues_priority",
    )
    await db["issue_reports"].create_index(
        [("linked_asset_id", ASCENDING), ("status", ASCENDING)],
        name="idx_issue_asset_status",
    )
    await db["issue_reports"].create_index(
        [("corridor", ASCENDING), ("created_at", DESCENDING)],
        name="idx_issue_corridor_time",
    )

    await db["users"].create_index([("user_id", ASCENDING)], unique=True, name="uq_user_id")
    await db["users"].create_index([("email", ASCENDING)], unique=True, name="uq_user_email")
    await db["data_sources"].create_index([("source_id", ASCENDING)], unique=True, name="uq_source_id")
    await db["corridor_health_snapshots"].create_index(
        [("corridor", ASCENDING)], unique=True, name="uq_snapshot_corridor"
    )
