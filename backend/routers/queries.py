from fastapi import APIRouter, HTTPException, Query

from db import get_db
from queries import pipelines
from queries.registry import QUERY_REGISTRY
from schemas.models import QueryEnvelope

router = APIRouter(prefix="/api/queries", tags=["queries"])


@router.get("/catalog")
async def get_query_catalog():
    return {"queries": [m.model_dump() for m in QUERY_REGISTRY.values()]}


@router.get("/db-overview")
async def get_db_overview():
    """Returns live MongoDB 7.0 cluster metadata, all 8 collections, validators, and indexes."""
    db = get_db()
    build_info = await db.command("buildInfo")
    coll_infos = await db.list_collections()
    raw_colls = await coll_infos.to_list(length=50)

    collections = []
    total_docs = 0
    for info in raw_colls:
        name = info["name"]
        if name.startswith("system."):
            continue
        ctype = info.get("type", "collection")
        options = info.get("options", {})
        count = await db[name].count_documents({})
        total_docs += count

        idx_cursor = await db[name].list_indexes()
        idx_list = await idx_cursor.to_list(length=30)
        indexes = []
        for idx in idx_list:
            indexes.append(
                {
                    "name": idx.get("name"),
                    "keys": dict(idx.get("key", {})),
                    "unique": bool(idx.get("unique", False)),
                    "sparse": bool(idx.get("sparse", False)),
                    "partial": idx.get("partialFilterExpression"),
                }
            )

        has_validator = "validator" in options and "$jsonSchema" in options.get("validator", {})
        required_fields = (
            options.get("validator", {}).get("$jsonSchema", {}).get("required", [])
            if has_validator
            else []
        )
        collections.append(
            {
                "name": name,
                "type": ctype,
                "count": count,
                "timeseries": options.get("timeseries"),
                "validation_level": options.get("validationLevel") if has_validator else None,
                "required_fields": required_fields,
                "indexes": indexes,
            }
        )

    collections.sort(key=lambda c: (0 if c["type"] == "timeseries" else 1, c["name"]))
    return {
        "database": db.name,
        "mongodb_version": build_info.get("version", "7.0"),
        "replica_set": "rs0",
        "total_collections": len(collections),
        "total_documents": total_docs,
        "collections": collections,
    }


def _wrap(query_id: str, result: dict) -> QueryEnvelope:
    meta = QUERY_REGISTRY[query_id]
    return QueryEnvelope(
        query_id=query_id,
        meta=meta,
        count=len(result["data"]),
        data=result["data"],
        summary=result.get("summary", {}),
        pipeline=result.get("pipeline", []),
        explain_stats=result.get("explain_stats"),
    )


@router.get("/q01", response_model=QueryEnvelope)
async def query_q01(
    radius_m: int = Query(default=500, ge=100, le=2000),
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q01(get_db(), radius_m=radius_m, corridor=corridor, explain=explain)
    return _wrap("q01", res)


@router.get("/q02", response_model=QueryEnvelope)
async def query_q02(
    hours: int = Query(default=48, ge=6, le=336),
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q02(get_db(), hours=hours, corridor=corridor, explain=explain)
    return _wrap("q02", res)


@router.get("/q03", response_model=QueryEnvelope)
async def query_q03(
    days: int = Query(default=4, ge=1, le=30),
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q03(get_db(), days=days, corridor=corridor, explain=explain)
    return _wrap("q03", res)


@router.get("/q04", response_model=QueryEnvelope)
async def query_q04(
    road_id: str = Query(default="road_supply_main"),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q04(get_db(), road_id=road_id, explain=explain)
    return _wrap("q04", res)


@router.get("/q05", response_model=QueryEnvelope)
async def query_q05(explain: bool = Query(default=False)):
    res = await pipelines.run_q05(get_db(), explain=explain)
    return _wrap("q05", res)


@router.get("/q06", response_model=QueryEnvelope)
async def query_q06(
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q06(get_db(), corridor=corridor, explain=explain)
    return _wrap("q06", res)


@router.get("/q07", response_model=QueryEnvelope)
async def query_q07(
    road_id: str = Query(default="road_supply_main"),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q07(get_db(), road_id=road_id, explain=explain)
    return _wrap("q07", res)


@router.get("/q08", response_model=QueryEnvelope)
async def query_q08(
    days: int = Query(default=14, ge=1, le=30),
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q08(get_db(), days=days, corridor=corridor, explain=explain)
    return _wrap("q08", res)


@router.get("/q09", response_model=QueryEnvelope)
async def query_q09(explain: bool = Query(default=False)):
    res = await pipelines.run_q09(get_db(), explain=explain)
    return _wrap("q09", res)


@router.get("/q10", response_model=QueryEnvelope)
async def query_q10(explain: bool = Query(default=True)):
    res = await pipelines.run_q10(get_db(), explain=explain)
    return _wrap("q10", res)


@router.get("/q11", response_model=QueryEnvelope)
async def query_q11(
    shift_hours: float = Query(default=8.0, ge=2.0, le=24.0),
    corridor: str | None = Query(default=None),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q11(get_db(), shift_hours=shift_hours, corridor=corridor, explain=explain)
    return _wrap("q11", res)


@router.get("/q12", response_model=QueryEnvelope)
async def query_q12(
    station_id: str = Query(default="stn_supply_dhq"),
    hours: int = Query(default=36, ge=12, le=96),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q12(get_db(), station_id=station_id, hours=hours, explain=explain)
    return _wrap("q12", res)


@router.get("/q13", response_model=QueryEnvelope)
async def query_q13(explain: bool = Query(default=False)):
    res = await pipelines.run_q13(get_db(), explain=explain)
    return _wrap("q13", res)


@router.get("/q14", response_model=QueryEnvelope)
async def query_q14(
    radius_m: int = Query(default=150, ge=50, le=500),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q14(get_db(), radius_m=radius_m, explain=explain)
    return _wrap("q14", res)


@router.get("/q15", response_model=QueryEnvelope)
async def query_q15(
    days: int = Query(default=7, ge=1, le=30),
    explain: bool = Query(default=False),
):
    res = await pipelines.run_q15(get_db(), days=days, explain=explain)
    return _wrap("q15", res)
