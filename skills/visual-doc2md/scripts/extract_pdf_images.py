from __future__ import annotations

import argparse
import re
from pathlib import Path

from pypdf import PdfReader

from common import parse_pages, sha256_file, write_json


def safe_extension(name: str) -> str:
    suffix = Path(name).suffix.lower()
    return suffix if re.fullmatch(r"\.[a-z0-9]{2,5}", suffix) else ".bin"


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract embedded raster images from selected PDF pages.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--pages")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise SystemExit(f"Expected an existing PDF: {source}")
    reader = PdfReader(str(source))
    selected = parse_pages(args.pages, len(reader.pages))
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []

    for page_number in selected:
        for image_number, image in enumerate(reader.pages[page_number - 1].images, start=1):
            extension = safe_extension(image.name)
            output = output_dir / f"page-{page_number:04d}-image-{image_number:02d}{extension}"
            output.write_bytes(image.data)
            records.append(
                {
                    "page": page_number,
                    "image_number": image_number,
                    "original_name": image.name,
                    "path": str(output),
                    "bytes": output.stat().st_size,
                    "sha256": sha256_file(output),
                }
            )

    index = output_dir / "extracted-images.json"
    write_json(
        index,
        {
            "schema_version": 1,
            "source": str(source),
            "source_sha256": sha256_file(source),
            "selected_pages": selected,
            "images": records,
        },
    )
    print(str(index))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
