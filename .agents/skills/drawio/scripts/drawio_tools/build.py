"""Turn a small JSON description into native, editable mxCells."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from .common import Problem, clean_text, number, pair, records
from .document import Drawing
from .layout import extent, layout
from .state_diagrams import state_pages
from .styles import ACCENT, edge_style, encoded, label_value, node_style, style_parts


def identifier(item):
    if not isinstance(item, dict):
        raise Problem("Expected an object with an id")
    return clean_text(item.get("id"), "id", required=True)


def reserve(item, used):
    key = identifier(item)
    if key in used:
        raise Problem(f"duplicate cell id {key!r}")
    used.add(key)
    return key


def layer_flags(cell, data):
    for field in ("visible", "locked"):
        if field in data and type(data[field]) is not bool:
            raise Problem(f"Layer {field} must be true or false")
    if "visible" in data:
        if data["visible"]:
            cell.attrib.pop("visible", None)
        else:
            cell.set("visible", "0")
    if "locked" in data:
        raw = cell.get("style", "")
        style = style_parts(raw)
        if data["locked"]:
            style["locked"] = 1
        else:
            style.pop("locked", None)
        if style:
            cell.set("style", (";" if raw.startswith(";") else "") + encoded(style))
        else:
            cell.attrib.pop("style", None)


def emit_layer(root, key, parent, data):
    cell = ET.SubElement(root, "mxCell", id=key, parent=parent, value=clean_text(data.get("name", "")))
    layer_flags(cell, data)


def _geometry(**values):
    return ET.Element("mxGeometry", {"as": "geometry", **{k: str(v) for k, v in values.items()}})


def prepare_node(item, default_parent, custom, assets, *, accent=ACCENT):
    node = dict(item)
    key = identifier(node)
    node.setdefault("parent", default_parent)
    clean_text(node["parent"], f"{key}.parent", required=True)
    clean_text(node.get("label", ""), f"{key}.label")
    if "x" in node or "y" in node:
        for dim in ("x", "y"):
            number(node.get(dim), f"{key}.{dim}")
    style, w, h = node_style(node, custom, assets, accent=accent)
    node.update(_style=style, w=w, h=h, _pinned=set(item))
    if (
        node.get("shape") in (custom or {})
        or {"verticalLabelPosition", "verticalAlign", "labelPosition", "align"}
        & style_parts(node.get("style", {})).keys()
    ):
        node["_explicit_caption"] = True
    rows = node.get("rows", [])
    if not isinstance(rows, list):
        raise Problem(f"{key}.rows must be a list")
    sub = []
    if rows:
        start = float(style.get("startSize", 40))
        row_h = number(node.get("rowHeight", 28), "rowHeight", positive=True)
        has_keys = any(isinstance(row, dict) and "key" in row for row in rows)
        key_width = number(node.get("keyWidth", 36), "keyWidth", positive=True) if has_keys else 0
        if "h" not in item:
            node["h"] = start + len(rows) * row_h + 4
        for i, value in enumerate(rows):
            row = {"label": value} if isinstance(value, str) else value
            if not isinstance(row, dict) or "rows" in row:
                raise Problem(f"{key}.rows: use strings or row objects")
            if "key" in row:
                marker = {
                    "id": clean_text(row.get("id", f"{key}.r{i + 1}"), "row.id", required=True) + ".key",
                    "parent": key,
                    "shape": "row",
                    "x": 2,
                    "y": start + i * row_h,
                    "w": key_width,
                    "h": row_h,
                    "label": clean_text(row["key"], "row.key"),
                    "style": {
                        "fontSize": 12,
                        "fontStyle": 1,
                        "fontColor": "#515653",
                        "spacing": 0,
                        "spacingLeft": 10,
                    },
                }
                sub.append(prepare_node(marker, key, custom, assets, accent=accent)[0])
            fields = {
                "id": f"{key}.r{i + 1}",
                "shape": "row",
                "x": 2 + key_width,
                "y": start + i * row_h,
                "w": w - 4 - key_width,
                "h": row_h,
                **row,
                "parent": key,
            }
            sub.append(prepare_node(fields, key, custom, assets, accent=accent)[0])
    return node, sub


def emit_node(root, node):
    style = node["_style"]
    elem = ET.SubElement(
        root,
        "mxCell",
        id=node["id"],
        vertex="1",
        parent=node["parent"],
        value=label_value(node.get("label", ""), style),
        style=encoded(style),
    )
    elem.append(_geometry(x=node["x"], y=node["y"], width=node["w"], height=node["h"]))
    return elem


def edge_terminals(edge, *, partial=False):
    """Only attached endpoints participate in the graph. Other ends use parent coordinates."""
    attached = {}
    for end, port in (("source", "exit"), ("target", "entry")):
        point = end + "Point"
        if point in edge:
            if end in edge or port in edge:
                raise Problem(f"{edge['id']}: {point} cannot be combined with {end} or {port}")
        elif end in edge or not partial:
            attached[end] = clean_text(edge.get(end), f"{edge['id']}.{end}", required=True)
    return attached


def edge_geometry(geom, edge):
    if "points" in edge:
        old = geom.find("./Array[@as='points']")
        if old is not None:
            geom.remove(old)
        points = edge["points"]
        if not isinstance(points, list):
            raise Problem("points must be a list of [x, y] pairs")
        if points:
            waypoints = ET.SubElement(geom, "Array", {"as": "points"})
            for point in points:
                x, y = pair(point, "waypoint")
                ET.SubElement(waypoints, "mxPoint", x=str(x), y=str(y))
    for field in ("sourcePoint", "targetPoint", "offset"):
        if field not in edge:
            continue
        old = geom.find(f"./mxPoint[@as='{field}']")
        if old is not None:
            geom.remove(old)
        x, y = pair(edge[field], field)
        ET.SubElement(geom, "mxPoint", {"x": str(x), "y": str(y), "as": field})


def emit_edge(root, edge, *, accent=ACCENT):
    style = edge_style(edge, accent=accent)
    elem = ET.SubElement(
        root,
        "mxCell",
        id=identifier(edge),
        edge="1",
        parent=edge["parent"],
        **{end: edge[end] for end in ("source", "target") if end in edge},
        value=label_value(edge.get("label", ""), style),
        style=encoded(style),
    )
    geom = _geometry(relative=1)
    edge_geometry(geom, edge)
    elem.append(geom)
    return elem


def _build_page(page, defaults, assets, wrapper, accent):
    accent = accent if accent is not None else page.get("accent", defaults.get("accent", ACCENT))
    model = ET.SubElement(
        wrapper,
        "mxGraphModel",
        grid="1",
        gridSize="8",
        guides="1",
        connect="1",
        arrows="1",
        page="1",
        pageScale="1",
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    used = {"0"}
    layers = []
    for layer in records(page.get("layers", [{"id": "1", "name": "図"}]), "layers"):
        key = reserve(layer, used)
        layers.append(key)
        emit_layer(root, key, "0", layer)
    if not layers:
        raise Problem("Provide at least one layer")
    custom = {**defaults.get("shapes", {}), **page.get("shapes", {})}
    nodes = {}
    for item in records(page.get("nodes", []), "nodes"):
        node, rows = prepare_node(item, layers[0], custom, assets, accent=accent)
        for n in [node, *rows]:
            nodes[reserve(n, used)] = n
    edges = []
    links = []
    for i, item in enumerate(records(page.get("edges", []), "edges")):
        edge = {"id": f"edge-{i + 1}", **item}
        reserve(edge, used)
        attached = edge_terminals(edge)
        for terminal, key in attached.items():
            if key not in nodes:
                raise Problem(f"{edge['id']}: missing {terminal} node {key!r}")
        if len(attached) == 2:
            links.append(edge)
        else:
            clean_text(edge.setdefault("parent", layers[0]), f"{edge['id']}.parent", required=True)
        edges.append(edge)
    layout(
        nodes,
        links,
        layers,
        page.get("direction", defaults.get("direction", "LR")),
        page.get("gap", defaults.get("gap")),
        page.get("mainPath"),
    )
    for n in nodes.values():
        emit_node(root, n)
    right, bottom = extent(n for n in nodes.values() if n["parent"] in layers)
    for edge in edges:
        if edge["parent"] not in nodes and edge["parent"] not in layers:
            raise Problem(f"{edge['id']}: unknown edge parent {edge['parent']!r}")
        emit_edge(root, edge, accent=accent)
        if edge["parent"] in layers and ("sourcePoint" in edge or "targetPoint" in edge):
            ends = (edge.get("sourcePoint", (0, 0)), edge.get("targetPoint", (0, 0)))
            for x, y in (*ends, *edge.get("points", [])):
                right, bottom = max(right, x), max(bottom, y)
    for key, end, minimum in (("width", right, 800), ("height", bottom, 480)):
        size = max(minimum, math.ceil((end + 48) / 40) * 40)
        model.set("page" + key.title(), str(number(page.get(key, size), key, positive=True)))
    if "background" in page:
        model.set("background", clean_text(page["background"]))


def page_specs(spec):
    """Expand model-driven documents without changing their reusable JSON source."""
    if not isinstance(spec, dict):
        raise Problem("Expected a JSON object with nodes, pages or stateMachine")
    if "stateMachine" in spec:
        return state_pages(spec)
    if "pages" in spec and ("nodes" in spec or "edges" in spec):
        raise Problem("Move nodes and edges into the corresponding page")
    pages = records(spec.get("pages", [spec]), "pages")
    if not pages:
        raise Problem("pages must not be empty")
    return pages


def build(spec, assets=None, *, accent=None):
    pages = page_specs(spec)
    xml = ET.Element("mxfile", host="app.diagrams.net")
    seen = set()
    for i, page in enumerate(pages, 1):
        if "nodes" not in page:
            raise Problem(f"page {i}: missing nodes array (use [] for a blank page)")
        key = clean_text(page.get("id", f"page-{i}"), "page id", required=True)
        if key in seen:
            raise Problem(f"duplicate page id {key!r}")
        seen.add(key)
        name = clean_text(page.get("name", f"Page-{i}"), "page name", required=True)
        wrapper = ET.SubElement(xml, "diagram", id=key, name=name)
        _build_page(page, spec, assets or {}, wrapper, accent)
    return Drawing(xml)
