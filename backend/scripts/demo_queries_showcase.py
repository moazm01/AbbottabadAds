"""
AbbottabadAds — Standalone Side-by-Side Query Showcase Script
-------------------------------------------------------------
Run directly in terminal during your Advanced Database Systems defense:
    cd backend && .venv/bin/python scripts/demo_queries_showcase.py
    cd backend && .venv/bin/python scripts/demo_queries_showcase.py --only q01 q04 q10 q12 q15
    cd backend && .venv/bin/python scripts/demo_queries_showcase.py --only all

Prints for each query:
  1. Plain-English Question & MongoDB Concept
  2. Exact Aggregation Pipeline JSON
  3. Live Execution Stats (IXSCAN vs COLLSCAN, docsExamined, ms)
  4. Top Formatted Output Rows directly from MongoDB 7.0 (rs0)
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import close_client, get_db
from queries import pipelines
from queries.registry import QUERY_REGISTRY

# Core 7 highest-impact queries to demo first (covers Spatial, Time-Series, Graph, Window, Merge, Index Speed)
CORE_DEMO_ORDER = ["q01", "q04", "q10", "q11", "q12", "q13", "q15"]

RUNNERS = {
    "q01": lambda db: pipelines.run_q01(db, radius_m=500, explain=True),
    "q02": lambda db: pipelines.run_q02(db, hours=48, explain=True),
    "q03": lambda db: pipelines.run_q03(db, days=4, explain=True),
    "q04": lambda db: pipelines.run_q04(db, road_id="road_supply_main", explain=True),
    "q05": lambda db: pipelines.run_q05(db, explain=True),
    "q06": lambda db: pipelines.run_q06(db, explain=True),
    "q07": lambda db: pipelines.run_q07(db, road_id="road_supply_main", explain=True),
    "q08": lambda db: pipelines.run_q08(db, days=14, explain=True),
    "q09": lambda db: pipelines.run_q09(db, explain=True),
    "q10": lambda db: pipelines.run_q10(db, explain=True),
    "q11": lambda db: pipelines.run_q11(db, shift_hours=8.0, explain=True),
    "q12": lambda db: pipelines.run_q12(db, station_id="stn_supply_dhq", hours=36, explain=True),
    "q13": lambda db: pipelines.run_q13(db, explain=True),
    "q14": lambda db: pipelines.run_q14(db, radius_m=150, explain=True),
    "q15": lambda db: pipelines.run_q15(db, days=7, explain=True),
}


async def run_showcase(selected_ids: list[str]) -> None:
    db = get_db()
    try:
        print("=" * 84)
        print("  ABBOTTABADADS — MONGODB 7.0 COMPLEX QUERY SHOWCASE (LIVE EXECUTION)")
        print("=" * 84)
        for qid in selected_ids:
            if qid not in RUNNERS:
                continue
            meta = QUERY_REGISTRY[qid]
            res = await RUNNERS[qid](db)
            stats = res.get("explain_stats") or {}

            print(f"\n=== {meta.title} ===")
            print(f"  Summary       : {meta.kid_explanation}")
            print(f"  DB Mechanism  : {meta.db_concept}")
            print(
                f"  Explain Stats : scan={stats.get('scan_type', 'N/A')} | "
                f"docsExamined={stats.get('docs_examined', 'N/A')} | "
                f"time={stats.get('execution_time_ms', 'N/A')}ms | "
                f"returned={len(res['data'])} rows"
            )
            print("  --- PIPELINE (compact) ---")
            print("  " + json.dumps(res["pipeline"][:4], indent=2).replace("\n", "\n  "))
            print("  --- TOP 3 LIVE OUTPUT ROWS ---")
            for row in res["data"][:3]:
                print("  " + json.dumps(row, default=str))
            print("-" * 84)
    finally:
        await close_client()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run AbbottabadAds MongoDB Query Showcase")
    parser.add_argument(
        "--only",
        nargs="+",
        default=CORE_DEMO_ORDER,
        help="Query IDs to run (e.g. --only q01 q04 q10 q15), or 'all'",
    )
    args = parser.parse_args()
    qids = list(RUNNERS.keys()) if args.only == ["all"] else args.only
    asyncio.run(run_showcase(qids))
