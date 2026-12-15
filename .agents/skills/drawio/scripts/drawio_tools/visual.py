"""Advisory visual checks for explicit styles. The editor remains the final renderer."""

from __future__ import annotations

import math
import re
from functools import lru_cache

from .document import cell_index
from .layout import text_width


def _color(value):
    return value.upper() if isinstance(value, str) and re.fullmatch("#[0-9a-fA-F]{6}", value) else None


@lru_cache(maxsize=512)
def _luminance(color):
    # W3C WCAG 2.2 sRGB relative luminance.
    linear = []
    for i in (1, 3, 5):
        v = int(color[i : i + 2], 16) / 255
        linear.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    r, g, b = linear
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def _number(obj, key, default=0):
    try:
        value = float(obj.get(key, default))
        if math.isfinite(value):
            return value
    except (TypeError, ValueError):
        pass
    return default


def _icon(style):
    if "grIcon" in style:
        return False
    return any(k in style for k in ("image", "resIcon", "prIcon")) or (style.get("shape") or "").startswith(
        ("mxgraph.aws4.", "mxgraph.gcp2.", "mxgraph.networks2.")
    )


def _background(style, under, *, child=False):
    if style.get("gradientColor", "none") != "none" or _number(style, "fillOpacity", 100) != 100:
        return None
    key = "swimlaneFillColor" if child and style.get("shape") == "swimlane" else "fillColor"
    value = style.get(key, "none")
    return under if value == "none" else _color(value)


def _locations(index, canvas):
    """Resolve nested coordinates. Omit relative, hidden, collapsed or rotated items."""
    boxes = {}
    behind = {}
    for key, cell in index.items():
        if cell.kind not in ("node", "edge"):
            continue
        chain = []
        parent = cell
        while parent and parent.kind != "root" and len(chain) < 129:
            chain.append(parent)
            parent = index.get(parent.parent)
        if len(chain) > 128 or not parent:
            continue
        x = y = w = h = 0
        background = canvas
        for p in reversed(chain):
            style = p.style
            if (
                p.xml.get("visible") == "0"
                or p.xml.get("collapsed") == "1"
                or _number(style, "rotation")
                or _number(style, "opacity", 100) != 100
            ):
                break
            if p.kind == "node":
                geom = p.geom
                if geom is None or geom.get("relative") == "1":
                    break
                x += _number(geom, "x")
                y += _number(geom, "y")
                w, h = _number(geom, "width"), _number(geom, "height")
                if p is not cell:
                    background = _background(style, background, child=True)
        else:
            boxes[key] = (x, y, w, h)
            behind[key] = background
    return boxes, behind


def _caption(cell, style, box):
    """Approximate external captions and the top-left headers used by AWS frames."""
    x, y, w, h = box
    size = _number(style, "fontSize", 12)
    width = text_width(cell.label, size)
    height = max(1, len(cell.label.splitlines())) * size * 1.2
    space = _number(style, "spacing", 2)
    left = space + _number(style, "spacingLeft")
    top = space + _number(style, "spacingTop")
    side = style.get("labelPosition", "center")
    position = style.get("verticalLabelPosition", "middle")
    if position == "bottom":
        x += (w - width + _number(style, "spacingLeft") - _number(style, "spacingRight")) / 2
        y += h + top
    elif position == "top":
        x += (w - width) / 2
        y -= height + space + _number(style, "spacingBottom")
    elif side in ("left", "right"):
        x += w + left if side == "right" else -(space + _number(style, "spacingRight") + width)
        y += (h - height) / 2
    elif (
        style.get("container") == "1" and style.get("align") == "left" and style.get("verticalAlign") == "top"
    ):
        x += left
        y += top
    else:
        return None
    return x, y, x + width, y + height


def _segments(cell, style, boxes):
    """Only test orthogonal runs whose location is known without a router."""
    if cell.geom is None or style.get("curved") == "1":
        return
    points = cell.geom.findall("./Array[@as='points']/mxPoint")
    if points and style.get("edgeStyle") != "none":
        return

    def port(end, name):
        key = cell.xml.get(end)
        if key is None:
            point = cell.geom.find(f"./mxPoint[@as='{end}Point']")
            if point is None:
                return None
            px, py, _, _ = boxes[cell.id]
            return px + _number(point, "x"), py + _number(point, "y")
        if key not in boxes:
            return None
        box = boxes[key]
        x, y, w, h = box
        return x + w * _number(style, name + "X", 0.5), y + h * _number(style, name + "Y", 0.5)

    a, b = port("source", "exit"), port("target", "entry")
    if a is None or b is None:
        return
    x, y, _, _ = boxes[cell.id]
    path = [a, *((x + _number(p, "x"), y + _number(p, "y")) for p in points), b]
    for (x1, y1), (x2, y2) in zip(path, path[1:], strict=False):
        if (abs(x2 - x1) < 0.1) != (abs(y2 - y1) < 0.1):
            yield min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def review(page):
    index = cell_index(page.root)
    boxes, behind = _locations(index, _color(page.model.get("background", "#FFFFFF")))
    fills, strokes = set(), set()
    hints, ratios = [], []
    captions = {}
    wires = []
    for key, box in boxes.items():
        cell = index[key]
        style = cell.style
        if not _icon(style):
            fill = _color(style.get("fillColor"))
            if fill and fill != "#FFFFFF":
                fills.add(fill)
            stroke = _color(style.get("strokeColor"))
            if stroke:
                strokes.add(stroke)
                if cell.kind == "node" and behind[key]:
                    ratio = contrast(stroke, behind[key])
                    if ratio < 3:
                        hints.append(
                            {
                                "code": "stroke-contrast",
                                "ids": [key],
                                "ratio": round(ratio, 2),
                                "message": "意味のある輪郭なら、背景との明度差を確認してください。",
                            }
                        )
        if cell.kind == "edge":
            wires.extend((key, segment) for segment in _segments(cell, style, boxes))
        if not cell.label:
            continue
        foreground = _color(style.get("fontColor"))
        bg = _color(style.get("labelBackgroundColor"))
        if cell.kind == "node":
            caption = _caption(cell, style, box)
            if caption:
                captions[key] = caption
            outside = (
                style.get("verticalLabelPosition", "middle") != "middle"
                or style.get("labelPosition", "center") != "center"
            )
            bg = bg or (behind[key] if outside else _background(style, behind[key]))
        if foreground and bg and _number(style, "textOpacity", 100) == 100:
            ratio = contrast(foreground, bg)
            ratios.append(ratio)
            size = _number(style, "fontSize", 12)
            large = size >= 24 or (size >= 19 and int(_number(style, "fontStyle")) & 1)
            if ratio < (3 if large else 4.5):
                hints.append(
                    {
                        "code": "text-contrast",
                        "ids": [key],
                        "ratio": round(ratio, 2),
                        "message": "文字と背景のコントラストを確認してください。",
                    }
                )
    seen = set()
    for wire, (x1, y1, x2, y2) in wires:
        for key, (left, top, right, bottom) in captions.items():
            if (wire, key) not in seen and x1 < right and x2 > left and y1 < bottom and y2 > top:
                hints.append(
                    {
                        "code": "route-caption",
                        "ids": [wire, key],
                        "message": "線が外部ラベルまたは枠の見出しと重なる可能性があります。",
                    }
                )
                seen.add((wire, key))
    return {
        "page": page.name,
        "nonwhiteFills": sorted(fills),
        "strokes": sorted(strokes),
        "textChecks": len(ratios),
        "minTextContrast": round(min(ratios), 2) if ratios else None,
        "segmentsChecked": len(wires),
        "hints": hints,
    }
