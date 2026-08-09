# Contributing

Contributions are welcome — bug fixes, new skills, and improvements to existing ones.

## Adding a new skill

1. Create a folder under `skills/` named after your skill (kebab-case).
2. Add a `SKILL.md` with frontmatter:
   ```yaml
   ---
   name: your-skill-name
   description: One sentence describing what it does and when to use it.
   ---
   ```
   The `description` is what the agent reads to decide whether to load the skill — be specific about *when* to use it.
3. Put reusable knowledge in `references/` and deterministic code in `scripts/`. Keep the skill self-contained: it should not depend on other skills in this repo.
4. Never commit generated/runtime artifacts. The repo `.gitignore` already excludes common output directories (`markdown-output/`, `.work/`, etc.).
5. Add a row for your skill in the table in [`README.md`](./README.md).
6. Open a pull request.

## Improving an existing skill

- Keep `SKILL.md` procedural and move explanatory detail into `references/` — agents load only what the current step needs.
- Prefer explicit scripts over freeform instructions for anything that must be deterministic (parsing, validation, rendering).
- Don't hardcode absolute paths. Resolve paths at runtime from inputs.

## Quality bar

- **No secrets.** No API keys, tokens, or personal absolute paths.
- **Self-contained.** Each skill folder is independently usable.
- **Documented dependencies.** Skills must not auto-install packages; report missing deps and let the user install them.

## License

By contributing, you agree your contributions are licensed under the [MIT license](./LICENSE).
