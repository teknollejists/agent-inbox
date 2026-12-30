#!/usr/bin/env python3
"""Initialize and validate Docsmith project records using only the standard library."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable


CLAIM_STATES = {"verified", "bounded", "planned", "inferred"}
VISUAL_STATES = {"planned", "captured", "verified"}
WORKFLOW_VERIFICATION_STATES = {
    "live-verified",
    "test-verified",
    "implementation-derived",
    "document-derived",
    "partially-verified",
    "blocked",
    "unverified",
}
AUDIT_SEVERITIES = {"critical", "high", "medium", "low", "informational"}
AUDIT_DISPOSITIONS = {"preserve", "revise", "split", "retire", "create", "product-gap"}
ASSESSMENT_PHASES = {"benchmark", "audit", "discover", "design", "capture"}
GAP_STATES = {"open", "deferred", "resolved"}
ARTIFACT_CLASSES = {
    "tutorial",
    "cookbook",
    "procedure",
    "administrator-manual",
    "reference",
    "troubleshooting",
    "executive-whitepaper",
    "technical-whitepaper",
    "reference-architecture",
    "validated-design",
    "solution-brief",
}
ARTIFACT_REVIEW_MODES = {
    "tutorial": "procedure",
    "cookbook": "procedure",
    "procedure": "procedure",
    "administrator-manual": "procedure",
    "reference": "procedure",
    "troubleshooting": "procedure",
    "executive-whitepaper": "decision",
    "technical-whitepaper": "decision",
    "reference-architecture": "decision",
    "validated-design": "validation",
    "solution-brief": "decision",
}
SCORE_WEIGHTS = {
    "technical_accuracy": 20,
    "reader_success": 20,
    "procedural_completeness": 15,
    "information_architecture": 10,
    "audience_fit": 10,
    "troubleshooting": 10,
    "visual_instruction": 10,
    "editorial_accessibility": 5,
}
REQUIRED_PROFILE_PATHS = {
    "product.name": str,
    "product.repository_root": str,
    "documentation.source_roots": list,
    "documentation.output_root": str,
    "documentation.audiences": list,
    "documentation.reference_materials": list,
    "evidence.source_roots": list,
    "evidence.api_specs": list,
    "evidence.test_roots": list,
    "browser.roles": list,
    "browser.workflow_roots": list,
    "publishing.formats": list,
    "publishing.commands": list,
    "verification.commands": list,
}


class ValidationFailure(Exception):
    pass


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValidationFailure(f"{path}: file does not exist") from exc
    except json.JSONDecodeError as exc:
        raise ValidationFailure(
            f"{path}:{exc.lineno}:{exc.colno}: invalid JSON: {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise ValidationFailure(f"{path}: root: expected object")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def add_error(errors: list[str], path: Path, field: str, message: str) -> None:
    errors.append(f"{path}: {field}: {message}")


def nested_value(data: dict[str, Any], dotted: str) -> tuple[bool, Any]:
    value: Any = data
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return False, None
        value = value[part]
    return True, value


def require_type(
    data: dict[str, Any], path: Path, field: str, expected: type, errors: list[str]
) -> Any:
    present, value = nested_value(data, field)
    if not present:
        add_error(errors, path, field, "is required")
        return None
    if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
        add_error(errors, path, field, f"expected {expected.__name__}")
        return None
    return value


def require_nonempty_string(
    data: dict[str, Any], path: Path, field: str, errors: list[str]
) -> str | None:
    value = require_type(data, path, field, str, errors)
    if value is not None and not value.strip():
        add_error(errors, path, field, "must not be empty")
        return None
    return value


def require_string_list(
    owner: dict[str, Any],
    path: Path,
    field: str,
    errors: list[str],
    *,
    nonempty: bool,
    label: str | None = None,
) -> list[str]:
    display = label or field
    value = owner.get(field)
    if not isinstance(value, list):
        add_error(errors, path, display, "expected list")
        return []
    if nonempty and not value:
        add_error(errors, path, display, "must contain at least one item")
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            add_error(errors, path, f"{display}[{index}]", "expected nonempty string")
    return [item for item in value if isinstance(item, str) and item.strip()]


def validate_schema_version(data: dict[str, Any], path: Path, errors: list[str]) -> None:
    version = data.get("schema_version")
    if version != 1:
        add_error(errors, path, "schema_version", "expected integer 1")


def validate_profile_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    for field, expected in REQUIRED_PROFILE_PATHS.items():
        value = require_type(data, path, field, expected, errors)
        if expected is list and isinstance(value, list):
            for index, item in enumerate(value):
                if field == "documentation.reference_materials":
                    continue
                if not isinstance(item, str) or not item.strip():
                    add_error(errors, path, f"{field}[{index}]", "expected nonempty string")
    present, terminology = nested_value(data, "documentation.terminology_file")
    if not present or (terminology is not None and not isinstance(terminology, str)):
        add_error(errors, path, "documentation.terminology_file", "expected string or null")
    present, base_url = nested_value(data, "browser.base_url")
    if not present or (base_url is not None and not isinstance(base_url, str)):
        add_error(errors, path, "browser.base_url", "expected string or null")
    present, references = nested_value(data, "documentation.reference_materials")
    if present and isinstance(references, list):
        for index, item in enumerate(references):
            prefix = f"documentation.reference_materials[{index}]"
            if not isinstance(item, dict):
                add_error(errors, path, prefix, "expected object")
                continue
            for key in ("location", "artifact_class", "notes"):
                if not isinstance(item.get(key), str) or not item[key].strip():
                    add_error(errors, path, f"{prefix}.{key}", "expected nonempty string")
            informs = item.get("informs")
            if not isinstance(informs, list) or not informs:
                add_error(errors, path, f"{prefix}.informs", "expected nonempty list")
            elif any(not isinstance(value, str) or not value.strip() for value in informs):
                add_error(errors, path, f"{prefix}.informs", "expected nonempty strings")
    return errors


def validate_profile_paths(data: dict[str, Any], path: Path, project_root: Path) -> list[str]:
    errors: list[str] = []

    def check(location: str, field: str) -> None:
        if "://" in location:
            return
        candidate = Path(location)
        resolved = candidate if candidate.is_absolute() else project_root / candidate
        if not resolved.exists():
            add_error(errors, path, field, f"configured path does not exist: {resolved}")

    repository_root = data.get("product", {}).get("repository_root")
    if isinstance(repository_root, str) and repository_root:
        check(repository_root, "product.repository_root")
    for dotted in (
        "documentation.source_roots",
        "evidence.source_roots",
        "evidence.api_specs",
        "evidence.test_roots",
    ):
        present, values = nested_value(data, dotted)
        if present and isinstance(values, list):
            for index, location in enumerate(values):
                if isinstance(location, str) and location:
                    check(location, f"{dotted}[{index}]")
    present, terminology = nested_value(data, "documentation.terminology_file")
    if present and isinstance(terminology, str) and terminology:
        check(terminology, "documentation.terminology_file")
    present, references = nested_value(data, "documentation.reference_materials")
    if present and isinstance(references, list):
        for index, reference in enumerate(references):
            if isinstance(reference, dict) and isinstance(reference.get("location"), str):
                check(reference["location"], f"documentation.reference_materials[{index}].location")
    return errors


def infer_project_root(path: Path) -> Path | None:
    for parent in path.resolve().parents:
        if parent.name == ".docsmith":
            return parent.parent
    return None


def valid_timestamp(value: str) -> bool:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return "T" in value
    except ValueError:
        return False


def validate_evidence_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "feature_id", errors)
    captured = require_nonempty_string(data, path, "captured_at", errors)
    if captured and not valid_timestamp(captured):
        add_error(errors, path, "captured_at", "expected ISO-8601 date-time")
    require_nonempty_string(data, path, "product_version", errors)

    sources = data.get("sources")
    source_ids: set[str] = set()
    if not isinstance(sources, list) or not sources:
        add_error(errors, path, "sources", "expected nonempty list")
        sources = []
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        if not isinstance(source, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for key in ("id", "kind", "location", "locator", "observed"):
            value = source.get(key)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{key}", "expected nonempty string")
        source_id = source.get("id")
        if isinstance(source_id, str) and source_id:
            if source_id in source_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {source_id!r}")
            source_ids.add(source_id)

    claims = data.get("claims")
    claim_ids: set[str] = set()
    if not isinstance(claims, list) or not claims:
        add_error(errors, path, "claims", "expected nonempty list")
        claims = []
    for index, claim in enumerate(claims):
        prefix = f"claims[{index}]"
        if not isinstance(claim, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for key in ("id", "text"):
            value = claim.get(key)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{key}", "expected nonempty string")
        claim_id = claim.get("id")
        if isinstance(claim_id, str) and claim_id:
            if claim_id in claim_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {claim_id!r}")
            claim_ids.add(claim_id)
        if claim.get("status") not in CLAIM_STATES:
            add_error(errors, path, f"{prefix}.status", f"expected one of {sorted(CLAIM_STATES)}")
        for source_id in require_string_list(
            claim,
            path,
            "source_ids",
            errors,
            nonempty=True,
            label=f"{prefix}.source_ids",
        ):
            if source_id not in source_ids:
                add_error(errors, path, f"{prefix}.source_ids", f"unknown source ID {source_id!r}")

    workflows = data.get("workflows")
    workflow_ids: set[str] = set()
    if not isinstance(workflows, list):
        add_error(errors, path, "workflows", "expected list")
        workflows = []
    for index, workflow in enumerate(workflows):
        prefix = f"workflows[{index}]"
        if not isinstance(workflow, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for key in ("id", "role", "positive_check", "negative_check", "rollback"):
            value = workflow.get(key)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{key}", "expected nonempty string")
        for key in ("preconditions", "steps"):
            require_string_list(workflow, path, key, errors, nonempty=True, label=f"{prefix}.{key}")
        verification = workflow.get("verification")
        if not isinstance(verification, dict):
            if isinstance(workflow.get("verification_status"), str):
                add_error(
                    errors,
                    path,
                    f"{prefix}.verification",
                    "replace legacy verification_status with status, source_ids, and boundary",
                )
            else:
                add_error(errors, path, f"{prefix}.verification", "expected object")
        else:
            status = verification.get("status")
            if status not in WORKFLOW_VERIFICATION_STATES:
                add_error(
                    errors,
                    path,
                    f"{prefix}.verification.status",
                    f"expected one of {sorted(WORKFLOW_VERIFICATION_STATES)}",
                )
            evidence_ids = verification.get("source_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                add_error(errors, path, f"{prefix}.verification.source_ids", "expected nonempty list")
            else:
                for evidence_index, source_id in enumerate(evidence_ids):
                    if not isinstance(source_id, str) or not source_id.strip():
                        add_error(
                            errors,
                            path,
                            f"{prefix}.verification.source_ids[{evidence_index}]",
                            "expected nonempty string",
                        )
                    elif source_id not in source_ids:
                        add_error(
                            errors,
                            path,
                            f"{prefix}.verification.source_ids[{evidence_index}]",
                            f"unknown source ID {source_id!r}",
                        )
            boundary = verification.get("boundary")
            if not isinstance(boundary, str) or not boundary.strip():
                add_error(errors, path, f"{prefix}.verification.boundary", "expected nonempty string")
        workflow_id = workflow.get("id")
        if isinstance(workflow_id, str) and workflow_id:
            if workflow_id in workflow_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {workflow_id!r}")
            workflow_ids.add(workflow_id)
    if not isinstance(data.get("gaps"), list):
        add_error(errors, path, "gaps", "expected list")
    return errors


def validate_evidence_paths(data: dict[str, Any], path: Path, project_root: Path) -> list[str]:
    errors: list[str] = []
    for index, source in enumerate(data.get("sources", [])):
        if not isinstance(source, dict):
            continue
        location = source.get("location")
        if not isinstance(location, str) or not location or "://" in location:
            continue
        candidate = Path(location)
        resolved = candidate if candidate.is_absolute() else project_root / candidate
        if not resolved.exists():
            add_error(errors, path, f"sources[{index}].location", f"evidence source does not exist: {resolved}")
    return errors


def validate_benchmark_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "benchmark_id", errors)
    captured = require_nonempty_string(data, path, "captured_at", errors)
    if captured and not valid_timestamp(captured):
        add_error(errors, path, "captured_at", "expected ISO-8601 date-time")
    require_nonempty_string(data, path, "purpose", errors)
    target_classes = require_string_list(data, path, "target_artifact_classes", errors, nonempty=True)
    for index, artifact_class in enumerate(target_classes):
        if artifact_class not in ARTIFACT_CLASSES:
            add_error(errors, path, f"target_artifact_classes[{index}]", f"unknown artifact class {artifact_class!r}")

    reference_ids: set[str] = set()
    references = data.get("references")
    if not isinstance(references, list) or not references:
        add_error(errors, path, "references", "expected nonempty list")
        references = []
    for index, reference in enumerate(references):
        prefix = f"references[{index}]"
        if not isinstance(reference, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for field in (
            "id",
            "location",
            "source_owner",
            "title",
            "revision",
            "artifact_class",
            "audience",
            "sampling_method",
        ):
            value = reference.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
        reference_class = reference.get("artifact_class")
        if isinstance(reference_class, str) and reference_class not in ARTIFACT_CLASSES:
            add_error(errors, path, f"{prefix}.artifact_class", f"unknown artifact class {reference_class!r}")
        require_string_list(reference, path, "informs", errors, nonempty=True, label=f"{prefix}.informs")
        reference_id = reference.get("id")
        if isinstance(reference_id, str) and reference_id:
            if reference_id in reference_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {reference_id!r}")
            reference_ids.add(reference_id)

    citation_ids: set[str] = set()
    citations = data.get("citations")
    if not isinstance(citations, list) or not citations:
        add_error(errors, path, "citations", "expected nonempty list")
        citations = []
    for index, citation in enumerate(citations):
        prefix = f"citations[{index}]"
        if not isinstance(citation, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for field in ("id", "reference_id", "locator", "observation"):
            value = citation.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
        citation_id = citation.get("id")
        if isinstance(citation_id, str) and citation_id:
            if citation_id in citation_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {citation_id!r}")
            citation_ids.add(citation_id)
        reference_id = citation.get("reference_id")
        if isinstance(reference_id, str) and reference_id not in reference_ids:
            add_error(errors, path, f"{prefix}.reference_id", f"unknown reference ID {reference_id!r}")

    patterns = data.get("adopted_patterns")
    if not isinstance(patterns, list) or not patterns:
        add_error(errors, path, "adopted_patterns", "expected nonempty list")
        patterns = []
    pattern_ids: set[str] = set()
    for index, pattern in enumerate(patterns):
        prefix = f"adopted_patterns[{index}]"
        if not isinstance(pattern, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for field in ("id", "pattern", "reader_benefit", "adaptation_rule", "acceptance_check"):
            value = pattern.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
        pattern_id = pattern.get("id")
        if isinstance(pattern_id, str) and pattern_id:
            if pattern_id in pattern_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {pattern_id!r}")
            pattern_ids.add(pattern_id)
        linked = pattern.get("citation_ids")
        if not isinstance(linked, list) or not linked:
            add_error(errors, path, f"{prefix}.citation_ids", "expected nonempty list")
        else:
            for linked_index, citation_id in enumerate(linked):
                if not isinstance(citation_id, str) or citation_id not in citation_ids:
                    add_error(errors, path, f"{prefix}.citation_ids[{linked_index}]", f"unknown citation ID {citation_id!r}")

    rejected = data.get("rejected_patterns")
    if not isinstance(rejected, list):
        add_error(errors, path, "rejected_patterns", "expected list")
    else:
        for index, item in enumerate(rejected):
            prefix = f"rejected_patterns[{index}]"
            if not isinstance(item, dict):
                add_error(errors, path, prefix, "expected object")
                continue
            for field in ("pattern", "reason"):
                value = item.get(field)
                if not isinstance(value, str) or not value.strip():
                    add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
    return errors


def validate_audit_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "audit_id", errors)
    captured = require_nonempty_string(data, path, "captured_at", errors)
    if captured and not valid_timestamp(captured):
        add_error(errors, path, "captured_at", "expected ISO-8601 date-time")
    require_string_list(data, path, "scope", errors, nonempty=True)
    require_string_list(data, path, "sampled_artifacts", errors, nonempty=True)

    reader_jobs = data.get("reader_jobs")
    if not isinstance(reader_jobs, list) or not reader_jobs:
        add_error(errors, path, "reader_jobs", "expected nonempty list")
        reader_jobs = []
    for index, job in enumerate(reader_jobs):
        prefix = f"reader_jobs[{index}]"
        if not isinstance(job, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for field in ("job", "audience", "disposition"):
            value = job.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
        require_string_list(job, path, "existing_artifacts", errors, nonempty=False, label=f"{prefix}.existing_artifacts")

    findings = data.get("findings")
    if not isinstance(findings, list):
        add_error(errors, path, "findings", "expected list")
        findings = []
    finding_ids: set[str] = set()
    for index, finding in enumerate(findings):
        prefix = f"findings[{index}]"
        if not isinstance(finding, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        for field in ("id", "finding"):
            value = finding.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
        finding_id = finding.get("id")
        if isinstance(finding_id, str) and finding_id:
            if finding_id in finding_ids:
                add_error(errors, path, f"{prefix}.id", f"duplicate ID {finding_id!r}")
            finding_ids.add(finding_id)
        if finding.get("severity") not in AUDIT_SEVERITIES:
            add_error(errors, path, f"{prefix}.severity", f"expected one of {sorted(AUDIT_SEVERITIES)}")
        if finding.get("disposition") not in AUDIT_DISPOSITIONS:
            add_error(errors, path, f"{prefix}.disposition", f"expected one of {sorted(AUDIT_DISPOSITIONS)}")
        for field in ("affected_readers", "affected_artifacts", "evidence"):
            require_string_list(finding, path, field, errors, nonempty=True, label=f"{prefix}.{field}")
    require_string_list(data, path, "preserved_material", errors, nonempty=False)
    require_string_list(data, path, "gap_ids", errors, nonempty=False)
    return errors


def validate_assessment_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "assessment_id", errors)
    phase = require_nonempty_string(data, path, "phase", errors)
    if phase and phase not in ASSESSMENT_PHASES:
        add_error(errors, path, "phase", f"expected one of {sorted(ASSESSMENT_PHASES)}")
    assessed = require_nonempty_string(data, path, "assessed_at", errors)
    if assessed and not valid_timestamp(assessed):
        add_error(errors, path, "assessed_at", "expected ISO-8601 date-time")
    require_string_list(data, path, "scope", errors, nonempty=True)
    require_string_list(data, path, "reviewers", errors, nonempty=True)
    findings = data.get("findings")
    if not isinstance(findings, list):
        add_error(errors, path, "findings", "expected list")
        findings = []
    for index, finding in enumerate(findings):
        prefix = f"findings[{index}]"
        if not isinstance(finding, dict):
            add_error(errors, path, prefix, "expected object")
            continue
        if finding.get("severity") not in AUDIT_SEVERITIES:
            add_error(errors, path, f"{prefix}.severity", f"expected one of {sorted(AUDIT_SEVERITIES)}")
        for field in ("finding", "evidence", "disposition"):
            value = finding.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"{prefix}.{field}", "expected nonempty string")
    require_string_list(data, path, "blockers", errors, nonempty=False)
    require_nonempty_string(data, path, "next_boundary", errors)
    return errors


def validate_gap_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "gap_id", errors)
    status = require_nonempty_string(data, path, "status", errors)
    if status and status not in GAP_STATES:
        add_error(errors, path, "status", f"expected one of {sorted(GAP_STATES)}")
    require_string_list(data, path, "affected_readers", errors, nonempty=True)
    require_string_list(data, path, "affected_tasks", errors, nonempty=True)
    for field in (
        "stopping_point",
        "missing_capability",
        "workaround_risk",
        "recommendation",
        "publishable_boundary",
    ):
        require_nonempty_string(data, path, field, errors)
    workaround = data.get("supported_workaround")
    if workaround is not None and (not isinstance(workaround, str) or not workaround.strip()):
        add_error(errors, path, "supported_workaround", "expected nonempty string or null")
    require_string_list(data, path, "evidence_source_ids", errors, nonempty=True)
    owner = data.get("owner")
    if owner is not None and (not isinstance(owner, str) or not owner.strip()):
        add_error(errors, path, "owner", "expected nonempty string or null")
    require_string_list(data, path, "resolution_evidence", errors, nonempty=False)
    if status == "resolved" and not data.get("resolution_evidence"):
        add_error(errors, path, "resolution_evidence", "must be nonempty when status is 'resolved'")
    return errors


def validate_benchmark_paths(data: dict[str, Any], path: Path, project_root: Path) -> list[str]:
    errors: list[str] = []
    for index, reference in enumerate(data.get("references", [])):
        if not isinstance(reference, dict):
            continue
        location = reference.get("location")
        if not isinstance(location, str) or not location or "://" in location:
            continue
        candidate = Path(location)
        resolved = candidate if candidate.is_absolute() else project_root / candidate
        if not resolved.exists():
            add_error(errors, path, f"references[{index}].location", f"reference does not exist: {resolved}")
    return errors


def validate_audit_paths(data: dict[str, Any], path: Path, project_root: Path) -> list[str]:
    errors: list[str] = []
    for index, location in enumerate(data.get("sampled_artifacts", [])):
        if not isinstance(location, str) or not location or "://" in location:
            continue
        candidate = Path(location)
        resolved = candidate if candidate.is_absolute() else project_root / candidate
        if not resolved.exists():
            add_error(errors, path, f"sampled_artifacts[{index}]", f"sampled artifact does not exist: {resolved}")
    return errors


def validate_plan_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "artifact_id", errors)
    artifact_class = require_nonempty_string(data, path, "artifact_class", errors)
    if artifact_class and artifact_class not in ARTIFACT_CLASSES:
        add_error(errors, path, "artifact_class", f"expected one of {sorted(ARTIFACT_CLASSES)}")
    require_nonempty_string(data, path, "primary_audience", errors)
    require_nonempty_string(data, path, "reader_job", errors)
    for key, nonempty in (
        ("prerequisite_knowledge", False),
        ("scope", True),
        ("out_of_scope", True),
        ("evidence_packs", True),
        ("required_claim_ids", True),
        ("reference_materials", False),
        ("visuals", False),
    ):
        require_string_list(data, path, key, errors, nonempty=nonempty)
    if "benchmark_pattern_ids" in data:
        require_string_list(data, path, "benchmark_pattern_ids", errors, nonempty=False)
    verification = data.get("verification")
    if not isinstance(verification, dict):
        add_error(errors, path, "verification", "expected object")
    else:
        mode = verification.get("mode")
        expected_mode = ARTIFACT_REVIEW_MODES.get(artifact_class or "")
        if mode not in {"procedure", "decision", "validation"}:
            add_error(errors, path, "verification.mode", "expected procedure, decision, or validation")
        elif expected_mode and mode != expected_mode:
            add_error(errors, path, "verification.mode", f"{artifact_class} requires {expected_mode!r}")
        if not isinstance(verification.get("clean_environment"), bool):
            add_error(errors, path, "verification.clean_environment", "expected boolean")
        required_by_mode = {
            "procedure": ("positive_check", "negative_check", "controlled_failure"),
            "decision": ("decision_check", "counter_case", "evidence_check"),
            "validation": ("reproduction_check", "negative_check", "limitation_check"),
        }
        for key in required_by_mode.get(mode, ()):
            value = verification.get(key)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"verification.{key}", "expected nonempty string")

    contract = data.get("contract")
    classes_requiring_contract = {
        "administrator-manual",
        "executive-whitepaper",
        "technical-whitepaper",
        "reference-architecture",
        "validated-design",
        "solution-brief",
    }
    if artifact_class in classes_requiring_contract:
        if not isinstance(contract, dict):
            add_error(errors, path, "contract", f"{artifact_class} requires an artifact-specific contract object")
        else:
            string_fields: tuple[str, ...] = ()
            list_fields: tuple[str, ...] = ()
            if artifact_class == "administrator-manual":
                string_fields = ("operating_model", "navigation_model", "maintenance_owner")
                list_fields = ("lifecycle_coverage", "reference_surfaces", "revalidation_triggers")
            elif artifact_class == "executive-whitepaper":
                string_fields = ("thesis", "decision_maker", "evidence_method")
                list_fields = ("alternatives", "limitations")
            elif artifact_class in {"technical-whitepaper", "reference-architecture"}:
                string_fields = ("thesis", "decision_maker", "evidence_method", "threat_failure_model")
                list_fields = ("alternatives", "limitations", "architecture_flows")
            elif artifact_class == "validated-design":
                string_fields = ("evidence_method", "topology", "workload", "result_evidence")
                list_fields = ("alternatives", "limitations", "test_goals", "test_non_goals", "tested_versions")
            elif artifact_class == "solution-brief":
                string_fields = ("position", "fit", "next_action", "evidence_method")
                list_fields = ("exclusions", "limitations")
            for field in string_fields:
                value = contract.get(field)
                if not isinstance(value, str) or not value.strip():
                    add_error(errors, path, f"contract.{field}", "expected nonempty string")
            for field in list_fields:
                value = contract.get(field)
                if not isinstance(value, list) or not value:
                    add_error(errors, path, f"contract.{field}", "expected nonempty list")
                elif any(not isinstance(item, str) or not item.strip() for item in value):
                    add_error(errors, path, f"contract.{field}", "expected nonempty strings")
    return errors


def validate_visual_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    for field in (
        "visual_id",
        "section",
        "reader_question",
        "workflow_step",
        "required_state",
        "focal_content",
        "caption_intent",
        "alt_text_intent",
    ):
        require_nonempty_string(data, path, field, errors)
    artifact_ids = data.get("artifact_ids")
    if not isinstance(artifact_ids, list) and isinstance(data.get("artifact_id"), str):
        add_error(errors, path, "artifact_ids", "replace legacy artifact_id with a list of every consuming artifact ID")
    else:
        require_string_list(data, path, "artifact_ids", errors, nonempty=True)
    status = require_nonempty_string(data, path, "status", errors)
    if status and status not in VISUAL_STATES:
        add_error(errors, path, "status", f"expected one of {sorted(VISUAL_STATES)}")
    if not isinstance(data.get("annotation_needed"), bool):
        add_error(errors, path, "annotation_needed", "expected boolean")
    for field, nonempty in (
        ("sensitivity_risks", False),
        ("revalidation_triggers", True),
        ("derivative_paths", False),
    ):
        require_string_list(data, path, field, errors, nonempty=nonempty)
    capture = data.get("capture")
    if not isinstance(capture, dict):
        add_error(errors, path, "capture", "expected object")
    else:
        for field in ("role", "product_version", "viewport", "theme", "locale", "seed_data"):
            value = capture.get(field)
            if not isinstance(value, str) or not value.strip():
                add_error(errors, path, f"capture.{field}", "expected nonempty string")
    source_path = data.get("source_path")
    if source_path is not None and (not isinstance(source_path, str) or not source_path.strip()):
        add_error(errors, path, "source_path", "expected nonempty string or null")
    if status in {"captured", "verified"} and not isinstance(source_path, str):
        add_error(errors, path, "source_path", f"is required when status is {status!r}")
    return errors


def review_score(data: dict[str, Any]) -> float | None:
    scores = data.get("scores")
    if not isinstance(scores, dict):
        return None
    if any(not isinstance(scores.get(key), int) or isinstance(scores.get(key), bool) for key in SCORE_WEIGHTS):
        return None
    return sum(scores[key] * weight for key, weight in SCORE_WEIGHTS.items()) / 100


def validate_review_data(data: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    validate_schema_version(data, path, errors)
    require_nonempty_string(data, path, "artifact_id", errors)
    require_nonempty_string(data, path, "reviewed_artifact", errors)
    review_mode = require_nonempty_string(data, path, "review_mode", errors)
    if review_mode not in {"procedure", "decision", "validation"}:
        add_error(errors, path, "review_mode", "expected procedure, decision, or validation")
    require_string_list(data, path, "reviewers", errors, nonempty=True)
    scores = data.get("scores")
    if not isinstance(scores, dict):
        add_error(errors, path, "scores", "expected object")
    else:
        for key in SCORE_WEIGHTS:
            value = scores.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                add_error(errors, path, f"scores.{key}", "expected integer from 0 through 100")
            elif value < 70:
                add_error(errors, path, f"scores.{key}", "dimension score is below minimum 70")
    hard_failures = require_string_list(data, path, "hard_failures", errors, nonempty=False)
    if hard_failures:
        add_error(errors, path, "hard_failures", "publication blocked until empty")
    reader = data.get("reader_test")
    if not isinstance(reader, dict):
        add_error(errors, path, "reader_test", "expected object")
    else:
        common_checks = ("completed",)
        mode_checks = {
            "procedure": (
                "controlled_failure_recovered",
                "positive_check_passed",
                "negative_check_passed",
            ),
            "decision": (
                "decision_supported",
                "alternatives_identified",
                "limitations_identified",
                "evidence_chain_understood",
            ),
            "validation": (
                "results_reproducible",
                "non_goals_understood",
                "limitations_identified",
                "evidence_chain_understood",
            ),
        }
        for key in common_checks + mode_checks.get(review_mode, ()):
            if reader.get(key) is not True:
                add_error(errors, path, f"reader_test.{key}", "must be true for publication")
        elapsed = reader.get("elapsed_minutes")
        if not isinstance(elapsed, (int, float)) or isinstance(elapsed, bool) or elapsed < 0:
            add_error(errors, path, "reader_test.elapsed_minutes", "expected nonnegative number")
        for key in (
            "unexplained_terms",
            "missing_inputs",
            "backtracks",
            "ui_mismatches",
            "screenshot_findings",
        ):
            require_string_list(reader, path, key, errors, nonempty=False, label=f"reader_test.{key}")
    if not isinstance(data.get("notes"), list):
        add_error(errors, path, "notes", "expected list")
    score = review_score(data)
    if score is not None and score < 90:
        add_error(errors, path, "scores", f"weighted score {score:.1f} is below publication threshold 90.0")
    return errors


def validate_file(path: Path, validator: Callable[[dict[str, Any], Path], list[str]]) -> tuple[dict[str, Any], list[str]]:
    try:
        data = read_json(path)
    except ValidationFailure as exc:
        return {}, [str(exc)]
    return data, validator(data, path)


def print_result(path: Path, errors: list[str], *, score: float | None = None) -> int:
    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    suffix = f"; weighted score {score:.1f}" if score is not None else ""
    print(f"OK {path}{suffix}")
    return 0


def default_profile() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "product": {"name": "Example Product", "repository_root": "."},
        "documentation": {
            "source_roots": [],
            "output_root": "docs",
            "audiences": [],
            "terminology_file": None,
            "reference_materials": [],
        },
        "evidence": {"source_roots": [], "api_specs": [], "test_roots": []},
        "browser": {"base_url": None, "roles": [], "workflow_roots": []},
        "publishing": {"formats": ["markdown"], "commands": []},
        "verification": {"commands": []},
    }


def command_init(project_root: Path) -> int:
    root = project_root.resolve()
    workspace = root / ".docsmith"
    profile = workspace / "project.json"
    if profile.exists():
        print(f"ERROR {profile}: already exists; initialization will not overwrite it", file=sys.stderr)
        return 1
    if root.exists() and not root.is_dir():
        print(f"ERROR {root}: expected directory", file=sys.stderr)
        return 1
    root.mkdir(parents=True, exist_ok=True)
    for name in (
        "benchmark",
        "audit",
        "evidence",
        "plans",
        "visuals",
        "assessments",
        "reviews",
        "gaps",
    ):
        (workspace / name).mkdir(parents=True, exist_ok=True)
    write_json(profile, default_profile())
    print(f"Initialized {workspace}")
    print("Next: edit project.json, add any representative reference materials, then validate the profile.")
    return 0


def command_profile(path: Path) -> int:
    data, errors = validate_file(path, validate_profile_data)
    project_root = path.parent.parent if path.parent.name == ".docsmith" else path.parent
    if data:
        errors.extend(validate_profile_paths(data, path, project_root))
    return print_result(path, errors)


def command_evidence(path: Path) -> int:
    data, errors = validate_file(path, validate_evidence_data)
    project_root = infer_project_root(path)
    if data and project_root:
        errors.extend(validate_evidence_paths(data, path, project_root))
    return print_result(path, errors)


def command_benchmark(path: Path) -> int:
    data, errors = validate_file(path, validate_benchmark_data)
    project_root = infer_project_root(path)
    if data and project_root:
        errors.extend(validate_benchmark_paths(data, path, project_root))
    return print_result(path, errors)


def command_audit(path: Path) -> int:
    data, errors = validate_file(path, validate_audit_data)
    project_root = infer_project_root(path)
    if data and project_root:
        errors.extend(validate_audit_paths(data, path, project_root))
    return print_result(path, errors)


def command_assessment(path: Path) -> int:
    _, errors = validate_file(path, validate_assessment_data)
    return print_result(path, errors)


def command_gap(path: Path) -> int:
    _, errors = validate_file(path, validate_gap_data)
    return print_result(path, errors)


def command_plan(path: Path) -> int:
    _, errors = validate_file(path, validate_plan_data)
    return print_result(path, errors)


def command_visual(path: Path) -> int:
    _, errors = validate_file(path, validate_visual_data)
    return print_result(path, errors)


def command_review(path: Path) -> int:
    data, errors = validate_file(path, validate_review_data)
    score = review_score(data) if data else None
    return print_result(path, errors, score=score)


def command_validate(project_root: Path) -> int:
    workspace = project_root.resolve() / ".docsmith"
    profile_path = workspace / "project.json"
    profile, errors = validate_file(profile_path, validate_profile_data)
    if profile:
        errors.extend(validate_profile_paths(profile, profile_path, project_root.resolve()))
    benchmarks: list[tuple[Path, dict[str, Any]]] = []
    benchmark_pattern_ids: set[str] = set()
    benchmark_pattern_classes: dict[str, set[str]] = {}
    benchmarked_classes: set[str] = set()
    audits: list[tuple[Path, dict[str, Any]]] = []
    assessments: list[tuple[Path, dict[str, Any]]] = []
    gaps: list[tuple[Path, dict[str, Any]]] = []
    evidence_by_id: dict[str, tuple[Path, dict[str, Any]]] = {}
    claims_by_pack: dict[str, set[str]] = {}
    all_source_ids: set[str] = set()
    source_id_paths: dict[str, Path] = {}
    plans_by_id: dict[str, tuple[Path, dict[str, Any]]] = {}
    visuals_by_id: dict[str, tuple[Path, dict[str, Any]]] = {}
    reviews: list[tuple[Path, dict[str, Any]]] = []

    for path in sorted((workspace / "benchmark").glob("*.json")):
        data, file_errors = validate_file(path, validate_benchmark_data)
        errors.extend(file_errors)
        if data:
            errors.extend(validate_benchmark_paths(data, path, project_root.resolve()))
            benchmarked_classes.update(
                item for item in data.get("target_artifact_classes", []) if isinstance(item, str)
            )
            target_classes = {
                item for item in data.get("target_artifact_classes", []) if isinstance(item, str)
            }
            for pattern in data.get("adopted_patterns", []):
                if not isinstance(pattern, dict) or not isinstance(pattern.get("id"), str):
                    continue
                pattern_id = pattern["id"]
                if pattern_id in benchmark_pattern_ids:
                    add_error(errors, path, "adopted_patterns", f"pattern ID {pattern_id!r} is duplicated across benchmark records")
                benchmark_pattern_ids.add(pattern_id)
                benchmark_pattern_classes[pattern_id] = target_classes
        benchmarks.append((path, data))
    if any((workspace / "benchmark").glob("*.md")) and not benchmarks:
        add_error(errors, workspace / "benchmark", "records", "Markdown benchmark notes require at least one validated JSON benchmark record")

    for path in sorted((workspace / "audit").glob("*.json")):
        data, file_errors = validate_file(path, validate_audit_data)
        errors.extend(file_errors)
        if data:
            errors.extend(validate_audit_paths(data, path, project_root.resolve()))
        audits.append((path, data))
    if any((workspace / "audit").glob("*.md")) and not audits:
        add_error(errors, workspace / "audit", "records", "Markdown audit notes require at least one validated JSON audit record")

    for path in sorted((workspace / "evidence").glob("*.json")):
        data, file_errors = validate_file(path, validate_evidence_data)
        errors.extend(file_errors)
        feature_id = data.get("feature_id")
        if isinstance(feature_id, str):
            if feature_id in evidence_by_id:
                add_error(errors, path, "feature_id", f"duplicate across workspace: {feature_id!r}")
            evidence_by_id[feature_id] = (path, data)
            claims_by_pack[feature_id] = {
                claim.get("id") for claim in data.get("claims", [])
                if isinstance(claim, dict) and isinstance(claim.get("id"), str)
            }
        if data:
            errors.extend(validate_evidence_paths(data, path, project_root.resolve()))
            for source in data.get("sources", []):
                if isinstance(source, dict) and isinstance(source.get("id"), str):
                    source_id = source["id"]
                    if source_id in source_id_paths:
                        add_error(
                            errors,
                            path,
                            "sources",
                            f"source ID {source_id!r} is already defined in {source_id_paths[source_id]}",
                        )
                    source_id_paths[source_id] = path
                    all_source_ids.add(source_id)

    for path in sorted((workspace / "plans").glob("*.json")):
        data, file_errors = validate_file(path, validate_plan_data)
        errors.extend(file_errors)
        artifact_id = data.get("artifact_id")
        if isinstance(artifact_id, str):
            if artifact_id in plans_by_id:
                add_error(errors, path, "artifact_id", f"duplicate across workspace: {artifact_id!r}")
            plans_by_id[artifact_id] = (path, data)
        packs = data.get("evidence_packs", [])
        selected_claims: set[str] = set()
        if isinstance(packs, list):
            for index, pack_id in enumerate(packs):
                if isinstance(pack_id, str) and pack_id not in evidence_by_id:
                    add_error(errors, path, f"evidence_packs[{index}]", f"unknown evidence pack {pack_id!r}")
                elif isinstance(pack_id, str):
                    selected_claims.update(claims_by_pack.get(pack_id, set()))
        required_claims = data.get("required_claim_ids", [])
        if isinstance(required_claims, list):
            for index, claim_id in enumerate(required_claims):
                if isinstance(claim_id, str) and claim_id not in selected_claims:
                    add_error(errors, path, f"required_claim_ids[{index}]", f"claim {claim_id!r} is not in selected evidence packs")
        selected_patterns = data.get("benchmark_pattern_ids", [])
        if isinstance(selected_patterns, list):
            for index, pattern_id in enumerate(selected_patterns):
                if isinstance(pattern_id, str) and pattern_id not in benchmark_pattern_ids:
                    add_error(errors, path, f"benchmark_pattern_ids[{index}]", f"unknown benchmark pattern ID {pattern_id!r}")
                elif (
                    isinstance(pattern_id, str)
                    and isinstance(data.get("artifact_class"), str)
                    and data["artifact_class"] not in benchmark_pattern_classes.get(pattern_id, set())
                ):
                    add_error(
                        errors,
                        path,
                        f"benchmark_pattern_ids[{index}]",
                        f"pattern {pattern_id!r} does not target artifact class {data['artifact_class']!r}",
                    )
        if data.get("artifact_class") in benchmarked_classes and not selected_patterns:
            add_error(errors, path, "benchmark_pattern_ids", "at least one applicable benchmark pattern is required")

    for path in sorted((workspace / "visuals").glob("*.json")):
        data, file_errors = validate_file(path, validate_visual_data)
        errors.extend(file_errors)
        visual_id = data.get("visual_id")
        if isinstance(visual_id, str):
            if visual_id in visuals_by_id:
                add_error(errors, path, "visual_id", f"duplicate across workspace: {visual_id!r}")
            visuals_by_id[visual_id] = (path, data)
    for path, visual in visuals_by_id.values():
        declared_artifacts = visual.get("artifact_ids")
        if isinstance(declared_artifacts, list):
            for index, artifact_id in enumerate(declared_artifacts):
                if isinstance(artifact_id, str) and artifact_id not in plans_by_id:
                    add_error(errors, path, f"artifact_ids[{index}]", f"no matching artifact plan {artifact_id!r}")
        if visual.get("status") == "verified" and isinstance(visual.get("source_path"), str):
            source = Path(visual["source_path"])
            resolved = source if source.is_absolute() else project_root.resolve() / source
            if not resolved.exists():
                add_error(errors, path, "source_path", f"verified source does not exist: {resolved}")

    for artifact_id, (path, plan) in plans_by_id.items():
        for index, visual_id in enumerate(plan.get("visuals", [])):
            if not isinstance(visual_id, str):
                continue
            if visual_id not in visuals_by_id:
                add_error(errors, path, f"visuals[{index}]", f"unknown visual ID {visual_id!r}")
                continue
            visual = visuals_by_id[visual_id][1]
            declared_artifacts = visual.get("artifact_ids")
            if isinstance(declared_artifacts, list) and artifact_id not in declared_artifacts:
                add_error(errors, path, f"visuals[{index}]", f"visual {visual_id!r} does not declare artifact {artifact_id!r}")

    for path in sorted((workspace / "assessments").glob("*.json")):
        data, file_errors = validate_file(path, validate_assessment_data)
        errors.extend(file_errors)
        assessments.append((path, data))

    gap_ids: set[str] = set()
    for path in sorted((workspace / "gaps").glob("*.json")):
        data, file_errors = validate_file(path, validate_gap_data)
        errors.extend(file_errors)
        gaps.append((path, data))
        gap_id = data.get("gap_id")
        if isinstance(gap_id, str):
            if gap_id in gap_ids:
                add_error(errors, path, "gap_id", f"duplicate across workspace: {gap_id!r}")
            gap_ids.add(gap_id)
        for index, source_id in enumerate(data.get("evidence_source_ids", [])):
            if isinstance(source_id, str) and source_id not in all_source_ids:
                add_error(errors, path, f"evidence_source_ids[{index}]", f"unknown evidence source ID {source_id!r}")
    for markdown_path in sorted((workspace / "gaps").glob("*.md")):
        if not markdown_path.with_suffix(".json").exists():
            add_error(errors, markdown_path, "record", "narrative gap requires a validated JSON record with the same stem")

    if gap_ids:
        for evidence_path, evidence in evidence_by_id.values():
            for index, gap_id in enumerate(evidence.get("gaps", [])):
                if isinstance(gap_id, str) and gap_id not in gap_ids:
                    add_error(errors, evidence_path, f"gaps[{index}]", f"unknown gap ID {gap_id!r}")

    for path, audit in audits:
        for index, gap_id in enumerate(audit.get("gap_ids", [])):
            if isinstance(gap_id, str) and gap_id not in gap_ids:
                add_error(errors, path, f"gap_ids[{index}]", f"unknown gap ID {gap_id!r}")

    for path in sorted((workspace / "reviews").glob("*.json")):
        data, file_errors = validate_file(path, validate_review_data)
        errors.extend(file_errors)
        reviews.append((path, data))
    for path, review in reviews:
        artifact_id = review.get("artifact_id")
        if isinstance(artifact_id, str) and artifact_id not in plans_by_id:
            add_error(errors, path, "artifact_id", f"no matching artifact plan {artifact_id!r}")
        elif isinstance(artifact_id, str):
            plan = plans_by_id[artifact_id][1]
            expected_mode = ARTIFACT_REVIEW_MODES.get(plan.get("artifact_class"))
            if expected_mode and review.get("review_mode") != expected_mode:
                add_error(errors, path, "review_mode", f"plan requires {expected_mode!r}")

    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        print(f"FAILED {workspace}: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(
        f"STRUCTURALLY OK {workspace}: profile, {len(evidence_by_id)} evidence pack(s), "
        f"{len(benchmarks)} benchmark(s), {len(audits)} audit(s), {len(plans_by_id)} plan(s), "
        f"{len(visuals_by_id)} visual record(s), {len(assessments)} assessment(s), "
        f"{len(gaps)} gap(s), {len(reviews)} publication review(s). "
        "This result validates records and traceability; it is not publication approval."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    init_parser = subparsers.add_parser("init", help="initialize a neutral .docsmith workspace")
    init_parser.add_argument("project_root", type=Path)
    for command, help_text in (
        ("profile", "validate a project profile"),
        ("benchmark", "validate one benchmark record"),
        ("audit", "validate one documentation audit record"),
        ("evidence", "validate one evidence pack"),
        ("plan", "validate one artifact plan"),
        ("visual", "validate one screenshot or visual storyboard"),
        ("assessment", "validate one non-publication phase assessment"),
        ("gap", "validate one product or evidence gap"),
        ("review", "validate one quality review and compute its score"),
    ):
        command_parser = subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("path", type=Path)
    validate_parser = subparsers.add_parser("validate", help="validate all records and traceability")
    validate_parser.add_argument("project_root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init":
        return command_init(args.project_root)
    if args.command == "profile":
        return command_profile(args.path)
    if args.command == "benchmark":
        return command_benchmark(args.path)
    if args.command == "audit":
        return command_audit(args.path)
    if args.command == "evidence":
        return command_evidence(args.path)
    if args.command == "plan":
        return command_plan(args.path)
    if args.command == "visual":
        return command_visual(args.path)
    if args.command == "assessment":
        return command_assessment(args.path)
    if args.command == "gap":
        return command_gap(args.path)
    if args.command == "review":
        return command_review(args.path)
    if args.command == "validate":
        return command_validate(args.project_root)
    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
