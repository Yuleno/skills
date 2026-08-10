# Agent Markdown Contract

Produce `document.agent.md` as a text-complete derivative of Reviewed Markdown for an agent that cannot inspect images. Use only Reviewed Markdown, Structural Evidence, and reviewed Visual Evidence. Preserve facts and source order; record an Evidence Gap instead of completing a visual from general knowledge.

## Object protocol

Anchor every meaningful visual in Reviewed Markdown:

```markdown
<!-- asset-id: pptx:shape:256-7 -->
![Original caption](assets/figure-07.png)
```

For PDF schema v1, use stable coordinator-assigned IDs such as `pdf:asset:0001`; register newly recovered figures in `agent-objects.json`. Existing legacy PDF manifests without Agent artifacts remain readable, while newly prepared PDFs require both outputs.

Give that object exactly one text representation in Agent Markdown:

```markdown
<!-- agent-representation: pptx:shape:256-7; kind: structured-description; evidence: structural+visual -->
```

Use only these kinds: `table`, `mermaid`, `structured-description`, `formula`, `asset-description`, `evidence-gap`. Use `reviewed`, `structural`, and `visual` as evidence values, joined with `+`.

Run `derive_agent_markdown.py` after the Coordinator has updated the reviewed object inventory and its Reviewed Markdown hash. The script copies Reviewed Markdown and inserts each registered representation at its asset anchor. A missing representation becomes an explicit Evidence Gap; it cannot pass Agent validation.

## Representation choice

- Use GFM/HTML tables when headers, values, and merged relationships are recoverable.
- For charts, use a data table only when embedded data or legible labels prove the values. Otherwise describe axes, units, series, labels, and visible trends without inventing points.
- Use Mermaid only when every important node, label, direction, and edge has evidence. Treat Mermaid as relationship encoding, not visual imitation.
- Use structured descriptions for diagrams with incomplete topology. State nodes, relationships, grouping, reading order, and appearance-encoded meaning.
- Use asset descriptions for photographs, screenshots, maps, interfaces, and complex illustrations. Include legible text and semantic color/position; omit decorative details.
- Preserve the original asset link and caption for traceability even though the target agent need not open it.

## Office details

- PPTX speaker notes enter Agent Markdown under a `source-kind: speaker-notes` block bound to the slide locator.
- XLSX/XLS formulas use separate `Formula`, `Displayed value`, and meaning-bearing `Number format` fields.
- Hidden content and review metadata remain out of both final documents unless their scope flags are enabled. When enabled, label every included block as hidden or review-only.

## Validation

Require locator parity with Reviewed Markdown and exactly one representation for every meaningful in-scope object. Validate representation kind/evidence, links, Markdown structure, and Evidence Gaps. Independently review both artifacts. `Passed` requires both statuses to pass.
