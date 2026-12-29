import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import c2pa

from app.models.schemas import EvidenceItem, EvidenceStrength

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
_AI_EDIT_ACTIONS = {
    "c2pa.edited",
    "c2pa.placed",
    "c2pa.filtered",
    "c2pa.inpainted",
    "c2pa.outpainted",
    "c2pa.color_adjustments",
}


@dataclass(frozen=True)
class C2paAnalysis:
    manifest_present: bool
    manifest_valid: bool
    signature_trusted: bool
    validation_state: str | None = None
    issuer: str | None = None
    common_name: str | None = None
    claim_generator: str | None = None
    signing_time: str | None = None
    failure_reasons: list[str] = field(default_factory=list)
    claims_ai_generated: bool = False
    claims_ai_edited: bool = False
    raw_summary: dict[str, Any] = field(default_factory=dict)
    evidence: list[EvidenceItem] = field(default_factory=list)


def _classify_source_type(source_type: str) -> tuple[bool, bool]:
    lowered = source_type.lower()
    if any(token in lowered for token in _AI_EDIT_SOURCE_TYPES):
        return False, True
    if any(token in lowered for token in _AI_GEN_SOURCE_TYPES):
        return True, False
    return False, False


def _extract_actions(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for assertion in manifest.get("assertions", []):
        label = str(assertion.get("label", ""))
        if not label.startswith("c2pa.actions"):
            continue
        data = assertion.get("data")
        if isinstance(data, dict):
            raw_actions = data.get("actions", [])
            if isinstance(raw_actions, list):
                for item in raw_actions:
                    if isinstance(item, dict):
                        actions.append(item)
    return actions


def read_c2pa(path: Path) -> C2paAnalysis:
    try:
        with c2pa.Reader(str(path)) as reader:
            raw_json = reader.json()
            validation_state = reader.get_validation_state()
            validation_results = reader.get_validation_results() or {}
    except c2pa.C2paError.ManifestNotFound:
        return C2paAnalysis(
            manifest_present=False,
            manifest_valid=False,
            signature_trusted=False,
        )
    except c2pa.C2paError as exc:
        msg = str(exc).strip() or "C2PA manifest could not be decoded or verified."
        return C2paAnalysis(
            manifest_present=True,
            manifest_valid=False,
            signature_trusted=False,
            validation_state="Invalid",
            failure_reasons=[msg],
            evidence=[
                EvidenceItem(
                    source="c2pa",
                    field="validation_error",
                    value=msg,
                    strength="unsigned",
                )
            ],
        )

    store: dict[str, Any] = json.loads(raw_json) if raw_json else {}
    active_label = store.get("active_manifest")
    manifests = store.get("manifests", {})
    active_manifest: dict[str, Any] = (
        manifests.get(active_label, {}) if isinstance(manifests, dict) and active_label else {}
    )

    active_results = (
        validation_results.get("activeManifest", {}) if isinstance(validation_results, dict) else {}
    )
    failures_raw = active_results.get("failure", []) if isinstance(active_results, dict) else []

    non_trust_failures: list[str] = []
    untrusted_cert = False
    for failure in failures_raw:
        if not isinstance(failure, dict):
            continue
        code = str(failure.get("code", ""))
        explanation = str(failure.get("explanation", code))
        if code == "signingCredential.untrusted":
            untrusted_cert = True
        else:
            non_trust_failures.append(f"{code}: {explanation}" if code else explanation)

    manifest_valid = validation_state in {"Valid", "Trusted"} and len(non_trust_failures) == 0
    signature_trusted = manifest_valid and not untrusted_cert and validation_state == "Trusted"

    sig_info = active_manifest.get("signature_info", {})
    if not isinstance(sig_info, dict):
        sig_info = {}
    issuer = sig_info.get("issuer")
    common_name = sig_info.get("common_name")
    signing_time = sig_info.get("time")
    claim_generator = active_manifest.get("claim_generator") or active_manifest.get(
        "claim_generator_info"
    )
    if isinstance(claim_generator, list) and claim_generator:
        first_cg = claim_generator[0]
        claim_generator = (
            first_cg.get("name", str(first_cg)) if isinstance(first_cg, dict) else str(first_cg)
        )

    strength: EvidenceStrength = "signed" if manifest_valid else "unsigned"
    evidence: list[EvidenceItem] = []

    if not manifest_valid:
        reason = "; ".join(non_trust_failures) or f"validation_state={validation_state}"
        evidence.append(
            EvidenceItem(
                source="c2pa",
                field="validation_state",
                value=f"Invalid ({reason})",
                strength="unsigned",
            )
        )
    else:
        trust_note = "trusted root" if signature_trusted else "valid signature, untrusted root"
        evidence.append(
            EvidenceItem(
                source="c2pa",
                field="signature_status",
                value=f"{validation_state} ({trust_note})",
                strength="signed",
            )
        )

    if claim_generator:
        evidence.append(
            EvidenceItem(
                source="c2pa",
                field="claim_generator",
                value=str(claim_generator),
                strength=strength,
            )
        )

    if issuer or common_name:
        signer_desc = " / ".join(str(x) for x in (issuer, common_name) if x)
        evidence.append(
            EvidenceItem(
                source="c2pa",
                field="signer",
                value=signer_desc,
                strength=strength,
            )
        )

    claims_ai_generated = False
    claims_ai_edited = False

    actions = _extract_actions(active_manifest)
    for act in actions:
        action_name = str(act.get("action", ""))
        src_type = str(act.get("digitalSourceType", ""))
        software_agent = act.get("softwareAgent")

        if src_type:
            is_gen, is_edit = _classify_source_type(src_type)
            claims_ai_generated = claims_ai_generated or is_gen
            claims_ai_edited = claims_ai_edited or is_edit
            evidence.append(
                EvidenceItem(
                    source="c2pa",
                    field=f"action:{action_name or 'unknown'}:digitalSourceType",
                    value=src_type,
                    strength=strength,
                )
            )
        elif action_name:
            evidence.append(
                EvidenceItem(
                    source="c2pa",
                    field="action",
                    value=action_name,
                    strength=strength,
                )
            )

        if action_name.lower() in _AI_EDIT_ACTIONS and (
            src_type
            and any(tok in src_type.lower() for tok in _AI_GEN_SOURCE_TYPES + _AI_EDIT_SOURCE_TYPES)
        ):
            claims_ai_edited = True

        if software_agent:
            agent_name = (
                software_agent.get("name", str(software_agent))
                if isinstance(software_agent, dict)
                else str(software_agent)
            )
            evidence.append(
                EvidenceItem(
                    source="c2pa",
                    field="softwareAgent",
                    value=agent_name,
                    strength=strength,
                )
            )

    summary = {
        "manifest_present": True,
        "manifest_valid": manifest_valid,
        "signature_trusted": signature_trusted,
        "validation_state": validation_state,
        "active_manifest": active_label,
        "issuer": issuer,
        "common_name": common_name,
        "claim_generator": claim_generator,
        "signing_time": signing_time,
        "failure_reasons": non_trust_failures,
        "untrusted_signing_credential": untrusted_cert,
    }

    return C2paAnalysis(
        manifest_present=True,
        manifest_valid=manifest_valid,
        signature_trusted=signature_trusted,
        validation_state=validation_state,
        issuer=str(issuer) if issuer else None,
        common_name=str(common_name) if common_name else None,
        claim_generator=str(claim_generator) if claim_generator else None,
        signing_time=str(signing_time) if signing_time else None,
        failure_reasons=non_trust_failures,
        claims_ai_generated=claims_ai_generated,
        claims_ai_edited=claims_ai_edited,
        raw_summary=summary,
        evidence=evidence,
    )
