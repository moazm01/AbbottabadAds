from typing import Any, Literal
from pydantic import BaseModel, Field


class IssueCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=140)
    category: Literal["pothole", "blocked_drain", "streetlight", "road_blockage"]
    severity: int = Field(..., ge=1, le=5)
    lon: float = Field(..., ge=73.15, le=73.35)
    lat: float = Field(..., ge=34.10, le=34.26)
    corridor: str | None = None
    linked_asset_id: str | None = None
    estimated_repair_hours: float = Field(default=2.0, ge=0.5, le=24.0)
    block_linked_road: bool = False
    note: str = Field(default="Reported via live map dropper", max_length=240)


class IssueResolveRequest(BaseModel):
    changed_by: str = Field(default="Moaz Muhammad", min_length=2, max_length=80)
    note: str = Field(default="Resolved and road reopened atomically", max_length=240)


class SensorOverrideRequest(BaseModel):
    station_id: str
    pm25: float = Field(..., ge=0, le=500)
    co_ppm: float = Field(..., ge=0, le=50)
    vehicle_count: int = Field(..., ge=0, le=500)
    avg_speed_kmh: float = Field(default=28.0, ge=2, le=90)
    rainfall_mm: float = Field(default=0.0, ge=0, le=120)
    temp_c: float = Field(default=21.0, ge=-10, le=50)
    humidity: float = Field(default=58.0, ge=5, le=100)


class RawJsonInsertRequest(BaseModel):
    collection: Literal["issue_reports", "environment_readings"] = "issue_reports"
    document: dict[str, Any]


class SimulatorSpeedRequest(BaseModel):
    enabled: bool = True
    interval_seconds: float = Field(default=4.0, ge=1.0, le=30.0)


class QueryMeta(BaseModel):
    query_id: str
    title: str
    kid_explanation: str
    db_concept: str
    collections: list[str]
    operators: list[str]
    viva_qa: list[dict[str, str]]
    lens: str


class QueryEnvelope(BaseModel):
    query_id: str
    meta: QueryMeta
    count: int
    data: list[dict[str, Any]]
    summary: dict[str, Any] = Field(default_factory=dict)
    pipeline: list[dict[str, Any]] = Field(default_factory=list)
    explain_stats: dict[str, Any] | None = None
