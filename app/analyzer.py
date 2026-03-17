from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import networkx as nx

from .models import TaskDefinition, TaskType
from .semantic_model import SemanticGraph


TASK_FLOW_RELATIONS = {"precedes", "depends_on", "follows"}
DEFAULT_DURATIONS = {
    TaskType.MANUAL.value: 30.0,
    TaskType.AUTOMATIC.value: 10.0,
    TaskType.CONTROL_POINT.value: 18.0,
}
DEFAULT_ERROR_PROBABILITIES = {
    TaskType.MANUAL.value: 0.12,
    TaskType.AUTOMATIC.value: 0.03,
    TaskType.CONTROL_POINT.value: 0.08,
}
HIGHLIGHT_PRIORITY = [
    "cycle",
    "high_risk",
    "bottleneck",
    "duplicate",
    "isolated",
    "no_incoming",
    "no_outgoing",
]


def _normalize_name(value: str) -> str:
    return " ".join(str(value).strip().lower().split())


def _task_ref(model: SemanticGraph, task_id: str) -> dict[str, str]:
    return {"id": task_id, "label": model.label_for(task_id)}


def _paths_from(
    graph: nx.DiGraph,
    start: str,
    terminal_ids: set[str],
    *,
    limit: int = 8,
) -> list[list[str]]:
    paths: list[list[str]] = []

    def walk(node: str, path: list[str], visited: set[str]) -> None:
        if len(paths) >= limit:
            return
        successors = [item for item in graph.successors(node) if item not in visited]
        if not successors or node in terminal_ids:
            paths.append(path.copy())
            return
        for successor in successors:
            walk(successor, [*path, successor], visited | {successor})

    walk(start, [start], {start})
    return paths


def _effective_duration(task: TaskDefinition) -> float:
    if task.duration_minutes is not None:
        return float(task.duration_minutes)
    return DEFAULT_DURATIONS.get(task.task_type.value, 0.0)


def _effective_error_probability(task: TaskDefinition) -> float:
    if task.error_probability is not None:
        return float(task.error_probability)
    return DEFAULT_ERROR_PROBABILITIES.get(task.task_type.value, 0.0)


def _build_task_graph(model: SemanticGraph) -> nx.DiGraph:
    task_lookup = {task.id: task for task in model.definition.tasks}
    graph = nx.DiGraph()
    graph.add_nodes_from(task_lookup)

    for task in model.definition.tasks:
        for predecessor_id in task.predecessor_ids:
            if predecessor_id in task_lookup:
                graph.add_edge(predecessor_id, task.id, relation="precedes")
        for dependency_id in task.depends_on_ids:
            if dependency_id in task_lookup:
                graph.add_edge(dependency_id, task.id, relation="depends_on")

    for relation in model.definition.relations:
        if relation.source not in task_lookup or relation.target not in task_lookup:
            continue
        if relation.type not in TASK_FLOW_RELATIONS:
            continue
        if relation.type == "follows":
            graph.add_edge(relation.target, relation.source, relation="follows")
        else:
            graph.add_edge(relation.source, relation.target, relation=relation.type)

    return graph


def _find_suspicious_loops(model: SemanticGraph, task_graph: nx.DiGraph) -> tuple[list[list[str]], list[list[str]]]:
    observed_loops: list[list[str]] = []
    suspicious_loops: list[list[str]] = []

    for component in nx.strongly_connected_components(task_graph):
        component_list = sorted(component, key=model.label_for)
        if len(component_list) == 1 and not task_graph.has_edge(component_list[0], component_list[0]):
            continue

        observed_loops.append(component_list)
        component_ids = set(component_list)
        has_exit = any(
            successor not in component_ids
            for node_id in component_ids
            for successor in task_graph.successors(node_id)
        )
        if not has_exit:
            suspicious_loops.append(component_list)

    return observed_loops, suspicious_loops


def _find_duplicate_tasks(model: SemanticGraph) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[TaskDefinition]] = defaultdict(list)
    for task in model.definition.tasks:
        signature = (
            _normalize_name(task.name),
            task.performer_id or "",
            task.task_type.value,
            tuple(sorted(task.predecessor_ids)),
            tuple(sorted(task.depends_on_ids)),
            tuple(sorted(task.resource_ids)),
            tuple(sorted(task.input_ids)),
            tuple(sorted(task.output_ids)),
            task.result_id or "",
        )
        groups[signature].append(task)

    duplicates: list[dict[str, Any]] = []
    for signature, items in groups.items():
        if len(items) < 2:
            continue
        ordered = sorted(items, key=lambda current: current.name.lower())
        duplicates.append(
            {
                "task_ids": [task.id for task in ordered],
                "labels": [task.name for task in ordered],
                "task_type": signature[2],
            }
        )
    duplicates.sort(key=lambda item: item["labels"][0].lower())
    return duplicates


def _compute_task_metrics(model: SemanticGraph) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    for task in sorted(model.definition.tasks, key=lambda current: current.name.lower()):
        metrics.append(
            {
                "id": task.id,
                "label": task.name,
                "task_type": task.task_type.value,
                "duration_minutes": round(_effective_duration(task), 2),
                "error_probability": round(_effective_error_probability(task), 4),
                "performer_id": task.performer_id,
                "performer_label": model.label_for(task.performer_id) if task.performer_id else None,
                "responsible_role_id": task.responsible_role_id,
                "responsible_role_label": model.label_for(task.responsible_role_id)
                if task.responsible_role_id
                else None,
                "decision_role_id": task.decision_role_id,
                "decision_role_label": model.label_for(task.decision_role_id)
                if task.decision_role_id
                else None,
            }
        )
    return metrics


def _compute_task_type_distribution(model: SemanticGraph) -> dict[str, Any]:
    counts = Counter(task.task_type.value for task in model.definition.tasks)
    total = max(len(model.definition.tasks), 1)
    shares = {
        task_type: round(counts.get(task_type, 0) / total, 4)
        for task_type in (
            TaskType.MANUAL.value,
            TaskType.AUTOMATIC.value,
            TaskType.CONTROL_POINT.value,
        )
    }
    return {
        "counts": dict(counts),
        "shares": shares,
        "manual_count": counts.get(TaskType.MANUAL.value, 0),
        "automatic_count": counts.get(TaskType.AUTOMATIC.value, 0),
        "control_point_count": counts.get(TaskType.CONTROL_POINT.value, 0),
        "total_tasks": len(model.definition.tasks),
    }


def _percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = max(0, min(len(ordered) - 1, int(round((len(ordered) - 1) * ratio))))
    return ordered[position]


def _compute_performer_load(model: SemanticGraph) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    performer_tasks: dict[str, list[TaskDefinition]] = defaultdict(list)
    for task in model.definition.tasks:
        if task.performer_id:
            performer_tasks[task.performer_id].append(task)

    performers: list[dict[str, Any]] = []
    for performer in model.definition.performers:
        tasks = performer_tasks.get(performer.id, [])
        task_count = len(tasks)
        total_duration = sum(_effective_duration(task) for task in tasks)
        average_error = (
            sum(_effective_error_probability(task) for task in tasks) / task_count
            if task_count
            else 0.0
        )
        manual_count = sum(task.task_type == TaskType.MANUAL for task in tasks)
        control_count = sum(task.task_type == TaskType.CONTROL_POINT for task in tasks)
        performers.append(
            {
                "id": performer.id,
                "label": performer.name,
                "department_id": performer.department_id,
                "department_label": model.label_for(performer.department_id)
                if performer.department_id
                else None,
                "task_count": task_count,
                "total_duration_minutes": round(total_duration, 2),
                "average_error_probability": round(average_error, 4),
                "manual_task_count": manual_count,
                "control_point_count": control_count,
                "load_score": 0.0,
                "load_level": "low",
            }
        )

    total_duration_all = sum(item["total_duration_minutes"] for item in performers)
    total_tasks_all = sum(item["task_count"] for item in performers)
    total_control_all = sum(item["control_point_count"] for item in performers)
    total_manual_all = sum(item["manual_task_count"] for item in performers)

    for item in performers:
        duration_share = item["total_duration_minutes"] / total_duration_all if total_duration_all else 0.0
        task_share = item["task_count"] / total_tasks_all if total_tasks_all else 0.0
        control_share = item["control_point_count"] / total_control_all if total_control_all else 0.0
        manual_share = item["manual_task_count"] / total_manual_all if total_manual_all else 0.0

        components = [duration_share, task_share]
        if total_control_all:
            components.append(control_share)
        if total_manual_all:
            components.append(manual_share)

        load_index = sum(components) / len(components) if components else 0.0
        item["duration_share"] = round(duration_share, 4)
        item["task_share"] = round(task_share, 4)
        item["control_share"] = round(control_share, 4)
        item["manual_share"] = round(manual_share, 4)
        item["load_score"] = round(load_index, 4)

    max_score = max((item["load_score"] for item in performers), default=0.0)
    for item in performers:
        utilization_percent = int(round(item["load_score"] / max_score * 100)) if max_score > 0 else 0
        item["utilization_percent"] = utilization_percent
        if utilization_percent >= 85:
            item["load_level"] = "critical"
        elif utilization_percent >= 65:
            item["load_level"] = "high"
        elif utilization_percent >= 35:
            item["load_level"] = "medium"
        else:
            item["load_level"] = "low"

    performers.sort(key=lambda item: (-item["load_score"], item["label"].lower()))
    overloaded = [
        item for item in performers if item["load_level"] in {"high", "critical"}
    ]
    return performers, overloaded


def _compute_shared_resources(model: SemanticGraph) -> list[dict[str, Any]]:
    usage: dict[str, list[TaskDefinition]] = defaultdict(list)
    for task in model.definition.tasks:
        for resource_id in task.resource_ids:
            usage[resource_id].append(task)

    shared: list[dict[str, Any]] = []
    for resource_id, tasks in usage.items():
        if len(tasks) < 2:
            continue
        ordered_tasks = sorted(tasks, key=lambda current: current.name.lower())
        shared.append(
            {
                "id": resource_id,
                "label": model.label_for(resource_id),
                "task_count": len(ordered_tasks),
                "tasks": [_task_ref(model, task.id) for task in ordered_tasks],
            }
        )
    shared.sort(key=lambda item: (-item["task_count"], item["label"].lower()))
    return shared


def _compute_high_connectivity_nodes(model: SemanticGraph) -> list[dict[str, Any]]:
    ranked = []
    for node_id in model.graph.nodes:
        degree = model.graph.in_degree(node_id) + model.graph.out_degree(node_id)
        if degree < 3:
            continue
        ranked.append(
            {
                "id": node_id,
                "label": model.label_for(node_id),
                "type": model.type_for(node_id),
                "degree": degree,
            }
        )
    ranked.sort(key=lambda item: (-item["degree"], item["label"].lower()))
    return ranked[:10]


def _compute_execution_sequences(
    model: SemanticGraph,
    task_graph: nx.DiGraph,
) -> tuple[list[list[dict[str, str]]], list[list[dict[str, str]]]]:
    if not task_graph.nodes:
        return [], []

    start_ids = sorted(
        [
            task.id
            for task in model.definition.tasks
            if task_graph.in_degree(task.id) == 0 or task.trigger_event_ids
        ],
        key=model.label_for,
    )
    if not start_ids:
        start_ids = sorted(task_graph.nodes, key=model.label_for)

    terminal_ids = {
        task.id
        for task in model.definition.tasks
        if task_graph.out_degree(task.id) == 0
    }
    if not terminal_ids:
        terminal_ids = set(task_graph.nodes)

    unique_paths: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    for start_id in start_ids:
        for path in _paths_from(task_graph, start_id, terminal_ids, limit=4):
            key = tuple(path)
            if key in seen:
                continue
            seen.add(key)
            unique_paths.append(path)
            if len(unique_paths) >= 8:
                break
        if len(unique_paths) >= 8:
            break

    unique_paths.sort(key=lambda item: (-len(item), " ".join(item)))
    longest = unique_paths[:3]
    sequences = [
        [_task_ref(model, task_id) for task_id in path]
        for path in sorted(unique_paths[:6], key=lambda item: (len(item), item))
    ]
    longest_paths = [[_task_ref(model, task_id) for task_id in path] for path in longest]
    return sequences, longest_paths


def _max_control_chain(task_graph: nx.DiGraph, control_task_ids: set[str]) -> int:
    max_length = 0

    def walk(node_id: str, visited: set[str]) -> int:
        next_lengths = [
            walk(successor, visited | {successor})
            for successor in task_graph.successors(node_id)
            if successor in control_task_ids and successor not in visited
        ]
        return 1 + (max(next_lengths) if next_lengths else 0)

    for task_id in control_task_ids:
        max_length = max(max_length, walk(task_id, {task_id}))
    return max_length


def _compute_process_quality_issues(
    model: SemanticGraph,
    task_graph: nx.DiGraph,
    distribution: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    manual_issues: list[dict[str, Any]] = []
    approval_issues: list[dict[str, Any]] = []

    total_tasks = max(distribution["total_tasks"], 1)
    manual_share = distribution["manual_count"] / total_tasks
    control_share = distribution["control_point_count"] / total_tasks
    manual_tasks = [task for task in model.definition.tasks if task.task_type == TaskType.MANUAL]
    control_tasks = [
        task for task in model.definition.tasks if task.task_type == TaskType.CONTROL_POINT
    ]
    control_task_ids = {task.id for task in control_tasks}
    max_control_chain = _max_control_chain(task_graph, control_task_ids) if control_task_ids else 0

    if distribution["manual_count"] >= 3 and manual_share >= 0.5:
        manual_issues.append(
            {
                "count": distribution["manual_count"],
                "share": round(manual_share, 4),
                "labels": [task.name for task in sorted(manual_tasks, key=lambda current: current.name.lower())],
            }
        )

    if distribution["control_point_count"] >= 3 or control_share >= 0.3 or max_control_chain >= 2:
        approval_issues.append(
            {
                "count": distribution["control_point_count"],
                "share": round(control_share, 4),
                "max_chain": max_control_chain,
                "labels": [task.name for task in sorted(control_tasks, key=lambda current: current.name.lower())],
            }
        )

    return manual_issues, approval_issues


def _compute_high_risk_tasks(model: SemanticGraph) -> list[dict[str, Any]]:
    durations = [_effective_duration(task) for task in model.definition.tasks]
    duration_threshold = _percentile(durations, 0.75)
    risky: list[dict[str, Any]] = []
    for task in model.definition.tasks:
        duration = _effective_duration(task)
        error_probability = _effective_error_probability(task)
        risk_reasons: list[str] = []

        if error_probability >= 0.15:
            risk_reasons.append("high_error_probability")
        if error_probability >= 0.1 and duration >= duration_threshold:
            risk_reasons.append("combined_duration_and_error")
        if task.task_type == TaskType.CONTROL_POINT and error_probability >= 0.08:
            risk_reasons.append("control_point_with_risk")
        if task.task_type == TaskType.MANUAL and duration >= duration_threshold and error_probability >= 0.08:
            risk_reasons.append("long_manual_operation")

        if not risk_reasons:
            continue

        risk_level = "medium"
        if error_probability >= 0.2 or len(risk_reasons) >= 3:
            risk_level = "critical"
        elif error_probability >= 0.15 or len(risk_reasons) >= 2:
            risk_level = "high"
        risky.append(
            {
                "id": task.id,
                "label": task.name,
                "task_type": task.task_type.value,
                "duration_minutes": round(duration, 2),
                "error_probability": round(error_probability, 4),
                "risk_level": risk_level,
                "risk_reasons": risk_reasons,
                "performer_label": model.label_for(task.performer_id) if task.performer_id else None,
            }
        )
    level_rank = {"critical": 3, "high": 2, "medium": 1}
    risky.sort(
        key=lambda item: (
            -level_rank.get(item["risk_level"], 0),
            -item["error_probability"],
            -item["duration_minutes"],
            item["label"].lower(),
        )
    )
    return risky


def _compute_bottlenecks(
    model: SemanticGraph,
    task_graph: nx.DiGraph,
    performer_load: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    load_map = {item["id"]: item for item in performer_load}
    bottlenecks: list[dict[str, Any]] = []

    for task in model.definition.tasks:
        reasons: list[str] = []
        in_degree = task_graph.in_degree(task.id)
        out_degree = task_graph.out_degree(task.id)
        if in_degree + out_degree >= 4 and in_degree and out_degree:
            reasons.append("high_intermediation")
        if in_degree >= 2:
            reasons.append("many_prerequisites")
        if out_degree >= 2:
            reasons.append("many_dependents")
        if _effective_duration(task) >= 40:
            reasons.append("long_duration")
        if _effective_error_probability(task) >= 0.12:
            reasons.append("high_error_probability")
        performer_data = load_map.get(task.performer_id or "")
        if performer_data and performer_data["load_level"] in {"high", "critical"}:
            reasons.append("assigned_to_busy_performer")

        if reasons:
            bottlenecks.append(
                {
                    "id": task.id,
                    "label": task.name,
                    "reasons": reasons,
                }
            )

    bottlenecks.sort(key=lambda item: (-len(item["reasons"]), item["label"].lower()))
    return bottlenecks[:10]


def _build_problem_maps(
    suspicious_loops: list[list[str]],
    duplicates: list[dict[str, Any]],
    no_incoming: list[dict[str, Any]],
    no_outgoing: list[dict[str, Any]],
    isolated: list[dict[str, Any]],
    bottlenecks: list[dict[str, Any]],
    high_risk_tasks: list[dict[str, Any]],
) -> tuple[dict[str, str], dict[str, list[str]]]:
    problem_map: dict[str, list[str]] = defaultdict(list)

    for cycle in suspicious_loops:
        for task_id in cycle:
            problem_map[task_id].append("cycle")
    for group in duplicates:
        for task_id in group["task_ids"]:
            problem_map[task_id].append("duplicate")
    for item in no_incoming:
        problem_map[item["id"]].append("no_incoming")
    for item in no_outgoing:
        problem_map[item["id"]].append("no_outgoing")
    for item in isolated:
        problem_map[item["id"]].append("isolated")
    for item in bottlenecks:
        problem_map[item["id"]].append("bottleneck")
    for item in high_risk_tasks:
        problem_map[item["id"]].append("high_risk")

    highlight_map: dict[str, str] = {}
    for node_id, tags in problem_map.items():
        for tag in HIGHLIGHT_PRIORITY:
            if tag in tags:
                highlight_map[node_id] = tag
                break

    return highlight_map, {key: list(dict.fromkeys(value)) for key, value in problem_map.items()}


def _build_recommendations(
    *,
    suspicious_loops: list[list[str]],
    duplicates: list[dict[str, Any]],
    overloaded_performers: list[dict[str, Any]],
    manual_issues: list[dict[str, Any]],
    approval_issues: list[dict[str, Any]],
    high_risk_tasks: list[dict[str, Any]],
    no_incoming: list[dict[str, Any]],
    no_outgoing: list[dict[str, Any]],
) -> list[dict[str, str]]:
    recommendations: list[dict[str, str]] = []

    if suspicious_loops:
        recommendations.append(
            {
                "severity": "high",
                "title": "Проверить подозрительные циклы",
                "description": "В модели есть петли без явного выхода. Их стоит проверить на риск бесконечного возврата по задачам.",
            }
        )
    if overloaded_performers:
        recommendations.append(
            {
                "severity": "high",
                "title": "Выравнять загрузку исполнителей",
                "description": "Часть задач сосредоточена у перегруженных исполнителей. Полезно перераспределить этапы или автоматизировать часть операций.",
            }
        )
    if high_risk_tasks:
        recommendations.append(
            {
                "severity": "medium",
                "title": "Снизить риск ошибок на критичных задачах",
                "description": "У некоторых задач одновременно заметны высокая вероятность ошибки и длительное выполнение. Для них стоит добавить шаблоны, автоматизацию или контроль качества.",
            }
        )
    if manual_issues:
        recommendations.append(
            {
                "severity": "medium",
                "title": "Сократить долю ручных операций",
                "description": "Процесс заметно опирается на ручную работу. Это увеличивает длительность выполнения и повышает чувствительность к человеческим ошибкам.",
            }
        )
    if approval_issues:
        recommendations.append(
            {
                "severity": "medium",
                "title": "Пересмотреть цепочку согласований",
                "description": "В процессе накопилось слишком много контрольных точек или последовательных согласований. Часть из них может быть объединена или автоматизирована.",
            }
        )
    if duplicates:
        recommendations.append(
            {
                "severity": "low",
                "title": "Проверить возможные дубли задач",
                "description": "Найдены задачи с очень близкой ролью в процессе. Возможно, часть операций можно объединить без потери управляемости.",
            }
        )
    if no_incoming or no_outgoing:
        recommendations.append(
            {
                "severity": "low",
                "title": "Уточнить структуру входов и выходов процесса",
                "description": "Есть задачи без входящих или исходящих переходов. Для них полезно проверить, действительно ли они являются стартовыми или конечными точками.",
            }
        )

    return recommendations


def analyze_semantic_graph(model: SemanticGraph) -> dict[str, Any]:
    task_graph = _build_task_graph(model)
    task_metrics = _compute_task_metrics(model)
    type_distribution = _compute_task_type_distribution(model)
    performer_load, overloaded_performers = _compute_performer_load(model)
    observed_loops, suspicious_loops = _find_suspicious_loops(model, task_graph)
    duplicates = _find_duplicate_tasks(model)
    shared_resources = _compute_shared_resources(model)
    high_connectivity_nodes = _compute_high_connectivity_nodes(model)
    execution_sequences, longest_paths = _compute_execution_sequences(model, task_graph)
    manual_issues, approval_issues = _compute_process_quality_issues(
        model,
        task_graph,
        type_distribution,
    )
    high_risk_tasks = _compute_high_risk_tasks(model)
    bottlenecks = _compute_bottlenecks(model, task_graph, performer_load)

    no_incoming = [
        _task_ref(model, task.id)
        for task in sorted(model.definition.tasks, key=lambda current: current.name.lower())
        if task_graph.in_degree(task.id) == 0
    ]
    no_outgoing = [
        _task_ref(model, task.id)
        for task in sorted(model.definition.tasks, key=lambda current: current.name.lower())
        if task_graph.out_degree(task.id) == 0
    ]
    isolated = [
        item
        for item in no_incoming
        if task_graph.out_degree(item["id"]) == 0
    ]

    highlight_map, problem_map = _build_problem_maps(
        suspicious_loops,
        duplicates,
        no_incoming,
        no_outgoing,
        isolated,
        bottlenecks,
        high_risk_tasks,
    )

    entity_counts = Counter(model.type_for(node_id) for node_id in model.graph.nodes)
    relation_counts = Counter(data["relation"] for _, _, data in model.graph.edges(data=True))
    total_duration = sum(item["duration_minutes"] for item in task_metrics)
    average_duration = total_duration / len(task_metrics) if task_metrics else 0.0
    average_error_probability = (
        sum(item["error_probability"] for item in task_metrics) / len(task_metrics)
        if task_metrics
        else 0.0
    )

    recommendations = _build_recommendations(
        suspicious_loops=suspicious_loops,
        duplicates=duplicates,
        overloaded_performers=overloaded_performers,
        manual_issues=manual_issues,
        approval_issues=approval_issues,
        high_risk_tasks=high_risk_tasks,
        no_incoming=no_incoming,
        no_outgoing=no_outgoing,
    )

    return {
        "summary": {
            "process_id": model.definition.process_id,
            "process_name": model.definition.name,
            "entity_count": model.graph.number_of_nodes(),
            "relation_count": model.graph.number_of_edges(),
            "entity_counts": dict(entity_counts),
            "relation_counts": dict(relation_counts),
            "task_count": len(model.definition.tasks),
            "performer_count": len(model.definition.performers),
            "resource_count": len(model.definition.resources),
            "suspicious_loop_count": len(suspicious_loops),
            "observed_loop_count": len(observed_loops),
            "total_duration_minutes": round(total_duration, 2),
            "average_task_duration_minutes": round(average_duration, 2),
            "average_error_probability": round(average_error_probability, 4),
            "manual_task_share": round(type_distribution["shares"].get(TaskType.MANUAL.value, 0), 4),
            "automatic_task_share": round(type_distribution["shares"].get(TaskType.AUTOMATIC.value, 0), 4),
            "control_point_share": round(
                type_distribution["shares"].get(TaskType.CONTROL_POINT.value, 0),
                4,
            ),
        },
        "loop_statistics": {
            "observed_loops": len(observed_loops),
            "suspicious_loops": len(suspicious_loops),
            "regular_loops": len(observed_loops) - len(suspicious_loops),
        },
        "cycles": [[_task_ref(model, task_id) for task_id in cycle] for cycle in suspicious_loops],
        "cycles_flat": sorted({task_id for cycle in suspicious_loops for task_id in cycle}),
        "observed_loops": [[_task_ref(model, task_id) for task_id in cycle] for cycle in observed_loops],
        "duplicate_tasks": duplicates,
        "tasks_without_incoming_links": no_incoming,
        "tasks_without_outgoing_links": no_outgoing,
        "isolated_tasks": isolated,
        "performer_load": performer_load,
        "overloaded_performers": overloaded_performers,
        "shared_resources": shared_resources,
        "bottlenecks": bottlenecks,
        "high_connectivity_nodes": high_connectivity_nodes,
        "execution_sequences": execution_sequences,
        "longest_paths": longest_paths,
        "task_metrics": task_metrics,
        "task_type_distribution": type_distribution,
        "high_risk_tasks": high_risk_tasks,
        "excessive_manual_work": manual_issues,
        "excessive_approval_stages": approval_issues,
        "recommendations": recommendations,
        "highlight_map": highlight_map,
        "problem_map": problem_map,
    }
