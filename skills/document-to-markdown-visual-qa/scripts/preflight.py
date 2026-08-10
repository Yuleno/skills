from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import detect_format
from python_runtime import discover_python_candidates, probe_imports, select_python_runtime


MODULE_IMPORTS = {
    "markitdown": "markitdown",
    "pypdf": "pypdf",
    "pdfplumber": "pdfplumber",
    "pymupdf": "fitz",
    "pypdfium2": "pypdfium2",
    "python_docx": "docx",
    "python_pptx": "pptx",
    "openpyxl": "openpyxl",
    "xlrd": "xlrd",
    "pywin32": "win32com",
    "docling_optional": "docling",
}


REQUIRED_BY_FORMAT = {
    "pdf": ["markitdown", "pypdf", "pdfplumber"],
    "docx": ["markitdown", "python_docx"],
    "pptx": ["markitdown", "python_pptx"],
    "xlsx": ["markitdown", "openpyxl"],
    "xls": ["markitdown", "xlrd"],
}


def python_has_module(executable: Path, name: str) -> bool:
    return probe_imports(executable, [name]).get(name, False)


def module_matrix(executable: Path) -> dict[str, bool]:
    probed = probe_imports(executable, MODULE_IMPORTS.values())
    return {label: probed.get(import_name, False) for label, import_name in MODULE_IMPORTS.items()}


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


def backend_available_with_python(executable: Path, backend: str, document_format: str) -> bool:
    scripts_dir = Path(__file__).resolve().parent
    program = (
        "import sys;"
        f"sys.path.insert(0,{str(scripts_dir)!r});"
        "from render_document import backend_available;"
        f"raise SystemExit(0 if backend_available({backend!r},{document_format!r}) else 1)"
    )
    completed = subprocess.run([str(executable), "-c", program], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return completed.returncode == 0


def probe_office(source: Path, document_format: str, requested: str, timeout: int, python_executable: Path) -> tuple[str | None, list[dict[str, object]]]:

    candidates = ["microsoft-office", "wps", "libreoffice"] if requested == "auto" else [requested]
    attempts: list[dict[str, object]] = []
    for backend in candidates:
        discovered = backend_available_with_python(python_executable, backend, document_format)
        attempt: dict[str, object] = {"backend": backend, "discovered": discovered, "probe": "skipped"}
        if not discovered:
            attempts.append(attempt)
            continue
        with tempfile.TemporaryDirectory(prefix="doc2md-probe-") as directory:
            probe_source = Path(directory) / source.name
            shutil.copy2(source, probe_source)
            command = [
                str(python_executable),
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
    parser.add_argument("--dependency-python", type=Path, help="Preferred Python for MarkItDown and format-specific structural dependencies; DOC2MD_PYTHON is the environment equivalent")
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
    required_labels = REQUIRED_BY_FORMAT[document_format]
    dependency_python, candidate_reports = select_python_runtime(
        [MODULE_IMPORTS[label] for label in required_labels],
        args.dependency_python,
    )
    selected_python = dependency_python or Path(sys.executable).resolve()
    modules = module_matrix(selected_python)
    missing = [name for name in required_labels if not modules[name]]
    renderer: str | None = None
    attempts: list[dict[str, object]] = []
    if document_format == "pdf":
        renderer = pdf_renderer(modules, args.renderer_python or selected_python)
        if renderer is None:
            missing.append("pymupdf-or-pypdfium2-or-pdftoppm")
    elif args.backend != "none" and not args.skip_render_probe and source.is_file():
        renderer, attempts = probe_office(source, document_format, args.backend, args.probe_timeout, selected_python)
    elif args.backend != "none":
        candidates = ["microsoft-office", "wps", "libreoffice"] if args.backend == "auto" else [args.backend]
        renderer = next((candidate for candidate in candidates if backend_available_with_python(selected_python, candidate, document_format)), None)

    result = {
        "schema_version": 1 if document_format == "pdf" else 2,
        "python": sys.executable,
        "dependency_python": str(dependency_python) if dependency_python else None,
        "python_candidates": candidate_reports or discover_python_candidates(args.dependency_python),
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
