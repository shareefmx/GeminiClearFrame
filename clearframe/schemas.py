from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

REGION_RE = re.compile(r"^(?:\d+,\d+,\d+,\d+|br:auto|br:(?:\d+,\d+|auto),\d+,\d+)$")


class MetadataFields(BaseModel):
    title: str = Field(default="", max_length=200)
    author: str = Field(default="", max_length=200)
    copyright: str = Field(default="", max_length=200)
    comment: str = Field(default="", max_length=400)


class PrivacyOptions(BaseModel):
    strip_gps: bool = False
    strip_device_ids: bool = False
    strip_camera_details: bool = False
    strip_personal: bool = False
    strip_location: bool = False
    strip_c2pa: bool = False
    confirm_c2pa_invalidation: bool = False


class EditOptions(BaseModel):
    resolution: Literal["original", "480p", "720p", "1080p", "2160p", "1k", "2k", "4k"] = "original"
    clarity_preset: Literal["off", "natural", "crisp", "ultra", "vivid", "custom"] = "off"
    clarity: float = Field(default=0.0, ge=0.0, le=2.0)
    sharpness: float = Field(default=1.0, ge=0.5, le=2.5)
    contrast: float = Field(default=1.0, ge=0.5, le=2.0)
    brightness: float = Field(default=1.0, ge=0.5, le=2.0)
    saturation: float = Field(default=1.0, ge=0.0, le=2.0)
    exposure: float = Field(default=0.0, ge=-2.0, le=2.0)
    denoise: Literal["off", "light", "medium"] = "off"
    auto_tone: bool = False
    aspect_ratio: Literal["original", "16:9", "9:16", "1:1", "4:5", "4:3", "3:2"] = "original"
    crop_x: float | None = Field(default=None, ge=0.0, lt=1.0)
    crop_y: float | None = Field(default=None, ge=0.0, lt=1.0)
    crop_w: float | None = Field(default=None, gt=0.02, le=1.0)
    crop_h: float | None = Field(default=None, gt=0.02, le=1.0)
    rotate: Literal[0, 90, 180, 270] = 0
    flip_h: bool = False
    flip_v: bool = False
    trim_start: float | None = Field(default=None, ge=0.0)
    trim_end: float | None = Field(default=None, gt=0.0)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    output_format: Literal["original", "jpg", "jpeg", "png", "webp", "bmp", "mp4", "mov", "mkv"] = (
        "original"
    )
    video_codec: Literal["auto", "h264", "hevc", "vp9", "copy"] = "auto"
    preserve_audio: bool = True
    image_quality: int = Field(default=94, ge=50, le=100)
    video_crf: int = Field(default=18, ge=12, le=35)
    video_preset: Literal["ultrafast", "veryfast", "fast", "medium", "slow"] = "medium"

    @model_validator(mode="after")
    def _validate_ranges(self) -> EditOptions:
        if (
            self.trim_start is not None
            and self.trim_end is not None
            and self.trim_end <= self.trim_start
        ):
            raise ValueError("trim_end must be greater than trim_start.")
        crop_vals = [self.crop_x, self.crop_y, self.crop_w, self.crop_h]
        if any(v is not None for v in crop_vals) and not all(v is not None for v in crop_vals):
            raise ValueError("crop_x, crop_y, crop_w, and crop_h must all be provided together.")
        if (
            self.crop_x is not None
            and self.crop_w is not None
            and self.crop_x + self.crop_w > 1.001
        ):
            raise ValueError("crop_x + crop_w cannot exceed 1.0.")
        if (
            self.crop_y is not None
            and self.crop_h is not None
            and self.crop_y + self.crop_h > 1.001
        ):
            raise ValueError("crop_y + crop_h cannot exceed 1.0.")
        return self


class EnhanceJobRequest(BaseModel):
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)
    privacy: PrivacyOptions = Field(default_factory=PrivacyOptions)
    use_source: Literal["output", "input"] = "output"
    confirm_c2pa_invalidation: bool = False


class ImageJobOptions(BaseModel):
    mode: Literal["watermark", "edit", "watermark_and_edit"] = "watermark"
    denoise: Literal["ai", "ns", "telea", "soft", "off"] = "off"
    sigma: float = Field(default=50.0, ge=1.0, le=150.0)
    strength: float = Field(default=120.0, ge=0.0, le=300.0)
    threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    force: bool = False
    legacy: bool = False
    no_legacy: bool = False
    force_small: bool = False
    force_large: bool = False
    region: str = ""
    fallback_region: str = ""
    snap: bool = False
    snap_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    radius: int | None = Field(default=None, ge=1, le=25)
    restoration_method: Literal[
        "auto", "engine", "reverse_alpha", "inpaint_telea", "inpaint_ns"
    ] = "auto"
    confirm_c2pa_invalidation: bool = False
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)
    privacy: PrivacyOptions = Field(default_factory=PrivacyOptions)

    @model_validator(mode="after")
    def _validate_regions(self) -> ImageJobOptions:
        for field_name in ("region", "fallback_region"):
            val = str(getattr(self, field_name) or "").strip()
            setattr(self, field_name, val)
            if val and not REGION_RE.match(val):
                raise ValueError(
                    f"{field_name} must match 'x,y,w,h', 'br:auto', "
                    "'br:mx,my,w,h', or 'br:auto,w,h'."
                )
        return self


class VideoJobOptions(BaseModel):
    mode: Literal["watermark", "edit", "watermark_and_edit"] = "watermark"
    mark: Literal["auto", "diamond", "veo"] = "auto"
    legacy: bool = False
    no_legacy: bool = False
    ml: bool = False
    cpu: bool = False
    denoise: Literal["ai", "ns", "telea", "soft", "off"] | None = None
    sigma: float = Field(default=50.0, ge=1.0, le=150.0)
    strength: float | None = Field(default=None, ge=0.0, le=300.0)
    threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    variant: Literal["auto", "720p-1", "720p-2"] = "auto"
    region: str = ""
    fallback_region: str = ""
    snap: bool = False
    snap_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    force: bool = False
    auto_fallback: bool = True
    veo_alpha: float | None = Field(default=None, ge=0.05, le=3.0)
    radius: int | None = Field(default=None, ge=1, le=25)
    confirm_c2pa_invalidation: bool = False
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)
    privacy: PrivacyOptions = Field(default_factory=PrivacyOptions)

    @model_validator(mode="after")
    def _validate_regions(self) -> VideoJobOptions:
        for field_name in ("region", "fallback_region"):
            val = str(getattr(self, field_name) or "").strip()
            setattr(self, field_name, val)
            if val and not REGION_RE.match(val):
                raise ValueError(
                    f"{field_name} must match 'x,y,w,h', 'br:auto', "
                    "'br:mx,my,w,h', or 'br:auto,w,h'."
                )
        return self


class AppSettingsSchema(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    default_resolution: Literal["original", "480p", "720p", "1080p", "2160p", "1k", "2k", "4k"] = (
        "original"
    )
    default_output_format: Literal[
        "original", "jpg", "jpeg", "png", "webp", "bmp", "mp4", "mov", "mkv"
    ] = "original"
    output_folder: str = Field(default="", max_length=500)
    image_quality: int = Field(default=94, ge=50, le=100)
    video_crf: int = Field(default=18, ge=12, le=35)
    ffmpeg_preset: Literal["ultrafast", "veryfast", "fast", "medium", "slow"] = "medium"
    image_concurrency: int = Field(default=2, ge=1, le=4)
    preserve_c2pa: bool = True
    strip_gps_by_default: bool = False
    auto_clean_temp: bool = True

    @model_validator(mode="after")
    def _validate_output_folder(self) -> AppSettingsSchema:
        folder = self.output_folder.strip()
        if folder:
            expanded = Path(folder).expanduser()
            if not expanded.is_absolute():
                raise ValueError("output_folder must be an absolute path when set.")
        self.output_folder = folder
        return self


class ProcessStagedRequest(BaseModel):
    media_id: str = Field(..., min_length=8, max_length=64)
    options: dict[str, object] = Field(default_factory=dict)


class BatchItemConfig(BaseModel):
    media_id: str = Field(..., min_length=8, max_length=64)
    options: dict[str, object] | None = None


class BatchSubmitRequest(BaseModel):
    name: str = Field(default="Batch job", max_length=120)
    shared_options: dict[str, object] = Field(default_factory=dict)
    items: list[BatchItemConfig] = Field(..., min_length=1, max_length=100)
    confirm_c2pa_invalidation: bool = False


class MetadataEditRequest(BaseModel):
    job_id: str | None = None
    media_id: str | None = None
    metadata: MetadataFields = Field(default_factory=MetadataFields)
    privacy: PrivacyOptions = Field(default_factory=PrivacyOptions)


class ExportRequest(BaseModel):
    job_ids: list[str] = Field(..., min_length=1, max_length=100)
    filename: str = Field(default="geminiclearframe_export.zip", max_length=120)
