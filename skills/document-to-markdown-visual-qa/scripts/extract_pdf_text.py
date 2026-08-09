from __future__ import annotations

import argparse
from pathlib import Path

import pdfplumber

from common import read_json, sha256_file, write_json


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract one UTF-8 text file per PDF page for coordinator-only merging."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    manifest_path = args.manifest.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise SystemExit(f"Expected an existing PDF: {source}")
    if not manifest_path.is_file():
        raise SystemExit(f"Manifest does not exist: {manifest_path}")

    manifest = read_json(manifest_path)
    expected_hash = manifest.get("source", {}).get("sha256")
    actual_hash = sha256_file(source)
    if expected_hash != actual_hash:
        raise SystemExit("Source hash does not match the manifest")

    page_count = int(manifest["source"]["page_count"])
    work_dir = Path(manifest["work"]["directory"])
    text_dir = work_dir / "page-text"
    index_path = text_dir / "index.json"
    if index_path.exists() and not args.force:
        existing = read_json(index_path)
        if existing.get("source_sha256") == actual_hash and existing.get("page_count") == page_count:
            print(str(index_path))
            return 0

    text_dir.mkdir(parents=True, exist_ok=True)
    pages: list[dict[str, object]] = []
    with pdfplumber.open(source) as pdf:
        if len(pdf.pages) != page_count:
            raise RuntimeError("PDF page count changed after manifest creation")
        for number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(x_tolerance=3, y_tolerance=3) or ""
            output_path = text_dir / f"page-{number:04d}.txt"
            output_path.write_text(text.rstrip() + "\n", encoding="utf-8")
            pages.append(
                {
                    "number": number,
                    "path": str(output_path),
                    "characters": len(text),
                }
            )

    write_json(
        index_path,
        {
            "schema_version": 1,
            "source_sha256": actual_hash,
            "page_count": page_count,
            "pages": pages,
        },
    )
    print(str(index_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
