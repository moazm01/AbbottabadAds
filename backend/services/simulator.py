import asyncio
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from db import get_db
from services.change_streams import broadcaster

PKT_OFFSET = timedelta(hours=5)

CORRIDOR_TRAFFIC_MULT = {
    "Supply Bazaar": 1.35,
    "Mandian": 1.25,
    "Mansehra Road": 1.15,
    "Kakul Road": 0.90,
    "Jinnahabad": 0.80,
}


def _commuter_curve(pkt_hour_float: float) -> float:
    """Matches seed_history.py Abbottabad morning (8:30) and evening (18:00) traffic peaks."""
    morning = math.exp(-((pkt_hour_float - 8.5) ** 2) / (2 * 1.4 ** 2))
    evening = 1.15 * math.exp(-((pkt_hour_float - 18.0) ** 2) / (2 * 1.9 ** 2))
    midday = 0.35 * math.exp(-((pkt_hour_float - 13.0) ** 2) / (2 * 2.5 ** 2))
    return 0.14 + min(1.0, 0.72 * morning + 0.78 * evening + midday)


class VirtualSensorEngine:
    def __init__(self) -> None:
        self.enabled: bool = True
        self.interval_seconds: float = 4.0
        self.packets_sent: int = 0
        self.last_tick_at: str | None = None
        self.latest_snapshot: list[dict[str, Any]] = []
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._rng = random.Random()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "interval_seconds": self.interval_seconds,
            "packets_sent": self.packets_sent,
            "last_tick_at": self.last_tick_at,
            "latest_snapshot": self.latest_snapshot,
        }

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self.enabled:
                    await self.emit_tick()
                await asyncio.sleep(self.interval_seconds)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(3.0)

    async def emit_tick(self) -> dict[str, Any]:
        db = get_db()
        now = datetime.now(timezone.utc)
        pkt_dt = now + PKT_OFFSET
        pkt_hour_float = pkt_dt.hour + pkt_dt.minute / 60.0
        is_weekend = pkt_dt.weekday() >= 5
        curve = _commuter_curve(pkt_hour_float) * (0.76 if is_weekend else 1.0)
        peak_window = (7.0 <= pkt_hour_float < 10.0) or (17.0 <= pkt_hour_float < 20.0)

        roads = await db["urban_assets"].find({"category": "road"}).to_list(length=50)
        stations = await db["monitoring_stations"].find({"active": True}).to_list(length=20)
        if not roads or not stations:
            return {"emitted": 0}

        blocked_ids = {r["asset_id"] for r in roads if r.get("status") == "blocked"}
        downstream_affected: set[str] = set()
        for r in roads:
            if r["asset_id"] in blocked_ids:
                downstream_affected.update(r.get("connected_asset_ids", []))

        blocked_corridors = {
            r["corridor"] for r in roads if r["asset_id"] in blocked_ids or r["asset_id"] in downstream_affected
        }

        traffic_docs: list[dict[str, Any]] = []
        corridor_veh: dict[str, list[float]] = {}
        for r in roads:
            rid = r["asset_id"]
            corr = r["corridor"]
            cap = r.get("attributes", {}).get("capacity", 140)
            limit = r.get("attributes", {}).get("speed_limit", 45)
            mult = CORRIDOR_TRAFFIC_MULT.get(corr, 1.0)
            is_blocked = rid in blocked_ids
            is_cascade = rid in downstream_affected
            is_congested = r.get("status") == "congested"

            if is_blocked:
                vehicles = int(cap * self._rng.uniform(0.92, 1.15))
                congestion = round(self._rng.uniform(0.88, 0.98), 3)
                speed = round(self._rng.uniform(5.0, 10.5), 1)
            elif is_cascade:
                vehicles = int(cap * max(curve * mult, 0.72) * self._rng.uniform(0.95, 1.1))
                congestion = min(0.95, round(vehicles / max(cap * 1.12, 1.0), 3))
                speed = round(max(8.0, limit * (1.0 - 0.72 * congestion) + self._rng.gauss(0, 1.2)), 1)
            else:
                status_penalty = 1.25 if is_congested else 1.0
                vehicles = int(max(8, (cap * curve * mult * status_penalty) + self._rng.gauss(0, 6)))
                congestion = min(0.96, round(vehicles / max(cap * 1.15, 1.0), 3))
                speed = round(max(8.0, limit * (1.0 - 0.72 * congestion) + self._rng.gauss(0, 1.5)), 1)

            corridor_veh.setdefault(corr, []).append(vehicles)
            traffic_docs.append(
                {
                    "timestamp": now,
                    "road_meta": {
                        "asset_id": rid,
                        "corridor": corr,
                        "source_id": "src_live_sim",
                    },
                    "vehicle_count": vehicles,
                    "avg_speed_kmh": speed,
                    "congestion_index": congestion,
                    "peak_flag": peak_window or is_blocked or congestion > 0.72,
                }
            )

        env_docs: list[dict[str, Any]] = []
        snap: list[dict[str, Any]] = []
        base_temp = 17.5 + 6.5 * math.sin((pkt_hour_float - 6.0) * math.pi / 12.0)

        for st in stations:
            corr = st["corridor"]
            avg_v = sum(corridor_veh.get(corr, [45])) / max(len(corridor_veh.get(corr, [1])), 1)
            cascade_boost = 44.0 if corr in blocked_corridors else 0.0
            rain_mm = round(self._rng.uniform(0.6, 2.8), 1) if self._rng.random() < 0.05 else 0.0
            washout = max(0.55, 1.0 - min(0.45, rain_mm / 40.0))

            pm25 = round(max(12.0, (18.0 + avg_v * 0.62) * washout + cascade_boost + self._rng.gauss(0, 3.5)), 1)
            co_ppm = round(max(0.3, (0.45 + avg_v * 0.022) * washout + (cascade_boost * 0.025) + self._rng.gauss(0, 0.08)), 2)
            temp_c = round(base_temp + self._rng.gauss(0, 0.5), 1)
            humidity = round(min(98.0, max(28.0, 56.0 + rain_mm * 1.1 - (temp_c - 18.0) * 1.4 + self._rng.gauss(0, 1.8))), 1)

            doc = {
                "timestamp": now,
                "metadata": {
                    "station_id": st["station_id"],
                    "corridor": corr,
                    "source_id": "src_live_sim",
                },
                "pm25": pm25,
                "co_ppm": co_ppm,
                "temp_c": temp_c,
                "humidity": humidity,
                "rainfall_mm": rain_mm,
                "quality_flag": "suspect" if pm25 > 150 else "valid",
            }
            env_docs.append(doc)
            snap.append(
                {
                    "station_id": st["station_id"],
                    "name": st["name"],
                    "corridor": corr,
                    "pm25": pm25,
                    "co_ppm": co_ppm,
                    "avg_vehicles": round(avg_v, 0),
                }
            )

            if pm25 > 150:
                await broadcaster.publish(
                    {
                        "id": f"pm_{st['station_id']}_{int(now.timestamp())}",
                        "kind": "pollution_spike",
                        "source": "Live Virtual Sensor Stream",
                        "title": f"High Air Dust ({pm25} ug/m3) at {st['name']}",
                        "corridor": corr,
                        "severity": 4,
                        "timestamp": now.isoformat(),
                    }
                )

        await db["traffic_observations"].insert_many(traffic_docs, ordered=False)
        await db["environment_readings"].insert_many(env_docs, ordered=False)

        self.packets_sent += len(traffic_docs) + len(env_docs)
        self.last_tick_at = now.isoformat()
        self.latest_snapshot = snap
        return {"emitted": len(traffic_docs) + len(env_docs), "packets_sent": self.packets_sent}


sensor_engine = VirtualSensorEngine()
