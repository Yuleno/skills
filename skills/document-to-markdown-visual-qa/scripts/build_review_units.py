from __future__ import annotations

import argparse
from pathlib import Path

from common import page_ranges, parse_pages, read_json, write_json


def chunks(values: list[int], size: int) -> list[list[int]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Partition rendered pages into uniquely owned visual Review Units.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--visual-route", required=True)
    parser.add_argument("--pages")
    parser.add_argument("--unit-size", type=int, default=8)
    parser.add_argument("--context-pages", type=int, choices=(0, 1), default=1)
    parser.add_argument("--max-workers", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.visual_route != "native" and args.visual_route != "none" and not args.visual_route.startswith("mcp:"):
        raise SystemExit("--visual-route must be native, none, or mcp:<tool-name>")
    if args.unit_size < 1 or args.unit_size > 20:
        raise SystemExit("--unit-size must be between 1 and 20")
    if args.max_workers is not None and args.max_workers < 1:
        raise SystemExit("--max-workers must be positive")

    manifest_path = args.manifest.expanduser().resolve()
    manifest = read_json(manifest_path)
    page_count = int(manifest["source"]["page_count"])
    selected = parse_pages(args.pages, page_count)
    page_records = {int(item["number"]): item for item in manifest["pages"]}
    page_dir = Path(manifest["work"]["pages"])
    output = args.output.expanduser().resolve() if args.output else Path(manifest["work"]["review_units"]) / "units.json"

    units: list[dict[str, object]] = []
    for range_start, range_end in page_ranges(selected):
        for owned in chunks(list(range(range_start, range_end + 1)), args.unit_size):
            first, last = owned[0], owned[-1]
            context: list[int] = []
            if args.context_pages:
                if first > 1:
                    context.append(first - 1)
                if last < page_count:
                    context.append(last + 1)
            missing_images = [number for number in owned if not (page_dir / f"page-{number:04d}.png").is_file()]
            if missing_images:
                raise SystemExit(f"Render these owned pages before partitioning: {missing_images}")
            units.append(
                {
                    "unit_id": f"pages-{first:04d}-{last:04d}",
                    "owned_pages": owned,
                    "context_pages": context,
                    "page_images": [str(page_dir / f"page-{number:04d}.png") for number in owned],
                    "context_images": [
                        str(page_dir / f"page-{number:04d}.png")
                        for number in context
                        if (page_dir / f"page-{number:04d}.png").is_file()
                    ],
                    "risk_pages": [number for number in owned if page_records[number].get("risk_signals")],
                    "result_path": str(output.parent / "results" / f"pages-{first:04d}-{last:04d}.json"),
                }
            )

    payload = {
        "schema_version": 1,
        "source_sha256": manifest["source"]["sha256"],
        "manifest": str(manifest_path),
        "baseline": manifest["artifacts"]["raw_markdown"],
        "visual_route": args.visual_route,
        "max_workers": args.max_workers,
        "selected_pages": selected,
        "units": units,
    }
    write_json(output, payload)
    print(str(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
