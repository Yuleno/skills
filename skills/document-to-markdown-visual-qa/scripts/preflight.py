from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import detect_format


def module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def python_has_module(executable: Path, name: str) -> bool:
    if not executable.is_file():
        return False
    probe = subprocess.run([str(executable), "-c", f"import {name}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return probe.returncode == 0


def working_pdftoppm() -> str | None:
    executable = shutil.which("pdftoppm")
    if not executable:
        return None
    probe = subprocess.run([executable, "-v"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return executable if probe.returncode == 0 else None


def pdf_renderer(modules: dict[str, bool], renderer_python: Path | None) -> str | None:
    external = None
    if renderer_python:
        candidate = renderer_python.expanduser().resolve()
        if python_has_module(candidate, "fitz"):
            external = f"pymupdf:{candidate}"
        elif python_has_module(candidate, "pypdfium2"):
            external = f"pypdfium2:{candidate}"
    pdftoppm = working_pdftoppm()
    return "pymupdf" if modules["pymupdf"] else "pypdfium2" if modules["pypdfium2"] else external or (f"pdftoppm:{pdftoppm}" if pdftoppm else None)


def probe_office(source: Path, document_format: str, requested: str, timeout: int) -> tuple[str | None, list[dict[str, object]]]:
    from render_document import backend_available

    candidates = ["microsoft-office", "wps", "libreoffice"] if requested == "auto" else [requested]
    attempts: list[dict[str, object]] = []
    for backend in candidates:
        discovered = backend_available(backend, document_format)
        attempt: dict[str, object] = {"backend": backend, "discovered": discovered, "probe": "skipped"}
        if not discovered:
            attempts.append(attempt)
            continue
        with tempfile.TemporaryDirectory(prefix="doc2md-probe-") as directory:
            probe_source = Path(directory) / source.name
            shutil.copy2(source, probe_source)
            command = [
                sys.executable,
                str(Path(__file__).with_name("render_document.py")),
                str(probe_source),
                "--output-dir",
                directory,
                "--backend",
                backend,
                "--probe",
            ]
            try:
                completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
                index = Path(directory) / "render-index.json"
                passed = completed.returncode == 0 and index.is_file() and index.stat().st_size > 0
                attempt.update({"probe": "passed" if passed else "failed", "returncode": completed.returncode})
                if not passed:
                    attempt["reason"] = completed.stderr.strip()[-1000:]
            except subprocess.TimeoutExpired:
                passed = False
                attempt.update({"probe": "timeout", "reason": f"exceeded {timeout}s"})
        attempts.append(attempt)
        if passed:
            return backend, attempts
    return None, attempts


def main() -> int:
    parser = argparse.ArgumentParser(description="Check PDF/Office-to-Markdown dependencies and perform a real local render probe.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--renderer-python", type=Path)
    parser.add_argument("--backend", choices=("auto", "microsoft-office", "wps", "libreoffice", "none"), default="auto")
    parser.add_argument("--probe-timeout", type=int, default=90)
    parser.add_argument("--skip-render-probe", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    try:
        document_format = detect_format(source)
    except ValueError as exc:
        print(json.dumps({"schema_version": 2, "ready": False, "input": str(source), "error": str(exc)}, ensure_ascii=True, indent=2))
        return 2
    modules = {
        "markitdown": module_available("markitdown"),
        "pypdf": module_available("pypdf"),
        "pdfplumber": module_available("pdfplumber"),
        "pymupdf": module_available("fitz"),
        "pypdfium2": module_available("pypdfium2"),
        "python_docx": module_available("docx"),
        "python_pptx": module_available("pptx"),
        "openpyxl": module_available("openpyxl"),
        "xlrd": module_available("xlrd"),
        "pywin32": module_available("win32com"),
        "docling_optional": module_available("docling"),
    }
    required_by_format = {
        "pdf": ["markitdown", "pypdf", "pdfplumber"],
        "docx": ["markitdown", "python_docx"],
        "pptx": ["markitdown", "python_pptx"],
        "xlsx": ["markitdown", "openpyxl"],
        "xls": ["markitdown", "xlrd"],
    }
    missing = [name for name in required_by_format[document_format] if not modules[name]]
    renderer: str | None = None
    attempts: list[dict[str, object]] = []
    if document_format == "pdf":
        renderer = pdf_renderer(modules, args.renderer_python)
        if renderer is None:
            missing.append("pymupdf-or-pypdfium2-or-pdftoppm")
    elif args.backend != "none" and not args.skip_render_probe and source.is_file():
        renderer, attempts = probe_office(source, document_format, args.backend, args.probe_timeout)
    elif args.backend != "none":
        from render_document import backend_available

        candidates = ["microsoft-office", "wps", "libreoffice"] if args.backend == "auto" else [args.backend]
        renderer = next((candidate for candidate in candidates if backend_available(candidate, document_format)), None)

    result = {
        "schema_version": 1 if document_format == "pdf" else 2,
        "python": sys.executable,
        "input": str(source),
        "input_exists": source.is_file(),
        "format": document_format,
        "input_is_pdf": document_format == "pdf",
        "support_level": "experimental" if document_format == "xls" else "supported",
        "modules": modules,
        "renderer": renderer,
        "render_attempts": attempts,
        "structural_ready": source.is_file() and not missing,
        "visual_ready": renderer is not None,
        "missing_required": missing,
    }
    result["ready"] = result["structural_ready"] and result["visual_ready"]
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
