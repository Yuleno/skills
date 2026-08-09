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
| [**document-to-markdown-visual-qa**](./skills/document-to-markdown-visual-qa) | Convert born-digital PDFs to **evidence-backed** Markdown with immutable MarkItDown baselines, rendered-page visual review, parallel subagents, resumable manifests, and deterministic QA. · 将原生数字 PDF 转换为**有证据支撑**的 Markdown：不可变 MarkItDown 基线 + 渲染页面视觉复核 + 并行子代理 + 可断点续跑的清单 + 确定性 QA。 |

---

## ✨ Featured skill: Document to Markdown Visual QA

The headline problem: **off-the-shelf PDF→Markdown tools produce junk on real documents.** Headings get flattened to plain text, tables get shattered into misaligned fragments, figures are dropped (only the caption survives), hard line-wraps split every sentence, and page headers/footers (`第 1 页（共65页）`) are scattered through the body. The result reads terribly for both humans and RAG pipelines.

This skill fixes that with a **treat-every-parser-output-as-a-candidate** design: a parser builds the first draft, then visual workers compare that draft **page-by-page against the rendered images** and file evidence-backed revisions. Nothing is guessed — every change cites what's visible on the source page.

> 核心问题：**现成的 PDF→Markdown 工具在真实文档上效果很差。** 标题被拍平成普通文本，表格被打碎成错位片段，图片被丢弃（只剩题注），硬换行把每句话切成两半，页眉页脚（`第 1 页（共65页）`）散落在正文里。无论给人读还是喂给 RAG 都很难用。
>
> 本技能用「把每个解析器输出都当作候选稿」的设计来修复：先用解析器生成初稿，再让视觉复核 worker **逐页对照渲染图**，提交有证据支撑的修订。不做臆测——每一处改动都注明在源页面上的可见依据。

### Real before / after · 真实前后对比

Tested on a **65-page Chinese engineering thesis** (a ROS2 sweeping-robot graduation project: ESP32-S3 + LD14P lidar + SLAM Toolbox + Nav2) with 37 figures and 22 tables.

> 在一份 **65 页中文工程论文**（ROS2 扫地机器人毕设：ESP32-S3 + LD14P 激光雷达 + SLAM Toolbox + Nav2，含 37 张图、22 张表）上实测。

| Deterministic check · 确定性检查 | MarkItDown baseline · MarkItDown 基线 | **After this skill · 本技能处理后** |
| --- | :---: | :---: |
| Markdown headings · 标题数 | **0** | **70** |
| `<!-- source-page: N -->` markers · 页码标记 | **0** | **65 / 65** |
| Stray running headers/footers · 残留页眉页脚 | **65** | **0** |
| Broken/fragmented tables · 损坏表格 | multiple · 多处 | **0** (clean GFM) |
| Validation status · 校验状态 | ❌ **Failed** | ✅ **Passed** |
| Independent visual review · 独立视觉复核 | — | ✅ 65/65 pages · 0 findings |

**Baseline → failed validation:**
> *`source-page coverage/order mismatch: expected 1-65, got []` · `no Markdown headings found` · `running page headers/footers remain: 65`*

**After → passed validation:**
> *`status: passed` · `errors: []` · `evidence_gaps: []` · independent review inspected all 65 pages, 0 findings*

### What actually gets fixed · 具体修复了什么

Each revision is logged with its evidence. From the real run:

- **Headings reconstructed** — `绪论`, `1 绪论`, `1.1 ...` rebuilt from visible bold hierarchy → proper `#` / `##` / `###`. · 从可见加粗层级（如 `绪论`、`1 绪论`、`1.1 ...`）重建为正确的 `#` / `##` / `###` 标题层级。
- **Tables repaired** — a shattered 7-column mess rebuilt into a clean GFM table with correct headers (`指标项 | 需求值 | 说明`). · 被打碎成 7 列的混乱重建为表头正确的 GFM 表格。
- **Figures restored** — 37 dropped diagrams recovered into `assets/` with relative links, original captions **and** a concise source-grounded description. · 37 张被丢弃的图重新提取进 `assets/`，保留原题注并补充一段简洁的、基于源页面的描述。
- **Page furniture removed** — running titles and `第 N 页（共65页）` footers stripped. · 移除页眉处反复出现的标题与页脚的 `第 N 页（共65页）` 页码。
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
# Plus a renderer (any one) · 再加任意一个渲染后端:
pip install pymupdf        # or: pip install pypdfium2
```

### 4. Use it · 使用

In Claude Code, just describe the task naturally and the skill loads itself:

> *"Convert `paper.pdf` to clean Markdown and visually verify it."*
> *"把 paper.pdf 转成干净的 Markdown 并做视觉校验。"*

Or invoke it explicitly. The skill walks you through an 8-step pipeline (preflight → baseline → render → partition → visual review → merge → validate → status). See the skill's own [`SKILL.md`](./skills/document-to-markdown-visual-qa/SKILL.md) for the full procedure.

---

## 🧠 How it works · 工作原理

```
   PDF
    │
    ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 1. Preflight    check deps + pick a visual route         │
 │ 2. Baseline     MarkItDown → document.raw.md (immutable) │
 │                 + page manifest (sha256-keyed, resumable)│
 │ 3. Render       every page → PNG + per-page text         │
 │ 4. Partition    split into 6–12 page Review Units        │
 │ 5. Visual       N parallel workers compare their owned   │
 │    workers      pages vs. rendered images → evidence-    │
 │                 backed revisions (schema-strict JSON)    │
 │ 6. Merge        Coordinator applies revisions → reviewed │
 │ 7. Validate     coverage + structure + furniture +       │
 │                 tables + independent final reviewer      │
 │ 8. Status       Passed / Needs Review / Failed           │
 └──────────────────────────────────────────────────────────┘
    │
    ▼
 document.reviewed.md  +  document.qa.json
```

Key design choices · 关键设计:

- **Immutable baseline** · The MarkItDown output (`document.raw.md`) is never modified — it's the reference. All improvements land in `document.reviewed.md`. · 不可变基线：MarkItDown 原始输出永不改动，作为参照，所有改进写入 reviewed 稿。
- **Evidence-backed, never guessed** · Every revision cites a visible source fact. Unreadable symbols become an *Evidence Gap*, not a hallucination. · 每处修订都引用源页面可见依据；看不清的符号记为「证据缺口」而非模型幻觉。
- **Parallel by construction** · Review Units are uniquely owned (no page is reviewed by two workers, none is missed), and concurrency stays within the user/visual-backend limit. · 天然并行：每个页面唯一归属一个 worker，并发数受用户与视觉后端上限约束。
- **Resumable** · A sha256-keyed manifest means re-running a partially-done doc skips finished pages and picks up where it stopped. · 可断点续跑：以 sha256 为键的清单让重跑自动跳过已完成页。
- **Deterministic QA** · Coverage, heading count, table structure, broken image links, and repeated furniture are all checked by code — not vibes. · 确定性 QA：覆盖率、标题数、表格结构、失效图片链接、残留页眉页脚全由代码校验，而非凭感觉。

### Outputs · 产物

```
<doc>/
├── document.raw.md          # immutable MarkItDown baseline · 不可变基线
├── document.reviewed.md     # final, cleaned Markdown · 最终成果
├── document.qa.md  / .json  # QA report (status, checks, gaps) · QA 报告
├── document.manifest.json   # source hash + page index · 源哈希与页面索引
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
