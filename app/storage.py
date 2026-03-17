from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "storage" / "snapshots"


def _ensure_snapshot_dir() -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return slug or "snapshot"


def save_snapshot(
    *,
    name: str,
    source_format: str,
    raw_input: str,
    payload: dict[str, Any],
    analysis: dict[str, Any],
    query_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _ensure_snapshot_dir()
    created_at = datetime.now(timezone.utc).isoformat()
    snapshot_id = f"{_slugify(name)}-{uuid4().hex[:8]}"
    document = {
        "id": snapshot_id,
        "name": name,
        "created_at": created_at,
        "source_format": source_format,
        "raw_input": raw_input,
        "payload": payload,
        "analysis_summary": analysis.get("summary", {}),
        "query_results": query_results or [],
    }
    target = SNAPSHOT_DIR / f"{snapshot_id}.json"
    target.write_text(
        json.dumps(document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "id": snapshot_id,
        "name": name,
        "created_at": created_at,
        "summary": analysis.get("summary", {}),
    }


def list_snapshots() -> list[dict[str, Any]]:
    _ensure_snapshot_dir()
    items: list[dict[str, Any]] = []
    for path in sorted(SNAPSHOT_DIR.glob("*.json"), reverse=True):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items.append(
            {
                "id": document.get("id"),
                "name": document.get("name"),
                "created_at": document.get("created_at"),
                "summary": document.get("analysis_summary", {}),
                "source_format": document.get("source_format", "json"),
            }
        )
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return items


def load_snapshot(snapshot_id: str) -> dict[str, Any]:
    _ensure_snapshot_dir()
    target = SNAPSHOT_DIR / f"{snapshot_id}.json"
    if not target.exists():
        raise FileNotFoundError(snapshot_id)
    return json.loads(target.read_text(encoding="utf-8"))
