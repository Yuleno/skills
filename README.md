<div align="center">

# Visual Doc2MD

### Evidence-backed Markdown for humans and agents

Convert PDF, Word, PowerPoint, and Excel files into visually reviewed Markdown — plus a text-complete version that agents can understand without seeing the original images.

把 PDF、Word、PowerPoint 和 Excel 转成经过视觉复核的 Markdown，并额外生成无需视觉能力也能理解图片与图表的 Agent 版本。

[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e.svg)](./LICENSE)
[![Skill: Claude Code](https://img.shields.io/badge/skill-Claude%20Code-8b5cf6.svg)](https://docs.anthropic.com/en/docs/claude-code)
[![Compatible: Codex](https://img.shields.io/badge/compatible-Codex-111827.svg)](https://openai.com/codex/)
[![Formats](https://img.shields.io/badge/formats-PDF%20%7C%20DOCX%20%7C%20PPTX%20%7C%20XLSX-2563eb.svg)](#format-support)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Format support](#format-support) · [Outputs](#outputs) · [中文说明](#中文说明)

</div>

---

## Why Visual Doc2MD?

Ordinary document converters stop after text extraction. That is where the difficult part begins:

- headings become plain paragraphs;
- tables lose columns, merged cells, or formulas;
- slide reading order disappears;
- diagrams and charts become inaccessible image links;
- headers, footers, and page numbers leak into the body;
- a conversion can look plausible while silently omitting information.

Visual Doc2MD treats parser output as a **candidate**, not the truth. It checks format-native structure and rendered evidence, records every unresolved ambiguity, and produces two purpose-built documents:

| Output | Designed for | Visual content |
| --- | --- | --- |
| `document.reviewed.md` | Humans and vision-capable agents | Preserves assets, captions, and source traceability |
| `document.agent.md` | Text-only agents, RAG, and downstream automation | Replaces visual dependency with evidence-backed tables, Mermaid, or structured descriptions |

### What makes it different

- **Evidence-backed revisions** — changes must be supported by structural or visual evidence; uncertain content becomes an explicit Evidence Gap.
- **Format-native review** — PDFs use pages, Word uses content blocks, PowerPoint uses slides and shapes, and workbooks use sheets and ranges.
- **Text-complete Agent Markdown** — meaningful diagrams, charts, screenshots, and images receive a non-visual representation.
- **Deterministic QA** — scripts validate coverage, source order, links, tables, object representations, worker ownership, and final review status.
- **Resumable work** — source hashes, manifests, and bounded Review Units allow large documents to continue without starting over.
- **Local-first rendering** — Microsoft Office, WPS Office, LibreOffice, and local PDF renderers are probed before use; remote visual routes require explicit approval.

## Quick start

### 1. Install the skill

Clone this repository and copy the skill into your agent's skill directory:

```bash
git clone https://github.com/Yuleno/skills.git visual-doc2md-repo
mkdir -p ~/.claude/skills
cp -r visual-doc2md-repo/skills/visual-doc2md ~/.claude/skills/
```

PowerShell:

```powershell
git clone https://github.com/Yuleno/skills.git visual-doc2md-repo
New-Item -ItemType Directory -Force "$HOME/.claude/skills" | Out-Null
Copy-Item -Recurse "visual-doc2md-repo/skills/visual-doc2md" "$HOME/.claude/skills/"
```

For a project-local Claude Code installation, copy the same folder into `<your-project>/.claude/skills/`. For Codex or another agent that supports `SKILL.md`, copy [`skills/visual-doc2md`](./skills/visual-doc2md) into its configured skills directory.

### 2. Install Python dependencies

The skill reports missing packages and waits for permission; it does not install software automatically.

```bash
# Baseline conversion and PDF evidence
python -m pip install markitdown pypdf pdfplumber pypdfium2

# Office structural evidence
python -m pip install python-docx python-pptx openpyxl xlrd

# Windows Office/WPS automation
python -m pip install pywin32
```

`PyMuPDF` or `pdftoppm` can replace `pypdfium2` as the PDF renderer.

If MarkItDown is installed under a different Python from the one your agent started, Visual Doc2MD discovers compatible interpreters through `DOC2MD_PYTHON`, the Windows `py` launcher, PATH, and common installation locations. Preparation scripts can hand off automatically to the matching interpreter.

### 3. Ask your agent

Natural language is enough:

```text
Use $visual-doc2md to convert report.docx into Reviewed and Agent Markdown.
Visually verify every source unit and report any evidence gaps.
```

```text
用 $visual-doc2md 把 deck.pptx 转成 Reviewed Markdown 和无需视觉的 Agent Markdown，
逐页复核并保留 speaker notes。
```

The skill coordinates preflight, extraction, rendering, parallel review, merging, and validation. You do not need to invoke each script manually.

## How it works

```mermaid
flowchart TD
    A["PDF / DOCX / PPTX / XLSX / XLS"] --> B["Immutable MarkItDown baseline"]
    A --> C["Format-native structural evidence"]
    A --> D["Rendered visual evidence"]
    B --> E["Bounded Review Units"]
    C --> E
    D --> E
    E --> F["Evidence-backed review"]
    F --> G["document.reviewed.md"]
    G --> H["Deterministic Agent representations"]
    H --> I["document.agent.md"]
    G --> J["Deterministic QA + independent review"]
    I --> J
    J --> K["Passed / Needs Review / Failed"]
```

The workflow has eight guarded stages:

1. **Preflight** — discover Python dependencies and probe the selected visual backend with a real export.
2. **Baseline** — preserve the initial MarkItDown result as an immutable reference.
3. **Adapt** — extract native blocks, slides, shapes, sheets, ranges, formulas, notes, and embedded objects.
4. **Render** — create page, slide, or sheet evidence without modifying the source file.
5. **Review** — assign every source unit to exactly one bounded worker.
6. **Merge** — apply only evidence-backed revisions to Reviewed Markdown.
7. **Derive** — generate Agent Markdown from the reviewed artifact and registered object representations.
8. **Validate** — check both outputs independently and assign the worse status as the overall result.

## Format support

| Format | Support | Native review units | Notable handling |
| --- | --- | --- | --- |
| PDF | Supported | Pages | Page markers, figures, tables, formulas, code, headers/footers; schema-v1 cache compatibility |
| DOCX | Supported | Main-story blocks | Headings, paragraphs, tables, inline images, section context, review-metadata inventory |
| PPTX | Supported | Slides and shapes | Reading order, images, charts, tables, hidden slides, speaker notes in Agent Markdown |
| XLSX | Supported | Sheet ranges and object anchors | Formulas and cached values, number formats, charts, images, hidden sheets/rows/columns |
| XLS | Experimental | Sheet ranges | Displayed values and local rendering; formula text and drawing extraction remain limited |
| DOC / PPT | Manual conversion | — | Convert an isolated copy to DOCX/PPTX first; automatic legacy conversion is not claimed |

### Visual backends

| Source | Preferred local routes |
| --- | --- |
| PDF | PyMuPDF, pypdfium2, or `pdftoppm` |
| Word | Microsoft Word → WPS Writer → LibreOffice |
| PowerPoint | Microsoft PowerPoint → WPS Presentation → LibreOffice |
| Excel | Microsoft Excel → WPS Spreadsheets → LibreOffice |

Finding an executable is not enough. A backend becomes available only after a copied input opens, exports, and produces non-empty evidence. Structural-only conversion remains possible, but its final status cannot exceed `Needs Review`.

## Outputs

Each source receives an artifact directory like this:

```text
<document>/
├── document.raw.md          # immutable parser baseline
├── document.reviewed.md     # visually and structurally reviewed Markdown
├── document.agent.md        # text-complete derivative for non-visual agents
├── document.manifest.json   # source hash, scope, locators, evidence, and object inventory
├── document.qa.json         # machine-readable status and validation findings
├── document.qa.md           # human-readable QA summary
└── assets/                  # recovered source assets
```

Work files are kept separately under a source-hash directory so interrupted runs can resume.

### Agent representations

Agent Markdown does not pretend that an image link is understandable to a text-only model. Each meaningful visual receives one of the following:

- a GFM or HTML table when values and headers are recoverable;
- Mermaid when the complete topology is supported by evidence;
- a structured description for diagrams, screenshots, maps, and complex illustrations;
- an explicit Evidence Gap when content or relationships cannot be recovered safely.

The original asset and caption may remain for traceability, but understanding them is no longer required.

## Validation and status

Visual Doc2MD validates the two final documents separately:

- **Passed** — required source and object coverage is complete, both outputs pass, independent review is recorded, and no Evidence Gaps remain.
- **Needs Review** — usable artifacts exist, but visual proof, an Agent representation, or another fidelity requirement remains incomplete.
- **Failed** — baseline generation, source ownership, merge integrity, or required validation could not complete.

The overall status is always the worse of the Reviewed and Agent Markdown statuses.

## Real PDF regression

The pipeline was exercised on a 65-page, figure- and table-heavy born-digital academic PDF. This is one regression document, not a universal quality claim.

| Deterministic result | Baseline | Reviewed output |
| --- | ---: | ---: |
| Markdown headings | 0 | 70 |
| Ordered source-page markers | 0 | 65 / 65 |
| Repeated running page furniture | Present throughout | 0 validator findings |
| Figure links | Incomplete | 38 links for 37 expected figure captions |
| Final deterministic errors | Multiple | 0 |
| Independent visual review | Not performed | Every page inspected, 0 findings |

The final regression status was `Passed` with no recorded Evidence Gaps.

## 中文说明

Visual Doc2MD 的目标不是“尽快抽出一份文本”，而是生成可以追溯、可以复核、可以安全交给其他 Agent 使用的 Markdown。

- 支持 PDF、DOCX、PPTX、XLSX，实验性支持 XLS。
- 同时生成面向人类的 `document.reviewed.md` 和面向纯文本模型的 `document.agent.md`。
- 图片不会只剩一个链接：能恢复数据时使用表格，关系完整时使用 Mermaid，其余情况使用结构化描述。
- 每项修订都必须有结构或视觉证据；不确定内容会显式标为 Evidence Gap。
- 默认使用本地 Office、WPS、LibreOffice 或 PDF 渲染器；把文档交给远程视觉工具前必须获得用户允许。
- 没有视觉能力时仍可生成结构化结果，但最终状态会保持 `Needs Review`，不会假装已经完整验证。

安装后可以直接对 Agent 说：

```text
用 $visual-doc2md 把这份 PDF / Word / PPT / Excel 转成高保真 Markdown，
同时生成 Reviewed 版和无需视觉的 Agent 版，并完成逐页或逐单元复核。
```

## Repository layout

```text
skills/
├── README.md
├── LICENSE
└── skills/
    └── visual-doc2md/
        ├── SKILL.md
        ├── agents/
        ├── references/
        ├── scripts/
        └── tests/
```

The implementation lives in [`skills/visual-doc2md`](./skills/visual-doc2md). Contributions are welcome; see [`CONTRIBUTING.md`](./CONTRIBUTING.md).

## License

[MIT](./LICENSE) © 2026 Yuleno
