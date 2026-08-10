from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable


SUPPORTED_FORMATS = {"pdf", "docx", "pptx", "xlsx", "xls"}
STATUS_ORDER = {"passed": 0, "needs-review": 1, "failed": 2}


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def detect_format(path: Path) -> str:
    document_format = path.suffix.lower().lstrip(".")
    if document_format not in SUPPORTED_FORMATS:
        allowed = ", ".join(sorted(SUPPORTED_FORMATS))
        raise ValueError(f"Unsupported document format {path.suffix!r}; expected one of: {allowed}")
    return document_format


def locator_id(document_format: str, kind: str, identity: str | int) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.:-]+", "-", str(identity)).strip("-")
    return f"{document_format}:{kind}:{safe}"


def in_scope_units(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    if manifest.get("schema_version") == 1:
        return [
            {
                "locator_id": locator_id("pdf", "page", f"{int(page['number']):04d}"),
                "order": index,
                "locator": {"format": "pdf", "kind": "page", "page": int(page["number"])},
                "risk_signals": page.get("risk_signals", []),
            }
            for index, page in enumerate(manifest.get("pages", []), start=1)
        ]
    return [unit for unit in manifest.get("source_units", []) if unit.get("in_scope", True)]


def worst_status(*statuses: str) -> str:
    normalized = [status for status in statuses if status in STATUS_ORDER]
    return max(normalized, key=STATUS_ORDER.get) if normalized else "failed"


def parse_pages(spec: str | None, page_count: int) -> list[int]:
    if not spec:
        return list(range(1, page_count + 1))
    pages: set[int] = set()
    for token in spec.split(","):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", token)
        if not match:
            raise ValueError(f"Invalid page token: {token!r}")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start > end:
            raise ValueError(f"Page range starts after it ends: {token!r}")
        if start < 1 or end > page_count:
            raise ValueError(f"Page range outside 1-{page_count}: {token!r}")
        pages.update(range(start, end + 1))
    return sorted(pages)


def page_ranges(pages: Iterable[int]) -> list[tuple[int, int]]:
    ordered = sorted(set(pages))
    if not ordered:
        return []
    ranges: list[tuple[int, int]] = []
    start = previous = ordered[0]
    for page in ordered[1:]:
        if page != previous + 1:
            ranges.append((start, previous))
            start = page
        previous = page
    ranges.append((start, previous))
    return ranges
