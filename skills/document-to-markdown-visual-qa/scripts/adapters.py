from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any

from common import locator_id, sha256_file, write_json


MAX_PACKAGE_MEMBER = 256 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200


def _safe_package(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            normalized = member.filename.replace("\\", "/")
            if normalized.startswith("/") or "../" in f"/{normalized}":
                raise ValueError(f"Unsafe package member: {member.filename}")
            if member.file_size > MAX_PACKAGE_MEMBER:
                raise ValueError(f"Package member is too large: {member.filename}")
            if member.compress_size and member.file_size / member.compress_size > MAX_COMPRESSION_RATIO:
                raise ValueError(f"Suspicious compression ratio: {member.filename}")


def _write_unit(structural_dir: Path, unit_id: str, text: str) -> str:
    path = structural_dir / f"{unit_id.replace(':', '-')}.txt"
    path.write_text(text.rstrip() + "\n", encoding="utf-8")
    return str(path)


def _save_asset(assets_dir: Path, asset_id: str, suffix: str, data: bytes) -> dict[str, Any]:
    safe_suffix = suffix.lower() if re.fullmatch(r"\.[a-z0-9]{2,5}", suffix.lower()) else ".bin"
    path = assets_dir / f"{asset_id.replace(':', '-')}{safe_suffix}"
    path.write_bytes(data)
    return {"path": str(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def extract_docx(source: Path, work_dir: Path, include_hidden: bool, include_review_metadata: bool) -> dict[str, Any]:
    _safe_package(source)
    from docx import Document
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(str(source))
    structural_dir = work_dir / "structural"
    assets_dir = work_dir / "extracted-assets"
    structural_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    units: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    section_path: list[str] = []

    for ordinal, child in enumerate(document.element.body.iterchildren(), start=1):
        image_rel_ids = [str(blip.get(qn("r:embed"))) for blip in child.xpath(".//a:blip") if blip.get(qn("r:embed"))]
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if not text and not image_rel_ids:
                continue
            style = paragraph.style.name if paragraph.style else ""
            if style.lower().startswith("heading"):
                section_path = [text]
            kind = "heading" if style.lower().startswith("heading") else "paragraph"
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            rows = [[cell.text.replace("\n", " ").strip() for cell in row.cells] for row in table.rows]
            text = "\n".join("\t".join(row) for row in rows)
            kind = "table"
        else:
            continue
        unit_id = locator_id("docx", "block", f"{ordinal:06d}")
        units.append(
            {
                "locator_id": unit_id,
                "order": len(units) + 1,
                "in_scope": True,
                "locator": {
                    "format": "docx",
                    "kind": "block",
                    "story": "main",
                    "block_id": ordinal,
                    "block_kind": kind,
                    "section_path": section_path,
                },
                "label": text[:120],
                "structural_evidence": [_write_unit(structural_dir, unit_id, text)],
                "visual_evidence": [],
                "risk_signals": [kind] if kind in {"table"} else [],
                "object_ids": [],
            }
        )
        unit = units[-1]
        for image_index, rel_id in enumerate(image_rel_ids, start=1):
            rel = document.part.rels.get(rel_id)
            if rel is None or "/image" not in rel.reltype:
                continue
            part = rel.target_part
            suffix = Path(str(part.partname)).suffix
            asset_id = locator_id("docx", "asset", f"{ordinal:06d}-{image_index:02d}")
            saved = _save_asset(assets_dir, asset_id, suffix, part.blob)
            objects.append(
                {
                    "object_id": asset_id,
                    "locator_id": unit["locator_id"],
                    "kind": "image",
                    "meaningful": True,
                    "visible": True,
                    "in_scope": True,
                    **saved,
                }
            )
            unit["object_ids"].append(asset_id)
            unit["risk_signals"] = sorted(set(unit["risk_signals"] + ["image"]))

    with zipfile.ZipFile(source) as archive:
        names = set(archive.namelist())
        xml = archive.read("word/document.xml") if "word/document.xml" in names else b""
        review_metadata = {
            "comments_present": "word/comments.xml" in names,
            "footnotes_present": "word/footnotes.xml" in names,
            "endnotes_present": "word/endnotes.xml" in names,
            "tracked_insertions": xml.count(b"<w:ins"),
            "tracked_deletions": xml.count(b"<w:del"),
            "included": include_review_metadata,
        }
    return {"source_units": units, "object_inventory": objects, "review_metadata": review_metadata}


def extract_pptx(source: Path, work_dir: Path, include_hidden: bool, include_review_metadata: bool) -> dict[str, Any]:
    _safe_package(source)
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    presentation = Presentation(str(source))
    structural_dir = work_dir / "structural"
    assets_dir = work_dir / "extracted-assets"
    structural_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    units: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    hidden: list[dict[str, Any]] = []

    for slide_number, slide in enumerate(presentation.slides, start=1):
        slide_id = int(slide.slide_id)
        is_hidden = str(slide._element.get("show", "1")).lower() in {"0", "false", "off"}
        unit_id = locator_id("pptx", "slide", slide_id)
        lines: list[str] = []
        object_ids: list[str] = []
        risks: list[str] = []
        for shape in slide.shapes:
            shape_id = int(shape.shape_id)
            object_id = locator_id("pptx", "shape", f"{slide_id}-{shape_id}")
            shape_kind = str(shape.shape_type).split(" ", 1)[0].lower()
            text = shape.text.strip() if getattr(shape, "has_text_frame", False) else ""
            if text:
                lines.append(text)
            record: dict[str, Any] = {
                "object_id": object_id,
                "locator_id": unit_id,
                "kind": shape_kind,
                "meaningful": bool(text) or shape.shape_type in {MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.CHART, MSO_SHAPE_TYPE.TABLE},
                "visible": not is_hidden,
                "in_scope": include_hidden or not is_hidden,
                "shape_id": shape_id,
            }
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                image = shape.image
                record.update(_save_asset(assets_dir, object_id, f".{image.ext}", image.blob))
                risks.append("image")
            elif getattr(shape, "has_table", False):
                rows = [[cell.text.replace("\n", " ").strip() for cell in row.cells] for row in shape.table.rows]
                lines.extend("\t".join(row) for row in rows)
                record["rows"] = len(rows)
                record["columns"] = max((len(row) for row in rows), default=0)
                risks.append("table")
            elif getattr(shape, "has_chart", False):
                record["chart_type"] = str(shape.chart.chart_type)
                risks.append("chart")
            objects.append(record)
            object_ids.append(object_id)

        notes = ""
        try:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        except (AttributeError, ValueError):
            pass
        if notes:
            risks.append("speaker-notes")
        unit = {
            "locator_id": unit_id,
            "order": slide_number,
            "in_scope": include_hidden or not is_hidden,
            "locator": {
                "format": "pptx",
                "kind": "slide",
                "slide_number": slide_number,
                "slide_id": slide_id,
                "visibility": "hidden" if is_hidden else "visible",
            },
            "label": next((line for line in lines if line), f"Slide {slide_number}"),
            "structural_evidence": [_write_unit(structural_dir, unit_id, "\n\n".join(lines))],
            "visual_evidence": [],
            "risk_signals": sorted(set(risks)),
            "object_ids": object_ids,
            "speaker_notes": notes if notes else None,
        }
        units.append(unit)
        if is_hidden:
            hidden.append({"slide_number": slide_number, "slide_id": slide_id})
    return {"source_units": units, "object_inventory": objects, "hidden_inventory": {"slides": hidden}}


def _cell_display(formula_cell: Any, value_cell: Any) -> str:
    formula = formula_cell.value
    displayed = value_cell.value
    parts = [f"Cell: {formula_cell.coordinate}"]
    if isinstance(formula, str) and formula.startswith("="):
        parts.append(f"Formula: {formula}")
        parts.append(f"Displayed value: {displayed if displayed is not None else '[unavailable]'}")
    else:
        parts.append(f"Value: {formula if formula is not None else ''}")
    if formula_cell.number_format and formula_cell.number_format != "General":
        parts.append(f"Number format: {formula_cell.number_format}")
    return " | ".join(parts)


def extract_xlsx(source: Path, work_dir: Path, include_hidden: bool, include_review_metadata: bool) -> dict[str, Any]:
    _safe_package(source)
    import openpyxl
    from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries

    workbook = openpyxl.load_workbook(source, data_only=False, read_only=False)
    values_workbook = openpyxl.load_workbook(source, data_only=True, read_only=False)
    structural_dir = work_dir / "structural"
    assets_dir = work_dir / "extracted-assets"
    structural_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    units: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    hidden_sheets: list[str] = []
    hidden_rows: dict[str, list[int]] = {}
    hidden_columns: dict[str, list[str]] = {}
    comment_count = 0

    try:
        order = 0
        for sheet_index, sheet in enumerate(workbook.worksheets, start=1):
            value_sheet = values_workbook[sheet.title]
            visible = sheet.sheet_state == "visible"
            if not visible:
                hidden_sheets.append(sheet.title)
            if not visible and not include_hidden:
                continue
            sheet_hidden_rows = {int(index) for index, dimension in sheet.row_dimensions.items() if dimension.hidden}
            sheet_hidden_columns: set[int] = set()
            for key, dimension in sheet.column_dimensions.items():
                if not dimension.hidden:
                    continue
                start = int(dimension.min or column_index_from_string(key))
                end = int(dimension.max or start)
                sheet_hidden_columns.update(range(start, end + 1))
            if sheet_hidden_rows:
                hidden_rows[sheet.title] = sorted(sheet_hidden_rows)
            if sheet_hidden_columns:
                hidden_columns[sheet.title] = [get_column_letter(index) for index in sorted(sheet_hidden_columns)]
            max_row = max(1, min(sheet.max_row, 100000))
            max_col = max(1, min(sheet.max_column, 16384))
            sheet_id = getattr(sheet, "_id", None) or sheet_index
            for row_start in range(1, max_row + 1, 100):
                row_end = min(max_row, row_start + 99)
                for col_start in range(1, max_col + 1, 12):
                    col_end = min(max_col, col_start + 11)
                    range_a1 = f"{get_column_letter(col_start)}{row_start}:{get_column_letter(col_end)}{row_end}"
                    entries: list[str] = []
                    risks: set[str] = set()
                    contains_hidden = bool(
                        set(range(row_start, row_end + 1)).intersection(sheet_hidden_rows)
                        or set(range(col_start, col_end + 1)).intersection(sheet_hidden_columns)
                    )
                    if include_hidden and contains_hidden:
                        risks.add("hidden-content")
                    for row in sheet.iter_rows(min_row=row_start, max_row=row_end, min_col=col_start, max_col=col_end):
                        for cell in row:
                            if not include_hidden and (cell.row in sheet_hidden_rows or cell.column in sheet_hidden_columns):
                                continue
                            if cell.value is None:
                                continue
                            entry = _cell_display(cell, value_sheet[cell.coordinate])
                            if cell.comment:
                                comment_count += 1
                                if include_review_metadata:
                                    entry += f" | Comment: {cell.comment.text}"
                            entries.append(entry)
                            if isinstance(cell.value, str) and cell.value.startswith("="):
                                risks.add("formula")
                    if not entries:
                        continue
                    order += 1
                    unit_id = locator_id("xlsx", "range", f"{sheet_id}-{range_a1}")
                    units.append(
                        {
                            "locator_id": unit_id,
                            "order": order,
                            "in_scope": True,
                            "locator": {
                                "format": "xlsx",
                                "kind": "range",
                                "sheet_name": sheet.title,
                                "sheet_id": sheet_id,
                                "range": range_a1,
                                "visibility": "hidden" if not visible else "mixed" if contains_hidden else "visible",
                            },
                            "label": f"{sheet.title}!{range_a1}",
                            "structural_evidence": [_write_unit(structural_dir, unit_id, "\n".join(entries))],
                            "visual_evidence": [],
                            "risk_signals": sorted(risks),
                            "object_ids": [],
                        }
                    )
            def object_anchor(target: Any) -> tuple[int, int]:
                anchor = getattr(target, "anchor", None)
                marker = getattr(anchor, "_from", None)
                if marker is not None:
                    return int(marker.row) + 1, int(marker.col) + 1
                return 1, 1

            def owner_for(row: int, column: int, object_kind: str) -> dict[str, Any]:
                nonlocal order
                for candidate in units:
                    locator = candidate.get("locator", {})
                    if locator.get("sheet_name") != sheet.title:
                        continue
                    min_col, min_row, max_col_bound, max_row_bound = range_boundaries(str(locator["range"]))
                    if min_row <= row <= max_row_bound and min_col <= column <= max_col_bound:
                        return candidate
                order += 1
                cell = f"{get_column_letter(column)}{row}"
                unit_id = locator_id("xlsx", "object", f"{sheet_id}-{cell}-{object_kind}")
                candidate = {
                    "locator_id": unit_id,
                    "order": order,
                    "in_scope": True,
                    "locator": {
                        "format": "xlsx",
                        "kind": "object-anchor",
                        "sheet_name": sheet.title,
                        "sheet_id": sheet_id,
                        "range": f"{cell}:{cell}",
                        "visibility": "hidden" if not visible else "mixed" if row in sheet_hidden_rows or column in sheet_hidden_columns else "visible",
                    },
                    "label": f"{sheet.title}!{cell} {object_kind}",
                    "structural_evidence": [_write_unit(structural_dir, unit_id, f"{object_kind.title()} anchored at {sheet.title}!{cell}")],
                    "visual_evidence": [],
                    "risk_signals": [object_kind] + (["hidden-content"] if not visible or row in sheet_hidden_rows or column in sheet_hidden_columns else []),
                    "object_ids": [],
                }
                units.append(candidate)
                return candidate

            for image_index, image in enumerate(getattr(sheet, "_images", []), start=1):
                object_id = locator_id("xlsx", "image", f"{sheet_id}-{image_index}")
                anchor_row, anchor_column = object_anchor(image)
                object_in_scope = include_hidden or (visible and anchor_row not in sheet_hidden_rows and anchor_column not in sheet_hidden_columns)
                owner = owner_for(anchor_row, anchor_column, "image") if object_in_scope else None
                saved = _save_asset(assets_dir, object_id, f".{getattr(image, 'format', 'png')}", image._data())
                objects.append({"object_id": object_id, "locator_id": owner["locator_id"] if owner else None, "kind": "image", "meaningful": True, "visible": visible and anchor_row not in sheet_hidden_rows and anchor_column not in sheet_hidden_columns, "in_scope": object_in_scope, "anchor": f"{get_column_letter(anchor_column)}{anchor_row}", **saved})
                if objects[-1]["in_scope"]:
                    assert owner is not None
                    owner["object_ids"].append(object_id)
            for chart_index, chart in enumerate(getattr(sheet, "_charts", []), start=1):
                object_id = locator_id("xlsx", "chart", f"{sheet_id}-{chart_index}")
                anchor_row, anchor_column = object_anchor(chart)
                object_in_scope = include_hidden or (visible and anchor_row not in sheet_hidden_rows and anchor_column not in sheet_hidden_columns)
                owner = owner_for(anchor_row, anchor_column, "chart") if object_in_scope else None
                objects.append({"object_id": object_id, "locator_id": owner["locator_id"] if owner else None, "kind": "chart", "meaningful": True, "visible": visible and anchor_row not in sheet_hidden_rows and anchor_column not in sheet_hidden_columns, "in_scope": object_in_scope, "anchor": f"{get_column_letter(anchor_column)}{anchor_row}", "title": str(getattr(chart, "title", ""))})
                if objects[-1]["in_scope"]:
                    assert owner is not None
                    owner["object_ids"].append(object_id)
        return {
            "source_units": units,
            "object_inventory": objects,
            "hidden_inventory": {"sheets": hidden_sheets, "rows": hidden_rows, "columns": hidden_columns},
            "review_metadata": {"cell_comments": comment_count, "included": include_review_metadata},
        }
    finally:
        workbook.close()
        values_workbook.close()


def extract_xls(source: Path, work_dir: Path, include_hidden: bool, include_review_metadata: bool) -> dict[str, Any]:
    import xlrd
    from openpyxl.utils import get_column_letter

    book = xlrd.open_workbook(str(source), on_demand=True, formatting_info=True)
    structural_dir = work_dir / "structural"
    structural_dir.mkdir(parents=True, exist_ok=True)
    units: list[dict[str, Any]] = []
    hidden_sheets: list[str] = []
    hidden_rows: dict[str, list[int]] = {}
    hidden_columns: dict[str, list[str]] = {}
    order = 0
    for sheet_index, sheet in enumerate(book.sheets(), start=1):
        sheet_hidden = bool(getattr(sheet, "visibility", 0))
        if sheet_hidden:
            hidden_sheets.append(sheet.name)
        if sheet_hidden and not include_hidden:
            continue
        sheet_hidden_rows = {int(index) for index, info in getattr(sheet, "rowinfo_map", {}).items() if getattr(info, "hidden", 0)}
        sheet_hidden_columns = {int(index) for index, info in getattr(sheet, "colinfo_map", {}).items() if getattr(info, "hidden", 0)}
        if sheet_hidden_rows:
            hidden_rows[sheet.name] = sorted(index + 1 for index in sheet_hidden_rows)
        if sheet_hidden_columns:
            hidden_columns[sheet.name] = [get_column_letter(index + 1) for index in sorted(sheet_hidden_columns)]
        for row_start in range(0, max(1, sheet.nrows), 100):
            row_end = min(sheet.nrows, row_start + 100)
            for col_start in range(0, max(1, sheet.ncols), 12):
                col_end = min(sheet.ncols, col_start + 12)
                entries: list[str] = []
                contains_hidden = bool(
                    set(range(row_start, row_end)).intersection(sheet_hidden_rows)
                    or set(range(col_start, col_end)).intersection(sheet_hidden_columns)
                )
                for row in range(row_start, row_end):
                    for col in range(col_start, col_end):
                        if not include_hidden and (row in sheet_hidden_rows or col in sheet_hidden_columns):
                            continue
                        value = sheet.cell_value(row, col)
                        if value in (None, ""):
                            continue
                        entries.append(f"Cell: {get_column_letter(col + 1)}{row + 1} | Displayed value: {value}")
                if not entries:
                    continue
                order += 1
                range_a1 = f"{get_column_letter(col_start + 1)}{row_start + 1}:{get_column_letter(max(col_start + 1, col_end))}{max(row_start + 1, row_end)}"
                unit_id = locator_id("xls", "range", f"{sheet_index}-{range_a1}")
                units.append(
                    {
                        "locator_id": unit_id,
                        "order": order,
                        "in_scope": True,
                        "locator": {"format": "xls", "kind": "range", "sheet_name": sheet.name, "sheet_id": sheet_index, "range": range_a1, "visibility": "hidden" if sheet_hidden else "mixed" if contains_hidden else "visible"},
                        "label": f"{sheet.name}!{range_a1}",
                        "structural_evidence": [_write_unit(structural_dir, unit_id, "\n".join(entries))],
                        "visual_evidence": [],
                        "risk_signals": ["legacy-values-only"] + (["hidden-content"] if sheet_hidden or (include_hidden and contains_hidden) else []),
                        "object_ids": [],
                    }
                )
    book.release_resources()
    return {
        "source_units": units,
        "object_inventory": [],
        "hidden_inventory": {"sheets": hidden_sheets, "rows": hidden_rows, "columns": hidden_columns},
        "limitations": ["XLS structural extraction preserves displayed values but not formula text or drawing fidelity."],
    }


def extract_office(source: Path, document_format: str, work_dir: Path, include_hidden: bool = False, include_review_metadata: bool = False) -> dict[str, Any]:
    extractors = {
        "docx": extract_docx,
        "pptx": extract_pptx,
        "xlsx": extract_xlsx,
        "xls": extract_xls,
    }
    payload = extractors[document_format](source, work_dir, include_hidden, include_review_metadata)
    write_json(work_dir / "structural" / "index.json", {"schema_version": 1, "source_sha256": sha256_file(source), **payload})
    return payload
