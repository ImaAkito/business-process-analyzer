from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from .analyzer import _build_task_graph
from .semantic_model import SemanticGraph, build_entity_catalog


def _task_type_label(value: str) -> str:
    labels = {
        "manual": "ручная",
        "automatic": "автоматическая",
        "control_point": "контрольная точка",
    }
    return labels.get(value, value)


def _paths_to_target(task_graph, target: str, limit: int = 6) -> list[list[str]]:
    reverse_graph = task_graph.reverse(copy=True)
    paths: list[list[str]] = []

    def walk(node: str, path: list[str], visited: set[str]) -> None:
        if len(paths) >= limit:
            return
        predecessors = [item for item in reverse_graph.successors(node) if item not in visited]
        if not predecessors:
            paths.append(list(reversed(path)))
            return
        for predecessor in predecessors:
            walk(predecessor, [predecessor, *path], visited | {predecessor})

    walk(target, [target], {target})
    return paths[:limit]


def _task_by_id(model: SemanticGraph, task_id: str):
    return next((task for task in model.definition.tasks if task.id == task_id), None)


def query_tasks_for_performer(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    items = [
        {"id": task.id, "label": task.name}
        for task in model.definition.tasks
        if task.performer_id == target_id
    ]
    return {
        "title": "Задачи исполнителя",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранного исполнителя задачи не найдены.",
    }


def query_tasks_for_role(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    items = [
        {
            "id": task.id,
            "label": task.name,
            "type": "task",
            "meta": [
                f"тип: {_task_type_label(task.task_type.value)}",
                f"исполнитель: {model.label_for(task.performer_id)}" if task.performer_id else None,
            ],
        }
        for task in model.definition.tasks
        if task.responsible_role_id == target_id
    ]
    return {
        "title": "Этапы по ответственной роли",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранной роли ответственные этапы не найдены.",
    }


def query_decisions_for_role(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    items = [
        {
            "id": task.id,
            "label": task.name,
            "type": "task",
            "meta": [
                "роль принимает решение",
                f"исполнитель: {model.label_for(task.performer_id)}" if task.performer_id else None,
            ],
        }
        for task in model.definition.tasks
        if task.decision_role_id == target_id
    ]
    return {
        "title": "Этапы по роли принятия решения",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранной роли задачи принятия решения не найдены.",
    }


def query_chain_to_result(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    task_graph = _build_task_graph(model)
    target_tasks = [task.id for task in model.definition.tasks if task.result_id == target_id]
    paths: list[list[dict[str, str]]] = []
    for task_id in target_tasks:
        for path in _paths_to_target(task_graph, task_id):
            paths.append([{"id": current_id, "label": model.label_for(current_id)} for current_id in path])
    return {
        "title": "Цепочка задач к результату",
        "target_label": model.label_for(target_id),
        "items": paths,
        "empty_message": "Связанные цепочки задач для результата не найдены.",
        "mode": "paths",
    }


def query_tasks_by_resource(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    items = [
        {
            "id": task.id,
            "label": task.name,
            "meta": [
                f"тип: {_task_type_label(task.task_type.value)}",
                f"длительность: {task.duration_minutes} мин" if task.duration_minutes is not None else None,
            ],
        }
        for task in model.definition.tasks
        if target_id in task.resource_ids
    ]
    return {
        "title": "Задачи, зависящие от ресурса",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Выбранный ресурс не используется задачами процесса.",
    }


def query_elements_by_event(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    related_ids = set(model.graph.predecessors(target_id)) | set(model.graph.successors(target_id))
    items = [
        {"id": entity_id, "label": model.label_for(entity_id), "type": model.type_for(entity_id)}
        for entity_id in sorted(related_ids, key=model.label_for)
    ]
    return {
        "title": "Элементы, связанные с событием",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранного события связанные элементы не найдены.",
    }


def query_subprocesses_by_department(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    performer_ids = {
        performer.id for performer in model.definition.performers if performer.department_id == target_id
    }
    subprocess_ids = {
        task.subprocess_id
        for task in model.definition.tasks
        if task.subprocess_id and (task.performer_id in performer_ids or task.department_id == target_id)
    }
    items = [
        {"id": subprocess_id, "label": model.label_for(subprocess_id)}
        for subprocess_id in sorted(subprocess_ids, key=model.label_for)
    ]
    return {
        "title": "Подпроцессы подразделения",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Подпроцессы для выбранного подразделения не найдены.",
    }


def query_top_dependencies(model: SemanticGraph, target_id: str | None = None) -> dict[str, Any]:
    scores = defaultdict(int)
    for node_id in model.graph.nodes:
        scores[node_id] = model.graph.in_degree(node_id) + model.graph.out_degree(node_id)
    items = [
        {
            "id": node_id,
            "label": model.label_for(node_id),
            "type": model.type_for(node_id),
            "dependency_score": score,
        }
        for node_id, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:8]
    ]
    return {
        "title": "Элементы с наибольшим количеством зависимостей",
        "target_label": None,
        "items": items,
        "empty_message": "Зависимости в модели не обнаружены.",
    }


def query_elements_by_document(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    related_ids = set(model.graph.predecessors(target_id)) | set(model.graph.successors(target_id))
    items = [
        {"id": entity_id, "label": model.label_for(entity_id), "type": model.type_for(entity_id)}
        for entity_id in sorted(related_ids, key=model.label_for)
    ]
    return {
        "title": "Элементы, связанные с документом",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранного документа связанные элементы не найдены.",
    }


def query_elements_by_rule(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    related_ids = set(model.graph.predecessors(target_id)) | set(model.graph.successors(target_id))
    items = [
        {"id": entity_id, "label": model.label_for(entity_id), "type": model.type_for(entity_id)}
        for entity_id in sorted(related_ids, key=model.label_for)
    ]
    return {
        "title": "Элементы, контролируемые правилом",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Для выбранного правила связанные элементы не найдены.",
    }


def query_neighbors_of_entity(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    related_ids = set(model.graph.predecessors(target_id)) | set(model.graph.successors(target_id))
    items = [
        {"id": entity_id, "label": model.label_for(entity_id), "type": model.type_for(entity_id)}
        for entity_id in sorted(related_ids, key=model.label_for)
    ]
    return {
        "title": "Соседние элементы графа",
        "target_label": model.label_for(target_id),
        "items": items,
        "empty_message": "Соседние элементы для выбранной сущности не найдены.",
    }


def query_stage_responsibility(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    task = _task_by_id(model, target_id)
    if task is None:
        raise KeyError(target_id)

    items = []
    if task.performer_id:
        items.append(
            {
                "id": task.performer_id,
                "label": f"Исполнитель: {model.label_for(task.performer_id)}",
                "type": "performer",
            }
        )
    if task.responsible_role_id:
        items.append(
            {
                "id": task.responsible_role_id,
                "label": f"Ответственная роль: {model.label_for(task.responsible_role_id)}",
                "type": "role",
            }
        )
    if task.department_id:
        items.append(
            {
                "id": task.department_id,
                "label": f"Подразделение: {model.label_for(task.department_id)}",
                "type": "department",
            }
        )
    if task.subprocess_id:
        items.append(
            {
                "id": task.subprocess_id,
                "label": f"Подпроцесс: {model.label_for(task.subprocess_id)}",
                "type": "subprocess",
            }
        )
    items.append(
        {
            "id": task.id,
            "label": f"Тип задачи: {_task_type_label(task.task_type.value)}",
            "type": "task",
        }
    )

    return {
        "title": "Ответственные за этап",
        "target_label": task.name,
        "items": items,
        "empty_message": "Для выбранного этапа ответственные не определены.",
    }


def query_stage_decision_owner(model: SemanticGraph, target_id: str) -> dict[str, Any]:
    task = _task_by_id(model, target_id)
    if task is None:
        raise KeyError(target_id)

    items = []
    if task.decision_role_id:
        items.append(
            {
                "id": task.decision_role_id,
                "label": f"Роль принятия решения: {model.label_for(task.decision_role_id)}",
                "type": "role",
            }
        )
    if task.performer_id:
        items.append(
            {
                "id": task.performer_id,
                "label": f"Исполнитель этапа: {model.label_for(task.performer_id)}",
                "type": "performer",
            }
        )
    items.append(
        {
            "id": task.id,
            "label": f"Тип задачи: {_task_type_label(task.task_type.value)}",
            "type": "task",
        }
    )
    return {
        "title": "Ответственные за решение",
        "target_label": task.name,
        "items": items,
        "empty_message": "Для выбранного этапа роль принятия решения не задана.",
    }


QUERY_REGISTRY: dict[str, dict[str, Any]] = {
    "tasks_by_performer": {
        "label": "Задачи исполнителя",
        "target_type": "performer",
        "handler": query_tasks_for_performer,
    },
    "tasks_by_role": {
        "label": "Этапы по роли",
        "target_type": "role",
        "handler": query_tasks_for_role,
    },
    "decisions_by_role": {
        "label": "Решения по роли",
        "target_type": "role",
        "handler": query_decisions_for_role,
    },
    "chain_to_result": {
        "label": "Цепочка к результату",
        "target_type": "result",
        "handler": query_chain_to_result,
    },
    "tasks_by_resource": {
        "label": "Задачи по ресурсу",
        "target_type": "resource",
        "handler": query_tasks_by_resource,
    },
    "elements_by_event": {
        "label": "Элементы по событию",
        "target_type": "event",
        "handler": query_elements_by_event,
    },
    "subprocesses_by_department": {
        "label": "Подпроцессы подразделения",
        "target_type": "department",
        "handler": query_subprocesses_by_department,
    },
    "elements_by_document": {
        "label": "Элементы по документу",
        "target_type": "document",
        "handler": query_elements_by_document,
    },
    "elements_by_rule": {
        "label": "Элементы по правилу",
        "target_type": "rule",
        "handler": query_elements_by_rule,
    },
    "neighbors_of_entity": {
        "label": "Соседи выбранной сущности",
        "target_type": "any_entity",
        "handler": query_neighbors_of_entity,
    },
    "responsibility_for_stage": {
        "label": "Кто отвечает за этап",
        "target_type": "task",
        "handler": query_stage_responsibility,
    },
    "decision_owner_for_stage": {
        "label": "Кто отвечает за решение",
        "target_type": "task",
        "handler": query_stage_decision_owner,
    },
    "top_dependencies": {
        "label": "Наиболее зависимые элементы",
        "target_type": None,
        "handler": query_top_dependencies,
    },
}


def build_query_catalog(model: SemanticGraph) -> list[dict[str, Any]]:
    entity_catalog = build_entity_catalog(model)
    catalog = []
    for query_name, definition in QUERY_REGISTRY.items():
        target_type = definition["target_type"]
        targets = entity_catalog.get(target_type, []) if target_type else []
        if target_type and not targets:
            continue
        catalog.append(
            {
                "name": query_name,
                "label": definition["label"],
                "target_type": target_type,
                "targets": targets,
            }
        )
    return catalog


def run_query(model: SemanticGraph, query_name: str, target_id: str | None = None) -> dict[str, Any]:
    if query_name not in QUERY_REGISTRY:
        raise KeyError(f"Unknown query '{query_name}'.")
    handler: Callable[..., dict[str, Any]] = QUERY_REGISTRY[query_name]["handler"]
    if QUERY_REGISTRY[query_name]["target_type"] and not target_id:
        raise ValueError("A target identifier is required for this query.")
    result = handler(model, target_id)
    result["query_name"] = query_name
    return result
