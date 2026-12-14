"""Check graph invariants separately from advisory layout heuristics."""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from .common import Problem
from .document import cells
from .layout import text_width
from .visual import review

# Desktop's mxCodec stores cells by ID on a JavaScript array. Names inherited
# from Array/Object can resolve to a function instead of the intended mxCell.
RESERVED_IDS = frozenset(
    [
        "length",
        "constructor",
        "__proto__",
        "toString",
        "valueOf",
        "hasOwnProperty",
        "isPrototypeOf",
        "propertyIsEnumerable",
        "toLocaleString",
        "__defineGetter__",
        "__defineSetter__",
        "__lookupGetter__",
        "__lookupSetter__",
        "at",
        "concat",
        "copyWithin",
        "entries",
        "every",
        "fill",
        "filter",
        "find",
        "findIndex",
        "findLast",
        "findLastIndex",
        "flat",
        "flatMap",
        "forEach",
        "includes",
        "indexOf",
        "join",
        "keys",
        "lastIndexOf",
        "map",
        "pop",
        "push",
        "reduce",
        "reduceRight",
        "reverse",
        "shift",
        "slice",
        "some",
        "sort",
        "splice",
        "toReversed",
        "toSorted",
        "toSpliced",
        "unshift",
        "values",
        "with",
    ]
)


def _numeric(elem, key, default=0):
    n = float(elem.get(key, default))
    if not math.isfinite(n):
        raise ValueError(key)
    return n


def _box(cell):
    geom = cell.geom
    if geom is None or geom.get("relative") == "1":
        return None
    x, y, w, h = (_numeric(geom, k) for k in ("x", "y", "width", "height"))
    return x, y, x + w, y + h


def _issues_for_page(page, report):
    findings = []

    def flag(code, message, *ids, error=False):
        findings.append(
            {
                "level": "error" if error else "warning",
                "page": page.name,
                "code": code,
                "ids": list(ids),
                "message": message,
            }
        )

    try:
        items = list(cells(page.root))
    except Problem as exc:
        flag("missing-root", str(exc), error=True)
        return findings
    counts = Counter(c.kind for c in items)
    report.append(
        {
            "name": page.name,
            "id": page.id,
            "nodes": counts["node"],
            "edges": counts["edge"],
            "layers": counts["layer"],
        }
    )
    index = {}
    for cell in items:
        if not cell.id or cell.id in index:
            flag("id", "Empty or duplicate cell ID", cell.id, error=True)
        elif cell.id in RESERVED_IDS:
            flag(
                "reserved-id",
                f"Desktop ID collision. Use e.g. n-{cell.id} and update references.",
                cell.id,
                error=True,
            )
        index[cell.id] = cell
    if counts["root"] != 1:
        flag("root-count", "Expected exactly one root cell", error=True)
    if not counts["layer"]:
        flag("layers", "No layer cell", error=True)

    siblings = defaultdict(list)
    outgoing = defaultdict(list)
    boxes = {}
    checked = set()
    for cell in items:
        key = cell.id
        if cell.kind != "root" and cell.parent not in index:
            flag("parent", "Missing parent", key, cell.parent, error=True)
        elif cell.parent in index and (cell.kind == "layer") != (index[cell.parent].kind == "root"):
            flag(
                "parent-kind",
                "Only layers belong directly under the model root",
                key,
                cell.parent,
                error=True,
            )
        path = set()
        current = key
        while current in index and current not in checked:
            if current in path:
                flag("parent-cycle", "Cyclic parent chain", key, current, error=True)
                break
            path.add(current)
            current = index[current].parent
        checked.update(path)
        if cell.kind not in ("node", "edge"):
            continue
        if cell.geom is None:
            flag("geometry", "No mxGeometry", key, error=True)
            continue
        try:
            for point in cell.geom.iter("mxPoint"):
                _numeric(point, "x")
                _numeric(point, "y")
            for attr in ("x", "y", "width", "height"):
                _numeric(cell.geom, attr)
            box = _box(cell)
        except (ValueError, OverflowError):
            flag("coordinates", "Non-finite geometry", key, error=True)
            continue
        if cell.kind == "edge":
            for terminal in ("source", "target"):
                ref = cell.xml.get(terminal)
                if ref is not None and ref not in index:
                    flag("endpoint", f"Unknown {terminal}", key, ref, error=True)
                elif ref in index and index[ref].kind in ("layer", "root"):
                    flag("endpoint", f"{terminal} cannot be a layer or model root", key, ref, error=True)
                elif ref is None and cell.geom.find(f"./mxPoint[@as='{terminal}Point']") is None:
                    flag("open-end", f"No {terminal} or {terminal}Point", key)
            outgoing[cell.xml.get("source")].append(cell)
        elif box:
            if box[2] < box[0] or box[3] < box[1]:
                flag("size", "Negative dimension", key, error=True)
            if box[0] == box[2] or box[1] == box[3]:
                flag("zero-size", "Zero dimension. Verify this is intentional.", key)
            if cell.xml.get("visible") == "0":
                continue
            boxes[key] = box
            siblings[cell.parent].append(key)
            style = cell.style
            if (
                cell.label
                and style.get("verticalLabelPosition", "middle") == "middle"
                and style.get("labelPosition", "center") == "center"
                and style.get("horizontal") != "0"
            ):
                try:
                    font = _numeric(style, "fontSize", 12)
                    w, h = box[2] - box[0], box[3] - box[1]
                    if style.get("shape") == "swimlane":
                        h = _numeric(style, "startSize", 40)
                    if style.get("shape") == "rhombus":
                        w *= 0.68
                        h *= 0.68
                    lines = sum(
                        max(1, math.ceil(text_width(line, font) / max(1, w - 8)))
                        for line in cell.label.split("\n")
                    )
                    if lines * font * 1.15 > h + 3:
                        flag("label-fit", "Label may overflow. Verify at render size.", key)
                except (ValueError, OverflowError, TypeError):
                    pass  # e.g. style variables from the editor
    for key, edges in outgoing.items():
        if key in index and index[key].style.get("shape") == "rhombus" and len(edges) > 1:
            for edge in edges:
                if not edge.label.strip():
                    flag("branch-label", "Label the outcome of this decision", key, edge.id)
    for parent, keys in siblings.items():
        active = []
        for key in sorted(keys, key=lambda k: boxes[k][0]):
            left, top, right, bottom = boxes[key]
            active = [k for k in active if boxes[k][2] > left + 1]
            for other in active:
                _, ot, _, ob = boxes[other]
                if min(bottom, ob) > max(top, ot) + 1:
                    flag("overlap", "Sibling bounding boxes overlap. Check intentional overlays.", other, key)
                    break
            active.append(key)
            if parent in boxes:
                x1, y1, x2, y2 = boxes[parent]
                if left < -1 or top < -1 or right > x2 - x1 + 1 or bottom > y2 - y1 + 1:
                    flag("outside", "Child extends beyond its parent", key, parent)
    # Conservative check for obvious straight paths, not a draw.io routing simulation.
    for cell in items:
        if cell.kind != "edge" or cell.geom is None or cell.geom.find("Array") is not None:
            continue
        a, b = cell.xml.get("source"), cell.xml.get("target")
        if (
            a not in boxes
            or b not in boxes
            or index[a].parent != cell.parent
            or index[b].parent != cell.parent
        ):
            continue
        if any(k in cell.style for k in ("exitX", "entryX", "curved")):
            continue
        ax, ay, ar, ab = boxes[a]
        bx, by, br, bb = boxes[b]
        cx, cy = (ax + ar) / 2, (ay + ab) / 2
        same_y = abs(cy - (by + bb) / 2) < 1
        same_x = abs(cx - (bx + br) / 2) < 1
        if not (same_y or same_x):
            continue
        for k in siblings[cell.parent]:
            if k in (a, b):
                continue
            left, top, right, bottom = boxes[k]
            if (same_y and top < cy < bottom and max(left, min(ar, br)) < min(right, max(ax, bx))) or (
                same_x and left < cx < right and max(top, min(ab, bb)) < min(bottom, max(ay, by))
            ):
                flag("route", "Possible connector through another node. Check waypoints.", cell.id, k)
                break
    return findings


def check(drawing, *, visual=False):
    pages, issues, ids = [], [], set()
    for page in drawing.pages:
        if page.id and page.id in ids:
            issues.append(
                {
                    "level": "error",
                    "page": page.name,
                    "code": "page-id",
                    "ids": [page.id],
                    "message": "Duplicate page id",
                }
            )
        ids.add(page.id)
        issues.extend(_issues_for_page(page, pages))
    errors = sum(i["level"] == "error" for i in issues)
    report = {"pages": pages, "errors": errors, "warnings": len(issues) - errors, "issues": issues}
    if visual and not errors:
        report["visual"] = [review(page) for page in drawing.pages]
    return report


def require_valid(drawing):
    report = check(drawing)
    if report["errors"]:
        error = next(i for i in report["issues"] if i["level"] == "error")
        raise Problem(f"{error['page']}: {error['message']} {error['ids']}. No output written.")
    return report
