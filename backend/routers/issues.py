import math
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query
from pymongo.errors import WriteError

from db import get_client, get_db
from queries.pipelines import _sanitize_for_json
from schemas.models import IssueCreateRequest, IssueResolveRequest

router = APIRouter(prefix="/api/issues", tags=["issues"])


def _approx_dist(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    return math.hypot((lon2 - lon1) * 91800, (lat2 - lat1) * 111000)


@router.get("")
async def list_issues(
    status: str | None = Query(default=None),
    corridor: str | None = Query(default=None),
):
    db = get_db()
    filt: dict = {}
    if status and status != "all":
        filt["status"] = status
    if corridor and corridor != "All":
        filt["corridor"] = corridor

    docs = (
        await db["issue_reports"]
        .find(filt, {"_id": 0})
        .sort([("status", 1), ("severity", -1), ("created_at", -1)])
        .to_list(length=200)
    )
    return {"issues": _sanitize_for_json(docs)}


@router.post("")
async def create_issue(payload: IssueCreateRequest):
    db = get_db()
    now = datetime.now(timezone.utc)

    linked_asset_id = payload.linked_asset_id
    corridor = payload.corridor

    if not linked_asset_id or not corridor:
        roads = await db["urban_assets"].find({"category": "road"}).to_list(length=50)
        best_road = None
        best_dist = float("inf")
        for r in roads:
            for pt in r["geometry"]["coordinates"]:
                d = _approx_dist(payload.lon, payload.lat, pt[0], pt[1])
                if d < best_dist:
                    best_dist = d
                    best_road = r
        if best_road:
            linked_asset_id = linked_asset_id or best_road["asset_id"]
            corridor = corridor or best_road["corridor"]

    corridor = corridor or "Supply Bazaar"
    report_id = f"iss_{uuid.uuid4().hex[:8]}"
    doc = {
        "report_id": report_id,
        "title": payload.title,
        "category": payload.category,
        "severity": payload.severity,
        "location": {"type": "Point", "coordinates": [payload.lon, payload.lat]},
        "linked_asset_id": linked_asset_id,
        "corridor": corridor,
        "estimated_repair_hours": payload.estimated_repair_hours,
        "created_at": now,
        "resolved_at": None,
        "status": "open",
        "source_id": "src_manual_demo",
        "status_history": [
            {
                "status": "open",
                "changed_by": "Moaz Muhammad",
                "note": payload.note,
                "timestamp": now,
            }
        ],
    }

    try:
        await db["issue_reports"].insert_one(doc)
    except WriteError as exc:
        raise HTTPException(status_code=422, detail=f"MongoDB $jsonSchema rejected document: {exc}")

    if payload.block_linked_road and linked_asset_id:
        await db["urban_assets"].update_one(
            {"asset_id": linked_asset_id},
            {"$set": {"status": "blocked"}},
        )

    return {
        "created": True,
        "report_id": report_id,
        "corridor": corridor,
        "linked_asset_id": linked_asset_id,
        "road_marked_blocked": bool(payload.block_linked_road and linked_asset_id),
    }


@router.post("/{report_id}/resolve")
async def resolve_issue_acid(
    report_id: str,
    payload: IssueResolveRequest | None = None,
    simulate_failure: bool = Query(default=False),
):
    """
    Multi-document ACID Transaction across `issue_reports` and `urban_assets`.
    If `simulate_failure=true`, aborts mid-transaction after modifying `issue_reports`
    to demonstrate automatic atomic rollback.
    """
    client = get_client()
    db = get_db()
    body = payload or IssueResolveRequest()
    now = datetime.now(timezone.utc)

    issue = await db["issue_reports"].find_one({"report_id": report_id})
    if not issue:
        raise HTTPException(status_code=404, detail=f"Issue '{report_id}' not found")

    linked_road_id = issue.get("linked_asset_id")

    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                await db["issue_reports"].update_one(
                    {"report_id": report_id},
                    {
                        "$set": {"status": "resolved", "resolved_at": now},
                        "$push": {
                            "status_history": {
                                "status": "resolved",
                                "changed_by": body.changed_by,
                                "note": body.note,
                                "timestamp": now,
                            }
                        },
                    },
                    session=session,
                )

                if simulate_failure:
                    raise RuntimeError(
                        "Simulated mid-transaction crash before updating urban_assets!"
                    )

                if linked_road_id:
                    # Check if any OTHER open road_blockage remains on this road
                    other_block = await db["issue_reports"].count_documents(
                        {
                            "linked_asset_id": linked_road_id,
                            "status": "open",
                            "category": "road_blockage",
                            "report_id": {"$ne": report_id},
                        },
                        session=session,
                    )
                    if other_block == 0:
                        await db["urban_assets"].update_one(
                            {"asset_id": linked_road_id, "category": "road"},
                            {"$set": {"status": "open"}},
                            session=session,
                        )
    except RuntimeError as sim_err:
        # Verify rollback kept the issue open
        after_check = await db["issue_reports"].find_one({"report_id": report_id}, {"status": 1, "_id": 0})
        return {
            "committed": False,
            "rolled_back": True,
            "reason": str(sim_err),
            "issue_status_after_rollback": after_check["status"] if after_check else "unknown",
            "report_id": report_id,
        }

    return {
        "committed": True,
        "rolled_back": False,
        "report_id": report_id,
        "linked_road_reopened": linked_road_id,
        "resolved_at": now.isoformat(),
    }
