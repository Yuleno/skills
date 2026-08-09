# Skills

A collection of open-source [agent skills](#what-is-a-skill) for AI coding assistants — currently built around the [Claude Code](https://docs.claude.com/en/docs/claude-code) skill format and portable to other agents that follow the same `SKILL.md` convention (e.g. Codex).

Each folder under [`skills/`](./skills) is one self-contained, drop-in skill.

## Skills

| Skill | Description |
| --- | --- |
| [document-to-markdown-visual-qa](./skills/document-to-markdown-visual-qa) | Convert born-digital PDFs to evidence-backed Markdown with immutable MarkItDown baselines, rendered-page visual review, parallel subagents, resumable manifests, and deterministic QA. |

## Install a skill

These skills follow the Claude Code skill layout. To use one, copy its folder into your local skills directory:

```powershell
# Claude Code (per-project)
Copy-Item -Recurse ./skills/<skill-name> .claude/skills/<skill-name>

# Claude Code (global, all projects)
Copy-Item -Recurse ./skills/<skill-name> "$HOME/.claude/skills/<skill-name>"
```

Replace `<skill-name>` with the folder, e.g. `document-to-markdown-visual-qa`.

Each skill documents its own Python/CLI dependencies in its `SKILL.md`. None of them install dependencies automatically — run the skill's preflight step and install what it reports as missing.

## What is a skill?

A skill is a small package of instructions plus optional scripts and references that an AI agent loads on demand when a task matches it. The entry point is a `SKILL.md` with frontmatter (`name`, `description`) that the agent reads to decide relevance, followed by the procedure the agent should follow.

- **Procedures** live in `SKILL.md`.
- **Reusable knowledge** lives in `references/` (read when needed).
- **Deterministic work** (parsing, rendering, validation) lives in `scripts/` and is invoked explicitly.

This keeps the agent's working context lean: it loads only what the current step requires.

## Repository layout

```
skills/
├── README.md
├── LICENSE
└── skills/
    └── <skill-name>/      # one folder per skill, self-contained
        ├── SKILL.md
        ├── references/
        └── scripts/
```

Adding a new skill = adding a new folder under `skills/` and a row in the table above. No central registry to edit.

## License

[MIT](./LICENSE) — free to use, modify, and redistribute with attribution.
