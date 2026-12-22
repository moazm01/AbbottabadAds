"""
Seeds MongoDB 7.0 (rs0) with:
  - Real/curated Abbottabad GeoJSON corridors, wards, hospitals, schools, depots, stations
  - 30 days of causally coupled 10-minute telemetry (~103,680 Time-Series docs)
  - 42 realistic open, in-progress, and resolved issues (including chronic clusters)
  - Users & Data Provenance records
"""
import asyncio
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Ensure backend root is importable when run as a script
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import close_client, get_db
from schemas.validators import ensure_collections_and_indexes
from scripts.fetch_osm_abbottabad import load_or_fetch_abbottabad_geo

PKT_OFFSET = timedelta(hours=5)


def _corridor_traffic_multiplier(corridor: str) -> float:
    return {
        "Supply Bazaar": 1.35,
        "Mandian": 1.25,
        "Mansehra Road": 1.15,
        "Kakul Road": 0.90,
        "Jinnahabad": 0.80,
    }.get(corridor, 1.0)


def _commuter_curve(pkt_hour_float: float) -> float:
    """Dual-peak Abbottabad school/office morning (8:30) and bazaar evening (18:00) Gaussian curve."""
    morning = math.exp(-((pkt_hour_float - 8.5) ** 2) / (2 * 1.4 ** 2))
    evening = 1.15 * math.exp(-((pkt_hour_float - 18.0) ** 2) / (2 * 1.9 ** 2))
    midday = 0.35 * math.exp(-((pkt_hour_float - 13.0) ** 2) / (2 * 2.5 ** 2))
    return 0.14 + min(1.0, 0.72 * morning + 0.78 * evening + midday)


async def seed_all(try_live_osm: bool = False) -> dict[str, int]:
    db = get_db()
    await ensure_collections_and_indexes(db)

    # Clear existing collections cleanly for repeatable seeding
    for coll in [
        "urban_assets",
        "monitoring_stations",
        "environment_readings",
        "traffic_observations",
        "issue_reports",
        "users",
        "data_sources",
        "corridor_health_snapshots",
    ]:
        await db[coll].delete_many({})

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    # 1. Data Sources (provenance transparency)
    sources = [
        {
            "source_id": "src_osm_real",
            "name": "OpenStreetMap Abbottabad Geometry",
            "type": "osm_real",
            "generation_notes": "Real Abbottabad roads, hospitals, schools, and ward boundaries curated/verified against OpenStreetMap Overpass API.",
            "imported_at": now,
        },
        {
            "source_id": "src_hist_sim",
            "name": "30-Day Coupled Historical Telemetry Engine",
            "type": "synthetic_historical",
            "generation_notes": "30 days of 10-minute synthetic traffic & air readings where PM2.5/CO causally follow commuter peaks and rainfall episodes.",
            "imported_at": now,
        },
        {
            "source_id": "src_live_sim",
            "name": "State-Aware Live Async Virtual Sensor",
            "type": "synthetic_live_stream",
            "generation_notes": "Real-time simulated sensor stream reacting to blocked/congested road status in MongoDB.",
            "imported_at": now,
        },
        {
            "source_id": "src_manual_demo",
            "name": "Committee Live Demo Override",
            "type": "manual_demo_override",
            "generation_notes": "Records manually injected from Control Room sliders, map-click dropper, or scenario buttons.",
            "imported_at": now,
        },
    ]
    await db["data_sources"].insert_many(sources)

    # 2. Users
    users = [
        {
            "user_id": "usr_moaz",
            "name": "Moaz Muhammad",
            "email": "fa23-bcs-044@cuiatd.edu.pk",
            "role": "admin",
            "assigned_zone": "All Abbottabad Corridors",
        },
        {
            "user_id": "usr_ops_1",
            "name": "Field Crew Alpha",
            "email": "crew.alpha@abbottabad-civic.pk",
            "role": "operator",
            "assigned_zone": "Supply Bazaar & Mansehra Road",
        },
        {
            "user_id": "usr_cit_1",
            "name": "Abbottabad Citizen Portal",
            "email": "citizen@abbottabad-civic.pk",
            "role": "citizen",
            "assigned_zone": "All Abbottabad Corridors",
        },
    ]
    await db["users"].insert_many(users)

    # 3. Geospatial Backbone (Wards, Roads with 75m Buffers, Facilities, Stations)
    geo = load_or_fetch_abbottabad_geo(try_live_osm=try_live_osm)
    assets = geo["wards"] + geo["roads"] + geo["facilities"]
    await db["urban_assets"].insert_many(assets)
    await db["monitoring_stations"].insert_many(geo["stations"])

    # 4. Coupled 30-Day Telemetry (10-minute interval => 4,320 slots)
    rng = random.Random(44)
    total_days = 30
    step_minutes = 10
    total_steps = (total_days * 24 * 60) // step_minutes
    start_ts = now - timedelta(days=total_days)

    # Define 3 realistic monsoon rain episodes (relative hours from start_ts)
    rain_windows = [
        (total_steps - 42, total_steps - 34, 28.0),   # ~6 hours ago (visible in Q12)
        (total_steps - 150, total_steps - 140, 34.0), # ~24 hours ago
        (total_steps - 600, total_steps - 588, 22.0), # ~4 days ago
    ]
    # Intentional 2-hour sensor gap (~12 steps) 14 hours ago on Supply Bazaar so Q12 $densify/$fill triggers cleanly
    gap_start = total_steps - 90
    gap_end = total_steps - 78

    # Intentional PM2.5 2-sigma anomaly bursts near recent hours for Q3 visibility
    anomaly_windows = [
        (total_steps - 18, total_steps - 15, "stn_supply_dhq", 115.0),
        (total_steps - 30, total_steps - 27, "stn_mandian_ayub", 105.0),
        (total_steps - 55, total_steps - 52, "stn_fawara_hub", 95.0),
    ]

    station_by_corridor: dict[str, list[str]] = {}
    for st in geo["stations"]:
        station_by_corridor.setdefault(st["corridor"], []).append(st["station_id"])

    env_batch: list[dict[str, Any]] = []
    traffic_batch: list[dict[str, Any]] = []

    for step in range(total_steps):
        ts = start_ts + timedelta(minutes=step * step_minutes)
        pkt_dt = ts + PKT_OFFSET
        pkt_hour_float = pkt_dt.hour + pkt_dt.minute / 60.0
        is_weekend = pkt_dt.weekday() >= 5
        curve = _commuter_curve(pkt_hour_float) * (0.76 if is_weekend else 1.0)
        peak_flag = (7.0 <= pkt_hour_float < 10.0) or (17.0 <= pkt_hour_float < 20.0)

        # Rain at current step and lag rain (1–2 hours prior slows traffic!)
        rain_now = 0.0
        for r_s, r_e, peak_mm in rain_windows:
            if r_s <= step <= r_e:
                mid = (r_s + r_e) / 2.0
                rain_now = max(rain_now, peak_mm * math.exp(-((step - mid) ** 2) / 14.0))

        rain_lag = 0.0
        for r_s, r_e, peak_mm in rain_windows:
            if (r_s + 6) <= step <= (r_e + 18):
                rain_lag = max(rain_lag, peak_mm * 0.55)

        corridor_avg_vehicles: dict[str, list[float]] = {}

        for road in geo["roads"]:
            corridor = road["corridor"]
            mult = _corridor_traffic_multiplier(corridor)
            cap = road["attributes"].get("capacity", 140)
            speed_limit = road["attributes"].get("speed_limit", 45)
            status_penalty = 1.28 if road["status"] == "congested" else 1.0

            vehicles = int(max(6, (cap * curve * mult * status_penalty) + rng.gauss(0, 8)))
            rain_slowdown = 0.72 if rain_lag > 5 else 1.0
            congestion = min(0.98, round((vehicles / max(cap * 1.15, 1.0)) * (1.18 if rain_lag > 5 else 1.0), 3))
            avg_speed = round(max(7.0, speed_limit * (1.0 - 0.72 * congestion) * rain_slowdown + rng.gauss(0, 1.5)), 1)

            corridor_avg_vehicles.setdefault(corridor, []).append(vehicles)
            traffic_batch.append(
                {
                    "timestamp": ts,
                    "road_meta": {
                        "asset_id": road["asset_id"],
                        "corridor": corridor,
                        "source_id": "src_hist_sim",
                    },
                    "vehicle_count": vehicles,
                    "avg_speed_kmh": avg_speed,
                    "congestion_index": congestion,
                    "peak_flag": peak_flag,
                }
            )

        for st in geo["stations"]:
            sid = st["station_id"]
            corridor = st["corridor"]
            if sid == "stn_supply_dhq" and gap_start <= step <= gap_end:
                continue  # Intentional gap to showcase Q12 $densify + $fill

            corridor_veh = sum(corridor_avg_vehicles.get(corridor, [45])) / max(
                len(corridor_avg_vehicles.get(corridor, [1])), 1
            )
            washout = max(0.42, 1.0 - min(0.55, rain_now / 45.0))
            spike_boost = 0.0
            for a_s, a_e, a_sid, a_val in anomaly_windows:
                if a_s <= step <= a_e and a_sid == sid:
                    spike_boost = a_val

            pm25 = round(max(12.0, (18.0 + corridor_veh * 0.62) * washout + spike_boost + rng.gauss(0, 4.5)), 1)
            co_ppm = round(max(0.3, (0.45 + corridor_veh * 0.022) * washout + (spike_boost * 0.03) + rng.gauss(0, 0.12)), 2)
            temp_c = round(17.5 + 6.5 * math.sin((pkt_hour_float - 6) * math.pi / 12.0) + rng.gauss(0, 0.6), 1)
            humidity = round(min(98.0, max(28.0, 56.0 + rain_now * 1.1 - (temp_c - 18.0) * 1.4 + rng.gauss(0, 2.0))), 1)

            env_batch.append(
                {
                    "timestamp": ts,
                    "metadata": {
                        "station_id": sid,
                        "corridor": corridor,
                        "source_id": "src_hist_sim",
                    },
                    "pm25": pm25,
                    "co_ppm": co_ppm,
                    "temp_c": temp_c,
                    "humidity": humidity,
                    "rainfall_mm": round(max(0.0, rain_now + (rng.uniform(0, 1.2) if rain_now > 0 else 0.0)), 1),
                    "quality_flag": "suspect" if spike_boost > 0 else "valid",
                }
            )

        if len(traffic_batch) >= 15000:
            await db["traffic_observations"].insert_many(traffic_batch, ordered=False)
            traffic_batch.clear()
        if len(env_batch) >= 10000:
            await db["environment_readings"].insert_many(env_batch, ordered=False)
            env_batch.clear()

    if traffic_batch:
        await db["traffic_observations"].insert_many(traffic_batch, ordered=False)
    if env_batch:
        await db["environment_readings"].insert_many(env_batch, ordered=False)

    # 5. Realistic Issue Reports (snapped directly onto real OSM road/facility coordinates)
    road_coords_map = {r["asset_id"]: r["geometry"]["coordinates"] for r in geo["roads"]}
    fac_coords_map = {f["asset_id"]: f["geometry"]["coordinates"] for f in geo["facilities"]}

    def _road_pt(rid: str, frac: float = 0.5, dlon: float = 0.0, dlat: float = 0.0) -> list[float]:
        pts = road_coords_map[rid]
        idx = min(len(pts) - 1, max(0, int(len(pts) * frac)))
        return [round(pts[idx][0] + dlon, 6), round(pts[idx][1] + dlat, 6)]

    def _fac_pt(fid: str, dlon: float = 0.0, dlat: float = 0.0) -> list[float]:
        pt = fac_coords_map[fid]
        return [round(pt[0] + dlon, 6), round(pt[1] + dlat, 6)]

    issue_seeds = [
        # --- OPEN HIGH-PRIORITY NEAR HOSPITALS & SCHOOLS ---
        ("iss_001", "Overflowing storm drain at DHQ Hospital Gate", "blocked_drain", 5, _fac_pt("hosp_dhq", -0.0002, -0.0001), "road_dhq_bypass", "Supply Bazaar", 3.5, 4, "open", None),
        ("iss_002", "Deep pothole slowing ambulances on Supply Spine", "pothole", 5, _road_pt("road_supply_main", 0.35), "road_supply_main", "Supply Bazaar", 3.0, 7, "open", None),
        ("iss_003", "Broken culvert flooding Cantt & Women Hospital lane", "blocked_drain", 4, _fac_pt("hosp_women", 0.0001, -0.0001), "road_cantt_west", "Supply Bazaar", 2.5, 11, "open", None),
        ("iss_004", "Fallen signboard blocking CMH Chowk lane", "road_blockage", 4, _fac_pt("hosp_cmh", 0.0001, -0.0002), "road_cmh_link", "Supply Bazaar", 2.0, 5, "open", None),
        ("iss_005", "Ayub Teaching Hospital entrance drainage choke", "blocked_drain", 5, _fac_pt("hosp_ayub", 0.0001, -0.0002), "road_mandian_ayub", "Mandian", 3.5, 6, "open", None),
        ("iss_006", "Waterlogged pothole on University Rd (COMSATS)", "pothole", 4, _fac_pt("sch_comsats", -0.0002, 0.0001), "road_mandian_university", "Mandian", 2.5, 9, "open", None),
        ("iss_007", "Dark streetlight stretch outside Burn Hall gate", "streetlight", 3, _fac_pt("sch_burnhall", 0.0001, 0.0001), "road_mansehra_mid", "Mansehra Road", 1.5, 18, "open", None),
        ("iss_008", "Silt-blocked gutter near Jinnahabad School", "blocked_drain", 4, _fac_pt("sch_aps_jinnah", -0.0001, -0.0001), "road_jinnahabad_west", "Jinnahabad", 2.0, 14, "open", None),
        ("iss_009", "Cracked asphalt trench near GPGC Mansehra Rd", "pothole", 4, _fac_pt("sch_gpgc", 0.0001, 0.0001), "road_mansehra_mid", "Mansehra Road", 3.0, 12, "open", None),
        ("iss_010", "Fawara Chowk taxi-stand lane blockage", "road_blockage", 5, _road_pt("road_fawara_link", 0.15), "road_fawara_link", "Supply Bazaar", 2.5, 3, "open", None),
        ("iss_011", "Mandian Bazaar clogged roadside drain", "blocked_drain", 4, _road_pt("road_mandian_south", 0.55), "road_mandian_south", "Mandian", 3.0, 16, "open", None),
        ("iss_012", "Sethi Masjid junction streetlight outage", "streetlight", 2, _road_pt("road_mansehra_south", 0.85), "road_mansehra_south", "Mansehra Road", 1.5, 29, "open", None),
        ("iss_013", "Jhangi–Kakul transverse sinkhole", "pothole", 4, _road_pt("road_link_connector", 0.45), "road_link_connector", "Mansehra Road", 4.0, 20, "open", None),
        ("iss_014", "PMA Kakul upper road shoulder landslide debris", "road_blockage", 3, _road_pt("road_kakul_upper", 0.55), "road_kakul_upper", "Kakul Road", 4.5, 34, "open", None),
        ("iss_015", "Jinnahabad East open manhole cover", "blocked_drain", 4, _road_pt("road_jinnahabad_east", 0.45), "road_jinnahabad_east", "Jinnahabad", 2.0, 10, "open", None),
        ("iss_016", "Supply Bazaar drainage silt buildup", "blocked_drain", 3, _road_pt("road_supply_main", 0.65), "road_supply_main", "Supply Bazaar", 2.0, 22, "open", None),
        ("iss_017", "Mandian North Bypass dark crossing", "streetlight", 2, _road_pt("road_mandian_north", 0.50), "road_mandian_north", "Mandian", 1.5, 40, "open", None),
        ("iss_018", "Kakul–Jinnahabad cross-link surface rut", "pothole", 3, _road_pt("road_jinnahabad_south", 0.50), "road_jinnahabad_south", "Jinnahabad", 2.5, 25, "open", None),
        # --- IN PROGRESS ---
        ("iss_019", "Supply Bazaar storm grate excavation", "blocked_drain", 4, _road_pt("road_supply_main", 0.50), "road_supply_main", "Supply Bazaar", 3.0, 30, "in_progress", None),
        ("iss_020", "Mansehra Road divider streetlight cable fix", "streetlight", 2, _road_pt("road_mansehra_south", 0.40), "road_mansehra_south", "Mansehra Road", 2.0, 36, "in_progress", None),
        ("iss_021", "Kakul mid-section drainage clearing", "blocked_drain", 3, _road_pt("road_kakul_mid", 0.50), "road_kakul_mid", "Kakul Road", 2.5, 28, "in_progress", None),
        # --- RESOLVED + CHRONIC REPEAT CLUSTERS (within 150m) ---
        # Cluster A: Supply Bazaar repeated blocked_drain (3+ within 150m)
        ("iss_022", "Supply Bazaar drain overflow #1", "blocked_drain", 4, _road_pt("road_supply_main", 0.65, 0.0001, 0.0001), "road_supply_main", "Supply Bazaar", 2.0, 620, "resolved", 614),
        ("iss_023", "Supply Bazaar drain overflow #2", "blocked_drain", 4, _road_pt("road_supply_main", 0.65, -0.0001, 0.0001), "road_supply_main", "Supply Bazaar", 2.5, 380, "resolved", 371),
        ("iss_024", "Supply Bazaar drain overflow #3", "blocked_drain", 5, _road_pt("road_supply_main", 0.65, 0.00015, -0.0001), "road_supply_main", "Supply Bazaar", 3.0, 140, "resolved", 128),
        # Cluster B: Jhangi/Link Road repeated pothole (4 within 150m)
        ("iss_025", "Link Road junction pothole repair #1", "pothole", 4, _road_pt("road_link_connector", 0.45, 0.0001, 0.0001), "road_link_connector", "Mansehra Road", 3.0, 660, "resolved", 648),
        ("iss_026", "Link Road junction pothole repair #2", "pothole", 3, _road_pt("road_link_connector", 0.45, -0.0001, 0.0001), "road_link_connector", "Mansehra Road", 2.5, 420, "resolved", 402),
        ("iss_027", "Link Road junction pothole repair #3", "pothole", 4, _road_pt("road_link_connector", 0.45, 0.0001, -0.0001), "road_link_connector", "Mansehra Road", 3.5, 190, "resolved", 174),
        # Cluster C: Mandian Bazaar repeated blocked_drain (4 within 150m)
        ("iss_028", "Mandian Bazaar clogged drain #1", "blocked_drain", 4, _road_pt("road_mandian_south", 0.55, 0.0001, 0.0001), "road_mandian_south", "Mandian", 3.0, 580, "resolved", 545),
        ("iss_029", "Mandian Bazaar clogged drain #2", "blocked_drain", 4, _road_pt("road_mandian_south", 0.55, -0.0001, 0.0001), "road_mandian_south", "Mandian", 3.5, 310, "resolved", 268),
        ("iss_030", "Mandian Bazaar clogged drain #3", "blocked_drain", 5, _road_pt("road_mandian_south", 0.55, 0.0001, -0.0001), "road_mandian_south", "Mandian", 3.0, 96, "resolved", 52),
        # Varying SLA turnaround buckets (0-6h, 6-24h, 24-72h, 72h+)
        ("iss_031", "DHQ ambulance bay lamp replacement", "streetlight", 3, _fac_pt("hosp_dhq", 0.0001, 0.0001), "road_dhq_bypass", "Supply Bazaar", 1.5, 480, "resolved", 476),
        ("iss_032", "Fawara Chowk emergency debris clear", "road_blockage", 5, _road_pt("road_fawara_link", 0.25), "road_fawara_link", "Supply Bazaar", 2.0, 240, "resolved", 236),
        ("iss_033", "CMH Chowk fallen tree branch", "road_blockage", 4, _fac_pt("hosp_cmh", -0.0001, 0.0001), "road_cmh_link", "Supply Bazaar", 2.0, 180, "resolved", 175),
        ("iss_034", "Kakul lower crossing zebra paint & patch", "pothole", 3, _road_pt("road_kakul_south", 0.45), "road_kakul_south", "Kakul Road", 2.5, 500, "resolved", 488),
        ("iss_035", "PMA gate culvert clearing", "blocked_drain", 4, _road_pt("road_kakul_mid", 0.70), "road_kakul_mid", "Kakul Road", 3.0, 360, "resolved", 342),
        ("iss_036", "Jinnahabad main gate streetlight fix", "streetlight", 2, _road_pt("road_jinnahabad_west", 0.65), "road_jinnahabad_west", "Jinnahabad", 1.5, 440, "resolved", 435),
        ("iss_037", "Jinnahabad sector drainage clean", "blocked_drain", 3, _road_pt("road_jinnahabad_east", 0.30), "road_jinnahabad_east", "Jinnahabad", 2.5, 290, "resolved", 272),
        ("iss_038", "Ayub Teaching road edge pothole fill", "pothole", 4, _fac_pt("hosp_ayub", -0.0001, 0.0001), "road_mandian_ayub", "Mandian", 3.0, 520, "resolved", 480),
        ("iss_039", "University Rd streetlight pole repair", "streetlight", 3, _road_pt("road_mandian_university", 0.60), "road_mandian_university", "Mandian", 2.0, 330, "resolved", 250),
        ("iss_040", "Mandian North shoulder washout fix", "pothole", 4, _road_pt("road_mandian_north", 0.65), "road_mandian_north", "Mandian", 4.0, 610, "resolved", 525),
        ("iss_041", "Kakul upper drain grate replacement", "blocked_drain", 3, _road_pt("road_kakul_upper", 0.40), "road_kakul_upper", "Kakul Road", 2.5, 210, "resolved", 196),
        ("iss_042", "Women Hospital lane speed-breaker fix", "pothole", 3, _fac_pt("hosp_women", -0.0001, 0.0001), "road_cantt_west", "Supply Bazaar", 2.0, 150, "resolved", 145),
    ]

    issues_docs: list[dict[str, Any]] = []
    for (
        rid,
        title,
        cat,
        sev,
        coords,
        linked_asset,
        corridor,
        est_hours,
        created_ago_h,
        status,
        resolved_ago_h,
    ) in issue_seeds:
        c_at = now - timedelta(hours=created_ago_h)
        r_at = (now - timedelta(hours=resolved_ago_h)) if resolved_ago_h is not None else None
        history = [
            {
                "status": "open",
                "changed_by": "Abbottabad Citizen Portal",
                "note": "Initial report logged",
                "timestamp": c_at,
            }
        ]
        if status == "in_progress":
            history.append(
                {
                    "status": "in_progress",
                    "changed_by": "Field Crew Alpha",
                    "note": "Crew dispatched on site",
                    "timestamp": c_at + timedelta(hours=2),
                }
            )
        elif status == "resolved" and r_at is not None:
            history.append(
                {
                    "status": "resolved",
                    "changed_by": "Moaz Muhammad",
                    "note": "Verified repaired and cleared",
                    "timestamp": r_at,
                }
            )
        issues_docs.append(
            {
                "report_id": rid,
                "title": title,
                "category": cat,
                "severity": sev,
                "location": {"type": "Point", "coordinates": coords},
                "linked_asset_id": linked_asset,
                "corridor": corridor,
                "estimated_repair_hours": est_hours,
                "created_at": c_at,
                "resolved_at": r_at,
                "status": status,
                "source_id": "src_hist_sim",
                "status_history": history,
            }
        )

    await db["issue_reports"].insert_many(issues_docs)

    counts = {
        "urban_assets": await db["urban_assets"].count_documents({}),
        "monitoring_stations": await db["monitoring_stations"].count_documents({}),
        "environment_readings": await db["environment_readings"].count_documents({}),
        "traffic_observations": await db["traffic_observations"].count_documents({}),
        "issue_reports": await db["issue_reports"].count_documents({}),
        "users": await db["users"].count_documents({}),
        "data_sources": await db["data_sources"].count_documents({}),
    }
    return counts


async def _main() -> None:
    try:
        counts = await seed_all(try_live_osm=True)
        print("Seed completed successfully:")
        for k, v in counts.items():
            print(f"  - {k}: {v:,}")
    finally:
        await close_client()


if __name__ == "__main__":
    asyncio.run(_main())
