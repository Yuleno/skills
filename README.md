<div align="center">

# Skills

**Open-source agent skills for AI coding assistants** · **面向 AI 编程助手的开源技能集合**

Currently built for the [Claude Code](https://docs.claude.com/en/docs/claude-code) skill format, portable to any agent that follows the same `SKILL.md` convention (e.g. Codex). · 目前面向 [Claude Code](https://docs.claude.com/en/docs/claude-code) 的技能格式构建，可移植到任何遵循同一 `SKILL.md` 约定的 Agent（如 Codex）。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Made for Claude Code](https://img.shields.io/badge/Made%20for-Claude%20Code-blueviolet.svg)](https://docs.claude.com/en/docs/claude-code)

</div>

---

> **EN** · This repo collects self-contained, drop-in agent skills. Each folder under [`skills/`](./skills) is one skill with its own `SKILL.md`, `references/`, and `scripts/`. Copy a folder into your assistant's skills directory and it just works — no central registry, no build step.
>
> **中文** · 本仓库收集开箱即用的 Agent 技能。[`skills/`](./skills) 目录下每个文件夹就是一个独立技能，自带 `SKILL.md`、`references/` 与 `scripts/`。把对应文件夹拷进你助手的技能目录即可直接使用——无需注册、无需构建。

## Skills · 技能列表

| Skill · 技能 | Description · 说明 |
| --- | --- |
| [**document-to-markdown-visual-qa**](./skills/document-to-markdown-visual-qa) | Convert PDF, DOCX, PPTX, XLSX, and XLS into **evidence-backed** Reviewed Markdown plus text-complete Agent Markdown. · 将 PDF、Word、PowerPoint 和 Excel 转换为**有证据支撑**的审阅版 Markdown 与无需视觉的 Agent Markdown。 |

---

## ✨ Featured skill: Document to Markdown Visual QA

The headline problem: **off-the-shelf document→Markdown tools lose structure and visual meaning.** PDF headings flatten, Word tables fragment, slide reading order disappears, workbook formulas collapse into displayed values, and figures become inaccessible to text-only agents.

This skill fixes that with a **treat-every-parser-output-as-a-candidate** design: a parser builds the first draft, then visual workers compare format-native units—pages, Word blocks, slides, or sheet ranges—against structural and rendered evidence. Nothing is guessed; every revision cites a source locator.

> 核心问题：**现成的文档→Markdown 工具会丢失结构和视觉语义。** PDF 标题被拍平、Word 表格破碎、幻灯片阅读顺序消失、Excel 公式只剩显示值，图片对纯文本 Agent 更是不可见。
>
> 本技能用「把每个解析器输出都当作候选稿」的设计来修复：先生成初稿，再让视觉复核 worker 按页面、Word 内容块、幻灯片或工作表区域对照结构与渲染证据。不做臆测——每一处改动都绑定来源定位。

### Real before / after · 真实前后对比

Measured on a long, figure- and table-heavy **born-digital PDF** (a multi-chapter academic document with many figures and tables — the kind that breaks naive converters).

> 在一份图、表密集的**原生数字 PDF**（多章节学术文档，正是会把朴素转换器搞崩的那种）上实测。

| Deterministic check · 确定性检查 | MarkItDown baseline · MarkItDown 基线 | **After this skill · 本技能处理后** |
| --- | :---: | :---: |
| Markdown headings · 标题数 | **0** | **all recovered** · 全部重建 |
| `<!-- source-page: N -->` markers · 页码标记 | **0** | **100% coverage** · 100% 覆盖 |
| Stray running headers/footers · 残留页眉页脚 | **one per page** · 每页都有 | **0** |
| Broken/fragmented tables · 损坏表格 | multiple · 多处 | **0** (clean GFM) |
| Validation status · 校验状态 | ❌ **Failed** | ✅ **Passed** |
| Independent visual review · 独立视觉复核 | — | ✅ every page · 0 findings |

**Baseline → failed validation:**
> *`source-page coverage/order mismatch` · `no Markdown headings found` · `running page headers/footers remain`*

**After → passed validation:**
> *`status: passed` · `errors: []` · `evidence_gaps: []` · independent review inspected every page, 0 findings*

### What actually gets fixed · 具体修复了什么

Each revision is logged with its evidence. From the real run:

- **Headings reconstructed** — flattened chapter/section titles rebuilt from visible bold hierarchy into proper `#` / `##` / `###`. · 被拍平的章节标题从可见加粗层级重建为正确的 `#` / `##` / `###` 标题层级。
- **Tables repaired** — shattered, misaligned columns rebuilt into clean GFM tables with correct headers. · 被打碎、错位的列重建为表头正确的 GFM 表格。
- **Figures restored** — dropped diagrams recovered into `assets/` with relative links, original captions **and** a concise source-grounded description. · 被丢弃的图重新提取进 `assets/`，保留原题注并补充一段简洁的、基于源页面的描述。
- **Page furniture removed** — running titles and page-number footers stripped. · 移除页眉处反复出现的标题与页脚的页码。
- **Paragraphs reflowed** — hard line-wraps rejoined into complete sentences. · 硬换行重新拼回完整段落。

---

## 📦 Installation · 安装

### 1. Clone · 克隆

```bash
git clone https://github.com/Yuleno/skills.git
cd skills   # you're now in the repo root
```

### 2. Copy the skill into your assistant's skills directory · 把技能拷进助手的技能目录

**Claude Code** — these skills follow the Claude Code layout, so a plain copy is all it takes. For the per-project variant, run it **inside the project** you want to use the skill in; create `.claude/skills/` first if it doesn't exist.

```bash
# Per-project (run inside your project) · 单项目（在你的项目目录内执行）
mkdir -p .claude/skills
cp -r skills/document-to-markdown-visual-qa .claude/skills/

# Global (all projects) · 全局（所有项目）
cp -r skills/document-to-markdown-visual-qa ~/.claude/skills/
```

> **Windows / PowerShell** — PowerShell needs the target dir to exist, so create it first:
> ```powershell
> # Per-project · 单项目
> New-Item -ItemType Directory -Force .claude/skills | Out-Null
> Copy-Item -Recurse skills/document-to-markdown-visual-qa .claude/skills/
>
> # Global · 全局
> Copy-Item -Recurse skills/document-to-markdown-visual-qa "$HOME/.claude/skills/"
> ```

**Other agents** — if your tool reads `SKILL.md` with frontmatter, point it at (or copy in) the skill folder. The `agents/openai.yaml` provides an interface hint for Codex-style agents.

### 3. Install Python deps · 安装 Python 依赖

The skill does **not** auto-install anything. Its preflight step reports what's missing and waits for your OK. The core pipeline needs:

```bash
pip install markitdown pypdf pdfplumber
# PDF renderer (any one) · PDF 渲染后端任选其一:
pip install pymupdf        # or: pip install pypdfium2

# Office structural extraction · Office 结构提取
pip install python-docx python-pptx openpyxl xlrd
```

Office visual QA uses the first backend that passes a real export probe: Microsoft Office, WPS Office, or LibreOffice. Merely finding an installed executable is not considered proof that rendering works. · Office 视觉校验会依次探测 Microsoft Office、WPS Office、LibreOffice；只有真实打开并成功导出才算可用。

If the agent's active Python differs from the Python where MarkItDown is installed, preflight discovers compatible interpreters through `DOC2MD_PYTHON`, the Windows `py` launcher, PATH, and common install locations, then reports the exact `dependency_python`. Preparation scripts also hand off automatically instead of reporting a false missing dependency. · 如果 Agent 当前使用的 Python 与安装 MarkItDown 的系统 Python 不同，preflight 会自动搜索并返回准确的 `dependency_python`，准备脚本也会自动切换，不再误报依赖缺失。

Legacy `.doc` and `.ppt` are not direct supported inputs, and this skill does not yet automate their conversion. A user may manually convert an isolated copy with a trusted Office application, then submit the resulting DOCX/PPTX as a new input while retaining the original hash and conversion provenance. · 旧 `.doc`、`.ppt` 暂不作为直接支持的输入，本技能目前也不会自动转换。用户可以自行用可信 Office 应用转换隔离副本，再把所得 DOCX/PPTX 作为新输入，并保留原文件哈希与转换来源。

### 4. Use it · 使用

In Claude Code, just describe the task naturally and the skill loads itself:

> *"Convert `paper.pdf` to Reviewed and Agent Markdown and visually verify both."*
> *"把 report.docx / deck.pptx / model.xlsx 转成审阅版与无视觉 Agent 版 Markdown。"*

Or invoke it explicitly. The skill walks you through an 8-step pipeline (preflight → baseline → render → partition → visual review → merge → validate → status). See the skill's own [`SKILL.md`](./skills/document-to-markdown-visual-qa/SKILL.md) for the full procedure.

---

## 🧠 How it works · 工作原理

```
 PDF / DOCX / PPTX / XLSX / XLS
    │
    ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 1. Preflight    check deps + pick a visual route         │
 │ 2. Baseline     MarkItDown → document.raw.md (immutable) │
 │                 + native manifest (sha256-keyed, resume) │
 │ 3. Adapt        pages / blocks / slides / sheet ranges   │
 │ 4. Render       probed local backend → visual evidence   │
 │ 5. Visual       N parallel workers compare their owned   │
 │    workers      native units vs. evidence → evidence-    │
 │                 backed revisions (schema-strict JSON)    │
 │ 6. Merge        Coordinator applies revisions → reviewed │
 │ 7. Validate     coverage + structure + furniture +       │
 │                 tables + independent final reviewer      │
 │ 8. Status       Passed / Needs Review / Failed           │
 └──────────────────────────────────────────────────────────┘
    │
    ▼
 document.reviewed.md + document.agent.md + document.qa.json
```

Key design choices · 关键设计:

- **Immutable baseline** · The MarkItDown output (`document.raw.md`) is never modified — it's the reference. All improvements land in `document.reviewed.md`. · 不可变基线：MarkItDown 原始输出永不改动，作为参照，所有改进写入 reviewed 稿。
- **Evidence-backed, never guessed** · Every revision cites a visible source fact. Unreadable symbols become an *Evidence Gap*, not a hallucination. · 每处修订都引用源页面可见依据；看不清的符号记为「证据缺口」而非模型幻觉。
- **Parallel by construction** · Review Units are uniquely owned (no page, block, slide, or sheet range is reviewed twice or missed), and concurrency stays within the user/visual-backend limit. · 天然并行：页面、内容块、幻灯片或工作表区域均唯一归属一个 worker，并发数受用户与视觉后端上限约束。
- **Resumable** · A sha256-keyed manifest means re-running a partially-done doc skips finished pages and picks up where it stopped. · 可断点续跑：以 sha256 为键的清单让重跑自动跳过已完成页。
- **Deterministic QA** · Coverage, heading count, table structure, broken image links, and repeated furniture are all checked by code — not vibes. · 确定性 QA：覆盖率、标题数、表格结构、失效图片链接、残留页眉页脚全由代码校验，而非凭感觉。
- **Text-complete Agent Markdown** · Every meaningful visual gets an evidence-backed table, Mermaid relationship encoding, or structured description so a non-visual agent can reason about it. · 文本完备 Agent 版：每个有意义的视觉对象都有表格、Mermaid 关系编码或结构化描述。

### Outputs · 产物

```
<doc>/
├── document.raw.md          # immutable MarkItDown baseline · 不可变基线
├── document.reviewed.md     # visually reviewed Markdown · 视觉审阅版
├── document.agent.md        # text-complete derivative · 无视觉 Agent 版
├── document.qa.md  / .json  # QA report (status, checks, gaps) · QA 报告
├── document.manifest.json   # source hash + native locator index · 源哈希与原生定位索引
└── assets/                  # extracted figures · 提取的图片
```

---

## 📁 Repository layout · 仓库结构

```
skills/
├── README.md
├── LICENSE                      # MIT
└── skills/
    └── <skill-name>/            # one self-contained skill · 一个独立技能
        ├── SKILL.md             # entry point · 入口
        ├── agents/              # interface hint for other agents · 给其他 Agent 的接口提示
        ├── references/          # knowledge loaded on demand · 按需加载的资料
        └── scripts/             # deterministic code · 确定性脚本
```

**Adding a new skill** = adding a folder under `skills/` and a row in the table above. No central registry. See [`CONTRIBUTING.md`](./CONTRIBUTING.md).

## License · 许可证

[MIT](./LICENSE) © 2026 Yuleno — free to use, modify, and redistribute with attribution.
