from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from common import parse_pages, sha256_file, write_json


def render_with_pymupdf(source: Path, output_dir: Path, pages: list[int], dpi: int) -> list[dict[str, object]]:
    import fitz

    document = fitz.open(source)
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)
    rendered: list[dict[str, object]] = []
    try:
        for number in pages:
            output = output_dir / f"page-{number:04d}.png"
            page = document.load_page(number - 1)
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            pixmap.save(output)
            rendered.append({"page": number, "path": str(output), "sha256": sha256_file(output)})
    finally:
        document.close()
    return rendered


def render_with_pypdfium2(source: Path, output_dir: Path, pages: list[int], dpi: int) -> list[dict[str, object]]:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(source))
    scale = dpi / 72.0
    rendered: list[dict[str, object]] = []
    try:
        for number in pages:
            output = output_dir / f"page-{number:04d}.png"
            page = document[number - 1]
            try:
                bitmap = page.render(scale=scale)
                try:
                    bitmap.to_pil().save(output)
                finally:
                    bitmap.close()
            finally:
                page.close()
            rendered.append({"page": number, "path": str(output), "sha256": sha256_file(output)})
    finally:
        document.close()
    return rendered


def render_with_pdftoppm(source: Path, output_dir: Path, pages: list[int], dpi: int) -> list[dict[str, object]]:
    executable = shutil.which("pdftoppm")
    if not executable:
        raise RuntimeError("Neither PyMuPDF nor pdftoppm is available")
    rendered: list[dict[str, object]] = []
    for number in pages:
        prefix = output_dir / f"page-{number:04d}"
        subprocess.run(
            [executable, "-f", str(number), "-l", str(number), "-r", str(dpi), "-png", "-singlefile", str(source), str(prefix)],
            check=True,
        )
        output = prefix.with_suffix(".png")
        rendered.append({"page": number, "path": str(output), "sha256": sha256_file(output)})
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description="Render selected PDF pages to deterministic PNG paths.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--pages")
    parser.add_argument("--dpi", type=int, default=150)
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"PDF not found: {source}")
    if args.dpi < 72 or args.dpi > 400:
        raise SystemExit("--dpi must be between 72 and 400")

    try:
        import fitz  # noqa: F401
        import fitz as _fitz

        with _fitz.open(source) as document:
            page_count = document.page_count
        backend = "pymupdf"
    except ImportError:
        try:
            import pypdfium2 as pdfium

            document = pdfium.PdfDocument(str(source))
            try:
                page_count = len(document)
            finally:
                document.close()
            backend = "pypdfium2"
        except ImportError:
            from pypdf import PdfReader

            page_count = len(PdfReader(str(source)).pages)
            backend = "pdftoppm"

    pages = parse_pages(args.pages, page_count)
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if backend == "pymupdf":
        rendered = render_with_pymupdf(source, output_dir, pages, args.dpi)
    elif backend == "pypdfium2":
        rendered = render_with_pypdfium2(source, output_dir, pages, args.dpi)
    else:
        rendered = render_with_pdftoppm(source, output_dir, pages, args.dpi)
    write_json(
        output_dir / "render-index.json",
        {"schema_version": 1, "source": str(source), "backend": backend, "dpi": args.dpi, "pages": rendered},
    )
    print(str(output_dir / "render-index.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
