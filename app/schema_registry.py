from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import EntityType, RelationType


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "schema_registry.json"


DEFAULT_SCHEMA = {
    "entity_labels": {
        EntityType.PROCESS.value: "Процесс",
        EntityType.SUBPROCESS.value: "Подпроцесс",
        EntityType.TASK.value: "Задача",
        EntityType.PERFORMER.value: "Исполнитель",
        EntityType.DEPARTMENT.value: "Подразделение",
        EntityType.RESOURCE.value: "Ресурс",
        EntityType.EVENT.value: "Событие",
        EntityType.INPUT_DATA.value: "Входные данные",
        EntityType.OUTPUT_DATA.value: "Выходные данные",
        EntityType.CONDITION.value: "Условие",
        EntityType.RULE.value: "Правило",
        EntityType.DOCUMENT.value: "Документ",
        EntityType.RESULT.value: "Результат",
        "role": "Процессная роль",
    },
    "relation_labels": {
        RelationType.CONTAINS.value: "входит в состав",
        RelationType.PRECEDES.value: "предшествует",
        RelationType.FOLLOWS.value: "следует за",
        RelationType.EXECUTED_BY.value: "выполняется исполнителем",
        RelationType.USES_RESOURCE.value: "использует ресурс",
        RelationType.PRODUCES_RESULT.value: "формирует результат",
        RelationType.INITIATED_BY_EVENT.value: "инициируется событием",
        RelationType.DEPENDS_ON.value: "зависит от",
        RelationType.GENERATES_DOCUMENT.value: "порождает документ",
        RelationType.CONTROLLED_BY_RULE.value: "контролируется правилом",
        RelationType.BELONGS_TO_DEPARTMENT.value: "относится к подразделению",
        RelationType.CONSUMES_INPUT.value: "использует вход",
        RelationType.PRODUCES_OUTPUT.value: "формирует выход",
        RelationType.HAS_CONDITION.value: "проверяется условием",
        "owned_by_role": "отвечает роль",
        "decision_owned_by_role": "решение за ролью",
    },
    "supported_formats": {
        "json": "Структурированный JSON",
        "text": "Упрощённое текстовое описание",
    },
}


def load_schema_registry() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return DEFAULT_SCHEMA
    try:
        payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SCHEMA
    merged = DEFAULT_SCHEMA | payload
    merged["entity_labels"] = DEFAULT_SCHEMA["entity_labels"] | payload.get("entity_labels", {})
    merged["relation_labels"] = DEFAULT_SCHEMA["relation_labels"] | payload.get("relation_labels", {})
    merged["supported_formats"] = DEFAULT_SCHEMA["supported_formats"] | payload.get("supported_formats", {})
    return merged
