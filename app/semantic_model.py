from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import networkx as nx

from .loader import iter_entity_collections
from .models import EntityType, ProcessDefinition, RelationType, type_value


DEFAULT_TYPE_ORDER = [
    EntityType.PROCESS.value,
    EntityType.SUBPROCESS.value,
    EntityType.EVENT.value,
    EntityType.TASK.value,
    EntityType.PERFORMER.value,
    EntityType.DEPARTMENT.value,
    EntityType.RESOURCE.value,
    EntityType.INPUT_DATA.value,
    EntityType.OUTPUT_DATA.value,
    EntityType.RULE.value,
    EntityType.CONDITION.value,
    EntityType.DOCUMENT.value,
    EntityType.RESULT.value,
]


@dataclass(slots=True)
class SemanticGraph:
    definition: ProcessDefinition
    graph: nx.MultiDiGraph
    entity_index: dict[str, dict[str, Any]]

    @property
    def task_ids(self) -> set[str]:
        return {task.id for task in self.definition.tasks}

    def label_for(self, entity_id: str) -> str:
        item = self.entity_index.get(entity_id)
        return item["label"] if item else entity_id

    def type_for(self, entity_id: str) -> str:
        item = self.entity_index.get(entity_id)
        return str(item["type"]) if item else "unknown"


def build_semantic_graph(
    definition: ProcessDefinition,
    entity_index: dict[str, dict[str, Any]],
) -> SemanticGraph:
    graph = nx.MultiDiGraph()
    for entity_id, item in entity_index.items():
        graph.add_node(
            entity_id,
            label=item["label"],
            type=str(item["type"]),
            payload=item["payload"],
        )

    def add_relation(
        source: str,
        target: str,
        relation: RelationType | str,
        derived: bool = True,
        description: str | None = None,
    ) -> None:
        graph.add_edge(
            source,
            target,
            relation=type_value(relation),
            derived=derived,
            description=description,
        )

    process_id = definition.process_id

    for subprocess in definition.subprocesses:
        add_relation(process_id, subprocess.id, RelationType.CONTAINS)

    for task in definition.tasks:
        container_id = task.subprocess_id or process_id
        add_relation(container_id, task.id, RelationType.CONTAINS)

        if task.performer_id:
            add_relation(task.id, task.performer_id, RelationType.EXECUTED_BY)
        if task.department_id:
            add_relation(task.id, task.department_id, RelationType.BELONGS_TO_DEPARTMENT)
        if task.result_id:
            add_relation(task.id, task.result_id, RelationType.PRODUCES_RESULT)
        if task.responsible_role_id:
            add_relation(task.id, task.responsible_role_id, "owned_by_role")
        if task.decision_role_id:
            add_relation(task.id, task.decision_role_id, "decision_owned_by_role")

        for predecessor_id in task.predecessor_ids:
            add_relation(predecessor_id, task.id, RelationType.PRECEDES)
        for dependency_id in task.depends_on_ids:
            add_relation(task.id, dependency_id, RelationType.DEPENDS_ON)
        for resource_id in task.resource_ids:
            add_relation(task.id, resource_id, RelationType.USES_RESOURCE)
        for event_id in task.trigger_event_ids:
            add_relation(task.id, event_id, RelationType.INITIATED_BY_EVENT)
        for input_id in task.input_ids:
            add_relation(task.id, input_id, RelationType.CONSUMES_INPUT)
        for output_id in task.output_ids:
            add_relation(task.id, output_id, RelationType.PRODUCES_OUTPUT)
        for rule_id in task.rule_ids:
            add_relation(task.id, rule_id, RelationType.CONTROLLED_BY_RULE)
        for document_id in task.document_ids:
            add_relation(task.id, document_id, RelationType.GENERATES_DOCUMENT)
        for condition_id in task.condition_ids:
            add_relation(task.id, condition_id, RelationType.HAS_CONDITION)

    for performer in definition.performers:
        if performer.department_id:
            add_relation(
                performer.id,
                performer.department_id,
                RelationType.BELONGS_TO_DEPARTMENT,
            )

    for relation in definition.relations:
        if relation.source in entity_index and relation.target in entity_index:
            add_relation(
                relation.source,
                relation.target,
                relation.type,
                derived=False,
                description=relation.description,
            )

    return SemanticGraph(
        definition=definition,
        graph=graph,
        entity_index=entity_index,
    )


def build_entity_catalog(model: SemanticGraph) -> dict[str, list[dict[str, str]]]:
    catalog: dict[str, list[dict[str, str]]] = {}
    all_entities: list[dict[str, str]] = []
    for _, entity_type, items in iter_entity_collections(model.definition):
        catalog.setdefault(entity_type, [])
        sorted_items = sorted(items, key=lambda current: current.name.lower())
        catalog[entity_type].extend(
            {"id": item.id, "label": item.name}
            for item in sorted_items
        )
        all_entities.extend({"id": item.id, "label": item.name} for item in sorted_items)
    catalog[EntityType.PROCESS.value] = [
        {"id": model.definition.process_id, "label": model.definition.name}
    ]
    all_entities.append({"id": model.definition.process_id, "label": model.definition.name})
    catalog["any_entity"] = sorted(all_entities, key=lambda item: item["label"].lower())
    return catalog


def serialize_graph_for_visualization(
    model: SemanticGraph,
    highlight_map: dict[str, str] | None = None,
    problem_map: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    highlight_map = highlight_map or {}
    problem_map = problem_map or {}
    type_order = list(DEFAULT_TYPE_ORDER)
    for node_id in model.graph.nodes:
        node_type = model.type_for(node_id)
        if node_type not in type_order:
            type_order.append(node_type)

    grouped_nodes: dict[str, list[dict[str, Any]]] = {item: [] for item in type_order}
    for node_id, data in model.graph.nodes(data=True):
        payload = data.get("payload", {})
        grouped_nodes.setdefault(data["type"], []).append(
            {
                "id": node_id,
                "label": data["label"],
                "type": data["type"],
                "description": payload.get("description"),
                "task_type": payload.get("task_type"),
                "duration_minutes": payload.get("duration_minutes"),
                "error_probability": payload.get("error_probability"),
                "responsible_role_id": payload.get("responsible_role_id"),
                "decision_role_id": payload.get("decision_role_id"),
                "highlight": highlight_map.get(node_id),
                "problem_tags": problem_map.get(node_id, []),
            }
        )

    nodes: list[dict[str, Any]] = []
    x_step = 230
    y_step = 122
    left_pad = 120
    top_pad = 100

    for column_index, entity_type in enumerate(type_order):
        items = grouped_nodes.get(entity_type, [])
        items.sort(key=lambda item: item["label"].lower())
        for row_index, item in enumerate(items):
            item["x"] = left_pad + column_index * x_step
            item["y"] = top_pad + row_index * y_step
            nodes.append(item)

    edges: list[dict[str, Any]] = []
    for edge_index, (source, target, data) in enumerate(model.graph.edges(data=True)):
        edges.append(
            {
                "id": f"edge-{edge_index}",
                "source": source,
                "target": target,
                "relation": data["relation"],
                "derived": data.get("derived", True),
                "description": data.get("description"),
            }
        )

    width = max((node["x"] for node in nodes), default=0) + 220
    height = max((node["y"] for node in nodes), default=0) + 180
    return {
        "nodes": nodes,
        "edges": edges,
        "width": width,
        "height": height,
        "type_order": type_order,
    }
