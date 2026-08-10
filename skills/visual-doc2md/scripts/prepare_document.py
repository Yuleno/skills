from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from adapters import extract_office
from common import detect_format, read_json, sha256_file, write_json
from python_runtime import handoff_to_dependency_python


def output_paths(source: Path, output_root: Path | None, document_format: str) -> tuple[Path, Path]:
    root = output_root.resolve() if output_root else source.parent / "markdown-output"
    artifact_name = source.stem if document_format == "pdf" else f"{source.stem}-{document_format}"
    return root / artifact_name, root / ".work"


def prepare_pdf_compat(source: Path, output_root: Path | None, force: bool) -> int:
    command = [sys.executable, str(Path(__file__).with_name("prepare_pdf.py")), str(source)]
    if output_root:
        command.extend(["--output-root", str(output_root.resolve())])
    if force:
        command.append("--force")
    return subprocess.run(command, check=False).returncode


def structural_candidate(source: Path, units: list[dict[str, object]]) -> str:
    lines = [f"# {source.stem}", ""]
    for unit in units:
        if not unit.get("in_scope", True):
            continue
        lines.extend([f"<!-- source-locator: {unit['locator_id']} -->", ""])
        if unit.get("locator", {}).get("visibility") in {"hidden", "mixed"}:
            lines.extend(["**Visibility:** Hidden content included by request.", ""])
        evidence_paths = unit.get("structural_evidence", [])
        text = "\n\n".join(Path(path).read_text(encoding="utf-8").strip() for path in evidence_paths if Path(path).is_file())
        lines.extend([text or "[No structural text recovered]", ""])
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an immutable baseline and schema-v2 manifest for PDF or Office documents.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--dependency-python", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--include-hidden", action="store_true")
    parser.add_argument("--include-review-metadata", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"Document not found: {source}")
    try:
        document_format = detect_format(source)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    required_imports = {
        "pdf": ["markitdown", "pypdf", "pdfplumber"],
        "docx": ["markitdown", "docx"],
        "pptx": ["markitdown", "pptx"],
        "xlsx": ["markitdown", "openpyxl"],
        "xls": ["markitdown", "xlrd"],
    }
    handoff_to_dependency_python(required_imports[document_format], args.dependency_python)
    if document_format == "pdf":
        return prepare_pdf_compat(source, args.output_root, args.force)

    from markitdown import MarkItDown

    source_hash = sha256_file(source)
    artifact_dir, work_base = output_paths(source, args.output_root, document_format)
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
    raw_path.write_text(result.text_content, encoding="utf-8")

    extracted = extract_office(
        source,
        document_format,
        work_dir,
        include_hidden=args.include_hidden,
        include_review_metadata=args.include_review_metadata,
    )
    if args.force or not reviewed_path.exists():
        reviewed_path.write_text(structural_candidate(source, extracted.get("source_units", [])), encoding="utf-8")
    if args.force or not agent_path.exists():
        shutil.copyfile(reviewed_path, agent_path)
    objects = extracted.get("object_inventory", [])
    write_json(
        object_index,
        {
            "schema_version": 1,
            "source_sha256": source_hash,
            "reviewed_sha256": sha256_file(reviewed_path),
            "speaker_notes": [
                {"locator_id": unit["locator_id"], "text": unit["speaker_notes"]}
                for unit in extracted.get("source_units", [])
                if unit.get("in_scope", True) and unit.get("speaker_notes")
            ],
            "objects": [
                {
                    **item,
                    "agent_representation": None,
                    "evidence": [],
                    "gaps": [],
                }
                for item in objects
                if item.get("meaningful", True)
                and item.get("in_scope", item.get("visible", True))
                and item.get("kind") in {"image", "picture", "chart", "diagram", "group"}
            ],
        },
    )

    manifest = {
        "schema_version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "path": str(source),
            "sha256": source_hash,
            "bytes": source.stat().st_size,
            "format": document_format,
            "support_level": "experimental" if document_format == "xls" else "supported",
        },
        "scope": {
            "visible": True,
            "speaker_notes": True,
            "hidden": args.include_hidden,
            "review_metadata": args.include_review_metadata,
        },
        "review": {"visual_route": "unselected", "visual_coverage": "none"},
        "artifacts": {
            "directory": str(artifact_dir),
            "raw_markdown": str(raw_path),
            "reviewed_markdown": str(reviewed_path),
            "agent_markdown": str(agent_path),
            "assets": str(artifact_dir / "assets"),
            "agent_objects": str(object_index),
        },
        "work": {
            "directory": str(work_dir),
            "visual_evidence": str(work_dir / "visual-evidence"),
            "structural_evidence": str(work_dir / "structural"),
            "extracted_assets": str(work_dir / "extracted-assets"),
            "parser_candidates": str(work_dir / "parser-candidates"),
            "review_units": str(work_dir / "review-units"),
        },
        "source_units": extracted.get("source_units", []),
        "object_inventory": objects,
        "hidden_inventory": extracted.get("hidden_inventory", {}),
        "review_metadata": extracted.get("review_metadata", {}),
        "limitations": extracted.get("limitations", []),
    }
    write_json(manifest_path, manifest)
    write_json(work_dir / "manifest.snapshot.json", manifest)
    print(str(manifest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
