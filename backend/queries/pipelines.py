"""
Parameterized MongoDB 7.0 Aggregation Pipelines for Q1 through Q15,
plus live explain('executionStats') extraction for X-Ray & Q10 benchmarks.
"""
import copy
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase


def _sanitize_for_json(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return 0.0
    return obj


def _extract_explain_summary(explain_doc: dict[str, Any]) -> dict[str, Any]:
    """Pull concise executionStats from both standard and sharded/TS explain shapes."""
    exec_stats = explain_doc.get("executionStats", {})
    if not exec_stats and "stages" in explain_doc:
        # Pipeline explain wrapper (e.g., $cursor stage)
        for st in explain_doc["stages"]:
            if "$cursor" in st and "executionStats" in st["$cursor"]:
                exec_stats = st["$cursor"]["executionStats"]
                break

    winning_plan = (
        explain_doc.get("queryPlanner", {}).get("winningPlan", {})
        or (
            explain_doc.get("stages", [{}])[0]
            .get("$cursor", {})
            .get("queryPlanner", {})
            .get("winningPlan", {})
        )
    )

    def _collect_stages(plan: dict[str, Any], out: list[str]) -> None:
        if not isinstance(plan, dict):
            return
        if "stage" in plan:
            out.append(plan["stage"])
        if "inputStage" in plan:
            _collect_stages(plan["inputStage"], out)
        for child in plan.get("inputStages", []):
            _collect_stages(child, out)
        if "queryPlan" in plan:
            _collect_stages(plan["queryPlan"], out)

    stages: list[str] = []
    _collect_stages(winning_plan, stages)
    scan_type = "IXSCAN" if any("IXSCAN" in s or "GEO_NEAR" in s for s in stages) else "COLLSCAN"

    return {
        "scan_type": scan_type,
        "stages": stages[:6],
        "execution_time_ms": exec_stats.get("executionTimeMillis", 0),
        "docs_examined": exec_stats.get("totalDocsExamined", 0),
        "keys_examined": exec_stats.get("totalKeysExamined", 0),
        "n_returned": exec_stats.get("nReturned", 0),
    }


async def run_pipeline(
    db: AsyncDatabase,
    collection: str,
    pipeline: list[dict[str, Any]],
    explain: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    cursor = await db[collection].aggregate(pipeline)
    docs = await cursor.to_list(length=500)
    explain_stats = None
    if explain:
        try:
            raw_explain = await db.command(
                "explain",
                {"aggregate": collection, "pipeline": pipeline, "cursor": {}},
                verbosity="executionStats",
            )
            explain_stats = _extract_explain_summary(raw_explain)
        except Exception as exc:
            explain_stats = {"scan_type": "INFO", "error": str(exc), "execution_time_ms": 0}
    return _sanitize_for_json(docs), explain_stats


# ---------------------------------------------------------------------------
# Q1: Emergency Facility Buffer & Urgency Triage
# ---------------------------------------------------------------------------
async def run_q01(
    db: AsyncDatabase,
    radius_m: int = 500,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    fac_match: dict[str, Any] = {"category": {"$in": ["hospital", "school"]}}
    if corridor and corridor != "All":
        fac_match["corridor"] = corridor

    now = datetime.now(timezone.utc)
    pipeline: list[dict[str, Any]] = [
        {"$match": fac_match},
        {
            "$lookup": {
                "from": "issue_reports",
                "let": {"fac_coords": "$geometry.coordinates"},
                "pipeline": [
                    {"$match": {"status": "open"}},
                    {
                        "$addFields": {
                            "lon1": {"$degreesToRadians": {"$arrayElemAt": ["$$fac_coords", 0]}},
                            "lat1": {"$degreesToRadians": {"$arrayElemAt": ["$$fac_coords", 1]}},
                            "lon2": {"$degreesToRadians": {"$arrayElemAt": ["$location.coordinates", 0]}},
                            "lat2": {"$degreesToRadians": {"$arrayElemAt": ["$location.coordinates", 1]}},
                        }
                    },
                    {
                        "$addFields": {
                            "_cos_angle": {
                                "$min": [
                                    1.0,
                                    {
                                        "$max": [
                                            -1.0,
                                            {
                                                "$add": [
                                                    {"$multiply": [{"$sin": "$lat1"}, {"$sin": "$lat2"}]},
                                                    {
                                                        "$multiply": [
                                                            {"$cos": "$lat1"},
                                                            {"$cos": "$lat2"},
                                                            {"$cos": {"$subtract": ["$lon2", "$lon1"]}},
                                                        ]
                                                    },
                                                ]
                                            },
                                        ]
                                    },
                                ]
                            }
                        }
                    },
                    {
                        "$addFields": {
                            "distance_m": {"$round": [{"$multiply": [6371000, {"$acos": "$_cos_angle"}]}, 1]}
                        }
                    },
                    {"$match": {"distance_m": {"$lte": radius_m}}},
                    {"$project": {"lon1": 0, "lat1": 0, "lon2": 0, "lat2": 0, "_cos_angle": 0}},
                ],
                "as": "nearby_issues",
            }
        },
        {"$unwind": "$nearby_issues"},
        {
            "$addFields": {
                "hours_open": {
                    "$round": [
                        {
                            "$divide": [
                                {"$subtract": [now, "$nearby_issues.created_at"]},
                                3600000,
                            ]
                        },
                        1,
                    ]
                }
            }
        },
        {
            "$addFields": {
                "urgency_score": {
                    "$round": [
                        {
                            "$add": [
                                {"$multiply": ["$nearby_issues.severity", 18]},
                                {
                                    "$multiply": [
                                        {
                                            "$divide": [
                                                {"$max": [0, {"$subtract": [radius_m, "$nearby_issues.distance_m"]}]},
                                                max(radius_m, 1),
                                            ]
                                        },
                                        30,
                                    ]
                                },
                                {"$min": [18, {"$multiply": ["$hours_open", 0.4]}]},
                                {"$cond": [{"$eq": ["$category", "hospital"]}, 10, 0]},
                            ]
                        },
                        1,
                    ]
                }
            }
        },
        {
            "$project": {
                "facility_id": "$asset_id",
                "facility_name": "$name",
                "facility_category": "$category",
                "facility_coords": "$geometry.coordinates",
                "report_id": "$nearby_issues.report_id",
                "title": "$nearby_issues.title",
                "issue_category": "$nearby_issues.category",
                "severity": "$nearby_issues.severity",
                "corridor": "$nearby_issues.corridor",
                "linked_asset_id": "$nearby_issues.linked_asset_id",
                "issue_coords": "$nearby_issues.location.coordinates",
                "distance_m": "$nearby_issues.distance_m",
                "hours_open": 1,
                "urgency_score": 1,
                "estimated_repair_hours": "$nearby_issues.estimated_repair_hours",
            }
        },
        {"$sort": {"urgency_score": -1, "distance_m": 1}},
        {"$limit": 25},
    ]

    data, explain_stats = await run_pipeline(db, "urban_assets", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {
            "radius_m": radius_m,
            "matches_found": len(data),
            "top_urgency": data[0]["urgency_score"] if data else 0,
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q2: Traffic-to-Pollution Correlation Analysis
# ---------------------------------------------------------------------------
async def run_q02(
    db: AsyncDatabase,
    hours: int = 48,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    match_stage: dict[str, Any] = {"timestamp": {"$gte": cutoff}}
    if corridor and corridor != "All":
        match_stage["road_meta.corridor"] = corridor

    pipeline: list[dict[str, Any]] = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": {
                    "corridor": "$road_meta.corridor",
                    "hour": {"$dateTrunc": {"date": "$timestamp", "unit": "hour"}},
                },
                "avg_vehicles": {"$avg": "$vehicle_count"},
                "avg_congestion": {"$avg": "$congestion_index"},
                "avg_speed_kmh": {"$avg": "$avg_speed_kmh"},
            }
        },
        {
            "$addFields": {
                "next_hour": {"$dateAdd": {"startDate": "$_id.hour", "unit": "hour", "amount": 1}}
            }
        },
        {
            "$lookup": {
                "from": "environment_readings",
                "let": {"corr": "$_id.corridor", "hr": "$_id.hour", "next_hr": "$next_hour"},
                "pipeline": [
                    {
                        "$match": {
                            "timestamp": {"$gte": cutoff},
                            "$expr": {
                                "$and": [
                                    {"$eq": ["$metadata.corridor", "$$corr"]},
                                    {"$gte": ["$timestamp", "$$hr"]},
                                    {"$lt": ["$timestamp", "$$next_hr"]},
                                ]
                            },
                        }
                    },
                    {
                        "$group": {
                            "_id": None,
                            "avg_pm25": {"$avg": "$pm25"},
                            "avg_co_ppm": {"$avg": "$co_ppm"},
                            "avg_rain": {"$avg": "$rainfall_mm"},
                        }
                    },
                ],
                "as": "env",
            }
        },
        {"$unwind": "$env"},
        {
            "$project": {
                "corridor": "$_id.corridor",
                "hour_utc": "$_id.hour",
                "hour_label": {
                    "$dateToString": {
                        "date": "$_id.hour",
                        "format": "%m-%d %H:00",
                        "timezone": "Asia/Karachi",
                    }
                },
                "avg_vehicles": {"$round": ["$avg_vehicles", 1]},
                "avg_congestion": {"$round": ["$avg_congestion", 2]},
                "avg_speed_kmh": {"$round": ["$avg_speed_kmh", 1]},
                "avg_pm25": {"$round": ["$env.avg_pm25", 1]},
                "avg_co_ppm": {"$round": ["$env.avg_co_ppm", 2]},
                "pm25_per_100_cars": {
                    "$round": [
                        {
                            "$multiply": [
                                {"$divide": ["$env.avg_pm25", {"$max": ["$avg_vehicles", 1]}]},
                                100,
                            ]
                        },
                        1,
                    ]
                },
            }
        },
        {"$sort": {"hour_utc": 1}},
        {"$limit": 120},
    ]
    data, explain_stats = await run_pipeline(db, "traffic_observations", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {"hours_window": hours, "points": len(data)},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q3: Rolling 24-Hour Sensor Anomaly Detection (2-sigma)
# ---------------------------------------------------------------------------
async def run_q03(
    db: AsyncDatabase,
    days: int = 4,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    match_stage: dict[str, Any] = {"timestamp": {"$gte": cutoff}}
    if corridor and corridor != "All":
        match_stage["metadata.corridor"] = corridor

    pipeline: list[dict[str, Any]] = [
        {"$match": match_stage},
        {
            "$setWindowFields": {
                "partitionBy": "$metadata.station_id",
                "sortBy": {"timestamp": 1},
                "output": {
                    "rolling_mean": {
                        "$avg": "$pm25",
                        "window": {"range": [-24, 0], "unit": "hour"},
                    },
                    "rolling_std": {
                        "$stdDevPop": "$pm25",
                        "window": {"range": [-24, 0], "unit": "hour"},
                    },
                },
            }
        },
        {
            "$addFields": {
                "upper_2sigma": {
                    "$round": [
                        {"$add": ["$rolling_mean", {"$multiply": [2, "$rolling_std"]}]},
                        1,
                    ]
                },
                "rolling_mean": {"$round": ["$rolling_mean", 1]},
                "rolling_std": {"$round": ["$rolling_std", 1]},
            }
        },
        {
            "$addFields": {
                "is_anomaly": {
                    "$and": [
                        {"$gt": ["$rolling_std", 1.5]},
                        {"$gt": ["$pm25", "$upper_2sigma"]},
                    ]
                }
            }
        },
        {"$match": {"is_anomaly": True}},
        {
            "$project": {
                "station_id": "$metadata.station_id",
                "corridor": "$metadata.corridor",
                "source_id": "$metadata.source_id",
                "timestamp": 1,
                "time_pkt": {
                    "$dateToString": {
                        "date": "$timestamp",
                        "format": "%m-%d %H:%M",
                        "timezone": "Asia/Karachi",
                    }
                },
                "pm25": 1,
                "rolling_mean": 1,
                "upper_2sigma": 1,
                "excess_pm25": {"$round": [{"$subtract": ["$pm25", "$upper_2sigma"]}, 1]},
            }
        },
        {"$sort": {"timestamp": -1}},
        {"$limit": 40},
    ]
    data, explain_stats = await run_pipeline(db, "environment_readings", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {"days": days, "anomalies_detected": len(data)},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q4: Cascading Road Blockage Impact Traversal ($graphLookup)
# ---------------------------------------------------------------------------
async def run_q04(
    db: AsyncDatabase,
    road_id: str = "road_supply_main",
    explain: bool = False,
) -> dict[str, Any]:
    pipeline: list[dict[str, Any]] = [
        {"$match": {"asset_id": road_id, "category": "road"}},
        {
            "$graphLookup": {
                "from": "urban_assets",
                "startWith": "$connected_asset_ids",
                "connectFromField": "connected_asset_ids",
                "connectToField": "asset_id",
                "as": "downstream_roads",
                "maxDepth": 2,
                "depthField": "hop_level",
            }
        },
        {"$unwind": {"path": "$downstream_roads", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "origin_id": "$asset_id",
                "origin_name": "$name",
                "origin_corridor": "$corridor",
                "downstream_id": "$downstream_roads.asset_id",
                "downstream_name": "$downstream_roads.name",
                "downstream_corridor": "$downstream_roads.corridor",
                "downstream_status": "$downstream_roads.status",
                "hospital_feeder": "$downstream_roads.attributes.hospital_feeder",
                "hop": {"$add": ["$downstream_roads.hop_level", 1]},
                "geometry": "$downstream_roads.geometry",
            }
        },
        {"$match": {"downstream_id": {"$ne": None}}},
        {"$sort": {"hop": 1, "downstream_name": 1}},
    ]
    data, explain_stats = await run_pipeline(db, "urban_assets", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {
            "origin_road_id": road_id,
            "affected_roads": len(data),
            "hospital_feeders_affected": sum(1 for r in data if r.get("hospital_feeder")),
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q5: Administrative Ward Hotspot & SLA Audit ($facet + $geoWithin)
# ---------------------------------------------------------------------------
async def run_q05(db: AsyncDatabase, explain: bool = False) -> dict[str, Any]:
    wards = await db["urban_assets"].find({"category": "ward"}).to_list(length=20)
    facets: dict[str, list[dict[str, Any]]] = {}
    for w in wards:
        facets[w["asset_id"]] = [
            {"$match": {"location": {"$geoWithin": {"$geometry": w["geometry"]}}}},
            {
                "$addFields": {
                    "resolution_hours": {
                        "$cond": [
                            {"$ne": ["$resolved_at", None]},
                            {"$dateDiff": {"startDate": "$created_at", "endDate": "$resolved_at", "unit": "hour"}},
                            None,
                        ]
                    }
                }
            },
            {
                "$group": {
                    "_id": None,
                    "total_issues": {"$sum": 1},
                    "open_issues": {"$sum": {"$cond": [{"$eq": ["$status", "open"]}, 1, 0]}},
                    "resolved_issues": {"$sum": {"$cond": [{"$eq": ["$status", "resolved"]}, 1, 0]}},
                    "avg_severity": {"$avg": "$severity"},
                    "avg_repair_hours": {"$avg": "$resolution_hours"},
                }
            },
        ]

    pipeline: list[dict[str, Any]] = [{"$facet": facets}]
    raw, explain_stats = await run_pipeline(db, "issue_reports", pipeline, explain=explain)
    facet_row = raw[0] if raw else {}

    ward_rows: list[dict[str, Any]] = []
    for w in wards:
        stats = (facet_row.get(w["asset_id"]) or [{}])[0]
        ward_rows.append(
            {
                "ward_id": w["asset_id"],
                "ward_name": w["name"],
                "corridor": w["corridor"],
                "population_est": w.get("attributes", {}).get("population_est", 0),
                "total_issues": stats.get("total_issues", 0),
                "open_issues": stats.get("open_issues", 0),
                "resolved_issues": stats.get("resolved_issues", 0),
                "avg_severity": round(stats.get("avg_severity") or 0, 2),
                "avg_repair_hours": round(stats.get("avg_repair_hours") or 0, 1),
            }
        )
    ward_rows.sort(key=lambda x: (-x["open_issues"], -x["total_issues"]))

    # Keep pipeline concise in X-Ray view (avoid printing giant polygons repetitively)
    display_pipeline = [
        {
            "$facet": {
                w["asset_id"]: [
                    {"$match": {"location": {"$geoWithin": {"$geometry": {"type": "Polygon", "coordinates": "[ward_boundary]"}}}}},
                    {"$group": {"_id": None, "total_issues": {"$sum": 1}, "avg_repair_hours": {"$avg": "$resolution_hours"}}},
                ]
                for w in wards
            }
        }
    ]
    return {
        "data": ward_rows,
        "summary": {"wards_audited": len(ward_rows)},
        "pipeline": display_pipeline,
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q6: Single-Round-Trip Executive Dashboard ($facet)
# ---------------------------------------------------------------------------
async def run_q06(
    db: AsyncDatabase,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    match_stage: dict[str, Any] = {}
    if corridor and corridor != "All":
        match_stage["corridor"] = corridor

    pipeline: list[dict[str, Any]] = [
        {"$match": match_stage} if match_stage else {"$match": {}},
        {
            "$facet": {
                "sla_buckets": [
                    {"$match": {"status": "resolved", "resolved_at": {"$ne": None}}},
                    {
                        "$addFields": {
                            "repair_hours": {
                                "$dateDiff": {"startDate": "$created_at", "endDate": "$resolved_at", "unit": "hour"}
                            }
                        }
                    },
                    {
                        "$bucket": {
                            "groupBy": "$repair_hours",
                            "boundaries": [0, 6, 24, 72, 10000],
                            "default": "72h+",
                            "output": {"count": {"$sum": 1}},
                        }
                    },
                ],
                "by_category": [{"$sortByCount": "$category"}],
                "severity_summary": [
                    {
                        "$group": {
                            "_id": "$status",
                            "count": {"$sum": 1},
                            "high_severity_count": {"$sum": {"$cond": [{"$gte": ["$severity", 4]}, 1, 0]}},
                        }
                    }
                ],
            }
        },
    ]
    raw, explain_stats = await run_pipeline(db, "issue_reports", pipeline, explain=explain)
    doc = raw[0] if raw else {"sla_buckets": [], "by_category": [], "severity_summary": []}
    label_map = {0: "0–6h", 6: "6–24h", 24: "24–72h", 72: "72h+"}
    for b in doc.get("sla_buckets", []):
        b["label"] = label_map.get(b["_id"], str(b["_id"]))

    return {
        "data": [doc],
        "summary": {
            "total_issues": sum(s["count"] for s in doc.get("severity_summary", [])),
            "open_issues": next((s["count"] for s in doc.get("severity_summary", []) if s["_id"] == "open"), 0),
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q7: Corridor LineString 75m Buffer & Drainage Risk Check
# ---------------------------------------------------------------------------
async def run_q07(
    db: AsyncDatabase,
    road_id: str = "road_supply_main",
    explain: bool = False,
) -> dict[str, Any]:
    road = await db["urban_assets"].find_one({"asset_id": road_id, "category": "road"})
    if not road or "buffer_75m_geometry" not in road:
        return {"data": [], "summary": {"road_id": road_id, "open_hazards": 0}, "pipeline": [], "explain_stats": None}

    pipeline: list[dict[str, Any]] = [
        {
            "$match": {
                "status": "open",
                "category": {"$in": ["blocked_drain", "pothole", "road_blockage"]},
                "location": {"$geoWithin": {"$geometry": road["buffer_75m_geometry"]}},
            }
        },
        {
            "$project": {
                "report_id": 1,
                "title": 1,
                "category": 1,
                "severity": 1,
                "corridor": 1,
                "created_at": 1,
                "coordinates": "$location.coordinates",
            }
        },
        {"$sort": {"severity": -1, "created_at": 1}},
    ]
    data, explain_stats = await run_pipeline(db, "issue_reports", pipeline, explain=explain)
    display_pipeline = copy.deepcopy(pipeline)
    display_pipeline[0]["$match"]["location"]["$geoWithin"]["$geometry"] = {
        "type": "Polygon",
        "coordinates": f"[{road_id}_75m_buffer_polygon]",
    }
    return {
        "data": data,
        "summary": {"road_id": road_id, "road_name": road["name"], "open_hazards": len(data)},
        "pipeline": _sanitize_for_json(display_pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q8: Peak vs. Off-Peak Commuter Bottleneck Matrix ($dateToParts)
# ---------------------------------------------------------------------------
async def run_q08(
    db: AsyncDatabase,
    days: int = 14,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    match_stage: dict[str, Any] = {"timestamp": {"$gte": cutoff}}
    if corridor and corridor != "All":
        match_stage["road_meta.corridor"] = corridor

    pipeline: list[dict[str, Any]] = [
        {"$match": match_stage},
        {"$addFields": {"parts": {"$dateToParts": {"date": "$timestamp", "timezone": "Asia/Karachi"}}}},
        {
            "$addFields": {
                "period": {
                    "$switch": {
                        "branches": [
                            {
                                "case": {"$and": [{"$gte": ["$parts.hour", 7]}, {"$lt": ["$parts.hour", 10]}]},
                                "then": "morning_peak",
                            },
                            {
                                "case": {"$and": [{"$gte": ["$parts.hour", 17]}, {"$lt": ["$parts.hour", 20]}]},
                                "then": "evening_peak",
                            },
                        ],
                        "default": "off_peak",
                    }
                }
            }
        },
        {
            "$group": {
                "_id": {"asset_id": "$road_meta.asset_id", "corridor": "$road_meta.corridor", "period": "$period"},
                "avg_congestion": {"$avg": "$congestion_index"},
                "avg_speed": {"$avg": "$avg_speed_kmh"},
            }
        },
        {
            "$group": {
                "_id": {"asset_id": "$_id.asset_id", "corridor": "$_id.corridor"},
                "morning_congestion": {
                    "$max": {"$cond": [{"$eq": ["$_id.period", "morning_peak"]}, "$avg_congestion", 0]}
                },
                "evening_congestion": {
                    "$max": {"$cond": [{"$eq": ["$_id.period", "evening_peak"]}, "$avg_congestion", 0]}
                },
                "offpeak_congestion": {
                    "$max": {"$cond": [{"$eq": ["$_id.period", "off_peak"]}, "$avg_congestion", 0]}
                },
                "evening_speed": {
                    "$max": {"$cond": [{"$eq": ["$_id.period", "evening_peak"]}, "$avg_speed", 0]}
                },
            }
        },
        {
            "$lookup": {
                "from": "urban_assets",
                "localField": "_id.asset_id",
                "foreignField": "asset_id",
                "as": "road_doc",
            }
        },
        {"$unwind": {"path": "$road_doc", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "asset_id": "$_id.asset_id",
                "road_name": {"$ifNull": ["$road_doc.name", "$_id.asset_id"]},
                "corridor": "$_id.corridor",
                "morning_congestion": {"$round": ["$morning_congestion", 2]},
                "evening_congestion": {"$round": ["$evening_congestion", 2]},
                "offpeak_congestion": {"$round": ["$offpeak_congestion", 2]},
                "evening_speed_kmh": {"$round": ["$evening_speed", 1]},
                "rush_overload_ratio": {
                    "$round": [
                        {"$divide": ["$evening_congestion", {"$max": ["$offpeak_congestion", 0.05]}]},
                        2,
                    ]
                },
            }
        },
        {"$sort": {"evening_congestion": -1}},
    ]
    data, explain_stats = await run_pipeline(db, "traffic_observations", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {"roads_analyzed": len(data), "days": days},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q9: Cross-Stream Data Provenance & Completeness Audit ($unionWith)
# ---------------------------------------------------------------------------
async def run_q09(db: AsyncDatabase, explain: bool = False) -> dict[str, Any]:
    pipeline: list[dict[str, Any]] = [
        {"$project": {"stream": {"$literal": "environment_readings"}, "source_id": "$metadata.source_id"}},
        {
            "$unionWith": {
                "coll": "traffic_observations",
                "pipeline": [
                    {"$project": {"stream": {"$literal": "traffic_observations"}, "source_id": "$road_meta.source_id"}}
                ],
            }
        },
        {
            "$unionWith": {
                "coll": "issue_reports",
                "pipeline": [
                    {"$project": {"stream": {"$literal": "issue_reports"}, "source_id": "$source_id"}}
                ],
            }
        },
        {
            "$unionWith": {
                "coll": "urban_assets",
                "pipeline": [
                    {"$project": {"stream": {"$literal": "urban_assets"}, "source_id": {"$ifNull": ["$source_id", "src_osm_real"]}}}
                ],
            }
        },
        {"$group": {"_id": {"source_id": "$source_id", "stream": "$stream"}, "doc_count": {"$sum": 1}}},
        {
            "$group": {
                "_id": "$_id.source_id",
                "total_docs": {"$sum": "$doc_count"},
                "streams": {"$push": {"stream": "$_id.stream", "count": "$doc_count"}},
            }
        },
        {
            "$lookup": {
                "from": "data_sources",
                "localField": "_id",
                "foreignField": "source_id",
                "as": "meta",
            }
        },
        {"$unwind": {"path": "$meta", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "source_id": "$_id",
                "name": {"$ifNull": ["$meta.name", "$_id"]},
                "type": {"$ifNull": ["$meta.type", "unknown"]},
                "generation_notes": "$meta.generation_notes",
                "total_docs": 1,
                "streams": 1,
            }
        },
        {"$sort": {"total_docs": -1}},
    ]
    data, explain_stats = await run_pipeline(db, "environment_readings", pipeline, explain=explain)
    grand_total = sum(d["total_docs"] for d in data) or 1
    for d in data:
        d["percentage"] = round((d["total_docs"] / grand_total) * 100, 2)
    return {
        "data": data,
        "summary": {"total_audited_docs": grand_total, "source_types": len(data)},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q10: Index Efficiency & ESR Ordering Benchmark (Live explain Comparison)
# ---------------------------------------------------------------------------
async def run_q10(db: AsyncDatabase, explain: bool = True) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=6)

    # Test 1: Open high-severity issues (COLLSCAN vs Partial Compound Index)
    iss_filter = {"status": "open", "severity": {"$gte": 4}}
    iss_sort = {"severity": -1, "created_at": 1}

    iss_collscan = await db.command(
        "explain",
        {"find": "issue_reports", "filter": iss_filter, "sort": iss_sort, "hint": {"$natural": 1}},
        verbosity="executionStats",
    )
    iss_ixscan = await db.command(
        "explain",
        {"find": "issue_reports", "filter": iss_filter, "sort": iss_sort},
        verbosity="executionStats",
    )

    # Test 2: Time-Series ESR Query (road_meta.asset_id + 6h timestamp range across 77k+ traffic docs)
    ts_filter = {"road_meta.asset_id": "road_supply_main", "timestamp": {"$gte": cutoff}}
    ts_sort = {"timestamp": -1}

    ts_collscan = await db.command(
        "explain",
        {"find": "traffic_observations", "filter": ts_filter, "sort": ts_sort, "hint": {"$natural": 1}},
        verbosity="executionStats",
    )
    ts_ixscan = await db.command(
        "explain",
        {"find": "traffic_observations", "filter": ts_filter, "sort": ts_sort},
        verbosity="executionStats",
    )

    iss_bad = _extract_explain_summary(iss_collscan)
    iss_good = _extract_explain_summary(iss_ixscan)
    ts_bad = _extract_explain_summary(ts_collscan)
    ts_good = _extract_explain_summary(ts_ixscan)

    benchmarks = [
        {
            "benchmark_name": "Open High-Severity Triage (Partial Index)",
            "collection": "issue_reports",
            "index_used": "idx_open_issues_priority",
            "collscan_docs": iss_bad["docs_examined"],
            "ixscan_docs": iss_good["docs_examined"],
            "collscan_ms": iss_bad["execution_time_ms"],
            "ixscan_ms": iss_good["execution_time_ms"],
            "docs_reduction_ratio": round(
                iss_bad["docs_examined"] / max(iss_good["docs_examined"], 1), 1
            ),
        },
        {
            "benchmark_name": "6h Road Traffic Scan (ESR Time-Series Index)",
            "collection": "traffic_observations",
            "index_used": "esr_traffic_asset_time",
            "collscan_docs": ts_bad["docs_examined"],
            "ixscan_docs": ts_good["docs_examined"],
            "collscan_ms": ts_bad["execution_time_ms"],
            "ixscan_ms": ts_good["execution_time_ms"],
            "docs_reduction_ratio": round(
                ts_bad["docs_examined"] / max(ts_good["docs_examined"], 1), 1
            ),
        },
    ]

    return {
        "data": benchmarks,
        "summary": {
            "ts_collscan_docs": ts_bad["docs_examined"],
            "ts_ixscan_docs": ts_good["docs_examined"],
            "ts_speedup_ratio": benchmarks[1]["docs_reduction_ratio"],
        },
        "pipeline": [
            {"find": "traffic_observations", "filter": {"road_meta.asset_id": "road_supply_main", "timestamp": {"$gte": "6h_ago"}}, "sort": {"timestamp": -1}},
            {"note": "Compared with .hint({$natural: 1}) COLLSCAN vs ESR IXSCAN via explain('executionStats')"},
        ],
        "explain_stats": ts_good,
    }


# ---------------------------------------------------------------------------
# Q11: Repair Truck 8-Hour Shift Planner ($denseRank + Running Cumulative Sum)
# ---------------------------------------------------------------------------
async def run_q11(
    db: AsyncDatabase,
    shift_hours: float = 8.0,
    corridor: str | None = None,
    explain: bool = False,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    match_stage: dict[str, Any] = {"status": "open"}
    if corridor and corridor != "All":
        match_stage["corridor"] = corridor

    pipeline: list[dict[str, Any]] = [
        {"$match": match_stage},
        {
            "$addFields": {
                "age_hours": {"$divide": [{"$subtract": [now, "$created_at"]}, 3600000]},
                "est_hours": {"$ifNull": ["$estimated_repair_hours", 2.0]},
            }
        },
        {
            "$addFields": {
                "priority_score": {
                    "$round": [{"$add": [{"$multiply": ["$severity", 20]}, {"$min": [20, "$age_hours"]}]}, 1]
                }
            }
        },
        {
            "$setWindowFields": {
                "partitionBy": "$corridor",
                "sortBy": {"priority_score": -1},
                "output": {
                    "corridor_rank": {"$denseRank": {}},
                    "cumulative_hours": {
                        "$sum": "$est_hours",
                        "window": {"documents": ["unbounded", "current"]},
                    },
                },
            }
        },
        {
            "$addFields": {
                "shift_assignment": {
                    "$cond": [
                        {"$lte": ["$cumulative_hours", shift_hours]},
                        "Shift 1 (Today 8h)",
                        "Shift 2 (Next Day)",
                    ]
                }
            }
        },
        {
            "$project": {
                "report_id": 1,
                "title": 1,
                "category": 1,
                "corridor": 1,
                "severity": 1,
                "est_hours": 1,
                "priority_score": 1,
                "corridor_rank": 1,
                "cumulative_hours": {"$round": ["$cumulative_hours", 1]},
                "shift_assignment": 1,
            }
        },
        {"$sort": {"corridor": 1, "corridor_rank": 1}},
    ]
    data, explain_stats = await run_pipeline(db, "issue_reports", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {
            "shift_1_tasks": sum(1 for d in data if "Shift 1" in d["shift_assignment"]),
            "shift_2_tasks": sum(1 for d in data if "Shift 2" in d["shift_assignment"]),
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q12: Rain-to-Flood Delay Detector ($densify + $fill + $shift)
# ---------------------------------------------------------------------------
async def run_q12(
    db: AsyncDatabase,
    station_id: str = "stn_supply_dhq",
    hours: int = 36,
    explain: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    station_doc = await db["monitoring_stations"].find_one({"station_id": station_id})
    corridor = station_doc["corridor"] if station_doc else "Supply Bazaar"

    pipeline: list[dict[str, Any]] = [
        {"$match": {"metadata.station_id": station_id, "timestamp": {"$gte": cutoff}}},
        {
            "$group": {
                "_id": {"$dateTrunc": {"date": "$timestamp", "unit": "hour"}},
                "avg_pm25": {"$avg": "$pm25"},
                "max_rain": {"$max": "$rainfall_mm"},
            }
        },
        {"$sort": {"_id": 1}},
        {
            "$densify": {
                "field": "_id",
                "range": {"step": 1, "unit": "hour", "bounds": "full"},
            }
        },
        {
            "$addFields": {
                "was_gap_filled": {"$eq": ["$avg_pm25", None]},
                "next_hr": {"$dateAdd": {"startDate": "$_id", "unit": "hour", "amount": 1}},
            }
        },
        {
            "$fill": {
                "sortBy": {"_id": 1},
                "output": {
                    "avg_pm25": {"method": "linear"},
                    "max_rain": {"value": 0.0},
                },
            }
        },
        {
            "$lookup": {
                "from": "traffic_observations",
                "let": {"hr": "$_id", "next_hr": "$next_hr"},
                "pipeline": [
                    {
                        "$match": {
                            "road_meta.corridor": corridor,
                            "timestamp": {"$gte": cutoff},
                            "$expr": {
                                "$and": [
                                    {"$gte": ["$timestamp", "$$hr"]},
                                    {"$lt": ["$timestamp", "$$next_hr"]},
                                ]
                            },
                        }
                    },
                    {"$group": {"_id": None, "avg_speed": {"$avg": "$avg_speed_kmh"}, "avg_cong": {"$avg": "$congestion_index"}}},
                ],
                "as": "traffic",
            }
        },
        {"$unwind": {"path": "$traffic", "preserveNullAndEmptyArrays": True}},
        {
            "$setWindowFields": {
                "sortBy": {"_id": 1},
                "output": {
                    "rain_1h_ago": {"$shift": {"output": "$max_rain", "by": -1, "default": 0}},
                    "rain_2h_ago": {"$shift": {"output": "$max_rain", "by": -2, "default": 0}},
                },
            }
        },
        {
            "$project": {
                "hour_utc": "$_id",
                "hour_label": {
                    "$dateToString": {"date": "$_id", "format": "%m-%d %H:00", "timezone": "Asia/Karachi"}
                },
                "station_id": {"$literal": station_id},
                "corridor": {"$literal": corridor},
                "max_rain_mm": {"$round": ["$max_rain", 1]},
                "rain_1h_ago": {"$round": ["$rain_1h_ago", 1]},
                "rain_2h_ago": {"$round": ["$rain_2h_ago", 1]},
                "avg_pm25": {"$round": [{"$ifNull": ["$avg_pm25", 0]}, 1]},
                "avg_speed_kmh": {"$round": [{"$ifNull": ["$traffic.avg_speed", 32]}, 1]},
                "avg_congestion": {"$round": [{"$ifNull": ["$traffic.avg_cong", 0.35]}, 2]},
                "was_gap_filled": 1,
            }
        },
        {"$sort": {"hour_utc": 1}},
    ]
    data, explain_stats = await run_pipeline(db, "environment_readings", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {
            "station_id": station_id,
            "corridor": corridor,
            "hours_analyzed": len(data),
            "rainy_lag_hours": sum(1 for d in data if d["rain_2h_ago"] >= 5 or d["max_rain_mm"] >= 5),
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q13: Hospital Ambulance Access Safety Check ($graphLookup + $filter + $reduce)
# ---------------------------------------------------------------------------
async def run_q13(db: AsyncDatabase, explain: bool = False) -> dict[str, Any]:
    pipeline: list[dict[str, Any]] = [
        {"$match": {"category": "hospital"}},
        {
            "$graphLookup": {
                "from": "urban_assets",
                "startWith": "$connected_asset_ids",
                "connectFromField": "connected_asset_ids",
                "connectToField": "asset_id",
                "as": "approach_network",
                "maxDepth": 2,
                "depthField": "hop_depth",
            }
        },
        {
            "$addFields": {
                "blocked_roads": {
                    "$filter": {
                        "input": "$approach_network",
                        "as": "r",
                        "cond": {"$eq": ["$$r.status", "blocked"]},
                    }
                },
                "congested_roads": {
                    "$filter": {
                        "input": "$approach_network",
                        "as": "r",
                        "cond": {"$eq": ["$$r.status", "congested"]},
                    }
                },
                "safety_score": {
                    "$max": [
                        0,
                        {
                            "$reduce": {
                                "input": "$approach_network",
                                "initialValue": 100,
                                "in": {
                                    "$subtract": [
                                        "$$value",
                                        {
                                            "$switch": {
                                                "branches": [
                                                    {"case": {"$eq": ["$$this.status", "blocked"]}, "then": 30},
                                                    {"case": {"$eq": ["$$this.status", "congested"]}, "then": 10},
                                                ],
                                                "default": 0,
                                            }
                                        },
                                    ]
                                },
                            }
                        },
                    ]
                },
            }
        },
        {
            "$project": {
                "hospital_id": "$asset_id",
                "hospital_name": "$name",
                "corridor": 1,
                "beds": "$attributes.beds",
                "total_approach_roads": {"$size": "$approach_network"},
                "blocked_count": {"$size": "$blocked_roads"},
                "congested_count": {"$size": "$congested_roads"},
                "safety_score": 1,
                "access_status": {
                    "$switch": {
                        "branches": [
                            {"case": {"$gte": ["$safety_score", 80]}, "then": "Clear"},
                            {"case": {"$gte": ["$safety_score", 55]}, "then": "Caution"},
                        ],
                        "default": "At Risk",
                    }
                },
            }
        },
        {"$sort": {"safety_score": 1}},
    ]
    data, explain_stats = await run_pipeline(db, "urban_assets", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {
            "hospitals_checked": len(data),
            "at_risk_count": sum(1 for h in data if h["access_status"] != "Clear"),
        },
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q14: Repeat-Offender Trouble Spots (Spatial Self-$lookup + $bucketAuto)
# ---------------------------------------------------------------------------
async def run_q14(
    db: AsyncDatabase,
    radius_m: int = 150,
    explain: bool = False,
) -> dict[str, Any]:
    pipeline: list[dict[str, Any]] = [
        {
            "$lookup": {
                "from": "issue_reports",
                "let": {"cat": "$category", "coords": "$location.coordinates"},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$category", "$$cat"]}}},
                    {
                        "$addFields": {
                            "lon1": {"$degreesToRadians": {"$arrayElemAt": ["$$coords", 0]}},
                            "lat1": {"$degreesToRadians": {"$arrayElemAt": ["$$coords", 1]}},
                            "lon2": {"$degreesToRadians": {"$arrayElemAt": ["$location.coordinates", 0]}},
                            "lat2": {"$degreesToRadians": {"$arrayElemAt": ["$location.coordinates", 1]}},
                        }
                    },
                    {
                        "$addFields": {
                            "_c": {
                                "$min": [
                                    1.0,
                                    {
                                        "$max": [
                                            -1.0,
                                            {
                                                "$add": [
                                                    {"$multiply": [{"$sin": "$lat1"}, {"$sin": "$lat2"}]},
                                                    {
                                                        "$multiply": [
                                                            {"$cos": "$lat1"},
                                                            {"$cos": "$lat2"},
                                                            {"$cos": {"$subtract": ["$lon2", "$lon1"]}},
                                                        ]
                                                    },
                                                ]
                                            },
                                        ]
                                    },
                                ]
                            }
                        }
                    },
                    {"$addFields": {"dist": {"$multiply": [6371000, {"$acos": "$_c"}]}}},
                    {"$match": {"dist": {"$lte": radius_m}}},
                    {"$project": {"report_id": 1, "severity": 1, "status": 1}},
                ],
                "as": "nearby_same_type",
            }
        },
        {"$addFields": {"repeat_count": {"$size": "$nearby_same_type"}}},
        {"$match": {"repeat_count": {"$gte": 3}}},
        {
            "$group": {
                "_id": {
                    "category": "$category",
                    "corridor": "$corridor",
                    "grid_lon": {"$round": [{"$arrayElemAt": ["$location.coordinates", 0]}, 3]},
                    "grid_lat": {"$round": [{"$arrayElemAt": ["$location.coordinates", 1]}, 3]},
                },
                "sample_title": {"$first": "$title"},
                "max_repeats": {"$max": "$repeat_count"},
                "avg_severity": {"$avg": "$severity"},
                "open_now": {"$sum": {"$cond": [{"$eq": ["$status", "open"]}, 1, 0]}},
            }
        },
        {
            "$project": {
                "category": "$_id.category",
                "corridor": "$_id.corridor",
                "coordinates": ["$_id.grid_lon", "$_id.grid_lat"],
                "sample_title": 1,
                "repeat_count": "$max_repeats",
                "avg_severity": {"$round": ["$avg_severity", 1]},
                "open_now": 1,
                "chronic_tier": {
                    "$cond": [{"$gte": ["$max_repeats", 4]}, "Severe Repeat Zone", "Chronic Repeat Zone"]
                },
            }
        },
        {"$sort": {"repeat_count": -1, "avg_severity": -1}},
    ]
    data, explain_stats = await run_pipeline(db, "issue_reports", pipeline, explain=explain)
    return {
        "data": data,
        "summary": {"radius_m": radius_m, "chronic_spots": len(data)},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }


# ---------------------------------------------------------------------------
# Q15: A–F Corridor Health Grades ($percentile + $median + $merge)
# ---------------------------------------------------------------------------
async def run_q15(
    db: AsyncDatabase,
    days: int = 7,
    explain: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    now = datetime.now(timezone.utc)

    pipeline: list[dict[str, Any]] = [
        {"$match": {"timestamp": {"$gte": cutoff}}},
        {
            "$group": {
                "_id": "$road_meta.corridor",
                "cong_pcts": {
                    "$percentile": {"input": "$congestion_index", "p": [0.5, 0.9], "method": "approximate"}
                },
                "median_speed_kmh": {"$median": {"input": "$avg_speed_kmh", "method": "approximate"}},
            }
        },
        {
            "$lookup": {
                "from": "environment_readings",
                "let": {"corr": "$_id"},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [{"$eq": ["$metadata.corridor", "$$corr"]}, {"$gte": ["$timestamp", cutoff]}]}}},
                    {
                        "$group": {
                            "_id": None,
                            "pm25_pcts": {
                                "$percentile": {"input": "$pm25", "p": [0.5, 0.95], "method": "approximate"}
                            },
                        }
                    },
                ],
                "as": "air",
            }
        },
        {"$unwind": {"path": "$air", "preserveNullAndEmptyArrays": True}},
        {
            "$lookup": {
                "from": "issue_reports",
                "let": {"corr": "$_id"},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [{"$eq": ["$corridor", "$$corr"]}, {"$eq": ["$status", "open"]}]}}},
                    {"$count": "open_count"},
                ],
                "as": "issues",
            }
        },
        {
            "$addFields": {
                "p50_congestion": {"$round": [{"$arrayElemAt": ["$cong_pcts", 0]}, 2]},
                "p90_congestion": {"$round": [{"$arrayElemAt": ["$cong_pcts", 1]}, 2]},
                "median_speed_kmh": {"$round": ["$median_speed_kmh", 1]},
                "p50_pm25": {"$round": [{"$ifNull": [{"$arrayElemAt": ["$air.pm25_pcts", 0]}, 35.0]}, 1]},
                "p95_pm25": {"$round": [{"$ifNull": [{"$arrayElemAt": ["$air.pm25_pcts", 1]}, 65.0]}, 1]},
                "open_issues": {"$ifNull": [{"$arrayElemAt": ["$issues.open_count", 0]}, 0]},
            }
        },
        {
            "$addFields": {
                "health_score": {
                    "$round": [
                        {
                            "$max": [
                                5.0,
                                {
                                    "$subtract": [
                                        100.0,
                                        {
                                            "$add": [
                                                {"$multiply": ["$p50_congestion", 32.0]},
                                                {"$multiply": ["$p90_congestion", 14.0]},
                                                {"$multiply": [{"$divide": ["$p50_pm25", 100.0]}, 20.0]},
                                                {"$multiply": ["$open_issues", 3.5]},
                                            ]
                                        },
                                    ]
                                },
                            ]
                        },
                        1,
                    ]
                }
            }
        },
        {
            "$addFields": {
                "grade": {
                    "$switch": {
                        "branches": [
                            {"case": {"$gte": ["$health_score", 82]}, "then": "A"},
                            {"case": {"$gte": ["$health_score", 70]}, "then": "B"},
                            {"case": {"$gte": ["$health_score", 58]}, "then": "C"},
                            {"case": {"$gte": ["$health_score", 45]}, "then": "D"},
                        ],
                        "default": "F",
                    }
                }
            }
        },
        {
            "$project": {
                "_id": 0,
                "corridor": "$_id",
                "p50_congestion": 1,
                "p90_congestion": 1,
                "median_speed_kmh": 1,
                "p50_pm25": 1,
                "p95_pm25": 1,
                "open_issues": 1,
                "health_score": 1,
                "grade": 1,
                "computed_at": now,
            }
        },
        {
            "$merge": {
                "into": "corridor_health_snapshots",
                "on": "corridor",
                "whenMatched": "replace",
                "whenNotMatched": "insert",
            }
        },
    ]

    _, explain_stats = await run_pipeline(db, "traffic_observations", pipeline, explain=explain)
    snapshots = await db["corridor_health_snapshots"].find({}, {"_id": 0}).sort("health_score", -1).to_list(length=20)
    return {
        "data": _sanitize_for_json(snapshots),
        "summary": {"corridors_graded": len(snapshots), "materialized_to": "corridor_health_snapshots"},
        "pipeline": _sanitize_for_json(pipeline),
        "explain_stats": explain_stats,
    }
