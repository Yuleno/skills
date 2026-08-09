from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path


def module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def python_has_module(executable: Path, name: str) -> bool:
    if not executable.is_file():
        return False
    probe = subprocess.run(
        [str(executable), "-c", f"import {name}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return probe.returncode == 0


def working_pdftoppm() -> str | None:
    executable = shutil.which("pdftoppm")
    if not executable:
        return None
    probe = subprocess.run(
        [executable, "-v"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return executable if probe.returncode == 0 else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Check PDF-to-Markdown deterministic dependencies.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--renderer-python", type=Path)
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    modules = {
        "markitdown": module_available("markitdown"),
        "pypdf": module_available("pypdf"),
        "pdfplumber": module_available("pdfplumber"),
        "pymupdf": module_available("fitz"),
        "pypdfium2": module_available("pypdfium2"),
        "docling_optional": module_available("docling"),
    }
    external_renderer = None
    if args.renderer_python:
        candidate = args.renderer_python.expanduser().resolve()
        if python_has_module(candidate, "fitz"):
            external_renderer = f"pymupdf:{candidate}"
        elif python_has_module(candidate, "pypdfium2"):
            external_renderer = f"pypdfium2:{candidate}"
    pdftoppm = working_pdftoppm()
    renderer = (
        "pymupdf"
        if modules["pymupdf"]
        else "pypdfium2"
        if modules["pypdfium2"]
        else external_renderer or (f"pdftoppm:{pdftoppm}" if pdftoppm else None)
    )
    missing = [name for name in ("markitdown", "pypdf", "pdfplumber") if not modules[name]]
    if renderer is None:
        missing.append("pymupdf-or-pypdfium2-or-pdftoppm")

    result = {
        "schema_version": 1,
        "python": sys.executable,
        "input": str(source),
        "input_exists": source.is_file(),
        "input_is_pdf": source.suffix.lower() == ".pdf",
        "modules": modules,
        "renderer": renderer,
        "missing_required": missing,
    }
    result["ready"] = result["input_exists"] and result["input_is_pdf"] and not missing
    # ASCII-escaped JSON remains machine-readable on Windows terminals whose
    # active code page does not match Python's UTF-8 stdout encoding.
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
