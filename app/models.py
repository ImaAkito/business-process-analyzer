from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EntityType(str, Enum):
    PROCESS = "process"
    SUBPROCESS = "subprocess"
    TASK = "task"
    PERFORMER = "performer"
    DEPARTMENT = "department"
    RESOURCE = "resource"
    EVENT = "event"
    INPUT_DATA = "input_data"
    OUTPUT_DATA = "output_data"
    CONDITION = "condition"
    RULE = "rule"
    DOCUMENT = "document"
    RESULT = "result"


class RelationType(str, Enum):
    CONTAINS = "contains"
    PRECEDES = "precedes"
    FOLLOWS = "follows"
    EXECUTED_BY = "executed_by"
    USES_RESOURCE = "uses_resource"
    PRODUCES_RESULT = "produces_result"
    INITIATED_BY_EVENT = "initiated_by_event"
    DEPENDS_ON = "depends_on"
    GENERATES_DOCUMENT = "generates_document"
    CONTROLLED_BY_RULE = "controlled_by_rule"
    BELONGS_TO_DEPARTMENT = "belongs_to_department"
    CONSUMES_INPUT = "consumes_input"
    PRODUCES_OUTPUT = "produces_output"
    HAS_CONDITION = "has_condition"


class TaskType(str, Enum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"
    CONTROL_POINT = "control_point"


def type_value(value: EntityType | RelationType | TaskType | str) -> str:
    return value.value if isinstance(value, (EntityType, RelationType, TaskType)) else str(value)


class NamedEntity(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    description: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("id", "name", mode="before")
    @classmethod
    def normalize_required_text(cls, value: Any) -> str:
        return str(value).strip()


class PerformerDefinition(NamedEntity):
    department_id: str | None = None


class TaskDefinition(NamedEntity):
    performer_id: str | None = None
    department_id: str | None = None
    subprocess_id: str | None = None
    task_type: TaskType = TaskType.MANUAL
    duration_minutes: float | None = None
    error_probability: float | None = None
    responsible_role_id: str | None = None
    decision_role_id: str | None = None
    predecessor_ids: list[str] = Field(default_factory=list)
    depends_on_ids: list[str] = Field(default_factory=list)
    resource_ids: list[str] = Field(default_factory=list)
    trigger_event_ids: list[str] = Field(default_factory=list)
    input_ids: list[str] = Field(default_factory=list)
    output_ids: list[str] = Field(default_factory=list)
    condition_ids: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    result_id: str | None = None

    @field_validator("task_type", mode="before")
    @classmethod
    def normalize_task_type(cls, value: Any) -> TaskType:
        normalized = str(value or TaskType.MANUAL.value).strip().lower()
        return TaskType(normalized)

    @field_validator("duration_minutes", mode="before")
    @classmethod
    def normalize_duration(cls, value: Any) -> float | None:
        if value in (None, ""):
            return None
        duration = float(value)
        if duration < 0:
            raise ValueError("Значение duration_minutes не может быть отрицательным.")
        return duration

    @field_validator("error_probability", mode="before")
    @classmethod
    def normalize_error_probability(cls, value: Any) -> float | None:
        if value in (None, ""):
            return None
        probability = float(value)
        if probability < 0 or probability > 1:
            raise ValueError("Значение error_probability должно находиться в диапазоне от 0 до 1.")
        return probability


class RelationDefinition(BaseModel):
    source: str
    target: str
    type: str
    description: str | None = None

    @field_validator("source", "target", "type", mode="before")
    @classmethod
    def normalize_relation_fields(cls, value: Any) -> str:
        return str(value).strip()


class ProcessDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    process_id: str
    name: str
    description: str | None = None
    subprocesses: list[NamedEntity] = Field(default_factory=list)
    tasks: list[TaskDefinition] = Field(default_factory=list)
    performers: list[PerformerDefinition] = Field(default_factory=list)
    departments: list[NamedEntity] = Field(default_factory=list)
    resources: list[NamedEntity] = Field(default_factory=list)
    events: list[NamedEntity] = Field(default_factory=list)
    input_data: list[NamedEntity] = Field(default_factory=list)
    output_data: list[NamedEntity] = Field(default_factory=list)
    conditions: list[NamedEntity] = Field(default_factory=list)
    rules: list[NamedEntity] = Field(default_factory=list)
    documents: list[NamedEntity] = Field(default_factory=list)
    results: list[NamedEntity] = Field(default_factory=list)
    extra_entities: dict[str, list[NamedEntity]] = Field(default_factory=dict)
    relations: list[RelationDefinition] = Field(default_factory=list)

    @field_validator("process_id", "name", mode="before")
    @classmethod
    def normalize_process_fields(cls, value: Any) -> str:
        return str(value).strip()

    @model_validator(mode="after")
    def ensure_basic_structure(self) -> "ProcessDefinition":
        if not self.tasks:
            raise ValueError("В описании процесса должна присутствовать хотя бы одна задача.")
        self.extra_entities = {
            str(entity_type).strip(): entities
            for entity_type, entities in self.extra_entities.items()
            if str(entity_type).strip()
        }
        return self


class ValidationIssue(BaseModel):
    level: str
    code: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
