---
name: document-to-markdown-visual-qa
description: Convert born-digital PDFs to evidence-backed Markdown with immutable MarkItDown baselines, rendered-page visual review, parallel subagents, resumable manifests, and deterministic QA. Use when Codex or Claude Code must convert one or many PDFs to Markdown, preserve figures, tables, formulas, or code, audit conversion fidelity against page images, or repair weak MarkItDown output.
---

# Document to Markdown Visual QA

Produce one semantically faithful Markdown document for AI and human reading. Treat the source PDF and rendered pages as authority; treat every parser output as a candidate.

## 1. Run the visual preflight

Pause before rendering pages for a remote model or dispatching visual workers. Ask the user:

1. Can the current model inspect images directly?
2. If not, which visual MCP/tool is available?
3. May that route receive document pages, and may it be called concurrently?
4. What `max_workers` limit should apply, or should the harness choose its safe default?

Record `visual_route` as `native`, `mcp:<tool-name>`, or `none`. Proceed without visual review only when the user selects `none`; the final status must then be `Needs Review` unless every visual fidelity requirement is otherwise proven.

Completion criterion: the user has explicitly selected the route and upload/concurrency boundary for this run.

## 2. Check dependencies

Run:

```powershell
python scripts/preflight.py --input "<source.pdf>" [--renderer-python "<python-with-pymupdf>"]
```

Require MarkItDown, `pypdf`, and `pdfplumber` for the baseline. Require PyMuPDF, pypdfium2, or a working `pdftoppm` for rendering. The conversion and rendering interpreters may differ; when the harness supplies a renderer in another Python, pass that interpreter with `--renderer-python` and run `render_pdf.py` with it. Report missing dependencies and wait for installation permission; do not install them automatically. Keep Docling and other specialized parsers optional.

Completion criterion: the preflight returns `ready: true`, or the user accepts an explicitly degraded route.

## 3. Prepare the immutable baseline

Run with the Python interpreter that contains MarkItDown:

```powershell
python scripts/prepare_pdf.py "<source.pdf>"
```

This creates `document.raw.md`, an initial `document.reviewed.md`, a resumable manifest, and a hash-keyed work directory. Preserve `document.raw.md` unchanged. Generate parser candidates under the work directory when a specialized parser is available; never replace the baseline with a candidate.

Completion criterion: the manifest covers every source page and its source hash matches the PDF.

## 4. Render evidence and partition work

Render every page for the full run. For a smoke test, render selected pages first:

```powershell
python scripts/render_pdf.py "<source.pdf>" --output-dir "<work>/pages" --pages "6,19,32,44,58,60"
python scripts/extract_pdf_images.py "<source.pdf>" --output-dir "<work>/extracted-assets"
python scripts/extract_pdf_text.py "<source.pdf>" --manifest "<manifest.json>"
python scripts/build_review_units.py --manifest "<manifest.json>" --visual-route native --pages "6,19,32,44,58,60"
```

Prefer document-level parallelism for multiple PDFs. Split large PDFs into 6-12 owned pages per Review Unit. Give each unit at most one preceding and following context page. A worker may read context pages but owns only its listed pages.

Completion criterion: every required page has a readable image and page-text file, embedded image extraction is indexed, and every page has exactly one owning Review Unit.

## 5. Dispatch visual workers

Read [worker-contract.md](references/worker-contract.md) before dispatching. Give each worker only its unit JSON, baseline/manifest paths, page-image paths, selected Visual Route, and the contract. Do not rely on inherited chat attachments. Use as many workers as allowed by the user, harness, and visual backend; never exceed any of those limits.

Workers return one uniquely named JSON result and do not edit `document.reviewed.md`, shared assets, manifests, or another worker's files. Retry transient or invalid worker results at most twice, then mark the unit `Needs Review` and continue.

For an MCP route, probe one call first. Reduce concurrency when the server serializes work, rate-limits, or cannot safely serve parallel calls.

Completion criterion: every unit has one schema-valid result with `reviewed`, `needs-review`, or `failed` status.

## 6. Merge semantically

Read [fidelity-rules.md](references/fidelity-rules.md) before merging. Let the Review Coordinator alone update `document.reviewed.md` and `assets/`.

Apply only evidence-backed revisions. Preserve source meaning, hierarchy, reading order, captions, cross-references, formulas, code, and meaningful visuals. Remove physical-layout noise such as hard line wrapping, repeated headers/footers, standalone page numbers, and decorative whitespace. Use page-source comments without splitting a paragraph.

Resolve parser disagreement from extractable source content and rendered pages. Record unresolved ambiguity as an Evidence Gap instead of guessing.

Completion criterion: all owned pages are merged once, page order is monotonic, and every worker revision or Evidence Gap is accounted for.

## 7. Validate and independently review

Validate worker coverage, then validate the merged Markdown:

```powershell
python scripts/validate_worker_results.py --units "<units.json>" --results-dir "<work>/review-units/results"
python scripts/validate_output.py --manifest "<manifest.json>" --reviewed "<document.reviewed.md>" --results-dir "<work>/review-units/results"
```

The first output validation will remain `Needs Review` until an independent review is recorded. After deterministic checks, dispatch one read-only final reviewer that did not create or merge revisions. It must inspect all pages at low detail and changed/risky pages at high detail, then return findings without editing files. The Coordinator records that response as `<work>/independent-review.json`, applies supported fixes, and reruns both validators with:

```powershell
python scripts/validate_output.py --manifest "<manifest.json>" --reviewed "<document.reviewed.md>" --results-dir "<work>/review-units/results" --independent-review "<work>/independent-review.json"
```

Completion criterion: deterministic validation is clean and the independent reviewer has no unaccounted finding.

## 8. Assign final status

- `Passed`: 100% page and Review Unit coverage, valid structure and links, no repeated page furniture, every meaningful figure/table/formula/code item represented, independent review complete, and zero Evidence Gaps.
- `Needs Review`: usable reviewed Markdown exists, but one or more explicit Evidence Gaps remain or the selected route cannot prove visual fidelity.
- `Failed`: the baseline, page coverage, merge integrity, or required validation cannot be completed.

Deliver `document.raw.md`, `document.reviewed.md`, `document.qa.md`, `document.qa.json`, `document.manifest.json`, and `assets/`. Preserve hash-keyed work files for resume; remove them only when the user explicitly requests cleanup.
