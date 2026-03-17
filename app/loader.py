from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .models import EntityType, ProcessDefinition, ValidationIssue, type_value
from .validation import run_logical_validation


BUILTIN_ENTITY_COLLECTIONS: list[tuple[str, str]] = [
    ("subprocesses", EntityType.SUBPROCESS.value),
    ("tasks", EntityType.TASK.value),
    ("performers", EntityType.PERFORMER.value),
    ("departments", EntityType.DEPARTMENT.value),
    ("resources", EntityType.RESOURCE.value),
    ("events", EntityType.EVENT.value),
    ("input_data", EntityType.INPUT_DATA.value),
    ("output_data", EntityType.OUTPUT_DATA.value),
    ("conditions", EntityType.CONDITION.value),
    ("rules", EntityType.RULE.value),
    ("documents", EntityType.DOCUMENT.value),
    ("results", EntityType.RESULT.value),
]


@dataclass(slots=True)
class LoadedProcess:
    definition: ProcessDefinition | None
    errors: list[ValidationIssue]
    warnings: list[ValidationIssue]
    entity_index: dict[str, dict[str, Any]]


def _issue(level: str, code: str, message: str, **context: Any) -> ValidationIssue:
    return ValidationIssue(level=level, code=code, message=message, context=context)


def _translate_validation_error(entry: dict[str, Any]) -> str:
    error_type = entry.get("type", "")
    field_name = ".".join(str(part) for part in entry.get("loc", []))
    messages = {
        "missing": "Обязательное поле отсутствует.",
        "extra_forbidden": "Обнаружено лишнее поле, которое не поддерживается схемой.",
        "list_type": "Ожидался список значений.",
        "dict_type": "Ожидался объект со структурированными данными.",
        "string_type": "Ожидалась строка.",
        "float_parsing": "Не удалось преобразовать значение в число.",
        "enum": "Указано значение вне допустимого набора.",
    }
    translated = messages.get(error_type)
    if translated:
        return f"{translated} Поле: {field_name}." if field_name else translated
    return str(entry.get("msg", "Ошибка валидации входных данных."))


def load_process_definition(payload: dict[str, Any]) -> LoadedProcess:
    try:
        definition = ProcessDefinition.model_validate(payload)
    except ValidationError as exc:
        errors = [
                _issue(
                    "error",
                    "schema_validation_error",
                    _translate_validation_error(entry),
                    location=".".join(str(part) for part in entry["loc"]),
                    type=entry["type"],
                )
            for entry in exc.errors()
        ]
        return LoadedProcess(
            definition=None,
            errors=errors,
            warnings=[],
            entity_index={},
        )

    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    entity_index: dict[str, dict[str, Any]] = {
        definition.process_id: {
            "type": EntityType.PROCESS.value,
            "label": definition.name,
            "payload": {
                "id": definition.process_id,
                "name": definition.name,
                "description": definition.description,
            },
        }
    }

    def register(entity: Any, entity_type: str) -> None:
        if entity.id in entity_index:
            errors.append(
                _issue(
                    "error",
                    "duplicate_identifier",
                    f"Обнаружен повторяющийся идентификатор '{entity.id}'.",
                    entity_id=entity.id,
                    entity_type=entity_type,
                )
            )
            return
        entity_index[entity.id] = {
            "type": entity_type,
            "label": entity.name,
            "payload": entity.model_dump(mode="json"),
        }

    for collection_name, entity_type in BUILTIN_ENTITY_COLLECTIONS:
        for entity in getattr(definition, collection_name):
            register(entity, entity_type)

    for entity_type, entities in definition.extra_entities.items():
        for entity in entities:
            register(entity, entity_type)

    known_ids = set(entity_index)

    def check_reference(
        owner_id: str,
        reference_id: str | None,
        field_name: str,
        expected_label: str,
        level: str = "error",
    ) -> None:
        if not reference_id:
            return
        if reference_id not in known_ids:
            target = errors if level == "error" else warnings
            target.append(
                _issue(
                    level,
                    "unknown_reference",
                    f"Поле '{field_name}' ссылается на неизвестную сущность типа '{expected_label}' с идентификатором '{reference_id}'.",
                    owner_id=owner_id,
                    field=field_name,
                    reference_id=reference_id,
                    expected_type=expected_label,
                )
            )

    if not definition.performers:
        warnings.append(
            _issue(
                "warning",
                "missing_performers",
                "Исполнители не заданы. Часть семантических запросов будет менее информативной.",
            )
        )
    if not definition.resources:
        warnings.append(
            _issue(
                "warning",
                "missing_resources",
                "Ресурсы не заданы. Анализ общих ресурсов будет пропущен.",
            )
        )
    if not definition.events:
        warnings.append(
            _issue(
                "warning",
                "missing_events",
                "События запуска не заданы.",
            )
        )

    for performer in definition.performers:
        if performer.department_id:
            check_reference(
                performer.id,
                performer.department_id,
                "department_id",
                EntityType.DEPARTMENT.value,
            )

    for task in definition.tasks:
        if not task.performer_id:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_performer",
                    f"Для задачи '{task.name}' не назначен исполнитель.",
                    task_id=task.id,
                )
            )
        if not task.result_id:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_result",
                    f"Для задачи '{task.name}' не задан явный результат.",
                    task_id=task.id,
                )
            )
        if task.task_type == "control_point" and not task.decision_role_id:
            warnings.append(
                _issue(
                    "warning",
                    "control_point_without_decision_role",
                    f"Для контрольной точки '{task.name}' не задана роль принятия решения.",
                    task_id=task.id,
                )
            )

        single_refs = [
            ("performer_id", task.performer_id, EntityType.PERFORMER.value),
            ("department_id", task.department_id, EntityType.DEPARTMENT.value),
            ("subprocess_id", task.subprocess_id, EntityType.SUBPROCESS.value),
            ("result_id", task.result_id, EntityType.RESULT.value),
            ("responsible_role_id", task.responsible_role_id, "role"),
            ("decision_role_id", task.decision_role_id, "role"),
        ]
        for field_name, ref_id, expected_type in single_refs:
            check_reference(task.id, ref_id, field_name, expected_type, level="warning")

        list_refs = [
            ("predecessor_ids", task.predecessor_ids, EntityType.TASK.value),
            ("depends_on_ids", task.depends_on_ids, EntityType.TASK.value),
            ("resource_ids", task.resource_ids, EntityType.RESOURCE.value),
            ("trigger_event_ids", task.trigger_event_ids, EntityType.EVENT.value),
            ("input_ids", task.input_ids, EntityType.INPUT_DATA.value),
            ("output_ids", task.output_ids, EntityType.OUTPUT_DATA.value),
            ("condition_ids", task.condition_ids, EntityType.CONDITION.value),
            ("rule_ids", task.rule_ids, EntityType.RULE.value),
            ("document_ids", task.document_ids, EntityType.DOCUMENT.value),
        ]
        for field_name, ref_ids, expected_type in list_refs:
            for ref_id in ref_ids:
                check_reference(task.id, ref_id, field_name, expected_type)

    for relation in definition.relations:
        check_reference(relation.source, relation.source, "source", "entity")
        check_reference(relation.source, relation.target, "target", "entity")

    logical_errors, logical_warnings = run_logical_validation(definition, entity_index)
    errors.extend(logical_errors)
    warnings.extend(logical_warnings)

    return LoadedProcess(
        definition=definition,
        errors=errors,
        warnings=warnings,
        entity_index=entity_index,
    )


def iter_entity_collections(definition: ProcessDefinition) -> list[tuple[str, str, list[Any]]]:
    collections = [
        (collection_name, entity_type, getattr(definition, collection_name))
        for collection_name, entity_type in BUILTIN_ENTITY_COLLECTIONS
    ]
    collections.extend(
        (entity_type, entity_type, entities)
        for entity_type, entities in definition.extra_entities.items()
    )
    return collections
