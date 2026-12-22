import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import close_client, get_db
from main import app


@pytest_asyncio.fixture
async def client():
    await close_client()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await close_client()


@pytest.mark.asyncio
async def test_health_and_assets(client: AsyncClient):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["mongo_ok"] is True

    assets = await client.get("/api/assets")
    assert assets.status_code == 200
    fc = assets.json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) >= 30

    stations = await client.get("/api/assets/stations")
    assert stations.status_code == 200
    assert len(stations.json()["stations"]) == 6


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "qid",
    [f"q{i:02d}" for i in range(1, 16)],
)
async def test_all_15_queries_succeed(client: AsyncClient, qid: str):
    resp = await client.get(f"/api/queries/{qid}?explain=true")
    assert resp.status_code == 200, f"{qid} failed: {resp.text}"
    body = resp.json()
    assert body["query_id"] == qid
    assert body["count"] > 0, f"{qid} returned empty data: {body}"
    assert len(body["pipeline"]) > 0
    assert body["meta"]["kid_explanation"]


@pytest.mark.asyncio
async def test_q10_index_speedup(client: AsyncClient):
    resp = await client.get("/api/queries/q10?explain=true")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data) == 2
    ts_bench = data[1]
    assert ts_bench["collscan_docs"] > ts_bench["ixscan_docs"]
    assert ts_bench["docs_reduction_ratio"] >= 5.0


@pytest.mark.asyncio
async def test_json_schema_rejects_invalid_document(client: AsyncClient):
    bad_payload = {
        "collection": "issue_reports",
        "document": {
            "report_id": "iss_bad_test",
            "title": "Invalid severity test",
            "category": "pothole",
            "severity": 99,
            "location": {"type": "Point", "coordinates": [73.22, 34.15]},
            "corridor": "Supply Bazaar",
            "status": "open",
        },
    }
    resp = await client.post("/api/simulator/raw-insert", json=bad_payload)
    assert resp.status_code == 422
    assert "$jsonSchema" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_acid_transaction_commit_and_rollback(client: AsyncClient):
    # Create an issue that blocks a road with no other open road_blockage
    create_resp = await client.post(
        "/api/issues",
        json={
            "title": "ACID Transaction Test Blockage",
            "category": "road_blockage",
            "severity": 5,
            "lon": 73.2262,
            "lat": 34.1642,
            "linked_asset_id": "road_mansehra_south",
            "corridor": "Mansehra Road",
            "block_linked_road": True,
        },
    )
    assert create_resp.status_code == 200
    rid = create_resp.json()["report_id"]

    # 1. Simulate failure -> must roll back cleanly
    fail_resp = await client.post(f"/api/issues/{rid}/resolve?simulate_failure=true")
    assert fail_resp.status_code == 200
    fail_data = fail_resp.json()
    assert fail_data["committed"] is False
    assert fail_data["rolled_back"] is True
    assert fail_data["issue_status_after_rollback"] == "open"

    road_mid = await get_db()["urban_assets"].find_one({"asset_id": "road_mansehra_south"})
    assert road_mid["status"] == "blocked"

    # 2. Real commit -> issue becomes resolved AND road becomes open atomically
    ok_resp = await client.post(f"/api/issues/{rid}/resolve")
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["committed"] is True
    assert ok_data["linked_road_reopened"] == "road_mansehra_south"

    road_after = await get_db()["urban_assets"].find_one({"asset_id": "road_mansehra_south"})
    assert road_after["status"] == "open"

    # Clean up test issue
    await client.post("/api/simulator/reset")


@pytest.mark.asyncio
async def test_virtual_sensor_injection_and_scenarios(client: AsyncClient):
    r1 = await client.post(
        "/api/simulator/reading",
        json={
            "station_id": "stn_supply_dhq",
            "pm25": 165.0,
            "co_ppm": 4.2,
            "vehicle_count": 145,
            "avg_speed_kmh": 14.0,
            "rainfall_mm": 0.0,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["alert_triggered"] is True

    r2 = await client.post("/api/simulator/scenario/monsoon_flood")
    assert r2.status_code == 200
    assert r2.json()["road_blocked"] == "road_dhq_bypass"

    r3 = await client.post("/api/simulator/reset")
    assert r3.status_code == 200
    assert r3.json()["reset"] is True
