from __future__ import annotations

from .domain import NodeHandler, WorkflowDefinition


class WorkflowRegistry:
    def __init__(self) -> None:
        self._definitions: dict[tuple[str, int], WorkflowDefinition] = {}
        self._handlers: dict[str, NodeHandler] = {}

    def register_definition(self, definition: WorkflowDefinition) -> None:
        key = (definition.type, definition.version)
        if key in self._definitions:
            raise ValueError(f"workflow definition already registered: {key}")
        self._definitions[key] = definition

    def register_handler(self, name: str, handler: NodeHandler) -> None:
        if name in self._handlers:
            raise ValueError(f"workflow node handler already registered: {name}")
        self._handlers[name] = handler

    def definition(self, workflow_type: str, version: int) -> WorkflowDefinition:
        try:
            return self._definitions[(workflow_type, version)]
        except KeyError as exc:
            raise KeyError(
                f"workflow definition is not registered: {workflow_type}@{version}"
            ) from exc

    def handler(self, name: str) -> NodeHandler:
        try:
            return self._handlers[name]
        except KeyError as exc:
            raise KeyError(f"workflow node handler is not registered: {name}") from exc
