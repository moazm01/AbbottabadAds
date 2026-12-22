import asyncio
from collections import deque
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket

from db import get_db


class AlertBroadcaster:
    def __init__(self) -> None:
        self.connections: set[WebSocket] = set()
        self.recent_alerts: deque[dict[str, Any]] = deque(maxlen=25)
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.connections.add(ws)
        for alert in list(self.recent_alerts)[-5:]:
            try:
                await ws.send_json(alert)
            except Exception:
                break

    def disconnect(self, ws: WebSocket) -> None:
        self.connections.discard(ws)

    async def publish(self, alert: dict[str, Any]) -> None:
        self.recent_alerts.append(alert)
        dead: list[WebSocket] = []
        for ws in list(self.connections):
            try:
                await ws.send_json(alert)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.connections.discard(ws)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._watch_issue_changes())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _watch_issue_changes(self) -> None:
        db = get_db()
        pipeline = [
            {
                "$match": {
                    "$or": [
                        {"operationType": "insert", "fullDocument.severity": {"$gte": 4}},
                        {"operationType": "update"},
                    ]
                }
            }
        ]
        while not self._stop_event.is_set():
            try:
                async with await db["issue_reports"].watch(
                    pipeline, full_document="updateLookup"
                ) as stream:
                    async for change in stream:
                        if self._stop_event.is_set():
                            break
                        doc = change.get("fullDocument") or {}
                        op = change.get("operationType")
                        if op == "insert":
                            await self.publish(
                                {
                                    "id": f"cs_{doc.get('report_id', '')}_{int(datetime.now().timestamp())}",
                                    "kind": "critical_issue",
                                    "source": "MongoDB Change Stream (issue_reports)",
                                    "title": f"High-Urgency Issue: {doc.get('title', 'Alert')}",
                                    "corridor": doc.get("corridor", "Abbottabad"),
                                    "severity": doc.get("severity", 4),
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                }
                            )
                        elif op == "update" and doc.get("status") == "resolved":
                            await self.publish(
                                {
                                    "id": f"cs_res_{doc.get('report_id', '')}_{int(datetime.now().timestamp())}",
                                    "kind": "issue_resolved",
                                    "source": "MongoDB Change Stream (ACID Commit)",
                                    "title": f"Fixed & Reopened: {doc.get('title', '')}",
                                    "corridor": doc.get("corridor", "Abbottabad"),
                                    "severity": 1,
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                }
                            )
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(2.5)


broadcaster = AlertBroadcaster()
