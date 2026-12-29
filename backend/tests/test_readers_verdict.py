from pathlib import Path

from tests.fixtures_helper import (
    create_jpeg_with_exiftool_tags,
    create_png_with_a1111_params,
    create_test_c2pa_signed_png,
    create_test_mp4,
    tamper_png_idat,
)

from app.core.config import Settings
from app.models.schemas import EvidenceItem
from app.services.c2pa_reader import read_c2pa
from app.services.exif_reader import read_image_metadata
from app.services.verdict import NO_MARKERS_DISCLAIMER, evaluate_verdict
from app.services.video_reader import read_video_metadata


def test_c2pa_signed_ai_generated_image(tmp_path: Path) -> None:
    img_path = create_test_c2pa_signed_png(tmp_path / "ai_c2pa.png")
    c2pa_res = read_c2pa(img_path)

    assert c2pa_res.manifest_present is True
    assert c2pa_res.manifest_valid is True
    assert c2pa_res.claims_ai_generated is True
    assert any(item.strength == "signed" for item in c2pa_res.evidence)

    verdict = evaluate_verdict(c2pa_res.evidence, c2pa_res)
    assert verdict.verdict == "ai_generated"


def test_c2pa_signed_ai_edited_image(tmp_path: Path) -> None:
    img_path = create_test_c2pa_signed_png(
        tmp_path / "edited_c2pa.png",
        digital_source_type="http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia",
        action="c2pa.edited",
    )
    c2pa_res = read_c2pa(img_path)

    assert c2pa_res.manifest_present is True
    assert c2pa_res.manifest_valid is True
    assert c2pa_res.claims_ai_edited is True

    verdict = evaluate_verdict(c2pa_res.evidence, c2pa_res)
    assert verdict.verdict == "ai_edited"


def test_tampered_c2pa_manifest_returns_could_not_verify_with_claims(tmp_path: Path) -> None:
    signed = create_test_c2pa_signed_png(tmp_path / "signed.png")
    tampered = tamper_png_idat(signed, tmp_path / "tampered.png")
    c2pa_res = read_c2pa(tampered)

    assert c2pa_res.manifest_present is True
    assert c2pa_res.manifest_valid is False
    # Claims extracted from the manifest should still be listed
    assert any("trainedAlgorithmicMedia" in item.value for item in c2pa_res.evidence)

    verdict = evaluate_verdict(c2pa_res.evidence, c2pa_res)
    assert verdict.verdict == "could_not_verify"
    assert len(verdict.supporting_evidence) >= 1


def test_iptc_tagged_ai_image_returns_unsigned_ai_generated(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "iptc_ai.jpg",
        {"XMP-iptcExt:DigitalSourceType": "trainedAlgorithmicMedia"},
    )
    c2pa_res = read_c2pa(jpg)
    meta = read_image_metadata(jpg, settings, "image/jpeg")

    assert c2pa_res.manifest_present is False
    assert any(
        "trainedAlgorithmicMedia" in item.value and item.strength == "unsigned"
        for item in meta.evidence
    )
    verdict = evaluate_verdict(meta.evidence, c2pa_res)
    assert verdict.verdict == "ai_generated"


def test_camera_photo_with_gps_returns_no_markers_found(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "camera_gps.jpg",
        {
            "Make": "Nikon",
            "Model": "Z6 II",
            "GPSLatitude": "37.7749",
            "GPSLatitudeRef": "N",
            "GPSLongitude": "122.4194",
            "GPSLongitudeRef": "W",
            "XMP-iptcExt:DigitalSourceType": "digitalCapture",
        },
    )
    c2pa_res = read_c2pa(jpg)
    meta = read_image_metadata(jpg, settings, "image/jpeg")

    assert meta.evidence == []
    assert any("GPSLatitude" in k for k in meta.tags)
    verdict = evaluate_verdict(meta.evidence, c2pa_res)
    assert verdict.verdict == "no_markers_found"
    assert NO_MARKERS_DISCLAIMER in verdict.explanation


def test_png_generator_parameters_detected(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    png = create_png_with_a1111_params(tmp_path / "a1111.png")
    meta = read_image_metadata(png, settings, "image/png")

    assert any(item.source == "png" and item.field == "parameters" for item in meta.evidence)
    verdict = evaluate_verdict(meta.evidence, None)
    assert verdict.verdict == "ai_generated"


def test_video_metadata_reader_handles_clean_and_tagged_mp4(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    clean_mp4 = create_test_mp4(tmp_path / "clean.mp4")
    clean_meta = read_video_metadata(clean_mp4, settings)
    assert clean_meta.evidence == []
    assert clean_meta.container_info["streams"][0]["codec_type"] == "video"

    ai_mp4 = create_test_mp4(tmp_path / "veo_clip.mp4", comment="Generated with Google Veo 2")
    ai_meta = read_video_metadata(ai_mp4, settings)
    assert any(item.source == "video" and "Veo" in item.value for item in ai_meta.evidence)
    assert evaluate_verdict(ai_meta.evidence, None).verdict == "ai_generated"


def test_verdict_engine_pure_priority_order() -> None:
    # Visible watermark alone -> likely_ai_generated
    wm = EvidenceItem(
        source="visible_watermark",
        field="gemini_watermark",
        value="Detected in bottom-right region",
        strength="unsigned",
    )
    assert evaluate_verdict([wm]).verdict == "likely_ai_generated"

    # Stronger IPTC trainedAlgorithmicMedia + visible watermark -> ai_generated
    iptc = EvidenceItem(
        source="iptc",
        field="DigitalSourceType",
        value="trainedAlgorithmicMedia",
        strength="unsigned",
    )
    assert evaluate_verdict([wm, iptc]).verdict == "ai_generated"
