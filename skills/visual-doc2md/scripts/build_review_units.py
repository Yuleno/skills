from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import in_scope_units, page_ranges, parse_pages, read_json, write_json


def chunks(values: list[Any], size: int) -> list[list[Any]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def validate_common(args: argparse.Namespace) -> None:
    if args.visual_route != "native" and args.visual_route != "none" and not args.visual_route.startswith("mcp:"):
        raise SystemExit("--visual-route must be native, none, or mcp:<tool-name>")
    if args.unit_size is not None and not 1 <= args.unit_size <= 20:
        raise SystemExit("--unit-size must be between 1 and 20")
    if not 1 <= args.max_workers <= 16:
        raise SystemExit("--max-workers must be between 1 and 16; an explicit workflow override is required above 16")


def build_v1(manifest_path: Path, manifest: dict[str, Any], args: argparse.Namespace, output: Path) -> dict[str, Any]:
    page_count = int(manifest["source"]["page_count"])
    selected = parse_pages(args.pages, page_count)
    page_records = {int(item["number"]): item for item in manifest["pages"]}
    page_dir = Path(manifest["work"]["pages"])
    units: list[dict[str, object]] = []
    size = args.unit_size or 8
    for range_start, range_end in page_ranges(selected):
        for owned in chunks(list(range(range_start, range_end + 1)), size):
            first, last = owned[0], owned[-1]
            context = ([first - 1] if args.context_units and first > 1 else []) + ([last + 1] if args.context_units and last < page_count else [])
            missing = [number for number in owned if not (page_dir / f"page-{number:04d}.png").is_file()]
            if args.visual_route != "none" and missing:
                raise SystemExit(f"Render these owned pages before partitioning: {missing}")
            units.append(
                {
                    "unit_id": f"pages-{first:04d}-{last:04d}",
                    "owned_pages": owned,
                    "context_pages": context,
                    "page_images": [str(page_dir / f"page-{number:04d}.png") for number in owned if (page_dir / f"page-{number:04d}.png").is_file()],
                    "context_images": [str(page_dir / f"page-{number:04d}.png") for number in context if (page_dir / f"page-{number:04d}.png").is_file()],
                    "risk_pages": [number for number in owned if page_records[number].get("risk_signals")],
                    "agent_representation_pages": [number for number in owned if page_records[number].get("image_count") or page_records[number].get("figure_captions")],
                    "result_path": str(output.parent / "results" / f"pages-{first:04d}-{last:04d}.json"),
                }
            )
    full_selection = selected == list(range(1, page_count + 1))
    coverage = "none" if args.visual_route == "none" else "complete" if full_selection and all((page_dir / f"page-{number:04d}.png").is_file() for number in selected) else "partial"
    manifest["review"] = {"visual_route": args.visual_route, "visual_coverage": coverage}
    write_json(manifest_path, manifest)
    return {
        "schema_version": 1,
        "source_sha256": manifest["source"]["sha256"],
        "manifest": str(manifest_path),
        "baseline": manifest["artifacts"]["raw_markdown"],
        "visual_route": args.visual_route,
        "max_workers": args.max_workers,
        "selected_pages": selected,
        "units": units,
    }


def build_v2(manifest_path: Path, manifest: dict[str, Any], args: argparse.Namespace, output: Path) -> dict[str, Any]:
    source_units = in_scope_units(manifest)
    agent_objects = {
        item["object_id"]
        for item in manifest.get("object_inventory", [])
        if item.get("meaningful", True) and item.get("in_scope", item.get("visible", True)) and item.get("kind") in {"image", "picture", "chart", "diagram", "group"}
    }
    if args.pages:
        raise SystemExit("--pages is PDF-only; use --locators for schema-v2 Office manifests")
    if args.locators:
        selected_ids = {item.strip() for item in args.locators.split(",") if item.strip()}
        source_units = [unit for unit in source_units if unit["locator_id"] in selected_ids]
        missing = selected_ids - {unit["locator_id"] for unit in source_units}
        if missing:
            raise SystemExit(f"Unknown or out-of-scope locators: {sorted(missing)}")
    default_sizes = {"docx": 12, "pptx": 6, "xlsx": 4, "xls": 4}
    size = args.unit_size or default_sizes.get(manifest["source"]["format"], 8)
    units: list[dict[str, Any]] = []
    for owned in chunks(source_units, size):
        first_index = source_units.index(owned[0])
        last_index = first_index + len(owned) - 1
        context: list[dict[str, Any]] = []
        if args.context_units and first_index > 0:
            context.append(source_units[first_index - 1])
        if args.context_units and last_index + 1 < len(source_units):
            context.append(source_units[last_index + 1])
        owned_ids = [item["locator_id"] for item in owned]
        unit_id = f"locators-{first_index + 1:04d}-{last_index + 1:04d}"
        evidence = sorted({path for item in owned + context for key in ("structural_evidence", "visual_evidence") for path in item.get(key, [])})
        if args.visual_route != "none" and any(not item.get("visual_evidence") for item in owned):
            missing_visual = [item["locator_id"] for item in owned if not item.get("visual_evidence")]
            raise SystemExit(f"Render visual evidence for these locators before partitioning: {missing_visual}")
        units.append(
            {
                "unit_id": unit_id,
                "owned_locator_ids": owned_ids,
                "context_locator_ids": [item["locator_id"] for item in context],
                "evidence_paths": evidence,
                "risk_locator_ids": [item["locator_id"] for item in owned if item.get("risk_signals")],
                "object_ids": sorted({object_id for item in owned for object_id in item.get("object_ids", [])}),
                "agent_object_ids": sorted({object_id for item in owned for object_id in item.get("object_ids", []) if object_id in agent_objects}),
                "result_path": str(output.parent / "results" / f"{unit_id}.json"),
            }
        )
    coverage = "none" if args.visual_route == "none" else "complete" if source_units and all(unit.get("visual_evidence") for unit in source_units) else "partial"
    manifest["review"] = {"visual_route": args.visual_route, "visual_coverage": coverage}
    write_json(manifest_path, manifest)
    return {
        "schema_version": 2,
        "source_sha256": manifest["source"]["sha256"],
        "source_format": manifest["source"]["format"],
        "manifest": str(manifest_path),
        "baseline": manifest["artifacts"]["raw_markdown"],
        "reviewed": manifest["artifacts"]["reviewed_markdown"],
        "agent": manifest["artifacts"]["agent_markdown"],
        "visual_route": args.visual_route,
        "max_workers": args.max_workers,
        "selected_locator_ids": [unit["locator_id"] for unit in source_units],
        "units": units,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Partition PDF pages or Office source locators into uniquely owned Review Units.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--visual-route", required=True)
    parser.add_argument("--pages")
    parser.add_argument("--locators")
    parser.add_argument("--unit-size", type=int)
    parser.add_argument("--context-units", "--context-pages", dest="context_units", type=int, choices=(0, 1), default=1)
    parser.add_argument("--max-workers", type=int, default=8)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    validate_common(args)
    manifest_path = args.manifest.expanduser().resolve()
    manifest = read_json(manifest_path)
    output = args.output.expanduser().resolve() if args.output else Path(manifest["work"]["review_units"]) / "units.json"
    payload = build_v1(manifest_path, manifest, args, output) if manifest.get("schema_version") == 1 else build_v2(manifest_path, manifest, args, output)
    write_json(output, payload)
    print(str(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
