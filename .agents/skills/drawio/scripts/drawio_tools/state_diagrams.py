"""Compile an embedded state machine into ordinary editable draw.io page specs."""

from __future__ import annotations

from collections import defaultdict
import math

from .common import Problem, clean_text, number, pair
from .layout import layout, text_width
from .state_machine import ROUTING, STATUS, StateMachine

WIDTH = 1024
GREEN = "#145C59"
MUTED = "#444E4B"
HEADER = {"fontStyle": 1, "fillColor": "#244E4B", "fontColor": "#FFFFFF", "strokeColor": "#244E4B"}
ROW = {"fontStyle": 1, "fillColor": "#F2F2EF"}
ACTIVE = {"fontColor": GREEN}
PASSIVE = {"fontColor": "#4F5C58", "fillColor": "#F8F9F8"}
PENDING = {"fontStyle": 1, "fillColor": "#FFF4EB"}
ARROW = {"rounded": 1, "endArrow": "open", "endSize": 9, "fontSize": 16, "strokeWidth": 1.6}


def _box(key, label, x, y, w, h, style, shape="process"):
    return {"id": key, "label": label, "x": x, "y": y, "w": w, "h": h, "style": style, "shape": shape}


def _page(key, name, title, heading, scope, width):
    return {
        "id": key, "name": name, "background": "#FFFFFF",
        "nodes": [
            _box("page.title", title, 32, 16, width - 220, 24,
                 {"fontSize": 15, "fontStyle": 1, "fontColor": GREEN}, "text"),
            _box("page.name", name, width - 168, 16, 200, 24,
                 {"fontSize": 15, "align": "right", "fontColor": MUTED}, "text"),
            _box("page.heading", heading, 32, 48, width, 40, {"fontSize": 26, "fontStyle": 1}, "text"),
            _box("page.scope", scope, 32, 92, width, 32, {"fontSize": 17, "fontColor": MUTED}, "text"),
        ],
        "edges": [],
    }


def _guard(rule):
    return f"[{rule['guard']}]" if "guard" in rule else ""


def _cell(machine, cases):
    lines = []
    for case in cases:
        if "target" in case:
            target = machine.destination(case["target"])
            result = machine.label(target)
            if case["target"] == case["source"]:
                result += "（再入）"
        else:
            result = STATUS[case["status"]]
        lines.append(" ".join(filter(None, (_guard(case), result))))
        if "action" in case or "note" in case:
            lines.append(case.get("action") or case["note"])
    return "\n".join(lines)


def _grid(nodes, rows, widths, y):
    for row in rows:
        lines = max(text.count("\n") + 1 for _, text, _ in row)
        height = max(56, 32 + 22 * lines)
        x = 32
        for (key, text, style), width in zip(row, widths, strict=True):
            box = _box(key, text, x, y, width, height,
                       {"fontSize": 16, "strokeWidth": 1, "strokeColor": "#697E7A", **style})
            if style is PENDING:
                box["emphasis"] = True
            nodes.append(box)
            x += width
        y += height
    return y


def _matrix(machine, title):
    headers = [("corner", "現在の状態", HEADER)]
    headers.extend((f"event.{e}", machine.event_label(e), HEADER) for e in machine.events)
    rows = [headers]
    for state in machine.leaves:
        path = "\n".join(machine.label(k) for k in reversed(machine.paths[state]))
        row = [(f"state.{state}", path, ROW)]
        for event in machine.events:
            cases = machine.cells[state, event]
            style = ACTIVE if any("target" in case for case in cases) else PASSIVE
            if (state, event) in machine.unknown:
                style = PENDING
            row.append((f"cell.{state}.{event}", _cell(machine, cases), style))
        rows.append(row)

    widths = [
        max(144, math.ceil(max(text_width(text, 16) for _, text, _ in column) + 32))
        for column in zip(*rows, strict=True)
    ]
    extra, remainder = divmod(max(0, WIDTH - sum(widths)), len(widths))
    widths = [w + extra + (i < remainder) for i, w in enumerate(widths)]
    width = sum(widths)
    unknown = len(machine.unknown)
    heading = f"{len(machine.leaves)} 状態 × {len(machine.events)} イベント　全 {len(machine.cells)} 通り"
    heading += f"（未確定 {unknown} 通り）" if unknown else ""
    scope = "行は現在の状態、列は受け取ったイベント。各欄に遷移先と動作を示す。"
    if machine.parents:
        scope = "親の遷移は子の各行に展開。親に戻るときは最初に入る子状態を示す。"
    elif any("guard" in rule for cases in machine.cells.values() for rule in cases):
        scope = "角括弧内は条件。条件ごとに遷移先と動作を示す。"
    elif any(c.get("status") == "outside" for cases in machine.cells.values() for c in cases):
        scope = "「対象外」は、この状態では当該イベントを扱わない組み合わせ。"
    page = _page("matrix", "状態遷移表", title, heading, scope, width)
    y = _grid(page["nodes"], rows, widths, 152)
    if machine.trace:
        rows = [[("trace.step", "観測したタイミング", HEADER),
                 ("trace.app", "アプリの状態", HEADER), ("trace.os", "OS の状態", HEADER)]]
        for i, step in enumerate(machine.trace, 1):
            rows.append([
                (f"trace.{i}.step", f"{i}　{step['label']}", ROW),
                (f"trace.{i}.app", step["application"], ACTIVE),
                (f"trace.{i}.os", machine.label(step["state"]), ACTIVE),
            ])
        _grid(page["nodes"], rows, [width // 2, width // 4, width - width // 2 - width // 4], y + 32)
    return page


def _state(key, state):
    label = state["label"]
    if "detail" in state:
        label += "\n" + state["detail"]
    style = {"fontSize": 20, "fontStyle": 1, "strokeWidth": 1.6, "arcSize": 28}
    if "initial" in state:
        style.update(container=1, verticalAlign="top", align="left", spacingLeft=16, spacingTop=8,
                     fillColor="#F4F8F7", strokeColor=GREEN, fontColor=GREEN, arcSize=12)
    node = {"id": key, "shape": "state", "label": label, "style": style}
    for field in ("parent", "emphasis"):
        if field in state:
            node[field] = state[field]
    if "x" in state or "y" in state:
        node["x"] = number(state.get("x"), f"{key}.x")
        node["y"] = number(state.get("y"), f"{key}.y")
    for field, default in (("w", 192), ("h", 88)):
        node[field] = number(state.get(field, default), f"{key}.{field}", positive=True)
    return node


def _arrows(machine):
    edges = []
    for (source, event), cases in machine.effective_rules():
        for i, case in enumerate(cases, 1):
            if "target" not in case:
                continue
            route = {k: case[k] for k in ROUTING if k in case}
            label = " ".join(filter(None, (machine.event_label(event), _guard(case))))
            if "action" in case:
                dx, dy = pair(route.get("offset", [0, 0]), "offset")
                action = "/ " + case["action"]
                wrap = dx and not dy and text_width(label + " " + action, 16) + 24 > 2 * abs(dx)
                label += ("\n" if wrap else " ") + action
            style = dict(ARROW)
            if "points" in route or ("entry" in route and "exit" in route):
                style["edgeStyle"] = "none"
            edges.append({
                "id": f"transition.{source}.{event}.{i}", "source": source, "target": case["target"],
                "label": label, "style": style, **route,
            })
    return edges


def _initials(machine, nodes, edges):
    for parent, child in machine.initial.items():
        node = nodes[child]
        key = f"initial.{child}"
        dot = {"id": key, "shape": "initial", "w": 18, "h": 18, "style": {}}
        if parent:
            dot["parent"] = parent
        ports = {"exit": [1, 0.5], "entry": [0, 0.5]}
        if "x" in node:
            if node["y"] >= 64 and any(e["target"] == child and e.get("entry") == [0, 0.5] for e in edges):
                dot.update(x=node["x"] + node["w"] / 2 - 9, y=node["y"] - 48)
                ports = {"exit": [0.5, 1], "entry": [0.5, 0]}
            else:
                dot.update(x=node["x"] - (52 if parent else 64), y=node["y"] + node["h"] / 2 - 9)
        nodes[key] = dot
        edges.append({"id": f"enter.{child}", "source": key, "target": child, "style": ARROW, **ports})


def _auto_place(machine, nodes, edges):
    """Use the existing left-to-right layout, keeping return paths out of the ranking."""
    placed = {}
    for key, node in nodes.items():
        placed[key] = dict(
            node, _pinned=set(machine.states.get(key, node)),
            _style={**node["style"], "shape": "rectangle"}, parent=node.get("parent", "1"),
        )
    order = {key: i for i, key in enumerate(machine.states)}
    forward, returns = [], []
    for edge in edges:
        a, b = edge["source"], edge["target"]
        if (
            order.get(a, -1) > order[b]
            and placed[a]["parent"] == placed[b]["parent"]
            and "x" not in nodes[a] and "x" not in nodes[b]
            and not ({"entry", "exit", "offset", "points"} & edge.keys())
        ):
            returns.append(edge)
        else:
            forward.append(edge)
    layout(placed, forward, ["1"], "LR")
    for key, node in nodes.items():
        node.update({dim: placed[key][dim] for dim in ("x", "y", "w", "h")})
    if not returns:
        return
    # Keep each return's arrowhead visible, including parallel guarded outcomes.
    ports = defaultdict(list)
    for edge in returns:
        ports[edge["source"]].append((edge, "exit"))
    for edge in reversed(returns):
        ports[edge["target"]].append((edge, "entry"))
    for group in ports.values():
        for i, (edge, port) in enumerate(group, 1):
            edge[port] = [i / (len(group) + 1), 1]
    below = {}
    for node in nodes.values():
        parent = node.get("parent")
        below[parent] = max(below.get(parent, 0), node["y"] + node["h"])
    for edge in returns:
        a, b = (nodes[edge[k]] for k in ("source", "target"))
        parent = a.get("parent")
        below[parent] += 64
        y = below[parent]
        edge["offset"] = [0, -18]
        edge["points"] = [
            [a["x"] + a["w"] * edge["exit"][0], y],
            [b["x"] + b["w"] * edge["entry"][0], y],
        ]
        edge["style"]["edgeStyle"] = "none"
        if parent and "h" not in machine.states[parent]:
            nodes[parent]["h"] = max(nodes[parent]["h"], y + 24)


def _position(machine, nodes, edges):
    """Place unpinned states before adding the heading and the generated notes."""
    if any("x" not in node for node in nodes.values()):
        _auto_place(machine, nodes, edges)
    # Only top-level coordinates are relative to the drawing area below the heading.
    bottom = 0
    for node in nodes.values():
        if "parent" not in node:
            node["y"] += 144
            bottom = max(bottom, node["y"] + node["h"])
    for edge in edges:
        if "points" not in edge:
            continue
        if not isinstance(edge["points"], list):
            raise Problem("points must be a list of [x, y] pairs")
        left, right = (machine.paths[edge[k]] for k in ("source", "target"))
        if not set(left[1:]).intersection(right[1:]):
            edge["points"] = [[x, y + 144] for x, y in (pair(p, "waypoint") for p in edge["points"])]
            for _, y in edge["points"]:
                bottom = max(bottom, y)
    return bottom


def _notes(nodes, machine, width, y):
    for (state, event), cases in machine.cells.items():
        for i, case in enumerate(cases, 1):
            unknown = case.get("status") == "unknown"
            overrides = any((parent, event) in machine.rules for parent in machine.paths[state][1:]
                            if parent != case.get("source"))
            if not unknown and not (case.get("status") == "stay" and ("guard" in case or overrides)):
                continue
            detail = case.get("note") or case.get("action", "")
            text = "　".join(filter(None, (STATUS[case["status"]],
                                        f"{machine.label(state)} × {machine.event_label(event)}",
                                        _guard(case), detail)))
            style = {"align": "left", "spacingLeft": 14, "strokeColor": "none", "fontSize": 16,
                     "fontStyle": 1, **(PENDING if unknown else {**ACTIVE, "fillColor": "#EDF5F3"})}
            h = 28 + 24 * sum(max(1, math.ceil(text_width(line, 16) / (width - 44))) for line in text.split("\n"))
            box = _box(f"note.{state}.{event}.{i}", text, 32, y, width, h, style)
            box["emphasis"] = unknown
            nodes.append(box)
            y += h + 8


def state_pages(spec):
    if {"nodes", "edges", "pages"} & spec.keys():
        raise Problem("Use stateMachine alone, without nodes, edges or pages")
    machine = StateMachine(spec["stateMachine"])
    title = clean_text(spec.get("name", "状態機械"), "name", required=True)
    heading = clean_text(spec.get("question", "状態とイベントの関係"), "question", required=True)
    scope = clean_text(spec.get("scope", "矢印の読み方　イベント [条件] / 動作"), "scope")
    nodes = {key: _state(key, state) for key, state in machine.states.items()}
    edges = _arrows(machine)
    _initials(machine, nodes, edges)
    bottom = _position(machine, nodes, edges)
    roots = [n for n in nodes.values() if "parent" not in n]
    width = max(WIDTH, max(n["x"] + n["w"] for n in roots) - 32)
    diagram = _page("diagram", "状態遷移図", title, heading, scope, width)
    diagram["nodes"].extend(nodes.values())
    diagram["edges"] = edges
    _notes(diagram["nodes"], machine, width, bottom + 40)
    return [diagram, _matrix(machine, title)]
