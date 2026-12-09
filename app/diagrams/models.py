"""Canonical structured diagram schema with strict reference validation."""

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

DiagramType = Literal[
    "engineering",
    "equipment",
    "system_architecture",
    "software_architecture",
    "flowchart",
    "process_workflow",
    "electrical_conceptual",
    "data_pipeline",
    "entity_relationship",
    "agent_workflow",
    "network_topology",
    "uml",
]


class DiagramNode(BaseModel):
    id: str = Field(..., min_length=1, max_length=48, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    label: str = Field(..., min_length=1, max_length=240)
    kind: str = Field(default="component", min_length=1, max_length=48)


class DiagramConnection(BaseModel):
    source: str = Field(..., min_length=1, max_length=48)
    target: str = Field(..., min_length=1, max_length=48)
    label: str | None = Field(default=None, max_length=120)


class DiagramEvidence(BaseModel):
    source: str = Field(..., min_length=1, max_length=240)
    excerpt: str = Field(..., min_length=1, max_length=1000)


class DiagramSpec(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    diagram_type: DiagramType
    nodes: list[DiagramNode] = Field(..., min_length=1, max_length=60)
    connections: list[DiagramConnection] = Field(default_factory=list, max_length=120)
    classification: Literal["conceptual", "source_verified"] = "conceptual"
    evidence: list[DiagramEvidence] = Field(default_factory=list, max_length=30)

    @model_validator(mode="before")
    @classmethod
    def normalize_model_json_arguments(cls, value: Any) -> Any:
        """Accept JSON-encoded array fields from local models, then validate strictly."""
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        title = normalized.get("title")
        if normalized.get("diagram_type") == "conceptual":
            normalized["diagram_type"] = "flowchart"
        if not isinstance(title, str) or not title.strip():
            diagram_type = normalized.get("diagram_type", "conceptual")
            readable_type = str(diagram_type).replace("_", " ").strip().title()
            normalized["title"] = f"{readable_type or 'Conceptual'} Diagram"
        for field_name in ("nodes", "connections", "evidence"):
            field_value = normalized.get(field_name)
            if isinstance(field_value, str):
                try:
                    field_value = json.loads(field_value)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Diagram field '{field_name}' must be an array or JSON-encoded array.") from exc
                if not isinstance(field_value, list):
                    raise ValueError(f"Diagram field '{field_name}' must decode to an array.")
                normalized[field_name] = field_value

        # Local models sometimes attach invented evidence while still labeling
        # the diagram conceptual. Conceptual output carries no source claims, so
        # discard that unused evidence instead of surfacing it or mislabeling it.
        if normalized.get("classification", "conceptual") == "conceptual":
            normalized["evidence"] = []

        nodes = normalized.get("nodes")
        if isinstance(nodes, list):
            aliases: dict[str, str] = {}
            safe_nodes = []
            for node in nodes:
                if not isinstance(node, dict) or not isinstance(node.get("id"), str):
                    safe_nodes.append(node)
                    continue
                original = node["id"]
                safe_id = re.sub(r"\W+", "_", original, flags=re.ASCII).strip("_")
                if not safe_id or not safe_id[0].isalpha():
                    safe_id = f"node_{safe_id}"
                aliases[original] = safe_id
                safe_node = dict(node)
                safe_node["id"] = safe_id
                safe_nodes.append(safe_node)
            normalized["nodes"] = safe_nodes
            connections = normalized.get("connections")
            if isinstance(connections, list):
                normalized["connections"] = [
                    {
                        **connection,
                        **(
                            {"source": aliases[connection["source"]]}
                            if isinstance(connection.get("source"), str) and connection["source"] in aliases
                            else {}
                        ),
                        **(
                            {"target": aliases[connection["target"]]}
                            if isinstance(connection.get("target"), str) and connection["target"] in aliases
                            else {}
                        ),
                    }
                    if isinstance(connection, dict)
                    else connection
                    for connection in connections
                ]
        return normalized

    @model_validator(mode="after")
    def validate_connections_and_evidence(self) -> "DiagramSpec":
        if not self.title.strip():
            raise ValueError("Diagram title cannot be blank.")
        if any(not node.label.strip() or not node.kind.strip() for node in self.nodes):
            raise ValueError("Diagram node labels and kinds cannot be blank.")
        ids = [node.id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("Diagram node IDs must be unique.")
        valid_ids = set(ids)
        for connection in self.connections:
            if connection.source not in valid_ids or connection.target not in valid_ids:
                raise ValueError("Every diagram connection must reference existing source and target nodes.")
            if connection.source == connection.target:
                raise ValueError("Self-connections are not supported in this diagram format.")
        if self.classification == "source_verified" and not self.evidence:
            raise ValueError("A source-verified diagram requires at least one verbatim evidence excerpt.")
        if any(not item.source.strip() or not item.excerpt.strip() for item in self.evidence):
            raise ValueError("Diagram evidence sources and excerpts cannot be blank.")
        if self.classification == "conceptual" and self.evidence:
            raise ValueError("Conceptual diagrams cannot include source-verification evidence.")
        return self
