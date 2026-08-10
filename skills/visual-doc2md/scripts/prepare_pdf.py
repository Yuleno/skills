from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from common import read_json, sha256_file, write_json
from python_runtime import handoff_to_dependency_python


FIGURE_RE = re.compile(r"(?m)^\s*(图\s*[A-Za-z0-9一二三四五六七八九十.-]+[^\n]*)")
TABLE_RE = re.compile(r"(?m)^\s*(表\s*[A-Za-z0-9一二三四五六七八九十.-]+[^\n]*)")
FORMULA_RE = re.compile(r"[=∑√∫±≤≥]|\([0-9]{1,3}\)\s*$", re.MULTILINE)
CODE_RE = re.compile(r"#include|\b(?:void|float|int|bool|class|def)\s+\w+|[{};]\s*$", re.MULTILINE)
MARKDOWN_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")


def output_paths(source: Path, output_root: Path | None) -> tuple[Path, Path]:
    root = output_root.resolve() if output_root else source.parent / "markdown-output"
    artifact_dir = root / source.stem
    return artifact_dir, root / ".work"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an immutable MarkItDown baseline and PDF manifest.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--dependency-python", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise SystemExit(f"Expected an existing PDF: {source}")
    handoff_to_dependency_python(["markitdown", "pypdf", "pdfplumber"], args.dependency_python)

    import pdfplumber
    from markitdown import MarkItDown
    from pypdf import PdfReader

    source_hash = sha256_file(source)
    artifact_dir, work_base = output_paths(source, args.output_root)
    work_dir = work_base / source_hash[:16]
    artifact_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    raw_path = artifact_dir / "document.raw.md"
    reviewed_path = artifact_dir / "document.reviewed.md"
    agent_path = artifact_dir / "document.agent.md"
    manifest_path = artifact_dir / "document.manifest.json"
    object_index = work_dir / "agent-objects.json"

    if manifest_path.exists() and not args.force:
        existing = read_json(manifest_path)
        if existing.get("source", {}).get("sha256") == source_hash and raw_path.exists():
            print(str(manifest_path))
            return 0

    result = MarkItDown(enable_plugins=False).convert(str(source))
    baseline = result.text_content
    raw_path.write_text(baseline, encoding="utf-8")
    if args.force or not reviewed_path.exists():
        shutil.copyfile(raw_path, reviewed_path)
    if args.force or not agent_path.exists():
        shutil.copyfile(reviewed_path, agent_path)
    initial_objects = [
        {
            "object_id": f"pdf:asset:{index:04d}",
            "locator_id": None,
            "kind": "image",
            "meaningful": True,
            "visible": True,
            "in_scope": True,
            "caption": alt.strip(),
            "source": target.strip(),
            "agent_representation": None,
            "evidence": [],
            "gaps": [],
        }
        for index, (alt, target) in enumerate(MARKDOWN_IMAGE_RE.findall(baseline), start=1)
    ]
    write_json(
        object_index,
        {
            "schema_version": 1,
            "source_sha256": source_hash,
            "reviewed_sha256": sha256_file(reviewed_path),
            "speaker_notes": [],
            "objects": initial_objects,
        },
    )

    reader = PdfReader(str(source))
    page_count = len(reader.pages)
    pages: list[dict[str, object]] = []
    with pdfplumber.open(source) as pdf:
        if len(pdf.pages) != page_count:
            raise RuntimeError("pypdf and pdfplumber disagree on page count")
        for number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            figures = [match.strip() for match in FIGURE_RE.findall(text)]
            tables = [match.strip() for match in TABLE_RE.findall(text)]
            image_count = len(page.images)
            signals: list[str] = []
            if image_count:
                signals.append("images")
            if image_count and len(text.strip()) < 400:
                signals.append("image-heavy")
            if tables:
                signals.append("table-caption")
            if FORMULA_RE.search(text):
                signals.append("formula-like")
            if CODE_RE.search(text):
                signals.append("code-like")
            if len(text.strip()) < 80:
                signals.append("low-text")
            pages.append(
                {
                    "number": number,
                    "text_chars": len(text.strip()),
                    "image_count": image_count,
                    "figure_captions": figures,
                    "table_captions": tables,
                    "risk_signals": signals,
                }
            )

    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "path": str(source),
            "sha256": source_hash,
            "bytes": source.stat().st_size,
            "page_count": page_count,
        },
        "review": {"visual_route": "unselected", "visual_coverage": "none"},
        "artifacts": {
            "directory": str(artifact_dir),
            "raw_markdown": str(raw_path),
            "reviewed_markdown": str(reviewed_path),
            "agent_markdown": str(agent_path),
            "agent_objects": str(object_index),
            "assets": str(artifact_dir / "assets"),
        },
        "work": {
            "directory": str(work_dir),
            "pages": str(work_dir / "pages"),
            "extracted_assets": str(work_dir / "extracted-assets"),
            "parser_candidates": str(work_dir / "parser-candidates"),
            "review_units": str(work_dir / "review-units"),
        },
        "pages": pages,
    }
    write_json(manifest_path, manifest)
    write_json(work_dir / "manifest.snapshot.json", manifest)
    print(str(manifest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
