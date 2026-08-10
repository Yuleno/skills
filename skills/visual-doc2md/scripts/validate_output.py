from __future__ import annotations

import argparse
from collections import Counter
import re
from pathlib import Path
from urllib.parse import unquote

from common import in_scope_units, read_json, sha256_file, worst_status, write_json


PAGE_MARKER_RE = re.compile(r"<!--\s*source-page(?:s)?\s*:\s*([0-9]+)(?:\s*-\s*([0-9]+))?\s*-->")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
RUNNING_PAGE_RE = re.compile(r"(?m)^.*第\s*\d+\s*页\s*[（(]\s*共\s*\d+\s*页\s*[）)].*$")
LOCATOR_RE = re.compile(r"<!--\s*source-locator:\s*([^>]+?)\s*-->")
ASSET_ID_RE = re.compile(r"<!--\s*asset-id:\s*([^>]+?)\s*-->")
AGENT_REP_RE = re.compile(
    r"<!--\s*agent-representation:\s*([^;>]+);\s*kind:\s*([a-z-]+);\s*evidence:\s*([a-z+]+)\s*-->"
)
REPRESENTATION_KINDS = {"table", "mermaid", "structured-description", "formula", "asset-description", "evidence-gap"}
EVIDENCE_KINDS = {"reviewed", "structural", "visual"}


def marker_pages(markdown: str) -> list[int]:
    pages: list[int] = []
    for match in PAGE_MARKER_RE.finditer(markdown):
        start = int(match.group(1))
        end = int(match.group(2) or start)
        pages.extend(range(start, end + 1))
    return pages


def table_errors(markdown: str) -> list[str]:
    errors: list[str] = []
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith("|"):
            index += 1
            continue
        block: list[str] = []
        while index < len(lines) and lines[index].lstrip().startswith("|"):
            block.append(lines[index].strip())
            index += 1
        counts = [line.count("|") for line in block]
        if len(block) >= 2 and len(set(counts)) > 1:
            errors.append(f"inconsistent GFM table columns near line {index - len(block) + 1}")
    return errors


def repeated_furniture(markdown: str, page_count: int) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    in_fence = False
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not (4 <= len(line) <= 120):
            continue
        if line.startswith(("#", "|", "!", "<!--", "<", ">", "- ", "* ")):
            continue
        if re.fullmatch(r"[0-9０-９\s./-]+", line):
            continue
        counts[line] += 1
    threshold = max(5, page_count // 5)
    return sorted(
        ((line, count) for line, count in counts.items() if count >= threshold),
        key=lambda item: (-item[1], item[0]),
    )


def ordered_unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        value = value.strip()
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def markdown_structure_errors(markdown: str, path: Path) -> list[str]:
    errors: list[str] = []
    if markdown.count("```") % 2:
        errors.append(f"unbalanced fenced code blocks: {path.name}")
    if len(re.findall(r"<table(?:\s|>)", markdown, flags=re.IGNORECASE)) != len(re.findall(r"</table>", markdown, flags=re.IGNORECASE)):
        errors.append(f"unbalanced HTML table tags: {path.name}")
    errors.extend(f"{item}: {path.name}" for item in table_errors(markdown))
    for raw_target in IMAGE_RE.findall(markdown):
        target = raw_target.strip().split()[0].strip("<>")
        if re.match(r"^[a-z]+://", target, flags=re.IGNORECASE) or target.startswith("data:"):
            continue
        if not (path.parent / unquote(target)).resolve().is_file():
            errors.append(f"broken image link in {path.name}: {target}")
    return errors


def write_report(report: dict[str, object], artifact_dir: Path, output_json: Path | None, output_md: Path | None) -> None:
    json_path = output_json.resolve() if output_json else artifact_dir / "document.qa.json"
    md_path = output_md.resolve() if output_md else artifact_dir / "document.qa.md"
    write_json(json_path, report)
    lines = [
        "# Document QA",
        "",
        f"Status: **{str(report['status']).replace('-', ' ').title()}**",
        "",
        f"Reviewed status: **{str(report.get('reviewed_status', report['status'])).replace('-', ' ').title()}**",
        f"Agent status: **{str(report.get('agent_status', report['status'])).replace('-', ' ').title()}**",
        "",
        "## Deterministic checks",
        "",
    ]
    for key, value in report.get("checks", {}).items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Errors", ""])
    errors = report.get("errors", [])
    lines.extend(f"- {item}" for item in errors) if errors else lines.append("- None")
    lines.extend(["", "## Evidence gaps", ""])
    gaps = report.get("evidence_gaps", [])
    lines.extend(f"- {item}" for item in gaps) if gaps else lines.append("- None")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(str(json_path))


def validate_v2(manifest: dict[str, object], reviewed_path: Path, agent_path: Path, results_dir: Path | None, independent_path: Path | None) -> dict[str, object]:
    reviewed = reviewed_path.read_text(encoding="utf-8")
    agent = agent_path.read_text(encoding="utf-8")
    expected_locators = [unit["locator_id"] for unit in in_scope_units(manifest)]
    reviewed_locators = [item.strip() for item in LOCATOR_RE.findall(reviewed)]
    agent_locators = [item.strip() for item in LOCATOR_RE.findall(agent)]
    reviewed_errors = markdown_structure_errors(reviewed, reviewed_path)
    agent_errors = markdown_structure_errors(agent, agent_path)
    reviewed_gaps: list[str] = []
    agent_gaps: list[str] = []
    review_state = manifest.get("review", {})
    visual_route = review_state.get("visual_route", "unselected")
    visual_coverage = review_state.get("visual_coverage", "none")
    if visual_route in {"none", "unselected"} or visual_coverage != "complete":
        reviewed_gaps.append(f"visual proof is not complete: route={visual_route}, coverage={visual_coverage}")
        agent_gaps.append(f"visual proof is not complete: route={visual_route}, coverage={visual_coverage}")
    else:
        for unit in in_scope_units(manifest):
            evidence_paths = [Path(path) for path in unit.get("visual_evidence", [])]
            if not evidence_paths or any(not path.is_file() or path.stat().st_size == 0 for path in evidence_paths):
                reviewed_errors.append(f"missing or unreadable Visual Evidence: {unit['locator_id']}")
                agent_errors.append(f"missing or unreadable Visual Evidence: {unit['locator_id']}")
    if reviewed_locators != expected_locators:
        reviewed_errors.append(f"Reviewed source locator coverage/order mismatch: expected {expected_locators}, got {reviewed_locators}")
    if agent_locators != expected_locators:
        agent_errors.append(f"Agent source locator coverage/order mismatch: expected {expected_locators}, got {agent_locators}")
    if not re.search(r"(?m)^#{1,6}\s+\S", reviewed):
        reviewed_errors.append("no Markdown headings found in Reviewed Markdown")
    if not re.search(r"(?m)^#{1,6}\s+\S", agent):
        agent_errors.append("no Markdown headings found in Agent Markdown")

    required_objects = {
        item["object_id"]
        for item in manifest.get("object_inventory", [])
        if item.get("meaningful", True) and item.get("in_scope", item.get("visible", True)) and item.get("kind") in {"image", "picture", "chart", "diagram", "group"}
    }
    reviewed_assets = set(item.strip() for item in ASSET_ID_RE.findall(reviewed))
    for missing in sorted(required_objects - reviewed_assets):
        reviewed_gaps.append(f"Reviewed Markdown does not anchor meaningful object: {missing}")
    representations: dict[str, tuple[str, str]] = {}
    for object_id, kind, evidence_raw in AGENT_REP_RE.findall(agent):
        object_id = object_id.strip()
        evidence = set(evidence_raw.split("+"))
        if object_id in representations:
            agent_errors.append(f"duplicate Agent Representation: {object_id}")
        representations[object_id] = (kind, evidence_raw)
        if kind not in REPRESENTATION_KINDS:
            agent_errors.append(f"invalid Agent Representation kind: {object_id}/{kind}")
        if kind == "evidence-gap":
            agent_gaps.append(f"Agent Representation remains an Evidence Gap: {object_id}")
        if not evidence or not evidence.issubset(EVIDENCE_KINDS):
            agent_errors.append(f"invalid Agent Representation evidence: {object_id}/{evidence_raw}")
    for missing in sorted(required_objects - set(representations)):
        agent_gaps.append(f"missing Agent Representation: {missing}")
    for extra in sorted(set(representations) - required_objects):
        agent_errors.append(f"Agent Representation references unknown or out-of-scope object: {extra}")
    expected_notes = [
        unit["locator_id"]
        for unit in in_scope_units(manifest)
        if manifest.get("scope", {}).get("speaker_notes", True) and unit.get("speaker_notes")
    ]
    for locator in expected_notes:
        if f"<!-- source-kind: speaker-notes; locator: {locator} -->" not in agent:
            agent_gaps.append(f"missing speaker notes block: {locator}")

    if results_dir:
        for path in sorted(results_dir.resolve().glob("*.json")):
            result = read_json(path)
            if result.get("status") == "failed":
                reviewed_errors.append(f"failed worker result: {path.name}")
            elif result.get("status") == "needs-review":
                reviewed_gaps.append(f"worker result needs review: {path.name}")
                agent_gaps.append(f"worker result needs review: {path.name}")
            for source_result in result.get("source_results", []):
                if source_result.get("status") == "needs-review":
                    reviewed_gaps.append(f"{source_result.get('locator_id')}: status needs review")
                    agent_gaps.append(f"{source_result.get('locator_id')}: status needs review")
                for gap in source_result.get("evidence_gaps", []):
                    reviewed_gaps.append(f"{source_result.get('locator_id')}: {gap}")

    independent: dict[str, object] | None = None
    if independent_path:
        independent = read_json(independent_path.resolve())
        inspected = independent.get("source_locators_inspected")
        if inspected != expected_locators:
            reviewed_errors.append("independent review source locator coverage mismatch")
        if independent.get("reviewed_status") in {"needs-review", "failed"}:
            (reviewed_errors if independent.get("reviewed_status") == "failed" else reviewed_gaps).append("independent review did not pass Reviewed Markdown")
        if independent.get("agent_status") in {"needs-review", "failed"}:
            (agent_errors if independent.get("agent_status") == "failed" else agent_gaps).append("independent review did not pass Agent Markdown")
        for finding in independent.get("findings", []):
            target = finding.get("artifact", "reviewed")
            severity = str(finding.get("severity", "warning")).lower()
            destination = agent_errors if target == "agent" and severity in {"error", "critical", "high"} else agent_gaps if target == "agent" else reviewed_errors if severity in {"error", "critical", "high"} else reviewed_gaps
            destination.append(f"independent finding at {finding.get('locator_id')}: {finding.get('evidence', 'unspecified issue')}")
    else:
        reviewed_gaps.append("independent visual review not recorded")
        agent_gaps.append("independent Agent Markdown review not recorded")

    reviewed_status = "failed" if reviewed_errors else ("needs-review" if reviewed_gaps else "passed")
    agent_status = "failed" if agent_errors else ("needs-review" if agent_gaps else "passed")
    status = worst_status(reviewed_status, agent_status)
    return {
        "schema_version": 2,
        "status": status,
        "overall_status": status,
        "reviewed_status": reviewed_status,
        "agent_status": agent_status,
        "source_sha256": manifest["source"]["sha256"],
        "reviewed": str(reviewed_path),
        "agent": str(agent_path),
        "checks": {
            "source_locator_count": len(expected_locators),
            "reviewed_locator_count": len(reviewed_locators),
            "agent_locator_count": len(agent_locators),
            "meaningful_object_count": len(required_objects),
            "agent_representation_count": len(representations),
            "speaker_notes_count": len(expected_notes),
            "visual_route": visual_route,
            "visual_coverage": visual_coverage,
        },
        "errors": reviewed_errors + agent_errors,
        "evidence_gaps": reviewed_gaps + agent_gaps,
        "independent_review": independent,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic fidelity checks on Reviewed Markdown.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--reviewed", required=True, type=Path)
    parser.add_argument("--agent", type=Path, help="Agent Markdown; required by schema-v2 manifests")
    parser.add_argument("--results-dir", type=Path)
    parser.add_argument(
        "--independent-review",
        type=Path,
        help="JSON returned by the read-only independent final reviewer",
    )
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--output-md", type=Path)
    args = parser.parse_args()

    manifest = read_json(args.manifest.resolve())
    reviewed_path = args.reviewed.resolve()
    if manifest.get("schema_version") == 2:
        agent_path = args.agent.resolve() if args.agent else Path(manifest["artifacts"]["agent_markdown"]).resolve()
        if not agent_path.is_file():
            raise SystemExit(f"Agent Markdown not found: {agent_path}")
        report = validate_v2(manifest, reviewed_path, agent_path, args.results_dir, args.independent_review)
        write_report(report, Path(manifest["artifacts"]["directory"]), args.output_json, args.output_md)
        return 0 if report["status"] == "passed" else (2 if report["status"] == "needs-review" else 1)
    markdown = reviewed_path.read_text(encoding="utf-8")
    configured_agent = args.agent or manifest.get("artifacts", {}).get("agent_markdown")
    agent_path = Path(configured_agent).resolve() if configured_agent else None
    if agent_path is not None and not agent_path.is_file():
        raise SystemExit(f"Agent Markdown not found: {agent_path}")
    page_count = int(manifest["source"]["page_count"])
    expected_pages = list(range(1, page_count + 1))
    pages = marker_pages(markdown)
    errors: list[str] = []
    gaps: list[str] = []
    if "review" in manifest:
        visual_route = manifest.get("review", {}).get("visual_route", "unselected")
        visual_coverage = manifest.get("review", {}).get("visual_coverage", "none")
        if visual_route in {"none", "unselected"} or visual_coverage != "complete":
            gaps.append(f"visual proof is not complete: route={visual_route}, coverage={visual_coverage}")
        else:
            page_dir = Path(manifest.get("work", {}).get("pages", ""))
            missing_evidence = [
                number
                for number in expected_pages
                if not (page_dir / f"page-{number:04d}.png").is_file()
                or (page_dir / f"page-{number:04d}.png").stat().st_size == 0
            ]
            if missing_evidence:
                errors.append(f"missing PDF Visual Evidence pages: {missing_evidence}")

    if pages != expected_pages:
        errors.append(f"source-page coverage/order mismatch: expected 1-{page_count}, got {pages}")
    if not re.search(r"(?m)^#{1,6}\s+\S", markdown):
        errors.append("no Markdown headings found")
    running = RUNNING_PAGE_RE.findall(markdown)
    if running:
        errors.append(f"running page headers/footers remain: {len(running)}")
    repeated = repeated_furniture(markdown, page_count)
    if repeated:
        sample = "; ".join(f"{line!r} x{count}" for line, count in repeated[:3])
        errors.append(f"probable repeated page furniture remains: {sample}")
    if markdown.count("```") % 2:
        errors.append("unbalanced fenced code blocks")
    if len(re.findall(r"<table(?:\s|>)", markdown, flags=re.IGNORECASE)) != len(re.findall(r"</table>", markdown, flags=re.IGNORECASE)):
        errors.append("unbalanced HTML table tags")
    errors.extend(table_errors(markdown))

    for raw_target in IMAGE_RE.findall(markdown):
        target = raw_target.strip().split()[0].strip("<>")
        if re.match(r"^[a-z]+://", target, flags=re.IGNORECASE) or target.startswith("data:"):
            continue
        resolved = (reviewed_path.parent / unquote(target)).resolve()
        if not resolved.is_file():
            errors.append(f"broken image link: {target}")

    expected_figures = [caption for page in manifest["pages"] for caption in page.get("figure_captions", [])]
    expected_tables = [caption for page in manifest["pages"] for caption in page.get("table_captions", [])]
    missing_figures = [caption for caption in expected_figures if caption not in markdown]
    missing_tables = [caption for caption in expected_tables if caption not in markdown]
    image_count = len(IMAGE_RE.findall(markdown))
    if missing_figures:
        gaps.append(f"missing figure captions: {len(missing_figures)}")
    if missing_tables:
        gaps.append(f"missing table captions: {len(missing_tables)}")
    if image_count < len(expected_figures):
        gaps.append(
            f"meaningful figure assets underrepresented: {image_count} links for "
            f"{len(expected_figures)} expected figure captions"
        )

    if args.results_dir:
        for path in sorted(args.results_dir.resolve().glob("*.json")):
            result = read_json(path)
            if result.get("status") == "failed":
                errors.append(f"failed worker result: {path.name}")
            for page in result.get("page_results", []):
                for gap in page.get("evidence_gaps", []):
                    gaps.append(f"page {page.get('page')}: {gap}")

    independent: dict[str, object] | None = None
    if args.independent_review:
        independent = read_json(args.independent_review.resolve())
        review_status = independent.get("status")
        inspected = independent.get("pages_visually_inspected")
        findings = independent.get("findings", [])
        if review_status not in {"passed", "needs-review", "failed"}:
            errors.append(f"invalid independent review status: {review_status!r}")
        if inspected != page_count:
            errors.append(
                f"independent review page coverage mismatch: expected {page_count}, got {inspected!r}"
            )
        if review_status == "failed":
            errors.append("independent visual review failed")
        elif review_status == "needs-review":
            gaps.append("independent visual review requires follow-up")
        for finding in findings if isinstance(findings, list) else []:
            severity = str(finding.get("severity", "warning")).lower()
            message = (
                f"independent finding on pages {finding.get('pages')}: "
                f"{finding.get('evidence', 'unspecified issue')}"
            )
            if severity in {"error", "critical", "high"}:
                errors.append(message)
            else:
                gaps.append(message)
        for gap in independent.get("evidence_gaps", []):
            gaps.append(f"independent review: {gap}")
    else:
        gaps.append("independent visual review not recorded")

    agent_errors: list[str] = []
    agent_gaps: list[str] = []
    agent_checks: dict[str, object] = {}
    has_agent = agent_path is not None and agent_path.is_file()
    if has_agent:
        agent_markdown = agent_path.read_text(encoding="utf-8")
        agent_pages = marker_pages(agent_markdown)
        if agent_pages != expected_pages:
            agent_errors.append(f"Agent source-page coverage/order mismatch: expected 1-{page_count}, got {agent_pages}")
        agent_errors.extend(markdown_structure_errors(agent_markdown, agent_path))
        if not re.search(r"(?m)^#{1,6}\s+\S", agent_markdown):
            agent_errors.append("no Markdown headings found in Agent Markdown")
        representation_matches = AGENT_REP_RE.findall(agent_markdown)
        representation_count = len(representation_matches)
        representation_counts = Counter(object_id.strip() for object_id, _, _ in representation_matches)
        for object_id, kind, evidence_raw in representation_matches:
            if kind == "evidence-gap":
                agent_gaps.append(f"Agent Representation remains an Evidence Gap: {object_id.strip()}")
            evidence = set(evidence_raw.split("+"))
            if kind not in REPRESENTATION_KINDS or not evidence or not evidence.issubset(EVIDENCE_KINDS):
                agent_errors.append(f"invalid Agent Representation contract: {object_id.strip()}")
        for object_id, count in representation_counts.items():
            if count != 1:
                agent_errors.append(f"duplicate Agent Representation: {object_id} x{count}")
        required_representation_count = max(image_count, len(expected_figures))
        if representation_count < required_representation_count:
            agent_gaps.append(
                f"PDF Agent Representations underrepresented: {representation_count} for {required_representation_count} reviewed images or expected figures"
            )
        object_index_value = manifest.get("artifacts", {}).get("agent_objects")
        if object_index_value:
            object_index_path = Path(object_index_value).resolve()
            if not object_index_path.is_file():
                agent_errors.append(f"PDF Agent object inventory not found: {object_index_path}")
            else:
                object_payload = read_json(object_index_path)
                if object_payload.get("source_sha256") != manifest["source"]["sha256"]:
                    agent_errors.append("PDF Agent object inventory source hash mismatch")
                if object_payload.get("reviewed_sha256") != sha256_file(reviewed_path):
                    agent_errors.append("PDF Agent object inventory Reviewed Markdown hash mismatch")
                required_ids = [
                    str(item.get("object_id", "")).strip()
                    for item in object_payload.get("objects", [])
                    if item.get("meaningful", True) and item.get("in_scope", item.get("visible", True))
                ]
                required_counts = Counter(required_ids)
                if "" in required_counts:
                    agent_errors.append("PDF Agent object inventory contains an empty object_id")
                for object_id, count in required_counts.items():
                    if object_id and count != 1:
                        agent_errors.append(f"duplicate PDF Agent object inventory ID: {object_id} x{count}")
                required_set = {item for item in required_ids if item}
                reviewed_anchor_counts = Counter(item.strip() for item in ASSET_ID_RE.findall(markdown))
                agent_anchor_counts = Counter(item.strip() for item in ASSET_ID_RE.findall(agent_markdown))
                for object_id in sorted(required_set):
                    if reviewed_anchor_counts[object_id] == 0:
                        gaps.append(f"Reviewed Markdown does not anchor PDF object: {object_id}")
                    elif reviewed_anchor_counts[object_id] != 1:
                        errors.append(f"Reviewed Markdown anchors PDF object more than once: {object_id}")
                    if agent_anchor_counts[object_id] != 1:
                        agent_errors.append(f"Agent Markdown anchor count mismatch for PDF object: {object_id}")
                    if representation_counts[object_id] == 0:
                        agent_gaps.append(f"missing PDF Agent Representation: {object_id}")
                for extra in sorted(set(representation_counts) - required_set):
                    agent_errors.append(f"Agent Representation references unknown PDF object: {extra}")
                for extra in sorted(set(reviewed_anchor_counts) - required_set):
                    errors.append(f"Reviewed Markdown anchors unregistered PDF object: {extra}")
                if len(required_set) < required_representation_count:
                    agent_gaps.append(
                        f"PDF Agent object registry underrepresents reviewed images or expected figures: {len(required_set)} registered for {required_representation_count}"
                    )
        if independent is None or independent.get("agent_status") not in {"passed", "needs-review", "failed"}:
            agent_gaps.append("independent Agent Markdown review not recorded")
        elif independent.get("agent_status") == "failed":
            agent_errors.append("independent Agent Markdown review failed")
        elif independent.get("agent_status") == "needs-review":
            agent_gaps.append("independent Agent Markdown review requires follow-up")
        agent_checks = {
            "agent_page_markers": len(agent_pages),
            "agent_representation_count": representation_count,
            "required_agent_representation_count": required_representation_count,
        }
    reviewed_status = "failed" if errors else ("needs-review" if gaps else "passed")
    agent_status = "failed" if agent_errors else ("needs-review" if agent_gaps else "passed") if has_agent else reviewed_status
    status = worst_status(reviewed_status, agent_status)
    report = {
        "schema_version": 1,
        "status": status,
        "overall_status": status,
        "reviewed_status": reviewed_status,
        "agent_status": agent_status,
        "source_sha256": manifest["source"]["sha256"],
        "reviewed": str(reviewed_path),
        "agent": str(agent_path) if agent_path and agent_path.is_file() else None,
        "checks": {
            "page_count": page_count,
            "page_markers": len(pages),
            "heading_count": len(re.findall(r"(?m)^#{1,6}\s+\S", markdown)),
            "image_link_count": image_count,
            "expected_figure_captions": len(expected_figures),
            "expected_table_captions": len(expected_tables),
            **agent_checks,
        },
        "errors": errors + agent_errors,
        "evidence_gaps": gaps + agent_gaps,
        "independent_review": independent,
    }

    artifact_dir = Path(manifest["artifacts"]["directory"])
    output_json = args.output_json.resolve() if args.output_json else artifact_dir / "document.qa.json"
    output_md = args.output_md.resolve() if args.output_md else artifact_dir / "document.qa.md"
    write_json(output_json, report)
    lines = ["# Document QA", "", f"Status: **{status.replace('-', ' ').title()}**", "", f"Reviewed status: **{reviewed_status.replace('-', ' ').title()}**", f"Agent status: **{agent_status.replace('-', ' ').title()}**", "", "## Deterministic checks", ""]
    for key, value in report["checks"].items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Errors", ""])
    lines.extend(f"- {item}" for item in report["errors"]) if report["errors"] else lines.append("- None")
    lines.extend(["", "## Evidence gaps", ""])
    lines.extend(f"- {item}" for item in report["evidence_gaps"]) if report["evidence_gaps"] else lines.append("- None")
    lines.extend(["", "## Independent visual review", ""])
    if independent:
        lines.append(f"- Status: {str(independent.get('status')).replace('-', ' ').title()}")
        lines.append(f"- Pages visually inspected: {independent.get('pages_visually_inspected')}")
        lines.append(f"- Findings: {len(independent.get('findings', []))}")
        lines.append(f"- Summary: {independent.get('summary', '')}")
    else:
        lines.append("- Not recorded")
    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(str(output_json))
    return 0 if status == "passed" else (2 if status == "needs-review" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
