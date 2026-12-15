"""Presets are conveniences. Native names, local extensions and full styles also work."""

from __future__ import annotations

import re
from html import escape

from .common import ASSETS, Problem, clean_text, load_json, number, pair
from .icons import icon_index, icon_shape, image_shape

SHAPES = load_json(ASSETS / "shapes.json")
AWS_GROUPS = load_json(ASSETS / "aws-groups.json")
SHAPES.update(AWS_GROUPS)
EDGES = load_json(ASSETS / "edges.json")
CARDINALITY = {
    "1": "ERmandOne",
    "0..1": "ERzeroToOne",
    "0..*": "ERzeroToMany",
    "1..*": "ERoneToMany",
    "*": "ERmany",
}

FONT = "Arial, Noto Sans JP, Yu Gothic UI, Hiragino Sans, Meiryo, sans-serif"
INK = "#232624"
LINE = "#494E4B"
SECONDARY = "#444946"
ACCENT = "#904027"

VERTEX = {
    "html": 1,
    "whiteSpace": "wrap",
    "align": "center",
    "verticalAlign": "middle",
    "fontFamily": FONT,
    "fontSize": 15,
    "fontColor": INK,
    "spacing": 4,
    "strokeWidth": 1.2,
    "strokeColor": LINE,
    "fillColor": "#FFFFFF",
}
EDGE = {
    "edgeStyle": "orthogonalEdgeStyle",
    "rounded": 0,
    "orthogonalLoop": 1,
    "jettySize": "auto",
    "html": 1,
    "fontFamily": FONT,
    "fontSize": 13,
    "fontColor": SECONDARY,
    "strokeColor": LINE,
    "strokeWidth": 1.25,
    "labelBackgroundColor": "#FFFFFF",
    "endArrow": "block",
    "endFill": 1,
    "endSize": 7,
}


def style_parts(value):
    """Represent bare named styles as keys with None values."""
    if isinstance(value, str):
        items = {}
        for part in value.strip().split(";"):
            if not part:
                continue
            key, sep, val = part.partition("=")
            items[key] = val if sep else None
        return items
    if not isinstance(value, dict):
        raise Problem("style must be an object or a draw.io style string")
    result = {}
    for key, val in value.items():
        if not isinstance(key, str) or not key or "=" in key or ";" in key:
            raise Problem(f"invalid style key {key!r}")
        if isinstance(val, bool):
            val = int(val)
        if type(val) not in (int, float, str, type(None)) or ";" in str(val):
            raise Problem(f"invalid style value for {key!r}. Use a scalar without ';'.")
        result[key] = val
    return result


def combine(*styles):
    result = {}
    for style in styles:
        result.update(style_parts(style))
    # mxStylesheet applies entries in order. A bare named style (e.g. text;)
    # must precede the inline overrides, or it can reset a requested alignment.
    return {**{k: None for k, v in result.items() if v is None}, **result}


def encoded(style):
    return clean_text("".join(f"{k};" if v is None else f"{k}={v};" for k, v in style.items()), "style")


def label_value(label, style):
    clean_text(label, "label")
    if str(style.get("html", 0)) == "1":
        return escape(label, quote=False).replace("\r\n", "\n").replace("\n", "<br>")
    return label


def shape_def(key, custom=None, assets=None, trail=()):
    key = clean_text(key, "shape", required=True)
    if key in (custom or {}):
        if key in trail:
            raise Problem(f"cyclic shape definition at {key}")
        definition = custom[key]
        if not isinstance(definition, dict):
            raise Problem(f"shapes.{key} must be an object")
        base = shape_def(definition.get("base", "process"), custom, assets, trail + (key,))
        return {
            "w": definition.get("w", base["w"]),
            "h": definition.get("h", base["h"]),
            "style": combine(base["style"], definition.get("style", {})),
        }
    if key in SHAPES:
        _, _, _, w, h, style = SHAPES[key]
        return {"w": w, "h": h, "style": style_parts(style)}
    if key in icon_index():
        return icon_shape(key)
    if key.startswith("asset:"):
        name = key[6:]
        if not name or name not in (assets or {}):
            raise Problem(f"bind this local image explicitly with --asset {name}=PATH")
        return image_shape(assets[name])
    if key.startswith("native:") and len(key) > 7:
        native = key[7:]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", native):
            raise Problem("native: needs a draw.io shape name. Use style for a full definition.")
        return {"w": 160, "h": 80, "style": {"shape": native}}
    raise Problem(
        f"unknown preset {key!r}. Use 'native:NAME', define shapes.{key}, or set style.shape on a process."
    )


def _emphasis(item, base, accent):
    """An author marks a particular relationship or shape. No category is special by default."""
    if "emphasis" in item and not isinstance(item["emphasis"], bool):
        raise Problem("emphasis expects true or false")
    if not item.get("emphasis"):
        return {}
    if not isinstance(accent, str) or not re.fullmatch(r"#[A-Fa-f0-9]{6}", accent):
        raise Problem("accent expects a color like #904027")
    # Keep vendor colors, open-ended native graphics and their geometry intact.
    if (
        "image" in base
        or "prIcon" in base
        or "resIcon" in base
        or str(base.get("shape", "")).startswith(("mxgraph.aws4.", "mxgraph.gcp2.", "mxgraph.networks2."))
    ):
        return {"fontColor": accent, "fontStyle": 1}
    if "text" in base or base.get("strokeColor") == "none":
        return {"fontColor": accent, "fontStyle": 1}
    return {"fontColor": accent, "strokeColor": accent, "strokeWidth": 1.75}


def node_style(node, custom=None, assets=None, *, accent=ACCENT):
    shape = node.get("shape", "process")
    base = shape_def(shape, custom, assets)
    style = combine(
        {} if shape == "group" else VERTEX,
        base["style"],
        _emphasis(node, base["style"], accent),
        node.get("style", {}),
    )
    w = number(node.get("w", base["w"]), f"{node['id']}.w", positive=True)
    h = number(node.get("h", base["h"]), f"{node['id']}.h", positive=True)
    return style, w, h


def edge_style(edge, *, accent=ACCENT):
    kind = edge.get("kind", "flow")
    if kind not in EDGES:
        raise Problem(f"unknown connector {kind!r}. Use 'line' with a custom style.")
    style = combine(EDGE, EDGES[kind][-1])
    if "sourcePoint" in edge or "targetPoint" in edge:
        # A ruler or waveform has an explicit path. Do not re-route it in Desktop.
        style["edgeStyle"] = "none"
    if "cardinality" in edge or kind == "er":
        ends = edge.get("cardinality")
        if not isinstance(ends, list) or len(ends) != 2 or any(v not in CARDINALITY for v in ends):
            raise Problem(f"edge {edge['id']}: cardinality must be [source, target] from {list(CARDINALITY)}")
        style.update(startArrow=CARDINALITY[ends[0]], endArrow=CARDINALITY[ends[1]])
    for terminal in ("exit", "entry"):
        if terminal in edge:
            x, y = pair(edge[terminal], terminal)
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise Problem(f"{terminal} must use fractions from 0 to 1")
            style.update({terminal + "X": x, terminal + "Y": y, terminal + "Perimeter": 0})
    return combine(style, _emphasis(edge, style, accent), edge.get("style", {}))
