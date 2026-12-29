import io
import os
import re
from dataclasses import dataclass

from PIL import Image

from app.core.config import Settings
from app.core.errors import AppError

# Bound image pixel count to guard against decompression bombs (64 megapixels).
Image.MAX_IMAGE_PIXELS = 64_000_000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")

_QUICKTIME_BRANDS = {b"qt  ", b"QT  "}
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}
_MP4_BRANDS = {
    b"isom",
    b"iso2",
    b"iso3",
    b"iso4",
    b"iso5",
    b"iso6",
    b"mp41",
    b"mp42",
    b"avc1",
    b"hvc1",
    b"hev1",
    b"M4V ",
    b"M4A ",
    b"f4v ",
    b"dash",
    b"msnv",
    b"ndas",
    b"ndsc",
    b"ndsh",
    b"ndsm",
    b"ndsp",
    b"ndss",
    b"ndxc",
    b"ndxh",
    b"ndxm",
    b"ndxp",
    b"ndxs",
}


@dataclass(frozen=True)
class DetectedFileType:
    mime: str
    extension: str
    kind: str  # "image" | "video"


def sanitize_filename(raw_name: str | None) -> str:
    if not raw_name:
        return "upload.bin"
    base = os.path.basename(raw_name.replace("\\", "/"))
    cleaned = _CONTROL_CHARS_RE.sub("", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        return "upload.bin"
    return cleaned[:200]


def detect_magic_type(header: bytes, filename: str | None = None) -> DetectedFileType:
    if len(header) < 12:
        raise AppError(
            code="INVALID_FILE",
            message="File is too small or corrupted to identify its format.",
            hint=(
                "Upload a supported image (JPG, PNG, WebP, TIFF, BMP) or "
                "video (MP4, MOV, MKV, WEBM, AVI)."
            ),
            status_code=400,
        )

    # JPEG: FF D8 FF
    if header.startswith(b"\xff\xd8\xff"):
        return DetectedFileType(mime="image/jpeg", extension=".jpg", kind="image")

    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return DetectedFileType(mime="image/png", extension=".png", kind="image")

    # WebP: RIFF <4 bytes> WEBP
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return DetectedFileType(mime="image/webp", extension=".webp", kind="image")

    # AVI: RIFF <4 bytes> AVI
    if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        return DetectedFileType(mime="video/x-msvideo", extension=".avi", kind="video")

    # TIFF: II*\0 (little-endian) or MM\0* (big-endian)
    if header[:4] in {b"II*\x00", b"MM\x00*"}:
        return DetectedFileType(mime="image/tiff", extension=".tiff", kind="image")

    # BMP: BM
    if header[:2] == b"BM":
        return DetectedFileType(mime="image/bmp", extension=".bmp", kind="image")

    # EBML Matroska / WebM: 1A 45 DF A3
    if header[:4] == b"\x1a\x45\xdf\xa3":
        lowered_header = header[:64].lower()
        ext = os.path.splitext(filename or "")[1].lower()
        if b"webm" in lowered_header or ext == ".webm":
            return DetectedFileType(mime="video/webm", extension=".webm", kind="video")
        return DetectedFileType(mime="video/x-matroska", extension=".mkv", kind="video")

    # ISO Base Media File Format (MP4 / MOV / HEIC): <4-byte size> ftyp <4-byte brand>
    if header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand in _HEIC_BRANDS:
            return DetectedFileType(mime="image/heic", extension=".heic", kind="image")
        if brand in _QUICKTIME_BRANDS:
            return DetectedFileType(mime="video/quicktime", extension=".mov", kind="video")
        if brand in _MP4_BRANDS:
            return DetectedFileType(mime="video/mp4", extension=".mp4", kind="video")
        ext = os.path.splitext(filename or "")[1].lower()
        if ext == ".mov":
            return DetectedFileType(mime="video/quicktime", extension=".mov", kind="video")
        if ext in {".mp4", ".m4v", ""}:
            return DetectedFileType(mime="video/mp4", extension=".mp4", kind="video")

    # Classic QuickTime containers without leading ftyp atom
    if header[4:8] in {b"moov", b"wide", b"mdat"}:
        return DetectedFileType(mime="video/quicktime", extension=".mov", kind="video")

    raise AppError(
        code="INVALID_FILE",
        message="Unsupported file format.",
        hint="Upload a valid JPG, PNG, WebP, TIFF, BMP, MP4, MOV, MKV, WEBM, or AVI file.",
        status_code=400,
    )


def validate_size_limit(size: int, kind: str, settings: Settings) -> None:
    if size <= 0:
        raise AppError(
            code="EMPTY_FILE",
            message="Uploaded file is empty.",
            hint="Select a non-empty image or video file.",
            status_code=400,
        )
    limit = settings.max_image_size_bytes if kind == "image" else settings.max_video_size_bytes
    if size > limit:
        limit_mb = limit // (1024 * 1024)
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"{kind.capitalize()} exceeds the maximum allowed size of {limit_mb} MB.",
            hint=f"Upload a {kind} smaller than {limit_mb} MB.",
            status_code=413,
        )


def verify_image_integrity(data: bytes, mime: str = "") -> None:
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
    except Image.DecompressionBombError as exc:
        raise AppError(
            code="DECOMPRESSION_BOMB",
            message="Image dimensions exceed safe decoding limits.",
            hint="Upload an image with at most 64 megapixels.",
            status_code=400,
        ) from exc
    except Exception as exc:
        if mime == "image/heic":
            raise AppError(
                code="HEIC_UNSUPPORTED",
                message="HEIC decoding is not enabled in this runtime.",
                hint="Convert the HEIC image to JPEG or PNG and re-upload.",
                status_code=400,
            ) from exc
        raise AppError(
            code="CORRUPT_IMAGE",
            message="Image file appears malformed or unreadable.",
            hint="Verify the image opens locally and re-upload.",
            status_code=400,
        ) from exc
