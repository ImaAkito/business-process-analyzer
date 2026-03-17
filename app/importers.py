from __future__ import annotations

import json
from typing import Any


SCALAR_PROCESS_FIELDS = {"process_id", "name", "description"}
LIST_FIELD_ALIASES = {
    "predecessor": "predecessor_ids",
    "predecessors": "predecessor_ids",
    "depends_on": "depends_on_ids",
    "dependency": "depends_on_ids",
    "resource": "resource_ids",
    "resources": "resource_ids",
    "event": "trigger_event_ids",
    "events": "trigger_event_ids",
    "trigger": "trigger_event_ids",
    "input": "input_ids",
    "inputs": "input_ids",
    "output": "output_ids",
    "outputs": "output_ids",
    "condition": "condition_ids",
    "conditions": "condition_ids",
    "rule": "rule_ids",
    "rules": "rule_ids",
    "document": "document_ids",
    "documents": "document_ids",
}
SINGLE_FIELD_ALIASES = {
    "performer": "performer_id",
    "department": "department_id",
    "subprocess": "subprocess_id",
    "result": "result_id",
    "task_type": "task_type",
    "duration": "duration_minutes",
    "duration_minutes": "duration_minutes",
    "error_probability": "error_probability",
    "responsible_role": "responsible_role_id",
    "decision_role": "decision_role_id",
    "description": "description",
}
BUILTIN_ENTITY_SECTIONS = {
    "subprocesses",
    "tasks",
    "performers",
    "departments",
    "resources",
    "events",
    "input_data",
    "output_data",
    "conditions",
    "rules",
    "documents",
    "results",
    "relations",
}


def parse_source(raw_input: str, source_format: str = "auto") -> tuple[dict[str, Any], str]:
    normalized_format = (source_format or "auto").strip().lower()
    content = raw_input.strip()
    if not content:
        raise ValueError("Входной текст пуст.")

    if normalized_format in {"auto", "json"}:
        if normalized_format == "json" or content.startswith("{") or content.startswith("["):
            try:
                payload = json.loads(content)
            except json.JSONDecodeError:
                if normalized_format == "json":
                    raise
            else:
                if not isinstance(payload, dict):
                    raise ValueError("JSON-вход должен описывать один объект процесса.")
                return payload, "json"

    if normalized_format not in {"auto", "text"}:
        raise ValueError(f"Неподдерживаемый формат входных данных: '{source_format}'.")
    return parse_text_process(content), "text"


def parse_text_process(raw_input: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "subprocesses": [],
        "tasks": [],
        "performers": [],
        "departments": [],
        "resources": [],
        "events": [],
        "input_data": [],
        "output_data": [],
        "conditions": [],
        "rules": [],
        "documents": [],
        "results": [],
        "relations": [],
        "extra_entities": {},
    }

    current_section: str | None = None
    for raw_line in raw_input.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].strip().lower()
            continue

        if current_section is None:
            key, value = _parse_key_value(line)
            if key not in SCALAR_PROCESS_FIELDS:
                raise ValueError(f"Поле верхнего уровня '{key}' не поддерживается в текстовом формате.")
            payload[key] = value
            continue

        if current_section == "relations":
            payload["relations"].append(_parse_relation_line(line))
            continue

        parsed_entity = _parse_entity_line(line, section=current_section)
        if current_section in BUILTIN_ENTITY_SECTIONS:
            payload[current_section].append(parsed_entity)
        else:
            payload["extra_entities"].setdefault(current_section, []).append(parsed_entity)

    if "process_id" not in payload or "name" not in payload:
        raise ValueError("В текстовом формате перед секциями должны быть заданы поля 'process_id' и 'name'.")
    return payload


def _parse_key_value(line: str) -> tuple[str, str]:
    if ":" not in line:
        raise ValueError(f"Ожидалась строка вида 'key: value', получено: '{line}'.")
    key, value = line.split(":", 1)
    return key.strip(), value.strip()


def _parse_relation_line(line: str) -> dict[str, str]:
    segments = [segment.strip() for segment in line.split("|")]
    if len(segments) < 2 or "->" not in segments[0]:
        raise ValueError(
            "Строка связи должна иметь вид 'source -> target | relation_type | description=...'."
        )
    source, target = [item.strip() for item in segments[0].split("->", 1)]
    relation_type = segments[1].strip().lower()
    description = None
    for segment in segments[2:]:
        if "=" in segment:
            key, value = [item.strip() for item in segment.split("=", 1)]
            if key == "description":
                description = value
    relation = {"source": source, "target": target, "type": relation_type}
    if description:
        relation["description"] = description
    return relation


def _parse_entity_line(line: str, section: str) -> dict[str, Any]:
    segments = [segment.strip() for segment in line.split("|") if segment.strip()]
    if len(segments) < 2:
        raise ValueError(
            f"Секция '{section}' ожидает как минимум формат 'id | name' в каждой строке."
        )

    entity: dict[str, Any] = {"id": segments[0], "name": segments[1]}
    attributes: dict[str, Any] = {}
    for segment in segments[2:]:
        if "=" not in segment:
            continue
        key, value = [item.strip() for item in segment.split("=", 1)]
        if key in SINGLE_FIELD_ALIASES:
            entity[SINGLE_FIELD_ALIASES[key]] = value
            continue
        if key in LIST_FIELD_ALIASES:
            entity[LIST_FIELD_ALIASES[key]] = _split_list_value(value)
            continue
        if key == "attributes":
            attributes.update(_parse_attributes(value))
            continue
        attributes[key] = value

    if attributes:
        entity["attributes"] = attributes
    return entity


def _split_list_value(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_attributes(value: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for segment in value.split(","):
        if "=" not in segment:
            continue
        key, item_value = [item.strip() for item in segment.split("=", 1)]
        result[key] = item_value
    return result
