# Document-to-Markdown Fidelity

This context defines the language for converting source documents into Markdown that remains faithful for human review and text-only agent consumption.

## Language

**Source Document**:
The authoritative PDF or Office document whose visible and embedded content establishes correctness.
_Avoid_: Original Markdown, reference copy

**Baseline Markdown**:
The immutable first-pass Markdown produced by a deterministic converter before evidence-based review.
_Avoid_: Final Markdown, reviewed output

**Parser Candidate**:
An optional extraction result used to propose recoverable structure without overriding the Source Document or Baseline Markdown.
_Avoid_: Better source, authoritative parse

**Reviewed Markdown**:
Markdown whose content, hierarchy, relationships, and referenced assets have been checked against the Source Document for human and vision-capable agent reading.
_Avoid_: Polished Markdown, rewritten document

**Agent Markdown**:
A text-complete derivative of Reviewed Markdown that preserves the same visible semantic scope while representing every meaningful non-textual asset without requiring vision. PPTX speaker notes are the sole default Agent-only exception: include them in source-labelled blocks even though they are not part of normal slide view.
_Avoid_: Plain text, image-free copy

**Semantic Fidelity**:
Preservation of the Source Document's information, hierarchy, reading order, relationships, and traceability without reproducing layout noise.
_Avoid_: Pixel fidelity, verbatim layout

**Visual Evidence**:
A rendered page, slide, sheet region, or embedded asset used to verify or reconstruct content and structure.
_Avoid_: Screenshot guess, visual hint

**Structural Evidence**:
Source-native text, objects, formulas, relationships, and metadata recovered without interpreting rendered appearance.
_Avoid_: Parser truth, visual reconstruction

**Visible Semantic Scope**:
The content and relationships presented in the Source Document's normal reading, slideshow, or worksheet view, excluding hidden and review-only material unless explicitly requested. PPTX speaker notes remain outside Reviewed Markdown but enter Agent Markdown under the explicit default notes policy.
_Avoid_: Everything in the file, rendered pixels

**Format Adapter**:
The format-specific boundary that emits common evidence, source locators, and review units while preserving native document identity.
_Avoid_: Converter clone, Office pipeline

**Render Backend**:
A locally available document application or headless renderer that produces Visual Evidence after passing a real export probe.
_Avoid_: Installed office suite, executable path

**Evidence-Backed Revision**:
A change to Baseline Markdown supported by extractable content or Visual Evidence from the Source Document.
_Avoid_: Cleanup, creative correction

**Evidence Gap**:
Content or structure that cannot be recovered with sufficient confidence and remains explicitly reported rather than silently inferred.
_Avoid_: Model guess, minor issue

**Source Locator**:
A format-aware identity that traces converted content to its source page, content block, slide object, sheet range, or equivalent native unit.
_Avoid_: Page number, filename reference

**Review Coordinator**:
The harness agent that inventories documents, partitions independent work, assigns Visual Workers, and exclusively merges and validates final artifacts.
_Avoid_: Main model, conversion script

**Visual Worker**:
A bounded subagent that inspects assigned Visual Evidence and returns structured findings without editing shared final artifacts.
_Avoid_: OCR process, generic subagent

**Review Unit**:
A non-overlapping, format-native source range assigned to one Visual Worker with explicit evidence and output boundaries.
_Avoid_: Agent task, arbitrary chunk

**Visual Route**:
The user-selected way a Visual Worker receives visual understanding, such as native multimodal input or a visual tool.
_Avoid_: Vision model name, automatic model choice

**Needs Review**:
The explicit status of a completed conversion that contains one or more Evidence Gaps requiring human judgment.
_Avoid_: Failed conversion, silent warning

**Passed**:
The status of final Markdown whose required coverage and integrity checks succeed with no Evidence Gaps.
_Avoid_: Conversion completed, probably correct

**Failed**:
The status of a conversion that cannot produce complete, structurally valid Markdown or establish required source coverage.
_Avoid_: Needs Review, worker error

**Independent Final Review**:
A read-only review of merged Markdown by an agent that did not produce or merge its revisions.
_Avoid_: Coordinator self-check, another editing pass
