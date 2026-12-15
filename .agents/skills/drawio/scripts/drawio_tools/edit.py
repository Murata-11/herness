"""Apply a sequence of ID-based edits in memory before writing a new document."""

from __future__ import annotations

from .build import (
    edge_geometry, edge_terminals, emit_edge, emit_layer, emit_node, layer_flags, prepare_node, reserve,
)
from .common import Problem, clean_text, number, pair, records
from .document import cell_index
from .styles import combine, edge_style, encoded, label_value, node_style


def _lookup(index, key):
    if key not in index:
        raise Problem(f"unknown cell id {key!r}")
    return index[key]


def _dimensions(cell):
    if cell.kind != "node" or cell.geom is None or cell.geom.get("relative") == "1":
        raise Problem(f"{cell.id}: expected a node with absolute geometry in its parent")
    return [float(cell.geom.get(k, 0)) for k in ("x", "y", "width", "height")]


def _arrange(index, op):
    ids = op.get("ids")
    if not isinstance(ids, list) or len(ids) < 2 or len(set(ids)) != len(ids):
        raise Problem("Use two or more distinct node ids")
    group = [_lookup(index, key) for key in ids]
    if len({cell.parent for cell in group}) != 1:
        raise Problem("Align or distribute nodes with the same parent")
    boxes = {c.id: _dimensions(c) for c in group}
    axis = op.get("axis")
    if op["op"] == "align":
        options = {
            "left": (0, 0),
            "center": (0, 0.5),
            "right": (0, 1),
            "top": (1, 0),
            "middle": (1, 0.5),
            "bottom": (1, 1),
        }
        if axis not in options:
            raise Problem(f"align axis: {list(options)}")
        dim, ratio = options[axis]
        ref = boxes[ids[0]]
        line = ref[dim] + ref[dim + 2] * ratio
        for cell in group[1:]:
            cell.geom.set("xy"[dim], str(line - boxes[cell.id][dim + 2] * ratio))
    else:
        if axis not in ("x", "y"):
            raise Problem("distribute axis: x or y")
        dim = "xy".index(axis)
        group.sort(key=lambda c: boxes[c.id][dim])
        first, last = boxes[group[0].id], boxes[group[-1].id]
        space = last[dim] + last[dim + 2] - first[dim] - sum(b[dim + 2] for b in boxes.values())
        gap = space / (len(group) - 1)
        cursor = first[dim]
        for cell in group:
            cell.geom.set(axis, str(round(cursor, 4)))
            cursor += gap + boxes[cell.id][dim + 2]


def _remove(root, index, cell, cascade):
    deleted = {cell.id}
    if cell.kind == "root":
        raise Problem("Cannot remove the model root")
    while True:
        extra = {
            c.id
            for c in index.values()
            if c.id not in deleted
            and (c.parent in deleted or c.xml.get("source") in deleted or c.xml.get("target") in deleted)
        }
        if not extra:
            break
        if not cascade:
            raise Problem(f"{cell.id}: dependent cells {sorted(extra)}. Reconnect first or set cascade=true.")
        deleted.update(extra)
    for key in deleted:
        root.remove(index[key].outer)


def _set_terminals(cell, op, style):
    """Remove the old endpoint representation when attaching or detaching a line."""
    attached = edge_terminals(op, partial=True)
    for end, port in (("source", "exit"), ("target", "entry")):
        field = end + "Point"
        if end in attached:
            cell.xml.set(end, attached[end])
            old = cell.geom.find(f"./mxPoint[@as='{field}']") if cell.geom is not None else None
            if old is not None:
                cell.geom.remove(old)
        elif field in op:
            cell.xml.attrib.pop(end, None)
            for suffix in ("X", "Y", "Dx", "Dy", "Perimeter"):
                style.pop(port + suffix, None)
            style["edgeStyle"] = "none"
        elif cell.xml.get(end) is None:
            if port in op:
                raise Problem(f"{cell.id}: {port} requires an attached {end}")
            if "kind" in op:
                style["edgeStyle"] = "none"


def _set(cell, op, assets, custom):
    allowed = {"op", "id", "label", "style", "parent"}
    vertex_fields = {"shape", "w", "h", "x", "y", "move"}
    edge_fields = {
        "source", "target", "sourcePoint", "targetPoint", "points", "offset",
        "kind", "cardinality", "entry", "exit",
    }
    if cell.kind == "node":
        allowed |= vertex_fields
    elif cell.kind == "edge":
        allowed |= edge_fields
    elif cell.kind == "layer":
        allowed |= {"locked", "visible"}
    elif cell.kind == "root":
        raise Problem("Cannot edit the model root")
    if unknown := set(op) - allowed:
        raise Problem(f"{cell.id}: unknown or incompatible set fields {sorted(unknown)}")
    if "parent" in op:
        cell.xml.set("parent", clean_text(op["parent"], "parent", required=True))
    style = cell.style
    rewrite = False
    if "shape" in op:
        style, _, _ = node_style(op, custom, assets)
        rewrite = True
    if "kind" in op:
        style = edge_style(op)
        rewrite = True
    elif any(k in op for k in ("exit", "entry", "cardinality")):
        # Retain existing line semantics when only editing a route.
        generated = edge_style(
            {"id": cell.id, "kind": "flow", **{k: op[k] for k in ("exit", "entry", "cardinality") if k in op}}
        )
        for k, v in generated.items():
            if k.startswith(("entry", "exit")) or "cardinality" in op and k in ("startArrow", "endArrow"):
                style[k] = v
        rewrite = True
    if cell.kind == "edge" and op.keys() & edge_fields:
        _set_terminals(cell, op, style)
        if "sourcePoint" in op or "targetPoint" in op:
            rewrite = True
    if "style" in op:
        style = combine(style, op["style"])
        rewrite = True
    if "label" in op:
        cell.set_label(label_value(op["label"], style))
    elif rewrite and str(cell.style.get("html", 0)) != str(style.get("html", 0)):
        cell.set_label(label_value(cell.label, style))
    if rewrite:
        prefix = ";" if cell.xml.get("style", "").startswith(";") else ""
        cell.xml.set("style", prefix + encoded(style))
    if cell.kind == "layer":
        layer_flags(cell.xml, op)
    if set(op) & (vertex_fields - {"shape"}):
        x, y, _, _ = _dimensions(cell)
        if "move" in op:
            if "x" in op or "y" in op:
                raise Problem("Choose move or absolute coordinates")
            dx, dy = pair(op["move"], "move")
            cell.geom.set("x", str(x + dx))
            cell.geom.set("y", str(y + dy))
        for field, attr in (("x", "x"), ("y", "y"), ("w", "width"), ("h", "height")):
            if field in op:
                cell.geom.set(attr, str(number(op[field], field, positive=field in ("w", "h"))))
    if op.keys() & {"points", "offset", "sourcePoint", "targetPoint"}:
        if cell.geom is None:
            raise Problem("No edge geometry")
        edge_geometry(cell.geom, op)


def edit(drawing, patch, selector=None, assets=None):
    if isinstance(patch, list):
        patch = {"ops": patch}
    if not isinstance(patch, dict) or not patch.get("ops"):
        raise Problem("Provide an array of operations or an object with ops")
    page = drawing.select(selector or patch.get("page"))
    page.make_editable()
    root = page.root
    custom = patch.get("shapes", {})
    for op in records(patch["ops"], "ops"):
        index = cell_index(root)
        action = op.get("op")
        if action == "rename-page":
            if page.model is page.wrapper:
                raise Problem("A standalone mxGraphModel has no page name")
            page.wrapper.set("name", clean_text(op.get("name"), "name", required=True))
        elif action in ("align", "distribute"):
            _arrange(index, op)
        elif action == "add":
            used = set(index)
            additions = [op[key] for key in ("node", "edge", "layer") if key in op]
            if len(additions) != 1 or not isinstance(additions[0], dict):
                raise Problem("add expects exactly one node, edge or layer object")
            default = next((k for k, cell in index.items() if cell.kind == "layer"), None)
            if "node" in op:
                node, sub = prepare_node(op["node"], default, custom, assets)
                if "x" not in node:
                    raise Problem("When editing, give new nodes x and y")
                for item in [node, *sub]:
                    reserve(item, used)
                    emit_node(root, item)
            elif "edge" in op:
                edge = {"parent": default, **op["edge"]}
                reserve(edge, used)
                for key in edge_terminals(edge).values():
                    _lookup(index, key)
                emit_edge(root, edge)
            else:
                layer = op["layer"]
                key = reserve(layer, used)
                base = next((k for k, c in index.items() if c.kind == "root"), None)
                if not base:
                    raise Problem("Missing root")
                emit_layer(root, key, base, layer)
        elif action in ("set", "delete"):
            cell = _lookup(index, op.get("id"))
            if action == "set":
                _set(cell, op, assets, custom)
            else:
                _remove(root, index, cell, op.get("cascade") is True)
        else:
            raise Problem(f"unknown operation {action!r}")
    return drawing
