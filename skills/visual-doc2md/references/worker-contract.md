# Visual Worker Contract

Use this contract for every native-vision or vision-tool Review Unit. Read [schema-v2.md](schema-v2.md) for Office manifests and [agent-markdown-contract.md](agent-markdown-contract.md) when the unit owns meaningful visuals.

## Inputs

Receive only the source hash and format, manifest/baseline paths, one Review Unit, its explicit evidence paths, and the selected Visual Route. Inspect every owned page or locator. Use context only to resolve structures that cross boundaries. Explicitly open each evidence path; inherited chat attachments are not evidence.

## Responsibilities

For every owned source unit, account for reading order, hierarchy, omissions, figures, diagrams, charts, screenshots, captions, tables and merged cells, formulas, code, cross-unit continuation, and repeated layout furniture. For PPTX, also check slide titles, shape order, and notes policy. For workbooks, check formula/display-value distinctions, units, number formats, merged cells, and chart/range relationships.

Base revisions and Agent Representations on extractable or visible evidence. Report ambiguous symbols, topology, values, or relationships as Evidence Gaps.

## PDF v1 result

Continue returning the existing schema-v1 `owned_pages` and `page_results` shape. Keep exact `<!-- source-page: N -->` semantics. This preserves old manifests and resume caches.

For newly prepared PDF manifests, also return Agent Representations for meaningful figures using the same representation fields shown below. The Coordinator registers each restored or retained PDF visual in `agent-objects.json`, anchors it in Reviewed Markdown, and derives `document.agent.md`. Existing v1 manifests without Agent artifacts remain valid legacy caches.

## Office v2 result

Return one uniquely named UTF-8 JSON object:

```json
{
  "schema_version": 2,
  "unit_id": "locators-0001-0006",
  "source_sha256": "...",
  "owned_locator_ids": ["pptx:slide:256"],
  "visual_route": "native",
  "status": "reviewed",
  "source_results": [
    {
      "locator_id": "pptx:slide:256",
      "status": "verified",
      "observations": ["..."],
      "revisions": [
        {
          "kind": "heading|text|figure|table|formula|code|page-furniture|order",
          "evidence": "Visible or structural source fact",
          "target": "Unique baseline or structural target",
          "replacement_markdown": "Evidence-backed Markdown"
        }
      ],
      "assets": [
        {
          "object_id": "pptx:shape:256-7",
          "source": "extracted or rendered evidence path",
          "suggested_name": "slide-001-image-01.png",
          "caption": "Original caption"
        }
      ],
      "agent_representations": [
        {
          "object_id": "pptx:shape:256-7",
          "kind": "structured-description",
          "markdown": "Source-grounded text representation",
          "evidence": ["structural", "visual"],
          "gaps": []
        }
      ],
      "evidence_gaps": []
    }
  ]
}
```

Use unit statuses `reviewed`, `needs-review`, `failed` and source statuses `verified`, `reconstructed`, `needs-review`. Set the unit to `needs-review` when a source result or Agent Representation has an Evidence Gap. Set it to `failed` only when owned evidence cannot be inspected or the result is structurally incomplete.

Write only the assigned result path. Do not edit Markdown, manifests, shared assets, object inventories, or another result.
