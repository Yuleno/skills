from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import read_json, sha256_file


ASSET_ANCHOR_RE = re.compile(r"(<!--\s*asset-id:\s*([^>]+?)\s*-->\s*(?:\r?\n)?)")
KINDS = {"table", "mermaid", "structured-description", "formula", "asset-description", "evidence-gap"}
EVIDENCE = {"reviewed", "structural", "visual"}


def representation_block(item: dict[str, object]) -> str:
    object_id = str(item["object_id"])
    representation = item.get("agent_representation")
    if not isinstance(representation, dict):
        kind = "evidence-gap"
        evidence = ["reviewed"]
        markdown = f"**Evidence gap:** No text-complete representation is available for `{object_id}`."
    else:
        kind = str(representation.get("kind"))
        evidence = representation.get("evidence", [])
        markdown = str(representation.get("markdown", "")).strip()
        if kind not in KINDS:
            raise ValueError(f"Invalid representation kind for {object_id}: {kind}")
        if not isinstance(evidence, list) or not evidence or any(value not in EVIDENCE for value in evidence):
            raise ValueError(f"Invalid evidence for {object_id}: {evidence}")
        if not markdown:
            raise ValueError(f"Empty Agent Representation for {object_id}")
    evidence_text = "+".join(sorted(set(str(value) for value in evidence)))
    return f"<!-- agent-representation: {object_id}; kind: {kind}; evidence: {evidence_text} -->\n\n{markdown}\n\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministically derive Agent Markdown from Reviewed Markdown and reviewed object representations.")
    parser.add_argument("--reviewed", required=True, type=Path)
    parser.add_argument("--objects", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    reviewed_path = args.reviewed.resolve()
    objects_path = args.objects.resolve()
    output_path = args.output.resolve()
    markdown = reviewed_path.read_text(encoding="utf-8")
    payload = read_json(objects_path)
    expected_reviewed_hash = payload.get("reviewed_sha256")
    if expected_reviewed_hash and expected_reviewed_hash != sha256_file(reviewed_path):
        raise SystemExit("Reviewed Markdown hash does not match the Agent object inventory")
    objects = {
        str(item["object_id"]): item
        for item in payload.get("objects", [])
        if item.get("meaningful", True) and item.get("in_scope", item.get("visible", True))
    }
    seen: set[str] = set()

    def insert(match: re.Match[str]) -> str:
        object_id = match.group(2).strip()
        if object_id not in objects:
            raise ValueError(f"Reviewed Markdown anchors unknown object: {object_id}")
        if object_id in seen:
            raise ValueError(f"Reviewed Markdown anchors object more than once: {object_id}")
        seen.add(object_id)
        return match.group(1) + representation_block(objects[object_id])

    derived = ASSET_ANCHOR_RE.sub(insert, markdown)
    missing = sorted(set(objects) - seen)
    if missing:
        raise SystemExit(f"Reviewed Markdown is missing object anchors: {missing}")
    for note in payload.get("speaker_notes", []):
        locator = str(note.get("locator_id", "")).strip()
        note_text = str(note.get("text", "")).strip()
        marker = f"<!-- source-locator: {locator} -->"
        if not locator or marker not in derived:
            raise SystemExit(f"Reviewed Markdown is missing the speaker-notes locator: {locator!r}")
        note_block = (
            f"{marker}\n\n<!-- source-kind: speaker-notes; locator: {locator} -->\n\n"
            f"<details><summary>Speaker notes</summary>\n\n{note_text}\n\n</details>"
        )
        derived = derived.replace(marker, note_block, 1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(derived, encoding="utf-8")
    print(str(output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
