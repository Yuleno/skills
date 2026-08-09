# Visual Worker Contract

Use this contract for every native-vision or vision-MCP Review Unit.

## Inputs

Receive only:

- the source document hash and manifest path;
- one unit ID with owned and context pages;
- explicit page-image paths;
- the baseline Markdown path;
- the selected Visual Route.

Inspect every owned page. Read context pages only to resolve cross-page structures. Explicitly open each image path or call the selected visual tool; parent-chat attachments are not evidence.

## Responsibilities

For every owned page, account for:

- reading order and heading level;
- body text omissions or order errors;
- figures, diagrams, charts, screenshots, captions, and cross-references;
- table boundaries, headers, merged cells, and cross-page continuation;
- inline and display formulas with equation numbers;
- code boundaries, language, indentation, and cross-page continuation;
- repeated headers, footers, and page-number furniture;
- source-page marker placement.

Base every proposed revision on visible or extractable evidence. Report ambiguous symbols or relationships as Evidence Gaps.

## Output

Return one UTF-8 JSON object using this shape:

```json
{
  "schema_version": 1,
  "unit_id": "pages-0001-0008",
  "source_sha256": "...",
  "owned_pages": [1, 2, 3, 4, 5, 6, 7, 8],
  "visual_route": "native",
  "status": "reviewed",
  "page_results": [
    {
      "page": 1,
      "status": "verified",
      "observations": ["..."],
      "revisions": [
        {
          "kind": "heading|text|figure|table|formula|code|page-furniture|order",
          "evidence": "Visible source fact and location",
          "target": "Unique baseline text or structural target",
          "replacement_markdown": "Evidence-backed Markdown"
        }
      ],
      "assets": [
        {
          "source": "page-0001.png or extracted asset path",
          "suggested_name": "figure-01.png",
          "caption": "Original caption",
          "description": "Source-grounded description"
        }
      ],
      "evidence_gaps": []
    }
  ]
}
```

Use only these status values:

- unit: `reviewed`, `needs-review`, `failed`;
- page: `verified`, `reconstructed`, `needs-review`.

Set the unit to `needs-review` when any page has an Evidence Gap. Set it to `failed` only when required owned pages could not be inspected or the result is structurally incomplete.

Write only the result path assigned by the Coordinator. Do not edit shared Markdown, assets, manifests, or another result.

