from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import read_json, write_json


UNIT_STATUSES = {"reviewed", "needs-review", "failed"}
SOURCE_STATUSES = {"verified", "reconstructed", "needs-review"}
REPRESENTATION_KINDS = {"table", "mermaid", "structured-description", "formula", "asset-description", "evidence-gap"}
EVIDENCE_KINDS = {"reviewed", "structural", "visual"}


def validate_v1(units_payload: dict[str, Any], results_dir: Path) -> dict[str, object]:
    expected_hash = units_payload["source_sha256"]
    errors: list[str] = []
    gaps: list[str] = []
    seen_pages: set[int] = set()
    expected_pages = set(int(page) for page in units_payload["selected_pages"])
    representation_ids: set[str] = set()
    for unit in units_payload["units"]:
        unit_id = unit["unit_id"]
        expected_owned = [int(page) for page in unit["owned_pages"]]
        result_path = results_dir / f"{unit_id}.json"
        if not result_path.is_file():
            errors.append(f"missing result: {unit_id}")
            continue
        try:
            result = read_json(result_path)
        except Exception as exc:
            errors.append(f"invalid JSON {unit_id}: {exc}")
            continue
        if result.get("schema_version") != 1:
            errors.append(f"unsupported schema: {unit_id}")
        if result.get("unit_id") != unit_id or result.get("source_sha256") != expected_hash:
            errors.append(f"identity mismatch: {unit_id}")
        if result.get("owned_pages") != expected_owned or result.get("status") not in UNIT_STATUSES:
            errors.append(f"ownership or status mismatch: {unit_id}")
        elif result.get("status") == "failed":
            errors.append(f"failed worker result: {unit_id}")
        elif result.get("status") == "needs-review":
            gaps.append(f"worker result needs review: {unit_id}")
        page_results = result.get("page_results")
        if not isinstance(page_results, list):
            errors.append(f"page_results must be an array: {unit_id}")
            continue
        if [item.get("page") for item in page_results if isinstance(item, dict)] != expected_owned:
            errors.append(f"page result coverage/order mismatch: {unit_id}")
        for item in page_results:
            if not isinstance(item, dict) or not isinstance(item.get("page"), int):
                errors.append(f"invalid page result: {unit_id}")
                continue
            page = item["page"]
            if page in seen_pages:
                errors.append(f"duplicate page ownership: {page}")
            seen_pages.add(page)
            if item.get("status") not in SOURCE_STATUSES:
                errors.append(f"invalid page status: {unit_id}/{page}")
            elif item.get("status") == "needs-review":
                gaps.append(f"page {page}: status needs review")
            evidence_gaps = item.get("evidence_gaps", [])
            if not isinstance(evidence_gaps, list):
                errors.append(f"evidence_gaps must be an array: {unit_id}/{page}")
            elif evidence_gaps:
                gaps.append(f"page {page}: {len(evidence_gaps)} evidence gap(s)")
            representations = item.get("agent_representations", [])
            if not isinstance(representations, list):
                errors.append(f"agent_representations must be an array: {unit_id}/{page}")
                representations = []
            for representation in representations:
                if not isinstance(representation, dict):
                    errors.append(f"invalid Agent Representation: {unit_id}/{page}")
                    continue
                object_id = representation.get("object_id")
                kind = representation.get("kind")
                evidence = representation.get("evidence", [])
                if not object_id or object_id in representation_ids:
                    errors.append(f"missing or duplicate Agent Representation object_id: {object_id!r}")
                else:
                    representation_ids.add(object_id)
                if kind not in REPRESENTATION_KINDS or not isinstance(representation.get("markdown"), str) or not representation.get("markdown", "").strip():
                    errors.append(f"invalid Agent Representation payload: {object_id!r}")
                if not isinstance(evidence, list) or not evidence or any(value not in EVIDENCE_KINDS for value in evidence):
                    errors.append(f"invalid Agent Representation evidence: {object_id!r}")
                if kind == "evidence-gap" or representation.get("gaps"):
                    gaps.append(f"{object_id}: Agent Representation has evidence gaps")
            if page in set(unit.get("agent_representation_pages", [])) and not representations and not evidence_gaps:
                gaps.append(f"page {page}: meaningful visual requires an Agent Representation or Evidence Gap")
    if seen_pages != expected_pages:
        errors.append(f"coverage mismatch: expected {sorted(expected_pages)}, got {sorted(seen_pages)}")
    status = "failed" if errors else ("needs-review" if gaps else "passed")
    return {"schema_version": 1, "status": status, "errors": errors, "evidence_gaps": gaps, "represented_objects": sorted(representation_ids)}


def validate_v2(units_payload: dict[str, Any], results_dir: Path) -> dict[str, object]:
    expected_hash = units_payload["source_sha256"]
    expected_locators = units_payload["selected_locator_ids"]
    seen: list[str] = []
    errors: list[str] = []
    gaps: list[str] = []
    representations: set[str] = set()
    expected_objects: set[str] = set()
    for unit in units_payload["units"]:
        unit_id = unit["unit_id"]
        expected_owned = unit["owned_locator_ids"]
        expected_objects.update(unit.get("agent_object_ids", unit.get("object_ids", [])))
        path = results_dir / f"{unit_id}.json"
        if not path.is_file():
            errors.append(f"missing result: {unit_id}")
            continue
        try:
            result = read_json(path)
        except Exception as exc:
            errors.append(f"invalid JSON {unit_id}: {exc}")
            continue
        if result.get("schema_version") != 2 or result.get("unit_id") != unit_id or result.get("source_sha256") != expected_hash:
            errors.append(f"schema or identity mismatch: {unit_id}")
        if result.get("owned_locator_ids") != expected_owned or result.get("status") not in UNIT_STATUSES:
            errors.append(f"ownership or status mismatch: {unit_id}")
        elif result.get("status") == "failed":
            errors.append(f"failed worker result: {unit_id}")
        elif result.get("status") == "needs-review":
            gaps.append(f"worker result needs review: {unit_id}")
        source_results = result.get("source_results")
        if not isinstance(source_results, list):
            errors.append(f"source_results must be an array: {unit_id}")
            continue
        actual = [item.get("locator_id") for item in source_results if isinstance(item, dict)]
        if actual != expected_owned:
            errors.append(f"source result coverage/order mismatch: {unit_id}")
        for item in source_results:
            if not isinstance(item, dict):
                errors.append(f"non-object source result: {unit_id}")
                continue
            locator = item.get("locator_id")
            if locator in seen:
                errors.append(f"duplicate locator ownership: {locator}")
            seen.append(locator)
            if item.get("status") not in SOURCE_STATUSES:
                errors.append(f"invalid source status: {unit_id}/{locator}")
            elif item.get("status") == "needs-review":
                gaps.append(f"{locator}: status needs review")
            item_gaps = item.get("evidence_gaps", [])
            if not isinstance(item_gaps, list):
                errors.append(f"evidence_gaps must be an array: {unit_id}/{locator}")
            elif item_gaps:
                gaps.append(f"{locator}: {len(item_gaps)} evidence gap(s)")
            for representation in item.get("agent_representations", []):
                if not isinstance(representation, dict):
                    errors.append(f"invalid Agent Representation: {unit_id}/{locator}")
                    continue
                object_id = representation.get("object_id")
                kind = representation.get("kind")
                evidence = representation.get("evidence", [])
                if not object_id or object_id in representations:
                    errors.append(f"missing or duplicate Agent Representation object_id: {object_id!r}")
                else:
                    representations.add(object_id)
                if kind not in REPRESENTATION_KINDS or not isinstance(representation.get("markdown"), str):
                    errors.append(f"invalid Agent Representation payload: {object_id!r}")
                if not isinstance(evidence, list) or not evidence or any(item not in EVIDENCE_KINDS for item in evidence):
                    errors.append(f"invalid Agent Representation evidence: {object_id!r}")
                if representation.get("gaps"):
                    gaps.append(f"{object_id}: Agent Representation has evidence gaps")
    if seen != expected_locators:
        errors.append(f"locator coverage/order mismatch: expected {expected_locators}, got {seen}")
    for missing in sorted(expected_objects - representations):
        gaps.append(f"missing Agent Representation: {missing}")
    status = "failed" if errors else ("needs-review" if gaps else "passed")
    return {"schema_version": 2, "status": status, "errors": errors, "evidence_gaps": gaps, "represented_objects": sorted(representations)}


def validate(units_path: Path, results_dir: Path) -> dict[str, object]:
    units_payload = read_json(units_path)
    return validate_v1(units_payload, results_dir) if units_payload.get("schema_version") == 1 else validate_v2(units_payload, results_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate unique coverage and schema of Visual Worker results.")
    parser.add_argument("--units", required=True, type=Path)
    parser.add_argument("--results-dir", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate(args.units.resolve(), args.results_dir.resolve())
    if args.output:
        write_json(args.output.resolve(), report)
    else:
        import json

        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else (2 if report["status"] == "needs-review" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
