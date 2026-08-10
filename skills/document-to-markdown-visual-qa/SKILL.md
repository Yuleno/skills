---
name: document-to-markdown-visual-qa
description: Convert PDF, DOCX, PPTX, XLSX, and XLS documents to evidence-backed Reviewed Markdown plus text-complete Agent Markdown, with immutable MarkItDown baselines, format-native structural extraction, rendered visual review, parallel workers, resumable manifests, and deterministic QA. Use when Codex or Claude Code must preserve figures, tables, formulas, code, slides, speaker notes, workbook formulas/values, or other document structure; visually audit conversion fidelity; or create Markdown usable by agents without vision.
---

# Document to Markdown Visual QA

Produce `document.reviewed.md` for human and vision-capable reading and `document.agent.md` for agents that cannot inspect images. Treat the Source Document, Structural Evidence, and Visual Evidence as authority; treat parser output as a candidate. Preserve existing PDF schema-v1 artifacts and caches.

Resolve this skill folder as `SKILL_DIR` and invoke every bundled script by its absolute path. The commands below are abbreviated as if the working directory were `SKILL_DIR`.

## 1. Confirm the visual boundary

Pause before rendering for a remote model or dispatching Visual Workers. Ask the user to select:

1. native image inspection, a named visual MCP/tool, or no visual route;
2. whether that route may receive the document;
3. the worker limit.

Record `visual_route` as `native`, `mcp:<tool-name>`, or `none`. Default to 8 workers. For a large batch, ask whether to raise the limit, capped at 16 unless the user explicitly overrides the workflow. A `none` route caps the final status at `Needs Review`.

Completion criterion: the route, upload boundary, and concurrency limit are explicit.

## 2. Preflight structure and rendering

Run:

```powershell
python scripts/preflight.py --input "<source>" --backend auto
```

For Office formats, read [format-adapters.md](references/format-adapters.md). `auto` probes Microsoft Office, WPS, then LibreOffice with a real local open/export check. Installation discovery alone is insufficient. Do not use WPS online conversion unless the user separately authorizes upload and credentials. Report missing dependencies; never install them without permission.

Read `dependency_python` from the preflight JSON and set `$Doc2MdPython` to that exact executable for subsequent scripts. Preflight probes the current interpreter, `DOC2MD_PYTHON`, Windows `py` installations, PATH, and common install locations by real imports. When `prepare_document.py` starts under an interpreter missing MarkItDown or a format adapter, it automatically hands off to a discovered compatible Python. Prefer `--dependency-python <path>` or `DOC2MD_PYTHON` only when the user wants an explicit override.

Proceed in structural-only mode only when the user accepts the degraded route.

Completion criterion: `ready: true`, or `structural_ready: true` plus explicit acceptance of `Needs Review` visual coverage.

## 3. Prepare the immutable baseline

Run:

```powershell
& $Doc2MdPython scripts/prepare_document.py "<source>"
```

Use `--include-hidden` or `--include-review-metadata` only when requested. Speaker notes are the default Agent Markdown exception and do not require either flag. This creates an immutable `document.raw.md`, scope-filtered initial Reviewed and Agent Markdown, a source-hash work directory, native Structural Evidence, and an object inventory. Office formats use schema v2; existing PDF preparation remains schema v1 through the compatibility path.

Keep MarkItDown output unchanged. Generate optional parser candidates only under the work directory.

Completion criterion: the manifest source hash matches and every in-scope native Source Unit has Structural Evidence.

## 4. Render and partition evidence

For PDF v1, keep using `render_pdf.py`, `extract_pdf_images.py`, and `extract_pdf_text.py`. For Office v2, run:

```powershell
& $Doc2MdPython scripts/render_document.py "<source>" --manifest "<manifest.json>" --output-dir "<work>/visual-evidence" --backend auto
& $Doc2MdPython scripts/build_review_units.py --manifest "<manifest.json>" --visual-route native --max-workers 8
```

Read [schema-v2.md](references/schema-v2.md) before coordinating Office units. Partition by format-native identity: DOCX blocks, PPTX slides, workbook ranges, or PDF pages. Prefer document-level parallelism for batches. Keep each source unit uniquely owned; allow one adjacent context unit.

Completion criterion: every in-scope source unit has exactly one owner and every visual route unit has readable Structural and Visual Evidence.

## 5. Dispatch Visual Workers

Read [worker-contract.md](references/worker-contract.md). Give each worker only its unit, manifest/baseline paths, explicit evidence paths, selected route, and contract. Do not rely on inherited attachments.

Workers write one unique JSON result and never edit shared Markdown, manifests, assets, or object inventories. Retry transient or invalid results at most twice, then mark the unit `Needs Review`. Probe one MCP call before parallel dispatch and reduce concurrency only when the backend demonstrates a lower safe bound.

Completion criterion: every unit has one schema-valid `reviewed`, `needs-review`, or `failed` result.

## 6. Merge Reviewed and Agent Markdown

Let one Review Coordinator exclusively merge. Read [fidelity-rules.md](references/fidelity-rules.md) and, for meaningful visuals, [agent-markdown-contract.md](references/agent-markdown-contract.md).

Apply only Evidence-Backed Revisions. Preserve meaning, hierarchy, reading order, captions, cross-references, formulas, code, notes policy, and meaningful visuals. Remove physical layout noise. Record ambiguity as an Evidence Gap.

After Reviewed Markdown and the reviewed object inventory are final, update the inventory's `reviewed_sha256` and run:

```powershell
& $Doc2MdPython scripts/derive_agent_markdown.py --reviewed "<document.reviewed.md>" --objects "<agent-objects.json>" --output "<document.agent.md>"
```

Agent Markdown must derive from Reviewed Markdown and registered evidence, not from a second freeform conversion.

Completion criterion: all revisions are accounted for, every meaningful visual is anchored, and every in-scope object has one Agent Representation or explicit Evidence Gap.

## 7. Validate and independently review

Run:

```powershell
& $Doc2MdPython scripts/validate_worker_results.py --units "<units.json>" --results-dir "<results>"
& $Doc2MdPython scripts/validate_output.py --manifest "<manifest.json>" --reviewed "<document.reviewed.md>" --agent "<document.agent.md>" --results-dir "<results>"
```

The first output validation remains `Needs Review` until a fresh read-only reviewer that did not create or merge revisions inspects both artifacts. It must inspect every source unit at low detail, risky/changed evidence at high detail, and verify that Agent Representations convey the source without vision. Record its response as `<work>/independent-review.json`, apply supported fixes, and rerun validation with `--independent-review`.

Completion criterion: deterministic validation is clean and neither artifact has an unaccounted independent finding.

## 8. Assign final status

- `Passed`: Reviewed and Agent statuses both pass, required source/object coverage is complete, independent review is complete, and no Evidence Gaps remain.
- `Needs Review`: usable artifacts exist, but either artifact has an Evidence Gap or the selected route cannot prove fidelity.
- `Failed`: baseline, ownership, merge integrity, or required validation cannot complete.

Deliver `document.raw.md`, `document.reviewed.md`, `document.agent.md`, `document.qa.md`, `document.qa.json`, `document.manifest.json`, and `assets/`. Preserve hash-keyed work files for resume; remove them only when explicitly requested.
