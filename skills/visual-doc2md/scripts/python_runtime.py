from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable


RUNTIME_ENV = "DOC2MD_PYTHON"
HANDOFF_ENV = "DOC2MD_RUNTIME_HANDOFF"


def _resolved_executable(value: str | Path | None) -> Path | None:
    if not value:
        return None
    raw = str(value).strip().strip('"')
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    located = str(candidate.resolve()) if candidate.is_file() else shutil.which(raw)
    if not located:
        return None
    path = Path(located).expanduser().resolve()
    return path if path.is_file() else None


def _command_lines(command: list[str]) -> list[str]:
    try:
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5, check=False)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return []
    return completed.stdout.splitlines() if completed.returncode == 0 else []


def discover_python_candidates(explicit: Path | None = None) -> list[dict[str, str]]:
    raw_candidates: list[tuple[str, str | Path | None]] = [
        ("explicit", explicit),
        ("environment", os.environ.get(RUNTIME_ENV)),
        ("current", sys.executable),
    ]
    if os.name == "nt":
        for line in _command_lines(["py", "-0p"]):
            match = re.search(r"([A-Za-z]:\\.*?python(?:w)?\.exe)\s*$", line, flags=re.IGNORECASE)
            if match:
                raw_candidates.append(("py-launcher", match.group(1)))
        for command in (["where.exe", "python"], ["where.exe", "python3"]):
            raw_candidates.extend(("path", line.strip()) for line in _command_lines(command))
        roots = [os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
        for root in filter(None, roots):
            base = Path(str(root))
            for pattern in ("Programs/Python/Python*/python.exe", "Python*/python.exe"):
                raw_candidates.extend(("common-location", path) for path in base.glob(pattern))
    else:
        for name in ("python3", "python"):
            located = shutil.which(name)
            if located:
                raw_candidates.append(("path", located))

    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for source, raw in raw_candidates:
        path = _resolved_executable(raw)
        if path is None:
            continue
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        candidates.append({"source": source, "python": str(path)})
    return candidates


def current_has_imports(import_names: Iterable[str]) -> bool:
    try:
        for name in import_names:
            importlib.import_module(name)
        return True
    except Exception:
        return False


def probe_imports(executable: Path, import_names: Iterable[str]) -> dict[str, bool]:
    names = list(dict.fromkeys(import_names))
    program = (
        "import importlib,json;"
        f"names={names!r};results={{}};"
        "\nfor name in names:\n"
        " try:\n  importlib.import_module(name);results[name]=True\n"
        " except Exception:\n  results[name]=False\n"
        "print(json.dumps(results))"
    )
    try:
        completed = subprocess.run(
            [str(executable), "-c", program],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
            check=False,
        )
        return json.loads(completed.stdout) if completed.returncode == 0 else {name: False for name in names}
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return {name: False for name in names}


def select_python_runtime(required_imports: Iterable[str], explicit: Path | None = None) -> tuple[Path | None, list[dict[str, object]]]:
    required = list(dict.fromkeys(required_imports))
    reports: list[dict[str, object]] = []
    for candidate in discover_python_candidates(explicit):
        executable = Path(candidate["python"])
        modules = probe_imports(executable, required)
        suitable = all(modules.values())
        reports.append({**candidate, "required_imports": modules, "suitable": suitable})
        if suitable:
            return executable, reports
    return None, reports


def handoff_to_dependency_python(required_imports: Iterable[str], explicit: Path | None = None) -> None:
    required = list(dict.fromkeys(required_imports))
    if current_has_imports(required):
        return
    executable, reports = select_python_runtime(required, explicit)
    if executable is None:
        checked = ", ".join(str(item["python"]) for item in reports) or "no Python interpreters"
        raise SystemExit(f"Required Python imports {required} were not found. Checked: {checked}. Set {RUNTIME_ENV} to the intended Python executable.")
    handoff_key = os.path.normcase(str(executable))
    if os.environ.get(HANDOFF_ENV) == handoff_key:
        raise SystemExit(f"Dependency runtime handoff did not expose required imports {required}: {executable}")
    environment = os.environ.copy()
    environment[HANDOFF_ENV] = handoff_key
    completed = subprocess.run([str(executable), str(Path(sys.argv[0]).resolve()), *sys.argv[1:]], env=environment, check=False)
    raise SystemExit(completed.returncode)
