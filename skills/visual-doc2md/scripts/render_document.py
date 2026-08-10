from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from common import detect_format, in_scope_units, read_json, sha256_file, write_json


OFFICE_PROGIDS = {
    "microsoft-office": {"docx": "Word.Application", "pptx": "PowerPoint.Application", "xlsx": "Excel.Application", "xls": "Excel.Application"},
    "wps": {"docx": "KWPS.Application", "pptx": "KWPP.Application", "xlsx": "KET.Application", "xls": "KET.Application"},
}


def _natural(path: Path) -> tuple[Any, ...]:
    return tuple(int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name))


def _render_pdf(pdf: Path, output_dir: Path, dpi: int) -> list[dict[str, Any]]:
    command = [sys.executable, str(Path(__file__).with_name("render_pdf.py")), str(pdf), "--output-dir", str(output_dir), "--dpi", str(dpi)]
    subprocess.run(command, check=True)
    return read_json(output_dir / "render-index.json")["pages"]


def _dispatch(progid: str) -> Any:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    return win32com.client.DispatchEx(progid)


def render_com(source: Path, document_format: str, output_dir: Path, backend: str, dpi: int, include_hidden: bool = False) -> dict[str, Any]:
    progid = OFFICE_PROGIDS[backend][document_format]
    app = None
    opened = None
    isolated_copy: tempfile.TemporaryDirectory[str] | None = None
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        app = _dispatch(progid)
        try:
            backend_version = str(app.Version)
        except Exception:
            backend_version = "unknown"
        try:
            app.Visible = False
        except Exception:
            pass
        try:
            app.DisplayAlerts = 0
        except Exception:
            pass
        try:
            app.AutomationSecurity = 3
        except Exception:
            pass

        if document_format == "docx":
            opened = app.Documents.Open(str(source), False, True, False)
            block_pages: list[int] = []
            blocks: list[tuple[int, int]] = []
            for paragraph in opened.Paragraphs:
                text = str(paragraph.Range.Text).replace("\r", "").replace("\x07", "").strip()
                if text:
                    blocks.append((int(paragraph.Range.Start), int(paragraph.Range.Information(1))))
            for table in opened.Tables:
                blocks.append((int(table.Range.Start), int(table.Range.Information(1))))
            block_pages = [page for _, page in sorted(blocks)]
            pdf = output_dir / "document.pdf"
            opened.ExportAsFixedFormat(str(pdf), 17)
            pages = _render_pdf(pdf, output_dir / "pages", dpi)
            return {"backend": backend, "backend_version": backend_version, "kind": "pages", "pages": pages, "block_pages": block_pages, "pdf": str(pdf)}

        if document_format == "pptx":
            opened = app.Presentations.Open(str(source), True, False, False)
            slide_dir = output_dir / "slides"
            slide_dir.mkdir(parents=True, exist_ok=True)
            opened.Export(str(slide_dir), "PNG", 1600, 900)
            exported = sorted(slide_dir.glob("*.PNG"), key=_natural) + sorted(slide_dir.glob("*.png"), key=_natural)
            records: list[dict[str, Any]] = []
            for index, path in enumerate(dict.fromkeys(exported), start=1):
                target = slide_dir / f"slide-{index:04d}.png"
                if path.resolve() != target.resolve():
                    path.replace(target)
                records.append({"slide_number": index, "path": str(target), "sha256": sha256_file(target)})
            if not records:
                raise RuntimeError("Presentation export produced no slide images")
            return {"backend": backend, "backend_version": backend_version, "kind": "slides", "slides": records}

        workbook_source = source
        if include_hidden:
            isolated_copy = tempfile.TemporaryDirectory(prefix="doc2md-workbook-")
            workbook_source = Path(isolated_copy.name) / source.name
            shutil.copy2(source, workbook_source)
        opened = app.Workbooks.Open(str(workbook_source), 0, True)
        sheets: list[dict[str, Any]] = []
        for index in range(1, int(opened.Worksheets.Count) + 1):
            sheet = opened.Worksheets.Item(index)
            visible = int(sheet.Visible) == -1
            if not visible and not include_hidden:
                continue
            if not visible:
                sheet.Visible = -1
            if include_hidden:
                sheet.Rows.Hidden = False
                sheet.Columns.Hidden = False
            sheet_root = output_dir / f"sheet-{index:04d}"
            sheet_root.mkdir(parents=True, exist_ok=True)
            pdf = sheet_root / "sheet.pdf"
            sheet.ExportAsFixedFormat(0, str(pdf), 0, True, False)
            pages = _render_pdf(pdf, sheet_root / "pages", dpi)
            sheets.append({"sheet_index": index, "sheet_name": str(sheet.Name), "visibility": "visible" if visible else "hidden-included", "pdf": str(pdf), "pages": pages})
        if not sheets:
            raise RuntimeError("Workbook export produced no visible sheet evidence")
        return {"backend": backend, "backend_version": backend_version, "kind": "sheets", "sheets": sheets}
    finally:
        if opened is not None:
            try:
                opened.Close(False)
            except Exception:
                pass
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        try:
            import pythoncom

            pythoncom.CoUninitialize()
        except Exception:
            pass
        if isolated_copy is not None:
            isolated_copy.cleanup()


def render_libreoffice(source: Path, document_format: str, output_dir: Path, dpi: int, include_hidden: bool = False) -> dict[str, Any]:
    executable = shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        raise RuntimeError("LibreOffice executable not found")
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="doc2md-lo-") as profile:
        profile_uri = Path(profile).resolve().as_uri()
        conversion_source = source
        if include_hidden and document_format == "xlsx":
            import openpyxl

            conversion_source = Path(profile) / source.name
            shutil.copy2(source, conversion_source)
            workbook = openpyxl.load_workbook(conversion_source, read_only=False)
            try:
                for sheet in workbook.worksheets:
                    sheet.sheet_state = "visible"
                    for dimension in sheet.row_dimensions.values():
                        dimension.hidden = False
                    for dimension in sheet.column_dimensions.values():
                        dimension.hidden = False
                workbook.save(conversion_source)
            finally:
                workbook.close()
        elif include_hidden and document_format == "xls":
            raise RuntimeError("LibreOffice hidden-sheet rendering is unavailable for legacy XLS; use Microsoft Office or WPS")
        subprocess.run(
            [executable, "--headless", f"-env:UserInstallation={profile_uri}", "--convert-to", "pdf", "--outdir", str(output_dir), str(conversion_source)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    pdf = output_dir / f"{source.stem}.pdf"
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise RuntimeError("LibreOffice conversion did not produce a readable PDF")
    pages = _render_pdf(pdf, output_dir / "pages", dpi)
    return {"backend": "libreoffice", "backend_version": "unknown", "kind": "pages", "pages": pages, "pdf": str(pdf), "mapping": "coarse"}


def backend_available(backend: str, document_format: str) -> bool:
    if backend == "libreoffice":
        return bool(shutil.which("soffice") or shutil.which("libreoffice"))
    if backend in OFFICE_PROGIDS:
        try:
            import win32com.client  # noqa: F401
            import winreg

            progid = OFFICE_PROGIDS[backend][document_format]
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid):
                return True
        except (ImportError, FileNotFoundError, OSError):
            return False
    return False


def render_selected(source: Path, document_format: str, output_dir: Path, requested: str, dpi: int, include_hidden: bool = False) -> tuple[str, dict[str, Any], list[dict[str, str]]]:
    candidates = ["microsoft-office", "wps", "libreoffice"] if requested == "auto" else [requested]
    attempts: list[dict[str, str]] = []
    for backend in candidates:
        if not backend_available(backend, document_format):
            attempts.append({"backend": backend, "status": "not-discovered"})
            continue
        try:
            rendered = render_libreoffice(source, document_format, output_dir, dpi, include_hidden) if backend == "libreoffice" else render_com(source, document_format, output_dir, backend, dpi, include_hidden)
            attempts.append({"backend": backend, "status": "passed"})
            return backend, rendered, attempts
        except Exception as exc:
            attempts.append({"backend": backend, "status": "failed", "reason": str(exc)[:1000]})
            if requested != "auto":
                raise
    raise RuntimeError(f"No Office render backend passed its export probe: {attempts}")


def attach_evidence(manifest: dict[str, Any], rendered: dict[str, Any]) -> None:
    units = manifest.get("source_units", [])
    if rendered["kind"] == "slides":
        images = {item["slide_number"]: item["path"] for item in rendered["slides"]}
        for unit in units:
            number = unit.get("locator", {}).get("slide_number")
            if number in images:
                unit["visual_evidence"] = [images[number]]
    elif rendered["kind"] == "sheets":
        images = {item["sheet_name"]: [page["path"] for page in item["pages"]] for item in rendered["sheets"]}
        for unit in units:
            unit["visual_evidence"] = images.get(unit.get("locator", {}).get("sheet_name"), [])
    else:
        all_pages = [page["path"] for page in rendered.get("pages", [])]
        block_pages = rendered.get("block_pages", [])
        for index, unit in enumerate(units):
            if index < len(block_pages) and 1 <= block_pages[index] <= len(all_pages):
                unit["locator"]["render_page"] = block_pages[index]
                unit["visual_evidence"] = [all_pages[block_pages[index] - 1]]
            else:
                unit["visual_evidence"] = all_pages
                unit.setdefault("risk_signals", []).append("coarse-visual-mapping")


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Office documents to local visual evidence with a verified backend.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--backend", choices=("auto", "microsoft-office", "wps", "libreoffice", "none"), default="auto")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"Document not found: {source}")
    document_format = detect_format(source)
    if document_format == "pdf":
        return subprocess.run([sys.executable, str(Path(__file__).with_name("render_pdf.py")), str(source), "--output-dir", str(args.output_dir.resolve()), "--dpi", str(args.dpi)], check=False).returncode
    if args.backend == "none":
        raise SystemExit("Structural-only mode produces no visual evidence")
    output_dir = args.output_dir.expanduser().resolve()
    manifest: dict[str, Any] | None = None
    if args.manifest and not args.probe:
        manifest = read_json(args.manifest.expanduser().resolve())
        if manifest.get("source", {}).get("sha256") != sha256_file(source):
            raise SystemExit("Source hash does not match manifest")
    include_hidden = bool(manifest and manifest.get("scope", {}).get("hidden"))
    backend, rendered, attempts = render_selected(source, document_format, output_dir, args.backend, args.dpi, include_hidden)
    rendered["attempts"] = attempts
    rendered.update({"schema_version": 2, "source": str(source), "source_sha256": sha256_file(source), "format": document_format, "dpi": args.dpi})
    rendered["cache_key"] = hashlib.sha256(
        f"{rendered['source_sha256']}:{backend}:{rendered.get('backend_version')}:{args.dpi}".encode("utf-8")
    ).hexdigest()[:16]
    index_path = output_dir / "render-index.json"
    write_json(index_path, rendered)
    if args.manifest and not args.probe:
        manifest_path = args.manifest.expanduser().resolve()
        assert manifest is not None
        attach_evidence(manifest, rendered)
        manifest["render"] = {"backend": backend, "index": str(index_path), "dpi": args.dpi}
        scoped = in_scope_units(manifest)
        manifest["review"] = {
            "visual_route": "native",
            "visual_coverage": "complete" if scoped and all(unit.get("visual_evidence") for unit in scoped) else "partial",
        }
        write_json(manifest_path, manifest)
    print(str(index_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
