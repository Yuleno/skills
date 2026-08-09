from __future__ import annotations

import argparse
from pathlib import Path

from common import read_json, write_json


UNIT_STATUSES = {"reviewed", "needs-review", "failed"}
PAGE_STATUSES = {"verified", "reconstructed", "needs-review"}


def validate(units_path: Path, results_dir: Path) -> dict[str, object]:
    units_payload = read_json(units_path)
    expected_hash = units_payload["source_sha256"]
    errors: list[str] = []
    gaps: list[str] = []
    seen_pages: set[int] = set()
    expected_pages = set(int(page) for page in units_payload["selected_pages"])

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
        if result.get("unit_id") != unit_id:
            errors.append(f"unit_id mismatch: {unit_id}")
        if result.get("source_sha256") != expected_hash:
            errors.append(f"source hash mismatch: {unit_id}")
        if result.get("owned_pages") != expected_owned:
            errors.append(f"owned_pages mismatch: {unit_id}")
        if result.get("status") not in UNIT_STATUSES:
            errors.append(f"invalid unit status: {unit_id}")

        page_results = result.get("page_results")
        if not isinstance(page_results, list):
            errors.append(f"page_results must be an array: {unit_id}")
            continue
        actual_pages = [item.get("page") for item in page_results if isinstance(item, dict)]
        if actual_pages != expected_owned:
            errors.append(f"page result coverage/order mismatch: {unit_id}")
        for item in page_results:
            if not isinstance(item, dict):
                errors.append(f"non-object page result: {unit_id}")
                continue
            page = item.get("page")
            if not isinstance(page, int):
                errors.append(f"invalid page number: {unit_id}")
                continue
            if page in seen_pages:
                errors.append(f"duplicate page ownership: {page}")
            seen_pages.add(page)
            if item.get("status") not in PAGE_STATUSES:
                errors.append(f"invalid page status: {unit_id}/{page}")
            evidence_gaps = item.get("evidence_gaps", [])
            if not isinstance(evidence_gaps, list):
                errors.append(f"evidence_gaps must be an array: {unit_id}/{page}")
            elif evidence_gaps:
                gaps.append(f"page {page}: {len(evidence_gaps)} evidence gap(s)")

    if seen_pages != expected_pages:
        errors.append(f"coverage mismatch: expected {sorted(expected_pages)}, got {sorted(seen_pages)}")
    status = "failed" if errors else ("needs-review" if gaps else "passed")
    return {"schema_version": 1, "status": status, "errors": errors, "evidence_gaps": gaps}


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

