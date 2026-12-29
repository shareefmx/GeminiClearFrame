from dataclasses import dataclass

from app.models.schemas import EvidenceItem, VerdictType
from app.services.c2pa_reader import C2paAnalysis

NO_MARKERS_DISCLAIMER = (
    "No AI markers found. This does not prove that the file is not AI-generated."
)

_AI_GEN_SOURCE_TYPES = (
    "trainedalgorithmicmedia",
    "algorithmicmedia",
    "digitalcreation",
)
_AI_EDIT_SOURCE_TYPES = (
    "compositewithtrainedalgorithmicmedia",
    "algorithmicallyenhanced",
    "compositesynthetic",
)
_AI_GEN_KEYWORDS = (
    "stable diffusion",
    "comfyui",
    "automatic1111",
    "midjourney",
    "dall-e",
    "dall·e",
    "imagen",
    "gemini",
    "novelai",
    "invokeai",
    "flux",
    "google ai",
    "sora",
    "veo",
    "runway",
    "kling",
    "pika",
    "luma",
    "ai generated",
    "ai-generated",
)


@dataclass(frozen=True)
class VerdictEvaluation:
    verdict: VerdictType
    explanation: str
    supporting_evidence: list[EvidenceItem]


def _has_any(text: str, tokens: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(tok in lowered for tok in tokens)


def evaluate_verdict(
    evidence: list[EvidenceItem],
    c2pa_analysis: C2paAnalysis | None = None,
) -> VerdictEvaluation:
    """Pure verdict engine applying strict priority rules over extracted evidence."""

    # Rule 1: C2PA present but invalid or tampered. Still list claims found.
    if c2pa_analysis is not None and (
        c2pa_analysis.manifest_present and not c2pa_analysis.manifest_valid
    ):
        reasons = ", ".join(c2pa_analysis.failure_reasons) or (
            c2pa_analysis.validation_state or "validation failed"
        )
        return VerdictEvaluation(
            verdict="could_not_verify",
            explanation=(
                f"A C2PA manifest is present, but cryptographic validation failed ({reasons}). "
                "Extracted claims are listed below for inspection; an invalid manifest alone "
                "cannot prove AI or human origin."
            ),
            supporting_evidence=list(evidence),
        )

    if any(
        item.source == "c2pa"
        and item.field in {"validation_state", "validation_error"}
        and item.strength == "unsigned"
        for item in evidence
    ):
        return VerdictEvaluation(
            verdict="could_not_verify",
            explanation=(
                "A C2PA manifest is present, but cryptographic validation failed. "
                "Extracted claims are listed below for inspection."
            ),
            supporting_evidence=list(evidence),
        )

    # Rule 2: AI generated
    ai_gen_evidence: list[EvidenceItem] = []
    for item in evidence:
        if item.source == "c2pa" and item.strength == "signed":
            if _has_any(item.value, _AI_GEN_SOURCE_TYPES) and not _has_any(
                item.value, _AI_EDIT_SOURCE_TYPES
            ):
                ai_gen_evidence.append(item)
        elif (
            (
                item.source in {"iptc", "xmp"}
                and _has_any(item.value, _AI_GEN_SOURCE_TYPES)
                and not _has_any(item.value, _AI_EDIT_SOURCE_TYPES)
            )
            or item.source == "png"
            and item.field.lower()
            in {
                "parameters",
                "prompt",
                "workflow",
                "sd-metadata",
                "invokeai_metadata",
                "dream",
            }
            or (
                item.source in {"exif", "xmp", "video"}
                and not _has_any(item.value, _AI_EDIT_SOURCE_TYPES)
                and _has_any(item.value, _AI_GEN_KEYWORDS + _AI_GEN_SOURCE_TYPES)
            )
        ):
            ai_gen_evidence.append(item)

    if (c2pa_analysis and c2pa_analysis.claims_ai_generated and c2pa_analysis.manifest_valid) or (
        ai_gen_evidence
    ):
        signed_count = sum(1 for item in ai_gen_evidence if item.strength == "signed")
        strength_note = (
            "Includes cryptographically valid C2PA signature evidence."
            if signed_count > 0
            else "Based on unsigned metadata, which can be edited or stripped by anyone."
        )
        return VerdictEvaluation(
            verdict="ai_generated",
            explanation=(
                f"Detected AI-generation markers across {len(ai_gen_evidence) or 1} "
                f"evidence item(s). {strength_note}"
            ),
            supporting_evidence=ai_gen_evidence or list(evidence),
        )

    # Rule 3: AI edited
    ai_edit_evidence: list[EvidenceItem] = []
    for item in evidence:
        if (
            _has_any(item.value, _AI_EDIT_SOURCE_TYPES)
            or (
                item.source == "c2pa"
                and item.strength == "signed"
                and "action" in item.field.lower()
                and _has_any(
                    item.value, ("edited", "inpainted", "outpainted", "placed", "filtered")
                )
            )
            or item.source in {"exif", "xmp"}
            and _has_any(item.value, ("generative fill", "firefly"))
        ):
            ai_edit_evidence.append(item)

    if (c2pa_analysis and c2pa_analysis.claims_ai_edited and c2pa_analysis.manifest_valid) or (
        ai_edit_evidence
    ):
        signed_count = sum(1 for item in ai_edit_evidence if item.strength == "signed")
        strength_note = (
            "Includes valid C2PA editing action assertions."
            if signed_count > 0
            else "Based on unsigned metadata, which can be edited by anyone."
        )
        return VerdictEvaluation(
            verdict="ai_edited",
            explanation=f"Detected AI-editing provenance markers. {strength_note}",
            supporting_evidence=ai_edit_evidence or list(evidence),
        )

    # Rule 4: Likely AI generated (visible watermark only)
    wm_evidence = [item for item in evidence if item.source == "visible_watermark"]
    if wm_evidence:
        return VerdictEvaluation(
            verdict="likely_ai_generated",
            explanation=(
                "Detected a visible Gemini or Veo corner watermark via read-only template "
                "matching. This is an unsigned visual indication, not cryptographic proof."
            ),
            supporting_evidence=wm_evidence,
        )

    # Rule 5: No markers found
    return VerdictEvaluation(
        verdict="no_markers_found",
        explanation=NO_MARKERS_DISCLAIMER,
        supporting_evidence=[],
    )
