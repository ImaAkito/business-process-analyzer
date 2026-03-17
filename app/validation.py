from __future__ import annotations

from collections import defaultdict
from typing import Any

import networkx as nx

from .models import ProcessDefinition, ValidationIssue


def _issue(level: str, code: str, message: str, **context: Any) -> ValidationIssue:
    return ValidationIssue(level=level, code=code, message=message, context=context)


def run_logical_validation(
    definition: ProcessDefinition,
    entity_index: dict[str, dict[str, Any]],
) -> tuple[list[ValidationIssue], list[ValidationIssue]]:
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []

    task_graph = nx.DiGraph()
    task_lookup = {task.id: task for task in definition.tasks}
    task_graph.add_nodes_from(task_lookup)

    outgoing_counter: defaultdict[str, int] = defaultdict(int)
    incoming_counter: defaultdict[str, int] = defaultdict(int)

    for task in definition.tasks:
        for predecessor_id in task.predecessor_ids:
            if predecessor_id == task.id:
                errors.append(
                    _issue(
                        "error",
                        "self_referencing_predecessor",
                        f"Задача '{task.name}' ссылается сама на себя как на предшествующую.",
                        task_id=task.id,
                    )
                )
                continue
            if predecessor_id in task_lookup:
                task_graph.add_edge(predecessor_id, task.id)
                outgoing_counter[predecessor_id] += 1
                incoming_counter[task.id] += 1
        for dependency_id in task.depends_on_ids:
            if dependency_id == task.id:
                errors.append(
                    _issue(
                        "error",
                        "self_referencing_dependency",
                        f"Задача '{task.name}' зависит сама от себя.",
                        task_id=task.id,
                    )
                )
                continue
            if dependency_id in task_lookup:
                task_graph.add_edge(dependency_id, task.id)
                outgoing_counter[dependency_id] += 1
                incoming_counter[task.id] += 1

    start_tasks = [
        task
        for task in definition.tasks
        if incoming_counter[task.id] == 0
        or task.trigger_event_ids
    ]
    terminal_tasks = [
        task
        for task in definition.tasks
        if outgoing_counter[task.id] == 0
    ]

    if not start_tasks:
        warnings.append(
            _issue(
                "warning",
                "no_start_tasks",
                "В процессе не определены явные стартовые задачи или события запуска.",
            )
        )
    if not terminal_tasks:
        warnings.append(
            _issue(
                "warning",
                "no_terminal_tasks",
                "В процессе не определены завершающие задачи.",
            )
        )

    if start_tasks:
        reachable: set[str] = set()
        for task in start_tasks:
            reachable.add(task.id)
            reachable.update(nx.descendants(task_graph, task.id))
        for task in definition.tasks:
            if task.id not in reachable:
                warnings.append(
                    _issue(
                        "warning",
                        "unreachable_task",
                        f"Задача '{task.name}' недостижима ни из одной стартовой точки процесса.",
                        task_id=task.id,
                    )
                )

    for task in definition.tasks:
        if incoming_counter[task.id] == 0 and not task.trigger_event_ids:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_incoming_links",
                    f"У задачи '{task.name}' нет входящих переходов или событий запуска.",
                    task_id=task.id,
                )
            )
        if outgoing_counter[task.id] == 0:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_outgoing_links",
                    f"У задачи '{task.name}' нет исходящих переходов.",
                    task_id=task.id,
                )
            )
        if not task.input_ids and not task.trigger_event_ids and incoming_counter[task.id] == 0:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_explicit_entry_data",
                    f"У задачи '{task.name}' нет входящих переходов, событий запуска или входных данных.",
                    task_id=task.id,
                )
            )
        if not task.result_id and not task.output_ids and outgoing_counter[task.id] == 0:
            warnings.append(
                _issue(
                    "warning",
                    "task_without_terminal_output",
                    f"Задача '{task.name}' завершает ветку, но не имеет явного результата или выходных данных.",
                    task_id=task.id,
                )
            )

    for subprocess in definition.subprocesses:
        has_tasks = any(task.subprocess_id == subprocess.id for task in definition.tasks)
        if not has_tasks:
            warnings.append(
                _issue(
                    "warning",
                    "empty_subprocess",
                    f"Подпроцесс '{subprocess.name}' не содержит задач.",
                    subprocess_id=subprocess.id,
                )
            )

    used_resources = {resource_id for task in definition.tasks for resource_id in task.resource_ids}
    for resource in definition.resources:
        if resource.id not in used_resources:
            warnings.append(
                _issue(
                    "warning",
                    "unused_resource",
                    f"Ресурс '{resource.name}' задан в модели, но не используется задачами.",
                    resource_id=resource.id,
                )
            )

    used_performers = {task.performer_id for task in definition.tasks if task.performer_id}
    for performer in definition.performers:
        if performer.id not in used_performers:
            warnings.append(
                _issue(
                    "warning",
                    "unused_performer",
                    f"Исполнитель '{performer.name}' задан в модели, но не назначен ни на одну задачу.",
                    performer_id=performer.id,
                )
            )

    produced_results = {task.result_id for task in definition.tasks if task.result_id}
    for result in definition.results:
        if result.id not in produced_results:
            warnings.append(
                _issue(
                    "warning",
                    "unused_result",
                    f"Результат '{result.name}' задан в модели, но не формируется ни одной задачей.",
                    result_id=result.id,
                )
            )

    generated_documents = {document_id for task in definition.tasks for document_id in task.document_ids}
    for document in definition.documents:
        if document.id not in generated_documents:
            warnings.append(
                _issue(
                    "warning",
                    "unused_document",
                    f"Документ '{document.name}' задан в модели, но не формируется ни одной задачей.",
                    document_id=document.id,
                )
            )

    duplicate_relation_pairs = defaultdict(list)
    for relation in definition.relations:
        duplicate_relation_pairs[(relation.source, relation.target, relation.type)].append(relation)
    for (source, target, relation_type), items in duplicate_relation_pairs.items():
        if len(items) > 1:
            warnings.append(
                _issue(
                    "warning",
                    "duplicate_relation",
                    f"Связь '{relation_type}' между '{source}' и '{target}' объявлена несколько раз.",
                    source=source,
                    target=target,
                    relation_type=relation_type,
                )
            )

    return errors, warnings
