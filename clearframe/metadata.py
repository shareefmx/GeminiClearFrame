from __future__ import annotations

import contextlib
import logging
import re
import shutil
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from PIL import ExifTags, Image, IptcImagePlugin, UnidentifiedImageError

from clearframe.engines import EngineError, read_media_metadata
from clearframe.watermark.detector import detect_image_watermark

_C2PA_JUMBF_UUID = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")
_PRINTABLE_TOKEN_RE = re.compile(rb"[A-Za-z0-9_.:/\- ]{4,96}")

_AI_SOURCE_KEYWORDS = (
    "trainedalgorithmicmedia",
    "digitalcapture",
    "compositewithTrainedAlgorithmicMedia",
    "google",
    "gemini",
    "imagen",
    "veo",
    "c2pa",
    "midjourney",
    "dall-e",
    "firefly",
    "stable diffusion",
)

_GPS_KEYS = {
    "GPSInfo",
    "GPSLatitude",
    "GPSLongitude",
    "GPSAltitude",
    "GPSLatitudeRef",
    "GPSLongitudeRef",
    "GPSTimeStamp",
    "GPSDateStamp",
}

_DEVICE_ID_KEYS = {
    "BodySerialNumber",
    "LensSerialNumber",
    "CameraSerialNumber",
    "SerialNumber",
    "InternalSerialNumber",
    "ImageUniqueID",
    "HostComputer",
    "DocumentID",
    "InstanceID",
    "OriginalDocumentID",
}

_CAMERA_KEYS = {
    "Make",
    "Model",
    "LensMake",
    "LensModel",
    "Software",
    "CreatorTool",
    "Firmware",
    "ExposureTime",
    "FNumber",
    "ISOSpeedRatings",
    "ISO",
    "FocalLength",
}

_PERSONAL_KEYS = {
    "Artist",
    "Author",
    "Creator",
    "CameraOwnerName",
    "OwnerName",
    "Copyright",
    "Rights",
    "By-line",
    "Credit",
    "Contact",
    "UserComment",
    "ImageDescription",
}

_LOCATION_KEYS = {
    "City",
    "Sub-location",
    "Location",
    "Province-State",
    "State",
    "Country",
    "CountryCode",
    "Country-PrimaryLocationName",
    "GPSAreaInformation",
}

PROVENANCE_DISCLAIMERS = [
    (
        "Absence of visible marks, XMP tags, or C2PA credentials does NOT prove media "
        "is not AI-generated."
    ),
    ("Embedded EXIF, XMP, and IPTC metadata alone do NOT prove authenticity and can be altered."),
    (
        "Modifying image/video pixels or stripping container segments invalidates "
        "cryptographic C2PA Content Credential signatures."
    ),
    (
        "Invisible provenance signals such as SynthID are neither detected nor removed "
        "by GeminiClearFrame."
    ),
]


def _extract_jpeg_segments(data: bytes) -> tuple[list[bytes], bytes | None, list[bytes]]:
    """Return (app11_c2pa_payloads, xmp_xml_bytes, raw_app_segments)."""
    app11_c2pa: list[bytes] = []
    xmp_bytes: bytes | None = None
    if not data.startswith(b"\xff\xd8"):
        return app11_c2pa, xmp_bytes, []

    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            break
        marker = data[pos + 1]
        if marker in {0xDA, 0xD9}:
            break
        if marker == 0x00 or (0xD0 <= marker <= 0xD7):
            pos += 2
            continue
        seg_len = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
        end = pos + 2 + seg_len
        if end > len(data) or seg_len < 2:
            break
        payload = data[pos + 4 : end]
        if marker == 0xE1 and payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
            xmp_bytes = payload[29:]
        elif marker == 0xEB and (
            b"c2pa" in payload[:64].lower()
            or b"jumb" in payload[:64].lower()
            or payload.startswith(b"JP")
        ):
            app11_c2pa.append(payload)
        pos = end
    return app11_c2pa, xmp_bytes, []


def _extract_png_chunks(data: bytes) -> tuple[list[bytes], bytes | None, dict[str, str]]:
    """Parse PNG chunks for caBX (C2PA JUMBF), XMP iTXt, and tEXt/zTXt pairs."""
    cabx: list[bytes] = []
    xmp_bytes: bytes | None = None
    text_items: dict[str, str] = {}
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return cabx, xmp_bytes, text_items

    pos = 8
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8]
        chunk_end = pos + 8 + length
        if chunk_end + 4 > len(data):
            break
        payload = data[pos + 8 : chunk_end]
        if chunk_type == b"caBX":
            cabx.append(payload)
        elif chunk_type == b"iTXt":
            parts = payload.split(b"\x00", 5)
            if len(parts) >= 6:
                key = parts[0].decode("latin-1", errors="replace")
                comp_flag = parts[1][:1]
                raw_txt = parts[5]
                if comp_flag == b"\x01":
                    try:
                        raw_txt = zlib.decompress(raw_txt)
                    except zlib.error:
                        raw_txt = b""
                if key == "XML:com.adobe.xmp":
                    xmp_bytes = raw_txt
                elif key:
                    text_items[f"PNG:{key}"] = raw_txt.decode("utf-8", errors="replace")[:400]
        elif chunk_type == b"tEXt" and b"\x00" in payload:
            key_b, val_b = payload.split(b"\x00", 1)
            key = key_b.decode("latin-1", errors="replace")
            text_items[f"PNG:{key}"] = val_b.decode("latin-1", errors="replace")[:400]
        elif chunk_type == b"zTXt" and b"\x00" in payload:
            key_b, rest = payload.split(b"\x00", 1)
            if len(rest) >= 2:
                try:
                    val = zlib.decompress(rest[1:]).decode("latin-1", errors="replace")
                    text_items[f"PNG:{key_b.decode('latin-1', errors='replace')}"] = val[:400]
                except zlib.error:
                    pass
        if chunk_type == b"IEND":
            break
        pos = chunk_end + 4
    return cabx, xmp_bytes, text_items


def _scan_mp4_boxes(path: Path) -> tuple[bool, list[str]]:
    """Walk top-level & nested ISO BMFF boxes for C2PA JUMBF UUID/jumb boxes."""
    found_c2pa = False
    box_tokens: list[str] = []
    file_size = path.stat().st_size
    if file_size < 16:
        return False, []

    def _walk(fh: Any, start: int, end: int, depth: int) -> None:
        nonlocal found_c2pa
        if depth > 4:
            return
        pos = start
        while pos + 8 <= end:
            fh.seek(pos)
            hdr = fh.read(8)
            if len(hdr) < 8:
                break
            box_size, box_type = struct.unpack(">I4s", hdr)
            hdr_len = 8
            if box_size == 1:
                ext = fh.read(8)
                if len(ext) < 8:
                    break
                box_size = struct.unpack(">Q", ext)[0]
                hdr_len = 16
            elif box_size == 0:
                box_size = end - pos
            if box_size < hdr_len or pos + box_size > end:
                break

            content_start = pos + hdr_len
            content_len = box_size - hdr_len
            if box_type == b"uuid" and content_len >= 16:
                uuid_bytes = fh.read(16)
                if uuid_bytes == _C2PA_JUMBF_UUID or b"c2pa" in fh.read(min(64, content_len - 16)):
                    found_c2pa = True
                    sample = fh.read(min(4096, max(0, content_len - 16)))
                    for m in _PRINTABLE_TOKEN_RE.findall(uuid_bytes + sample):
                        tok = m.decode("ascii", errors="ignore")
                        if any(k in tok.lower() for k in ("c2pa", "c2ma", "claim", "actions")):
                            box_tokens.append(tok)
            elif box_type == b"jumb":
                found_c2pa = True
                sample = fh.read(min(4096, content_len))
                for m in _PRINTABLE_TOKEN_RE.findall(sample):
                    tok = m.decode("ascii", errors="ignore")
                    if any(k in tok.lower() for k in ("c2pa", "c2ma", "claim", "actions")):
                        box_tokens.append(tok)
            elif box_type in {b"moov", b"udta", b"meta"}:
                sub_start = content_start + (4 if box_type == b"meta" else 0)
                if sub_start < pos + box_size:
                    _walk(fh, sub_start, pos + box_size, depth + 1)
            pos += box_size

    with path.open("rb") as fh:
        _walk(fh, 0, file_size, 0)
    return found_c2pa, sorted(set(box_tokens))[:25]


def _parse_c2pa_payloads(payloads: list[bytes]) -> dict[str, Any]:
    if not payloads:
        return {"present": False, "manifest_count": 0, "claim_generators": [], "assertions": []}
    claims: set[str] = set()
    assertions: set[str] = set()
    ai_markers: set[str] = set()
    for blob in payloads:
        for m in _PRINTABLE_TOKEN_RE.findall(blob):
            tok = m.decode("ascii", errors="ignore").strip()
            low = tok.lower()
            if "c2pa." in low or "stds." in low or "cawg." in low:
                assertions.add(tok)
            if any(
                g in low
                for g in ("google", "gemini", "imagen", "adobe", "openai", "c2pa-rs", "contentauth")
            ):
                claims.add(tok)
            if any(k in low for k in _AI_SOURCE_KEYWORDS):
                ai_markers.add(tok)
    return {
        "present": True,
        "manifest_count": len(payloads),
        "claim_generators": sorted(claims)[:12],
        "assertions": sorted(assertions)[:20],
        "ai_tokens": sorted(ai_markers)[:12],
    }


def _parse_xmp_xml(xmp_bytes: bytes | None) -> tuple[dict[str, str], list[str]]:
    if not xmp_bytes:
        return {}, []
    # Reject entity/DOCTYPE declarations safely before XML parsing
    head = xmp_bytes[:1024].lower()
    if b"<!doctype" in head or b"<!entity" in head:
        return {}, []
    start = xmp_bytes.find(b"<")
    end = xmp_bytes.rfind(b">")
    if start == -1 or end == -1 or end <= start:
        return {}, []
    snippet = xmp_bytes[start : end + 1]
    props: dict[str, str] = {}
    namespaces: set[str] = set()
    try:
        root = ElementTree.fromstring(snippet)  # noqa: S314
    except ElementTree.ParseError:
        return {}, []

    for elem in root.iter():
        tag = elem.tag
        if tag.startswith("{") and "}" in tag:
            ns, local = tag[1:].split("}", 1)
            namespaces.add(ns)
        else:
            local = tag
        for attr_k, attr_v in elem.attrib.items():
            clean_k = attr_k.split("}", 1)[-1]
            if attr_v.strip():
                props[f"XMP:{clean_k}"] = attr_v.strip()[:300]
        if elem.text and elem.text.strip():
            props[f"XMP:{local}"] = elem.text.strip()[:300]
    return props, sorted(namespaces)


def _extract_pillow_exif_and_iptc(
    path: Path,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    exif_map: dict[str, Any] = {}
    iptc_map: dict[str, Any] = {}
    xmp_from_info: bytes | None = None
    try:
        with Image.open(path) as img:
            if isinstance(img.info.get("XML:com.adobe.xmp"), (str, bytes)):
                raw_xmp = img.info["XML:com.adobe.xmp"]
                xmp_from_info = raw_xmp.encode("utf-8") if isinstance(raw_xmp, str) else raw_xmp
            elif isinstance(img.info.get("xmp"), bytes):
                xmp_from_info = img.info["xmp"]

            raw_exif = img.getexif()
            if raw_exif:
                for tag_id, val in raw_exif.items():
                    name = str(ExifTags.TAGS.get(tag_id, f"Tag_{tag_id}"))
                    if tag_id == 0x8825:  # GPSInfo IFD
                        try:
                            gps_ifd = raw_exif.get_ifd(tag_id)
                            for g_id, g_val in gps_ifd.items():
                                g_name = str(ExifTags.GPSTAGS.get(g_id, f"GPS_{g_id}"))
                                exif_map[f"EXIF:{g_name}"] = str(g_val)[:200]
                        except Exception:
                            exif_map["EXIF:GPSInfo"] = "Present"
                    elif tag_id == 0x8769:  # ExifOffset IFD
                        with contextlib.suppress(KeyError, TypeError, ValueError):
                            sub_ifd = raw_exif.get_ifd(tag_id)
                            for s_id, s_val in sub_ifd.items():
                                s_name = str(ExifTags.TAGS.get(s_id, f"Exif_{s_id}"))
                                exif_map[f"EXIF:{s_name}"] = str(s_val)[:200]
                    else:
                        if isinstance(val, bytes):
                            exif_map[f"EXIF:{name}"] = val.decode("utf-8", errors="replace")[:200]
                        else:
                            exif_map[f"EXIF:{name}"] = str(val)[:200]

            with contextlib.suppress(OSError, ValueError, TypeError):
                iptc_raw = IptcImagePlugin.getiptcinfo(img)
                if iptc_raw:
                    for (rec, ds), val in iptc_raw.items():
                        text = (
                            val.decode("utf-8", errors="replace")
                            if isinstance(val, bytes)
                            else str(val)
                        )
                        iptc_map[f"IPTC:{rec}:{ds}"] = text[:200]
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        logging.getLogger(__name__).debug("Skipping unreadable EXIF/IPTC on %s: %s", path, exc)

    xmp_props: dict[str, str] = {}
    xmp_ns: list[str] = []
    if xmp_from_info:
        xmp_props, xmp_ns = _parse_xmp_xml(xmp_from_info)
    exif_map.update(xmp_props)
    return exif_map, iptc_map, xmp_ns


def inspect_media_provenance(
    path: Path,
    media_type: str,
    include_visible_scan: bool = True,
) -> dict[str, Any]:
    """Perform comprehensive EXIF, XMP, IPTC, C2PA, and visible AI marker inspection."""
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")

    exiftool_tags = read_media_metadata(path)
    exiftool_avail = shutil.which("exiftool") is not None

    c2pa_info: dict[str, Any] = {
        "present": False,
        "manifest_count": 0,
        "claim_generators": [],
        "assertions": [],
        "ai_tokens": [],
    }
    xmp_ns: list[str] = []
    xmp_tags: dict[str, Any] = {}
    exif_tags: dict[str, Any] = {}
    iptc_tags: dict[str, Any] = {}
    other_tags: dict[str, Any] = {}

    if media_type == "image":
        raw_bytes = path.read_bytes()
        ext = path.suffix.lower()
        xmp_blob: bytes | None = None
        if ext in {".jpg", ".jpeg"}:
            app11, xmp_blob, _ = _extract_jpeg_segments(raw_bytes)
            c2pa_info = _parse_c2pa_payloads(app11)
        elif ext == ".png":
            cabx, xmp_blob, png_text = _extract_png_chunks(raw_bytes)
            c2pa_info = _parse_c2pa_payloads(cabx)
            other_tags.update(png_text)
        xmp_parsed, xmp_ns = _parse_xmp_xml(xmp_blob)
        xmp_tags.update(xmp_parsed)

        pil_exif_xmp, pil_iptc, pil_ns = _extract_pillow_exif_and_iptc(path)
        for k, v in pil_exif_xmp.items():
            if k.startswith("XMP:"):
                xmp_tags.setdefault(k, v)
            else:
                exif_tags.setdefault(k, v)
        iptc_tags.update(pil_iptc)
        xmp_ns = sorted(set(xmp_ns) | set(pil_ns))
    else:
        mp4_c2pa, mp4_tokens = _scan_mp4_boxes(path)
        if mp4_c2pa:
            c2pa_info = {
                "present": True,
                "manifest_count": 1,
                "claim_generators": [],
                "assertions": mp4_tokens,
                "ai_tokens": [t for t in mp4_tokens if "c2pa" in t.lower()],
            }

    # Merge ExifTool output (authoritative when installed)
    for k, v in exiftool_tags.items():
        if k.startswith("EXIF:"):
            exif_tags[k] = v
        elif k.startswith("XMP:"):
            xmp_tags[k] = v
        elif k.startswith("IPTC:"):
            iptc_tags[k] = v
        elif k.startswith(("JUMBF:", "C2PA:")):
            c2pa_info["present"] = True
            c2pa_info.setdefault("assertions", [])
            if f"{k}={v}" not in c2pa_info["assertions"]:
                c2pa_info["assertions"].append(f"{k}={v}")
        else:
            other_tags[k] = v

    # Structured evidence items
    evidence: list[dict[str, Any]] = []

    # 1. C2PA Content Credentials
    if c2pa_info["present"]:
        gen_str = ", ".join(c2pa_info.get("claim_generators") or []) or "JUMBF manifest box"
        evidence.append(
            {
                "marker_type": "C2PA Content Credentials",
                "status": "present",
                "evidence_source": "JUMBF / APP11 / caBX / ISO BMFF box",
                "confidence": 1.0,
                "field": "C2PA:JUMBF",
                "value": gen_str,
                "explanation": (
                    "A C2PA Content Credentials manifest structure is embedded in this file. "
                    "Editing pixels or stripping metadata invalidates its cryptographic signature."
                ),
                "recommendation": (
                    "Keep C2PA intact during inspection. Confirm explicitly before running "
                    "pixel edits or metadata removal."
                ),
            }
        )
    else:
        evidence.append(
            {
                "marker_type": "C2PA Content Credentials",
                "status": "not_found",
                "evidence_source": "Container & JUMBF scan",
                "confidence": None,
                "field": "C2PA:JUMBF",
                "value": "None detected",
                "explanation": (
                    "No C2PA / JUMBF manifest was detected. Absence of Content Credentials "
                    "does not prove the media is non-AI or authentic."
                ),
                "recommendation": "Proceed normally; preserve existing EXIF/XMP fields.",
            }
        )

    # 2. XMP & IPTC AI / DigitalSourceType declarations
    ai_xmp_hits = []
    for src_dict in (xmp_tags, iptc_tags, other_tags):
        for k, v in src_dict.items():
            combined = f"{k} {v}".lower()
            if any(kw in combined for kw in _AI_SOURCE_KEYWORDS):
                ai_xmp_hits.append((k, str(v)))
    if ai_xmp_hits:
        first_k, first_v = ai_xmp_hits[0]
        evidence.append(
            {
                "marker_type": "XMP / IPTC AI Attribution",
                "status": "present",
                "evidence_source": "XMP / IPTC metadata",
                "confidence": 0.9,
                "field": first_k,
                "value": first_v[:200],
                "explanation": (
                    "Metadata contains an algorithmic media or generator indicator "
                    f"({len(ai_xmp_hits)} matching tag(s))."
                ),
                "recommendation": (
                    "Preserve attribution tags unless privacy cleanup requires edits."
                ),
            }
        )
    else:
        evidence.append(
            {
                "marker_type": "XMP / IPTC Metadata",
                "status": "present" if (xmp_tags or iptc_tags) else "not_found",
                "evidence_source": "XMP / IPTC parser",
                "confidence": None,
                "field": "XMP / IPTC",
                "value": f"{len(xmp_tags)} XMP, {len(iptc_tags)} IPTC tag(s)",
                "explanation": (
                    "No explicit generative-AI attribution tag found in XMP/IPTC fields."
                ),
                "recommendation": "Standard metadata inspection complete.",
            }
        )

    # 3. EXIF camera / device / GPS privacy assessment
    gps_present = any(_key_matches(k, _GPS_KEYS) for k in exif_tags)
    camera_present = any(_key_matches(k, _CAMERA_KEYS) for k in exif_tags)
    device_present = any(_key_matches(k, _DEVICE_ID_KEYS) for k in exif_tags)
    personal_present = any(_key_matches(k, _PERSONAL_KEYS) for k in {**exif_tags, **xmp_tags})

    privacy_summary = {
        "has_gps": gps_present,
        "has_camera_details": camera_present,
        "has_device_ids": device_present,
        "has_personal": personal_present,
        "has_location": any(_key_matches(k, _LOCATION_KEYS) for k in {**iptc_tags, **xmp_tags}),
        "c2pa_present": bool(c2pa_info["present"]),
    }

    if gps_present or device_present or camera_present:
        flags = [
            lbl
            for lbl, flag in (
                ("GPS coordinates", gps_present),
                ("camera details", camera_present),
                ("device identifiers", device_present),
            )
            if flag
        ]
        evidence.append(
            {
                "marker_type": "EXIF Device & Location",
                "status": "present",
                "evidence_source": "EXIF IFD",
                "confidence": 1.0,
                "field": "EXIF",
                "value": ", ".join(flags),
                "explanation": (
                    f"Embedded EXIF includes {', '.join(flags)}. You can selectively strip "
                    "these fields via Privacy Controls without touching unrelated metadata."
                ),
                "recommendation": (
                    "Review GPS or serial tags before sharing publicly."
                    if gps_present or device_present
                    else "Keep or selectively strip camera EXIF as needed."
                ),
            }
        )

    # 4. Visible AI corner marker scan (images)
    visible_detection: dict[str, Any] | None = None
    if include_visible_scan and media_type == "image":
        try:
            det = detect_image_watermark(path, threshold=0.25)
            visible_detection = det.to_dict()
            evidence.append(
                {
                    "marker_type": "Visible Corner Marker Scan",
                    "status": "detected" if det.detected else "inconclusive",
                    "evidence_source": "Normalized Cross-Correlation + Gradient Alignment",
                    "confidence": round(det.confidence, 3),
                    "field": f"Region ({det.region})" if det.region else "Bottom-right corner",
                    "value": f"Profile {det.profile} (conf={det.confidence:.2f})",
                    "explanation": (
                        "Candidate visible corner sparkle/overlay detected above threshold. "
                        "Note: corner logos cannot be attributed solely by pixel shape."
                        if det.detected
                        else (
                            det.inconclusive_reason
                            or "No visible corner sparkle exceeded threshold."
                        )
                    ),
                    "recommendation": det.recommendation,
                }
            )
        except Exception as exc:
            visible_detection = {"detected": False, "error": str(exc)}

    return {
        "exiftool_available": exiftool_avail,
        "c2pa": c2pa_info,
        "exif": exif_tags,
        "xmp": xmp_tags,
        "xmp_namespaces": xmp_ns,
        "iptc": iptc_tags,
        "other": other_tags,
        "all_tags": {**other_tags, **exif_tags, **xmp_tags, **iptc_tags},
        "privacy_summary": privacy_summary,
        "visible_detection": visible_detection,
        "evidence": evidence,
        "disclaimers": PROVENANCE_DISCLAIMERS,
    }


def _key_matches(full_key: str, targets: set[str]) -> bool:
    short = full_key.split(":", 1)[-1]
    return short in targets or any(t.lower() in short.lower() for t in targets)


def strip_selective_metadata(
    path: Path,
    media_type: str,
    privacy: dict[str, Any],
) -> dict[str, Any]:
    """Selectively remove GPS/device/camera/personal/location tags while protecting C2PA."""
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")

    provenance = inspect_media_provenance(path, media_type, include_visible_scan=False)
    c2pa_present = bool(provenance["c2pa"]["present"])
    strip_c2pa = bool(privacy.get("strip_c2pa"))
    confirmed = bool(privacy.get("confirm_c2pa_invalidation"))

    requested_any = any(
        bool(privacy.get(k))
        for k in (
            "strip_gps",
            "strip_device_ids",
            "strip_camera_details",
            "strip_personal",
            "strip_location",
            "strip_c2pa",
        )
    )
    if not requested_any:
        return {"changed": False, "c2pa_present": c2pa_present, "removed_categories": []}

    if c2pa_present and not confirmed:
        raise EngineError(
            "This file contains C2PA Content Credentials. Modifying container metadata may "
            "invalidate the cryptographic signature. Re-submit with confirmation enabled "
            "if you intend to proceed."
        )

    removed: list[str] = []
    exiftool_bin = shutil.which("exiftool")
    if exiftool_bin:
        args: list[str] = []
        if privacy.get("strip_gps"):
            args.extend(["-GPS:All=", "-EXIF:GPSInfo="])
            removed.append("gps")
        if privacy.get("strip_device_ids"):
            for k in _DEVICE_ID_KEYS:
                args.append(f"-{k}=")
            removed.append("device_ids")
        if privacy.get("strip_camera_details"):
            for k in _CAMERA_KEYS:
                args.append(f"-{k}=")
            removed.append("camera_details")
        if privacy.get("strip_personal"):
            for k in _PERSONAL_KEYS:
                args.append(f"-{k}=")
            removed.append("personal")
        if privacy.get("strip_location"):
            for k in _LOCATION_KEYS:
                args.append(f"-{k}=")
            removed.append("location")
        if strip_c2pa and confirmed:
            args.extend(["-JUMBF:All=", "-C2PA:All="])
            removed.append("c2pa")

        if args:
            stdin_payload = "\n".join(args) + f"\n{path}\n"
            proc = subprocess.run(  # noqa: S603
                [exiftool_bin, "-overwrite_original", "-q", "-@", "-"],
                input=stdin_payload,
                capture_output=True,
                text=True,
                timeout=30,
                shell=False,
                check=False,
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "ExifTool error").strip()
                raise EngineError(f"Metadata privacy cleanup failed: {err}")

    # Pure-Python fallback / C2PA JPEG APP11 / PNG caBX cleanup when needed
    if media_type == "image" and (not exiftool_bin or (strip_c2pa and confirmed)):
        _python_strip_image_metadata(path, privacy, removed)

    return {
        "changed": len(removed) > 0,
        "c2pa_present": c2pa_present,
        "removed_categories": sorted(set(removed)),
    }


def _python_strip_image_metadata(
    path: Path,
    privacy: dict[str, Any],
    removed: list[str],
) -> None:
    ext = path.suffix.lower()
    raw = path.read_bytes()
    strip_c2pa = bool(privacy.get("strip_c2pa") and privacy.get("confirm_c2pa_invalidation"))

    if ext in {".jpg", ".jpeg"} and raw.startswith(b"\xff\xd8"):
        # Filter JPEG segments cleanly without re-compressing image pixels
        out = bytearray(b"\xff\xd8")
        pos = 2
        while pos + 4 <= len(raw):
            if raw[pos] != 0xFF:
                out.extend(raw[pos:])
                break
            marker = raw[pos + 1]
            if marker == 0xDA:
                out.extend(raw[pos:])
                break
            if marker == 0xD9:
                out.extend(raw[pos : pos + 2])
                break
            if marker == 0x00 or (0xD0 <= marker <= 0xD7):
                out.extend(raw[pos : pos + 2])
                pos += 2
                continue
            seg_len = struct.unpack(">H", raw[pos + 2 : pos + 4])[0]
            end = pos + 2 + seg_len
            if end > len(raw):
                out.extend(raw[pos:])
                break
            payload = raw[pos + 4 : end]
            if (
                strip_c2pa
                and marker == 0xEB
                and (b"c2pa" in payload[:64].lower() or b"jumb" in payload[:64].lower())
            ):
                removed.append("c2pa")
                pos = end
                continue
            if marker == 0xE1 and payload.startswith(b"Exif\x00\x00"):
                # Rebuild EXIF via Pillow filtering out requested keys
                with Image.open(path) as img:
                    exif = img.getexif()
                    changed = False
                    if privacy.get("strip_gps") and 0x8825 in exif:
                        del exif[0x8825]
                        removed.append("gps")
                        changed = True
                    drop_keys: set[str] = set()
                    if privacy.get("strip_camera_details"):
                        drop_keys |= _CAMERA_KEYS
                        removed.append("camera_details")
                    if privacy.get("strip_device_ids"):
                        drop_keys |= _DEVICE_ID_KEYS
                        removed.append("device_ids")
                    if privacy.get("strip_personal"):
                        drop_keys |= _PERSONAL_KEYS
                        removed.append("personal")
                    for tid in list(exif.keys()):
                        tname = str(ExifTags.TAGS.get(tid, ""))
                        if tname in drop_keys:
                            del exif[tid]
                            changed = True
                    if changed:
                        new_exif_bytes = exif.tobytes()
                        if len(new_exif_bytes) > 6:
                            seg = (
                                b"\xff\xe1"
                                + struct.pack(">H", len(new_exif_bytes) + 2)
                                + new_exif_bytes
                            )
                            out.extend(seg)
                        pos = end
                        continue
            out.extend(raw[pos:end])
            pos = end
        tmp = path.with_suffix(".meta.tmp")
        tmp.write_bytes(bytes(out))
        tmp.replace(path)
    elif ext == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n") and strip_c2pa:
        out = bytearray(raw[:8])
        pos = 8
        while pos + 12 <= len(raw):
            length = struct.unpack(">I", raw[pos : pos + 4])[0]
            ctype = raw[pos + 4 : pos + 8]
            end = pos + 12 + length
            if end > len(raw):
                out.extend(raw[pos:])
                break
            if ctype == b"caBX":
                removed.append("c2pa")
                pos = end
                continue
            out.extend(raw[pos:end])
            if ctype == b"IEND":
                break
            pos = end
        tmp = path.with_suffix(".meta.tmp")
        tmp.write_bytes(bytes(out))
        tmp.replace(path)
