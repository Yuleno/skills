# Fidelity Rules

Apply these rules when merging worker results into Reviewed Markdown.

## Semantic structure

- Reflow physical PDF line breaks into complete paragraphs.
- Remove repeated running headers, footers, and standalone page numbers.
- Reconstruct `#` through `######` headings from visible hierarchy and numbering.
- Preserve lists, footnotes, references, captions, and cross-references.
- Include exactly one `<!-- source-page: N -->` marker for every source page, in ascending order.
- Keep a block that spans pages intact. Place the next page's marker at the nearest valid block boundary instead of inserting it inside a paragraph, table, formula, or code fence.

## Figures

- Preserve every meaningful photograph, diagram, chart, map, screenshot, and figure.
- Store extracted assets under `assets/` and use relative Markdown links.
- Preserve the original caption and add a concise evidence-backed description.
- Describe diagrams, charts, and screenshots more fully than ordinary photographs.
- Omit decorative elements only when they carry no information.

## Tables

- Use GFM pipe tables for rectangular tables without merged cells.
- Use HTML `<table>` for merged cells, multi-level headers, or structures that GFM cannot express faithfully.
- Join cross-page fragments into one logical table.
- Preserve a source crop for every complex reconstructed table.
- Repeat labels only when normalization does not change their semantic relationships.

## Formulas

- Use `$...$` for inline formulas and `$$...$$` for display formulas.
- Preserve equation numbers and nearby definitions.
- Preserve a crop and create an Evidence Gap when a symbol cannot be read reliably.

## Code

- Join cross-page fragments belonging to the same snippet.
- Restore visible indentation and use a fenced block with the most specific supported language tag.
- Preserve source filename labels and explanatory prose outside the fence.
- Remove page furniture inserted inside code.
- Create an Evidence Gap for ambiguous identifiers or operators.

## Evidence and status

- Mark a result `Verified` when text or unambiguous visual evidence directly supports it.
- Mark it `Reconstructed` when visual layout evidence supports a rebuilt structure.
- Mark it `Needs Review` when any content or relationship remains ambiguous.
- Never convert model confidence into a percentage.
