from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


def list_demos() -> list[dict[str, str]]:
    demos: list[dict[str, str]] = []
    for path in sorted(SAMPLE_DIR.glob("*")):
        if path.suffix.lower() not in {".json", ".txt"}:
            continue
        demo_id = path.stem
        source_format = "json" if path.suffix.lower() == ".json" else "text"
        label = _read_demo_label(path, source_format)
        demos.append(
            {
                "id": demo_id,
                "label": label,
                "source_format": source_format,
            }
        )
    return demos


def get_demo_by_id(demo_id: str) -> dict[str, Any]:
    for extension, source_format in ((".json", "json"), (".txt", "text")):
        path = SAMPLE_DIR / f"{demo_id}{extension}"
        if not path.exists():
            continue
        raw_input = path.read_text(encoding="utf-8")
        payload = json.loads(raw_input) if source_format == "json" else None
        return {
            "id": demo_id,
            "source_format": source_format,
            "raw_input": raw_input,
            "payload": payload,
            "label": _read_demo_label(path, source_format),
        }
    raise FileNotFoundError(demo_id)


def get_default_demo() -> dict[str, Any]:
    demos = list_demos()
    if not demos:
        raise FileNotFoundError("No demo files were found.")
    return get_demo_by_id(demos[0]["id"])


def get_demo_process() -> dict[str, Any]:
    default_demo = get_default_demo()
    if default_demo["payload"] is None:
        raise ValueError("Default demo is not JSON-based.")
    return default_demo["payload"]


def _read_demo_label(path: Path, source_format: str) -> str:
    if source_format == "json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return path.stem
        return str(payload.get("name") or path.stem)

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if raw_line.strip().lower().startswith("name:"):
            return raw_line.split(":", 1)[1].strip()
    return path.stem
