from __future__ import annotations

import argparse
from collections import Counter
import re
from pathlib import Path
from urllib.parse import unquote

from common import read_json, write_json


PAGE_MARKER_RE = re.compile(r"<!--\s*source-page(?:s)?\s*:\s*([0-9]+)(?:\s*-\s*([0-9]+))?\s*-->")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
RUNNING_PAGE_RE = re.compile(r"(?m)^.*第\s*\d+\s*页\s*[（(]\s*共\s*\d+\s*页\s*[）)].*$")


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic fidelity checks on Reviewed Markdown.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--reviewed", required=True, type=Path)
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
    markdown = reviewed_path.read_text(encoding="utf-8")
    page_count = int(manifest["source"]["page_count"])
    expected_pages = list(range(1, page_count + 1))
    pages = marker_pages(markdown)
    errors: list[str] = []
    gaps: list[str] = []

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

    status = "failed" if errors else ("needs-review" if gaps else "passed")
    report = {
        "schema_version": 1,
        "status": status,
        "source_sha256": manifest["source"]["sha256"],
        "reviewed": str(reviewed_path),
        "checks": {
            "page_count": page_count,
            "page_markers": len(pages),
            "heading_count": len(re.findall(r"(?m)^#{1,6}\s+\S", markdown)),
            "image_link_count": image_count,
            "expected_figure_captions": len(expected_figures),
            "expected_table_captions": len(expected_tables),
        },
        "errors": errors,
        "evidence_gaps": gaps,
        "independent_review": independent,
    }

    artifact_dir = Path(manifest["artifacts"]["directory"])
    output_json = args.output_json.resolve() if args.output_json else artifact_dir / "document.qa.json"
    output_md = args.output_md.resolve() if args.output_md else artifact_dir / "document.qa.md"
    write_json(output_json, report)
    lines = ["# Document QA", "", f"Status: **{status.replace('-', ' ').title()}**", "", "## Deterministic checks", ""]
    for key, value in report["checks"].items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Errors", ""])
    lines.extend(f"- {item}" for item in errors) if errors else lines.append("- None")
    lines.extend(["", "## Evidence gaps", ""])
    lines.extend(f"- {item}" for item in gaps) if gaps else lines.append("- None")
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
