"""Safe deterministic SVG and Mermaid renderers for validated diagram specs."""

import html
import re
import uuid
from pathlib import Path

from app.diagrams.models import DiagramSpec
from app.tools.interface import validate_workspace_path


def _plain_text(value: str) -> str:
    """Remove controls while preserving printable user labels for escaped output."""
    return "".join(ch if ch.isprintable() else " " for ch in value).strip()


def _escape(value: str) -> str:
    return html.escape(_plain_text(value), quote=True)


def _mermaid_text(value: str) -> str:
    # Mermaid uses these characters as syntax in labels; strip them before
    # placing user/model supplied text inside a Mermaid declaration.
    return re.sub(r'[\[\]{}<>|#;"`]', " ", _plain_text(value))


def _wrap_label(value: str, width: int = 25, max_lines: int = 3) -> list[str]:
    words = _plain_text(value).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = (lines[-1][: width - 1].rstrip() + "…") if len(lines[-1]) >= width else lines[-1] + "…"
    return lines or [""]


def _layout(spec: DiagramSpec) -> tuple[dict[str, tuple[float, float]], int, int]:
    nodes = {node.id: node for node in spec.nodes}
    indegree = {node_id: 0 for node_id in nodes}
    outgoing: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    for edge in spec.connections:
        indegree[edge.target] += 1
        outgoing[edge.source].append(edge.target)

    layers: dict[str, int] = {node_id: 0 for node_id, degree in indegree.items() if degree == 0}
    queue = list(layers)
    while queue:
        node_id = queue.pop(0)
        for target in outgoing[node_id]:
            layers[target] = max(layers.get(target, 0), layers[node_id] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    max_layer = max(layers.values(), default=0)
    for node in spec.nodes:
        if node.id not in layers:
            max_layer += 1
            layers[node.id] = max_layer

    grouped: dict[int, list[str]] = {}
    for node in spec.nodes:
        grouped.setdefault(layers[node.id], []).append(node.id)

    node_width, node_height = 220, 96
    left, top, x_gap, y_gap = 50, 115, 100, 70
    max_rows = max(len(group) for group in grouped.values())
    width = left * 2 + (max(grouped) + 1) * node_width + max(grouped) * x_gap
    height = top + max_rows * node_height + max(0, max_rows - 1) * y_gap + 75
    positions: dict[str, tuple[float, float]] = {}
    for layer, group in grouped.items():
        group_height = len(group) * node_height + max(0, len(group) - 1) * y_gap
        start_y = top + (height - 75 - top - group_height) / 2
        for index, node_id in enumerate(group):
            positions[node_id] = (left + layer * (node_width + x_gap), start_y + index * (node_height + y_gap))
    return positions, width, height


class DiagramGenerator:
    """Writes the validated JSON source, SVG preview, and Mermaid source per session."""

    @staticmethod
    def render_svg(spec: DiagramSpec) -> str:
        positions, width, height = _layout(spec)
        title = _escape(spec.title)
        classification = (
            "Source-verified; excerpts attached"
            if spec.classification == "source_verified"
            else "Conceptual diagram; not engineering-certified"
        )
        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="diagram-title diagram-desc" viewBox="0 0 {width} {height}">',
            '<defs><marker id="arrow" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto"><polygon points="0 0, 10 3.5, 0 7" fill="#64748b"/></marker></defs>',
            '<rect width="100%" height="100%" fill="#f8fafc"/>',
            f'<text id="diagram-title" x="36" y="42" font-family="Arial,sans-serif" font-size="24" font-weight="700" fill="#0f172a">{title}</text>',
            f'<text id="diagram-desc" x="36" y="70" font-family="Arial,sans-serif" font-size="12" fill="#475569">{_escape(spec.diagram_type.replace("_", " ").title())} • {_escape(classification)}</text>',
        ]
        node_width, node_height = 220, 96
        for edge in spec.connections:
            sx, sy = positions[edge.source]
            tx, ty = positions[edge.target]
            x1, y1 = sx + node_width, sy + node_height / 2
            x2, y2 = tx, ty + node_height / 2
            if x2 <= x1:
                x1, x2 = sx + node_width / 2, tx + node_width / 2
                y1, y2 = sy + node_height, ty
            control = max(24, abs(x2 - x1) * 0.35)
            out.append(f'<path d="M {x1:.1f} {y1:.1f} C {x1 + control:.1f} {y1:.1f}, {x2 - control:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" fill="none" stroke="#64748b" stroke-width="2" marker-end="url(#arrow)"/>')
            if edge.label:
                out.append(f'<text x="{(x1 + x2) / 2:.1f}" y="{(y1 + y2) / 2 - 7:.1f}" text-anchor="middle" font-family="Arial,sans-serif" font-size="11" fill="#334155">{_escape(edge.label)}</text>')
        for node in spec.nodes:
            x, y = positions[node.id]
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_width}" height="{node_height}" rx="12" fill="#e0f2fe" stroke="#0284c7" stroke-width="2"/>')
            out.append(f'<text x="{x + 12}" y="{y + 20}" font-family="Arial,sans-serif" font-size="10" font-weight="700" fill="#0369a1">{_escape(node.kind.upper())}</text>')
            lines = _wrap_label(node.label)
            first_y = y + 48 - (len(lines) - 1) * 8
            for line_index, line in enumerate(lines):
                out.append(f'<text x="{x + node_width / 2}" y="{first_y + line_index * 20:.1f}" text-anchor="middle" font-family="Arial,sans-serif" font-size="14" fill="#0f172a">{_escape(line)}</text>')
        out.append("</svg>")
        return "\n".join(out)

    @staticmethod
    def render_mermaid(spec: DiagramSpec) -> str:
        lines = ["flowchart LR", f"  %% { _plain_text(spec.title).replace(chr(10), ' ') }", "  %% Conceptual diagrams are not engineering-certified."]
        for node in spec.nodes:
            label = _mermaid_text(node.label)
            lines.append(f'  {node.id}["{label}"]')
        for edge in spec.connections:
            label = _mermaid_text(edge.label or "")
            if label:
                lines.append(f"  {edge.source} -->|{label}| {edge.target}")
            else:
                lines.append(f"  {edge.source} --> {edge.target}")
        return "\n".join(lines) + "\n"

    @staticmethod
    def generate(spec: DiagramSpec, session_id: str) -> dict[str, Path]:
        slug = re.sub(r"[^a-z0-9]+", "_", spec.title.casefold()).strip("_")[:48] or "diagram"
        suffix = uuid.uuid4().hex[:8]
        prefix = f"{slug}_{suffix}"
        files = {
            "spec": validate_workspace_path(f"{prefix}.json", session_id, create_parents=True),
            "svg": validate_workspace_path(f"{prefix}.svg", session_id, create_parents=True),
            "mermaid": validate_workspace_path(f"{prefix}.mmd", session_id, create_parents=True),
        }
        files["spec"].write_text(spec.model_dump_json(indent=2), encoding="utf-8")
        files["svg"].write_text(DiagramGenerator.render_svg(spec), encoding="utf-8")
        files["mermaid"].write_text(DiagramGenerator.render_mermaid(spec), encoding="utf-8")
        return files
