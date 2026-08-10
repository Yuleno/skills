from __future__ import annotations

import base64
from pathlib import Path


PNG_1X1 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def create_docx(path: Path, image_path: Path) -> None:
    from docx import Document
    from docx.shared import Inches

    document = Document()
    document.add_heading("Synthetic document", level=1)
    document.add_paragraph("A paragraph with a source-grounded statement.")
    document.add_paragraph("First item", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Coverage"
    table.cell(1, 1).text = "100%"
    document.add_picture(str(image_path), width=Inches(0.25))
    document.add_paragraph("Figure 1. One-pixel fixture image.")
    document.save(path)


def create_pptx(path: Path, image_path: Path) -> None:
    from pptx import Presentation
    from pptx.chart.data import ChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "Synthetic deck"
    slide.shapes.add_picture(str(image_path), Inches(1), Inches(1.5), width=Inches(1))
    slide.notes_slide.notes_text_frame.text = "Speaker note retained for Agent Markdown."
    second = presentation.slides.add_slide(presentation.slide_layouts[5])
    second.shapes.title.text = "Chart and table"
    data = ChartData()
    data.categories = ["A", "B"]
    data.add_series("Series 1", (1, 2))
    second.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.2), Inches(4), Inches(3), data)
    table = second.shapes.add_table(2, 2, Inches(5), Inches(1.2), Inches(3), Inches(1.5)).table
    table.cell(0, 0).text = "Label"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "A"
    table.cell(1, 1).text = "1"
    second._element.set("show", "0")
    presentation.save(path)


def create_xlsx(path: Path, image_path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.drawing.image import Image

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Visible Data"
    sheet.append(["Item", "Input", "Derived", "Rate"] + [f"Wide {index}" for index in range(1, 14)])
    for row in range(2, 8):
        sheet.cell(row, 1, f"Item {row - 1}")
        sheet.cell(row, 2, row)
        sheet.cell(row, 3, f"=B{row}*2")
        sheet.cell(row, 4, row / 100).number_format = "0.0%"
    sheet.merge_cells("A9:B9")
    sheet["A9"] = "Merged label"
    sheet.row_dimensions[7].hidden = True
    sheet.column_dimensions["Q"].hidden = True
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=7), titles_from_data=True)
    sheet.add_chart(chart, "F10")
    sheet.add_image(Image(str(image_path)), "J10")
    hidden = workbook.create_sheet("Hidden Inputs")
    hidden["A1"] = "Hidden by default"
    hidden.sheet_state = "hidden"
    workbook.save(path)


def create_all(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = output_dir / "fixture.png"
    image_path.write_bytes(PNG_1X1)
    create_docx(output_dir / "fixture.docx", image_path)
    create_pptx(output_dir / "fixture.pptx", image_path)
    create_xlsx(output_dir / "fixture.xlsx", image_path)


def create_xls_with_office(output_dir: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    workbook = None
    try:
        app = win32com.client.DispatchEx("Excel.Application")
        app.Visible = False
        app.DisplayAlerts = False
        workbook = app.Workbooks.Open(str((output_dir / "fixture.xlsx").resolve()), 0, True)
        workbook.SaveAs(str((output_dir / "fixture.xls").resolve()), 56)
    finally:
        if workbook is not None:
            workbook.Close(False)
        if app is not None:
            app.Quit()
        pythoncom.CoUninitialize()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--with-xls", action="store_true")
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    create_all(output_dir)
    if args.with_xls:
        create_xls_with_office(output_dir)
