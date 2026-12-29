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
    ffmpeg: ToolStatus | None = None
    image_engine: ToolStatus | None = None
    video_engine: ToolStatus | None = None
    gpu: ToolStatus | None = None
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
JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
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
    spatial_score: float = 0.0
    gradient_score: float = 0.0
    variance_score: float = 0.0
    variant: str | None = None
    region: str | None = None
    method: str | None = None
    duration_ms: int = 0
    frames_sampled: int = 0
    box: WatermarkBoxSchema | None = None


class SampledFrameSchema(BaseModel):
    index: int
    timestamp_sec: float
    filename: str
    detected: bool
    kind: str | None = None
    confidence: float = 0.0
    spatial_score: float = 0.0
    gradient_score: float = 0.0
    variance_score: float = 0.0
    box: dict[str, int] | None = None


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
    batch_id: str | None = None
    filename: str
    mime: str
    size: int
    sha256: str
    status: JobStatus
    operation: str = "inspect"
    verdict: VerdictType | None = None
    duration_ms: int | None = None
    explanation: str | None = None
    created_at: datetime
    evidence: list[EvidenceItem] = Field(default_factory=list)
    events: list[EventItem] = Field(default_factory=list)
    c2pa: C2paSummarySchema | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    technical: dict[str, Any] = Field(default_factory=dict)
    watermark: WatermarkSummarySchema | None = None
    frames: list[SampledFrameSchema] = Field(default_factory=list)
    has_output: bool = False
    output_filename: str | None = None
    error_message: str | None = None


class HistoryItemSchema(BaseModel):
    id: str
    batch_id: str | None = None
    filename: str
    mime: str
    size: int
    sha256: str
    status: JobStatus
    operation: str = "inspect"
    verdict: VerdictType | None = None
    duration_ms: int | None = None
    watermark_detected: bool = False
    created_at: datetime
    has_output: bool = False
    output_filename: str | None = None


class HistoryStatsSchema(BaseModel):
    total_inspected: int = 0
    images_analyzed: int = 0
    videos_analyzed: int = 0
    ai_generated: int = 0
    ai_edited: int = 0
    likely_ai_generated: int = 0
    could_not_verify: int = 0
    no_markers_found: int = 0
    visible_watermarks: int = 0
    c2pa_credentials: int = 0
    cleanups_completed: int = 0


class FileTypeCountSchema(BaseModel):
    format: str
    count: int


class DailyActivitySchema(BaseModel):
    date: str
    count: int


class HistoryResponseSchema(BaseModel):
    items: list[HistoryItemSchema]
    total: int
    page: int
    page_size: int
    stats: HistoryStatsSchema
    file_types: list[FileTypeCountSchema] = Field(default_factory=list)
    daily_activity: list[DailyActivitySchema] = Field(default_factory=list)
    recent_activity: list["RecentActivitySchema"] = Field(default_factory=list)


class RecentActivitySchema(BaseModel):
    job_id: str
    filename: str
    level: EventLevel
    step: str
    message: str
    created_at: datetime


class DeleteJobResponseSchema(BaseModel):
    deleted: bool
    id: str
    files_deleted: bool = True


CleanCategory = Literal["gps", "serial", "owner", "comments"]


class PrivacyFieldPreviewSchema(BaseModel):
    category: CleanCategory
    tag: str
    value: str
    description: str


class PrivacyPreviewResponseSchema(BaseModel):
    job_id: str
    eligible: bool
    c2pa_present: bool
    reason: str | None = None
    removable_fields: list[PrivacyFieldPreviewSchema] = Field(default_factory=list)
    protected_fields: list[str] = Field(default_factory=list)


class BatchSummarySchema(BaseModel):
    id: str
    name: str
    status: Literal["queued", "running", "paused", "completed", "cancelled", "failed"]
    total_files: int
    completed_files: int
    failed_files: int
    created_at: datetime
    jobs: list[HistoryItemSchema] = Field(default_factory=list)


class LogEntrySchema(BaseModel):
    id: int
    job_id: str
    filename: str
    seq: int
    time: datetime
    level: EventLevel
    step: str
    message: str
    progress: int


class LogsResponseSchema(BaseModel):
    items: list[LogEntrySchema]
    total: int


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
