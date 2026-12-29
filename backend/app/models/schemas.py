from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    code: str
    message: str
    hint: str


class ToolStatus(BaseModel):
    available: bool
    version: str | None = None
    detail: str | None = None


class StorageStatus(BaseModel):
    ready: bool
    uploads_bytes: int = 0
    outputs_bytes: int = 0
    retained_hours: int = 24


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    subtitle: str
    version: str
    c2pa: ToolStatus
    exiftool: ToolStatus
    ffprobe: ToolStatus
    storage: StorageStatus


EvidenceSource = Literal["c2pa", "iptc", "xmp", "exif", "png", "video", "visible_watermark"]
EvidenceStrength = Literal["signed", "unsigned"]
VerdictType = Literal[
    "could_not_verify",
    "ai_generated",
    "ai_edited",
    "likely_ai_generated",
    "no_markers_found",
]
JobStatus = Literal["queued", "running", "completed", "failed"]
EventLevel = Literal["info", "success", "warning", "error"]


class EvidenceItem(BaseModel):
    source: EvidenceSource
    field: str
    value: str
    strength: EvidenceStrength


class EventItem(BaseModel):
    seq: int
    time: datetime
    level: EventLevel
    step: str
    message: str
    progress: int = Field(ge=0, le=100)


class InspectResponse(BaseModel):
    jobId: str


class WatermarkBoxSchema(BaseModel):
    x: int
    y: int
    width: int
    height: int
    image_width: int
    image_height: int
    frame_index: int | None = None


class WatermarkSummarySchema(BaseModel):
    detected: bool
    kind: Literal["gemini_watermark", "veo_watermark"] | None = None
    confidence: float = 0.0
    frames_sampled: int = 0
    box: WatermarkBoxSchema | None = None


class C2paSummarySchema(BaseModel):
    manifest_present: bool = False
    manifest_valid: bool = False
    signature_trusted: bool = False
    validation_state: str | None = None
    issuer: str | None = None
    common_name: str | None = None
    claim_generator: str | None = None
    signing_time: str | None = None
    failure_reasons: list[str] = Field(default_factory=list)
    untrusted_signing_credential: bool = False


class JobDetailResponse(BaseModel):
    id: str
    filename: str
    mime: str
    size: int
    sha256: str
    status: JobStatus
    verdict: VerdictType | None = None
    explanation: str | None = None
    created_at: datetime
    evidence: list[EvidenceItem] = Field(default_factory=list)
    events: list[EventItem] = Field(default_factory=list)
    c2pa: C2paSummarySchema | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    watermark: WatermarkSummarySchema | None = None
    has_output: bool = False
    error_message: str | None = None


class HistoryItemSchema(BaseModel):
    id: str
    filename: str
    mime: str
    size: int
    sha256: str
    status: JobStatus
    verdict: VerdictType | None = None
    created_at: datetime
    has_output: bool = False


class HistoryStatsSchema(BaseModel):
    total_inspected: int = 0
    ai_generated: int = 0
    ai_edited: int = 0
    likely_ai_generated: int = 0
    could_not_verify: int = 0
    no_markers_found: int = 0


class RecentActivitySchema(BaseModel):
    job_id: str
    filename: str
    level: EventLevel
    step: str
    message: str
    created_at: datetime


class HistoryResponseSchema(BaseModel):
    items: list[HistoryItemSchema]
    total: int
    page: int
    page_size: int
    stats: HistoryStatsSchema
    recent_activity: list[RecentActivitySchema] = Field(default_factory=list)


class DeleteJobResponseSchema(BaseModel):
    deleted: bool
    id: str


CleanCategory = Literal["gps", "serial", "owner"]


class CleanRequest(BaseModel):
    remove: list[CleanCategory] = Field(min_length=1)


class TagDiffItem(BaseModel):
    tag: str
    before: str | None = None
    after: str | None = None
    status: Literal["removed", "preserved"]


class CleanResponse(BaseModel):
    job_id: str
    original_sha256: str
    output_sha256: str
    removed_tags: list[str]
    preserved_evidence_count: int
    diff: list[TagDiffItem]
    download_url: str
