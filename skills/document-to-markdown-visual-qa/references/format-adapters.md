# Format Adapters

Read only the section for the active source format.

## Common boundary

Every adapter emits an immutable MarkItDown baseline, native Structural Evidence, format-aware Source Locators, an object inventory, Visual Evidence paths when rendering succeeds, and explicit limitations. Source-native evidence and renders remain authoritative over parser output.

Use the preflight `dependency_python` for structural extraction. Interpreter discovery validates imports in each candidate rather than assuming the agent's active Python owns system-installed packages. `DOC2MD_PYTHON` and `--dependency-python` are explicit overrides; `prepare_document.py` otherwise performs the same discovery and hands off automatically.

Run `preflight.py` with `--backend auto|microsoft-office|wps|libreoffice|none`. In `auto`, try Microsoft Office, WPS, then LibreOffice. Treat installation discovery as a candidate only. Enable a backend only after a copied input opens, exports, and produces non-empty readable evidence. Keep WPS online conversion outside the default route because it uploads content and requires credentials.

Use structural-only mode when no renderer passes. Produce artifacts, record the missing visual proof, and cap the final status at `Needs Review`.

## DOCX

- Use main-story paragraphs and tables as stable blocks; use rendered pages only as evidence.
- Preserve headings, lists, tables, images, equations, footnotes/endnotes, and cross-references.
- Render the normal final view. Inventory comments, tracked deletions, and other review metadata; include them only when `scope.review_metadata` is true.
- Map blocks to render pages when the backend exposes page information. Mark coarse mappings as risk signals.

## PPTX

- Use persistent slide identity and shape IDs. Preserve source reading order, titles, tables, charts, images, and diagrams.
- Keep speaker notes in the manifest and Agent Markdown with an explicit notes label.
- Inventory hidden slides. Exclude them from normal scope unless `scope.hidden` is true.
- Prefer one image per slide; a PDF page is an acceptable fallback when slide identity remains mapped.

## XLSX

- Use sheet ID/name plus A1 range. Partition large used ranges into bounded row and column bands; retain adjacent context for wide tables.
- Read formulas and cached/displayed values separately. Preserve both and label unavailable cached values. Never treat recalculation as original evidence.
- Preserve merged cells, number formats that carry meaning, tables, charts, images, comments/notes, print areas, and freeze/filter context.
- Inventory hidden sheets/rows/columns and exclude them by default.

## XLS

Treat XLS as experimental until a real-document visual run passes. With `xlrd` alone, preserve displayed values and disclose that formula text and drawing fidelity are unavailable. When a probed Office renderer is available, render the original and optionally convert an isolated copy to XLSX for additional Structural Evidence; never replace or save the source.

## Legacy DOC and PPT

Do not claim direct `.doc` or `.ppt` support, and do not attempt automatic legacy conversion: the helper and regression fixtures do not yet exist. A user may manually convert an isolated copy with a trusted Office application and submit the resulting DOCX/PPTX as a new input; record the legacy source hash and conversion provenance when supplied. Otherwise report the route as unavailable.

## Concurrency

- Default structural extraction and native visual review to 8 workers, capped at 16 without an explicit workflow override.
- When a large batch would benefit, ask whether to raise the current value up to 16.
- Serialize jobs within one Microsoft Office or WPS component; allow Word, PowerPoint, and Excel components to each run one job concurrently.
- Give each LibreOffice job an isolated user profile and default its rendering concurrency to 2.
- Keep rendering limits separate from downstream Visual Worker limits.
