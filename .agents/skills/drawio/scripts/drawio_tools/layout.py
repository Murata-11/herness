"""A deterministic starting layout. Explicit positions always win."""

from __future__ import annotations

import math
import unicodedata
from collections import defaultdict

from .common import Problem, number
from .styles import AWS_GROUPS, style_parts


def text_width(text, size):
    """Approximation only. Font choice and wrapping belong to the renderer."""
    return (
        max(
            (
                sum(1 if unicodedata.east_asian_width(c) in ("W", "F") else 0.56 for c in line)
                for line in text.splitlines()
            ),
            default=0,
        )
        * size
    )


def _ranks(ids, links):
    # Kahn layers. For a cycle, start a new layer at a vertex with fewest inputs.
    outgoing = {key: set() for key in ids}
    degrees = dict.fromkeys(ids, 0)
    for a, b in links:
        if a != b and b not in outgoing[a]:
            degrees[b] += 1
            outgoing[a].add(b)
    while degrees:
        layer = [key for key, count in degrees.items() if not count]
        if not layer:
            layer = [min(degrees, key=degrees.get)]
        yield layer
        for key in layer:
            del degrees[key]
            for nxt in outgoing[key]:
                if nxt in degrees:
                    degrees[nxt] -= 1


def _label_size(style):
    try:
        value = float(style.get("fontSize", 14))
        return value if math.isfinite(value) and value > 0 else 14
    except (ValueError, TypeError):
        return 14


def _bounds(node):
    """Space occupied relative to the shape's top-left, including external captions."""
    style = node["_style"]
    w, h = node["w"], node["h"]
    label = node.get("label")
    if not label:
        return 0, 0, w, h
    vertical = style.get("verticalLabelPosition", "middle")
    side = style.get("labelPosition", "center")
    if vertical == "middle" and side == "center":
        return 0, 0, w, h
    size = _label_size(style)
    width = text_width(label, size) + 16
    height = size * 1.3 * len(label.splitlines()) + 16
    left = -width if side == "left" else 0 if side == "right" else min(0, (w - width) / 2)
    right = w + width if side == "right" else w - left if side == "center" else w
    top = -height if vertical == "top" else 0 if vertical == "bottom" else min(0, (h - height) / 2)
    bottom = h + height if vertical == "bottom" else h - top if vertical == "middle" else h
    return left, top, right, bottom


def _rank_offsets(rank, bounds, anchors, axis, spacing, preferred, continuing):
    """Give the through path a straight baseline. Balance equivalent peers around it."""
    positions = {}
    cursor = 0
    for key in rank:
        positions[key] = cursor + anchors[key][axis] - bounds[key][axis]
        cursor += bounds[key][axis + 2] - bounds[key][axis] + spacing
    candidates = [key for key in rank if key in preferred]
    onward = [key for key in rank if key in continuing]
    if candidates:
        center = positions[min(candidates, key=preferred.get)]
    elif len(onward) == 1:
        center = positions[onward[0]]
    else:
        center = (positions[rank[0]] + positions[rank[-1]]) / 2
    return {key: pos - center for key, pos in positions.items()}, center


def _place(nodes, ids, links, x, y, direction, gap, preferred, label_gaps):
    horizontal = direction == "LR"
    fixed = [k for k in ids if "x" in nodes[k]]
    if len(fixed) == len(ids):
        return None
    bounds = {k: _bounds(nodes[k]) for k in ids}
    anchors = {k: nodes[k].get("_anchor", (nodes[k]["w"] / 2, nodes[k]["h"] / 2)) for k in ids}
    along, across = (0, 1) if horizontal else (1, 0)
    connected = {node for link in links for node in link}
    # A manually placed heading or note is an obstacle, not part of a flow rank.
    ranked = [key for key in ids if "x" not in nodes[key] or key in connected]
    ranks = list(_ranks(ranked, links))
    cross_gap = gap / 2 if gap else 32
    continuing = {left for left, right in links if left != right}
    offsets = {}
    lead = 0
    for rank in ranks:
        positions, before = _rank_offsets(rank, bounds, anchors, across, cross_gap, preferred, continuing)
        offsets.update(positions)
        lead = max(lead, before)
    if not horizontal:
        # Labels on the left of a vertical flow must fit inside the page or parent.
        lead = max(lead, max(label_gaps.get(k, 0) - offsets[k] for k in ranked))
        parent = nodes.get(nodes[ranked[0]]["parent"])
        if (
            parent
            and parent["_style"].get("verticalAlign") == "top"
            and parent["_style"].get("align") == "left"
        ):
            lead = max(lead, text_width(parent.get("label", ""), _label_size(parent["_style"])) + 24)
    baseline = (y if horizontal else x) + lead
    cursor = x if horizontal else y
    for rank in ranks:
        center = cursor + max(anchors[k][along] - bounds[k][along] for k in rank)
        for key in rank:
            node = nodes[key]
            if "x" in node:
                continue
            cross = baseline + offsets[key]
            px, py = (center, cross) if horizontal else (cross, center)
            left, top = px - anchors[key][0], py - anchors[key][1]
            x0, y0, x1, y1 = bounds[key]
            # Obstacles remain in absolute coordinates in this parent's space.
            for other in sorted(
                fixed, key=lambda i: nodes[i]["y" if horizontal else "x"] + bounds[i][across]
            ):
                obstacle = nodes[other]
                ox, oy = obstacle["x"], obstacle["y"]
                dx0, dy0, dx1, dy1 = bounds[other]
                if (
                    left + x0 < ox + dx1 + 8
                    and ox + dx0 < left + x1 + 8
                    and top + y0 < oy + dy1 + 8
                    and oy + dy0 < top + y1 + 8
                ):
                    if horizontal:
                        top = oy + dy1 + cross_gap - y0
                    else:
                        left = ox + dx1 + cross_gap - x0
            node["x"], node["y"] = round(left), round(top)
            if fixed:
                fixed.append(key)
        distance = gap or (max(56, *(label_gaps.get(k, 0) for k in rank)) if horizontal else 64)
        cursor = center + max(bounds[k][along + 2] - anchors[k][along] for k in rank) + distance
    return None if fixed else baseline


def _vertical_captions(nodes, edges):
    # Bottom captions on a vertical outgoing connector would sit on the wire.
    for edge in edges:
        node = nodes[edge["source"]]
        style = node["_style"]
        if (
            "x" in node
            or not node.get("label")
            or style.get("verticalLabelPosition") != "bottom"
            or node.get("_explicit_caption")
            or edge.get("points")
            or "exit" in edge
        ):
            continue
        style.update(
            verticalLabelPosition="middle",
            labelPosition="right",
            verticalAlign="middle",
            align="left",
            spacingLeft=8,
            spacingTop=0,
        )


def _space_for_edge(edge):
    width = text_width(edge.get("label", ""), _label_size(style_parts(edge.get("style", {}))))
    return math.ceil((width + 28) / 8) * 8


def _project(nodes, node, parent):
    """Find a shape's top left and its containing frame directly below parent."""
    x, y = node["x"], node["y"]
    while node["parent"] != parent:
        node = nodes.get(node["parent"])
        if node is None or "x" in node["_pinned"]:
            return None
        x += node["x"]
        y += node["y"]
    return x, y, node


def _offset_straight_labels(nodes, edges, direction):
    for edge in edges:
        if not edge.get("label") or "offset" in edge or edge.get("points"):
            continue
        a, b = (nodes[edge[k]] for k in ("source", "target"))
        if (
            "x" in a["_pinned"]
            or "x" in b["_pinned"]
            or "exit" in edge
            or "entry" in edge
            or edge.get("kind", "flow") not in ("flow", "async", "dependency", "line")
        ):
            continue
        src, dst = (_project(nodes, n, edge["parent"]) for n in (a, b))
        if not src or not dst:
            continue
        ax, ay, af = src
        bx, by, bf = dst
        if direction == "LR" and abs(ay + a["h"] / 2 - by - b["h"] / 2) < 1 and af["x"] < bf["x"]:
            # Center the label in the open gap, clear of nested frame borders.
            shift = (af["x"] + af["w"] + bf["x"] - ax - a["w"] - bx) / 2
            edge["offset"] = [round(shift), -14]
        elif direction == "TB" and abs(ax + a["w"] / 2 - bx - b["w"] / 2) < 1:
            shift = (af["y"] + af["h"] + bf["y"] - ay - a["h"] - by) / 2 if af["y"] < bf["y"] else 0
            edge["offset"] = [-_space_for_edge(edge) / 2, round(shift)]


def layout(nodes, edges, layers, direction, gap=None, main_path=None):
    if direction not in ("LR", "TB"):
        raise Problem("direction must be LR (left to right) or TB (top to bottom)")
    if gap is not None:
        number(gap, "gap", positive=True)
    if main_path is None:
        main_path = []
    if not isinstance(main_path, list) or not all(isinstance(k, str) and k in nodes for k in main_path):
        raise Problem("mainPath expects a list of node IDs on this page")
    preferred = {k: i for i, k in enumerate(main_path)}
    if direction == "TB":
        _vertical_captions(nodes, edges)
    label_gaps = {}
    children = defaultdict(list)
    for key, node in nodes.items():
        parent = node["parent"]
        if parent not in layers and parent not in nodes:
            raise Problem(f"{key}: missing parent {parent!r}")
        children[parent].append(key)

    # Project each edge onto the immediate children of its lowest common ancestor.
    paths = {}
    for key in nodes:
        path = []
        current = key
        while current in nodes:
            if current in path or len(path) > 128:
                raise Problem(f"cyclic or too deeply nested parent tree at {key}")
            path.append(current)
            current = nodes[current]["parent"]
        paths[key] = [current] + path[::-1]
    links = defaultdict(list)
    for edge in edges:
        a, b = (paths[edge[k]] for k in ("source", "target"))
        common = a[0]
        for left, right in zip(a, b, strict=False):
            if left != right:
                if a[0] == b[0]:
                    links[common].append((left, right))
                    if (gap is None or direction == "TB") and edge.get("label"):
                        label_gaps[left] = max(label_gaps.get(left, 0), _space_for_edge(edge))
                break
            common = left
        edge.setdefault("parent", common if common not in (a[-1], b[-1]) else nodes[common]["parent"])

    def arrange(parent):
        ids = children[parent]
        if not ids:
            return
        for key in ids:
            arrange(key)
        group = nodes.get(parent)
        pad = 24 if group else 48
        x = y = pad
        if group and group["_style"].get("shape") == "swimlane":
            style = group["_style"]
            header = float(style.get("startSize", 40))
            if str(style.get("horizontal", 1)) == "1":
                y += header
            else:
                x += header
        elif (
            group
            and group["_style"].get("verticalAlign") == "top"
            and str(group["_style"].get("container")) == "1"
        ):
            # The AWS corner icon and label occupy the top band of the frame.
            y += max(24, float(group["_style"].get("spacingTop", 0)) + 18)
        baseline = _place(nodes, ids, links[parent], x, y, direction, gap, preferred, label_gaps)
        if group and "rows" not in group:
            right, bottom = extent(nodes[k] for k in ids)
            compact = group.get("shape") in AWS_GROUPS or group.get("shape") == "zone"
            for dim, end in (("w", right), ("h", bottom)):
                if dim not in group["_pinned"]:
                    minimum = group[dim]
                    if compact and baseline is not None:
                        minimum = (
                            80
                            if dim == "h"
                            else text_width(group.get("label", ""), _label_size(group["_style"])) + 56
                        )
                    group[dim] = max(math.ceil(minimum), math.ceil((end + pad) / 8) * 8)
            if baseline is not None and compact:
                group["_anchor"] = (
                    (group["w"] / 2, baseline) if direction == "LR" else (baseline, group["h"] / 2)
                )

    for layer in layers:
        arrange(layer)
    _spread_branches(nodes, edges, direction)
    _offset_straight_labels(nodes, edges, direction)


def _spread_branches(nodes, edges, direction):
    """Use distinct ports for simple, automatically laid-out forks and joins."""
    horizontal = direction == "LR"
    spread = []
    for start, end, port in (("source", "target", "exit"), ("target", "source", "entry")):
        bundles = defaultdict(list)
        for edge in edges:
            a, b = (nodes[edge[k]] for k in (start, end))
            if (
                "x" in a["_pinned"]
                or "x" in b["_pinned"]
                or a["parent"] != b["parent"]
                or port in edge
                or edge.get("points")
                or edge.get("kind", "flow") != "flow"
            ):
                continue
            dx = b["x"] + b["w"] / 2 - a["x"] - a["w"] / 2
            dy = b["y"] + b["h"] / 2 - a["y"] - a["h"] / 2
            along, across = (dx, dy) if horizontal else (dy, dx)
            if along != 0:
                bundles[(a["id"], int(along > 0))].append((across, edge))
        for (key, side), peers in bundles.items():
            if len(peers) < 2:
                continue
            style = nodes[key]["_style"]
            shape = style.get("shape")
            for i, (delta, edge) in enumerate(sorted(peers, key=lambda p: p[0]), 1):
                if abs(delta) < 1:
                    continue
                if shape == "rhombus" and len(peers) <= 3:
                    if len(peers) == 3 and i == 2:
                        continue
                    xy = [0.5, int(delta > 0)]
                elif shape in ("rectangle", "mxgraph.aws4.resourceIcon") and style.get("arcSize") != "50":
                    xy = [side, round(i / (len(peers) + 1), 4)]
                else:
                    xy = [side, 0.5]
                edge[port] = xy if horizontal else xy[::-1]
                spread.append((edge, side if port == "exit" else 1 - side))
    # Fix the other end on a facing side. Otherwise draw.io can enter a later
    # peer from above, cutting across the previous peer or its caption.
    for edge, side in spread:
        edge.setdefault("exit", [side, 0.5] if horizontal else [0.5, side])
        edge.setdefault("entry", [1 - side, 0.5] if horizontal else [0.5, 1 - side])


def extent(nodes):
    right = bottom = 0
    for node in nodes:
        _, _, w, h = _bounds(node)
        right = max(right, node["x"] + w)
        bottom = max(bottom, node["y"] + h)
    return right, bottom
