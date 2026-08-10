# Schema v2

Use schema v2 for DOCX, PPTX, XLSX, and XLS. Continue accepting existing PDF schema-v1 manifests, Review Units, worker results, page markers, and resume caches unchanged.

## Manifest

Require:

- `source.format`, `source.sha256`, and `source.support_level`;
- `scope.visible`, `scope.speaker_notes`, `scope.hidden`, and `scope.review_metadata`;
- `review.visual_route` and `review.visual_coverage`; persist `none`/`unselected` and incomplete coverage so validation can cap both outputs at `Needs Review`;
- `artifacts.raw_markdown`, `reviewed_markdown`, `agent_markdown`, `agent_objects`, and `assets`;
- ordered `source_units`, each with `locator_id`, native `locator`, structural/visual evidence paths, risk signals, and object IDs;
- `object_inventory` for meaningful and decorative non-text objects.

Treat `locator_id` as the Markdown-facing stable identity. Keep the rich native locator in the manifest:

- PDF: `page`;
- DOCX: `story`, block ordinal/kind, optional section path and rendered page;
- PPTX: slide number, persistent slide ID, optional shape ID;
- XLSX/XLS: sheet ID/name, A1 range, optional object ID.

Scope positional IDs by source SHA-256. They need only remain stable while the source hash is unchanged.

## Markdown markers

- Preserve `<!-- source-page: N -->` for PDF v1.
- Use exactly one ordered `<!-- source-locator: <locator_id> -->` marker per in-scope Office source unit.
- Place `<!-- asset-id: <object_id> -->` immediately before every meaningful visual in Reviewed Markdown.
- Use the Agent Representation marker defined in [agent-markdown-contract.md](agent-markdown-contract.md).

## Review Units and results

Schema-v2 units use `owned_locator_ids`, `context_locator_ids`, `evidence_paths`, and `agent_object_ids`. Every in-scope locator has one owner.

Schema-v2 worker results use `source_results` in owned order. Each source result contains its locator ID, status, observations, revisions, assets, Evidence Gaps, and Agent Representations. Validate both coverage and object representation completeness.

## Status

Record `reviewed_status`, `agent_status`, and `overall_status`. Set `overall_status` to the worse status. Keep `status` as an alias of `overall_status` for consumers that read one field.

The `none` and `unselected` Visual Routes, or any `visual_coverage` other than `complete`, force both artifacts to at most `Needs Review`; Structural Evidence alone cannot prove visual fidelity.

## Cache compatibility

Keep old PDF artifact paths and v1 hashes unchanged. Use `<stem>-<format>` for new Office artifact directories to avoid same-stem collisions. Key rendered evidence by source hash plus backend, backend version when available, and rendering parameters.
