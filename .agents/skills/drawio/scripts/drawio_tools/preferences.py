"""Local opt-in feedback. Reading suggestions never creates profile data."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import unicodedata
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from .build import page_specs
from .common import Problem, clean_text, number, records, valid_name
from .document import cell_index
from .icons import icon_index, icon_shape
from .styles import ACCENT, SHAPES, node_style, shape_def


def canonical(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def home(profile):
    folder = os.environ.get("DRAWIO_SKILL_HOME")
    root = Path(folder).expanduser() if folder else Path.home() / ".drawio-skill"
    return root / valid_name(profile, "profile")


def _field(value, name, limit=120, required=False):
    result = clean_text(value, name, required=required).strip()
    if len(result) > limit:
        raise Problem(f"{name} is limited to {limit} characters")
    return result


def _stats(events):
    count = len(events)
    return {
        "count": count,
        "mean": round(sum(e["score"] for e in events) / count, 2),
        "positive": sum(e["score"] >= 4 for e in events),
        "negative": sum(e["score"] <= 2 for e in events),
    }


def appearance_from_spec(spec, node_id, page=None):
    """Retain only reusable drawing properties, never the original node or label."""
    if not isinstance(spec, dict):
        raise Problem("--from-spec needs a diagram JSON object")
    pages = page_specs(spec)
    if page:
        pages = [
            p
            for i, p in enumerate(pages, 1)
            if page in (p.get("id", f"page-{i}"), p.get("name", f"Page-{i}"))
        ]
    if len(pages) != 1:
        raise Problem("Use --page with a unique page name or ID")
    source = pages[0]
    nodes = [n for n in records(source.get("nodes"), "nodes") if n.get("id") == node_id]
    if len(nodes) != 1:
        raise Problem("Use --node with a unique node ID in the selected source page")
    node = nodes[0]
    custom = {**spec.get("shapes", {}), **source.get("shapes", {})}
    style, w, h = node_style(node, custom, accent=source.get("accent", spec.get("accent", ACCENT)))
    # node_style has already resolved and cycle-checked the custom base chain.
    base = node.get("shape", "process")
    while base in custom:
        base = custom[base].get("base", "process")
    if _signature(style) != _signature(shape_def(base)["style"]):
        base = _recognize(style)
    return _appearance(base, style, w, h)


def _signature(style):
    return tuple(style.get(k) for k in ("shape", "image", "resIcon", "prIcon", "grIcon"))


@lru_cache(maxsize=1)
def _known_icons():
    return {_signature(icon_shape(key)["style"]): key for key in icon_index()}


def _recognize(style):
    """Identify a drawing's reusable base without copying arbitrary metadata."""
    icon = _known_icons().get(_signature(style))
    if icon:
        return icon
    if any(k in style for k in ("image", "resIcon", "prIcon")) or style.get("shape") in (
        "image",
        "mxgraph.aws4.resourceIcon",
        "mxgraph.kubernetes.icon2",
    ):
        raise Problem("Rate an external image or unknown icon by a short --shape alias")
    name = style.get("shape")
    if not name:
        # Desktop can encode named styles as bare tokens, e.g. ellipse;html=1;
        bare = [k for k, v in style.items() if v is None]
        if len(bare) > 1:
            raise Problem("Ambiguous named styles. Rate with a short --shape alias.")
        name = bare[0] if bare else "rectangle"
        if name in ("text", "group"):
            return name
    candidates = {}
    for key in SHAPES:
        preset = shape_def(key)["style"]
        if preset.get("shape") == name and preset.get("grIcon") == style.get("grIcon"):
            candidates[key] = preset
    if len(candidates) == 1:
        return next(iter(candidates))
    if style.get("grIcon"):
        # Public and private subnet frames share a lock. If a user edits the
        # fill, keep the reusable preset when the remaining colors agree.
        matching = {
            key
            for key, preset in candidates.items()
            if any(style.get(k) == preset[k] for k in ("fillColor", "strokeColor", "fontColor"))
        }
        if len(matching) == 1:
            return next(iter(matching))
        raise Problem("Ambiguous AWS group. Use --from-spec or a short --shape alias.")
    if "aws.group_az" in candidates and all(
        style.get(k) == v
        for k, v in candidates["aws.group_az"].items()
        if k not in ("fontColor", "fillColor", "strokeColor", "fontSize", "fontStyle", "strokeWidth")
    ):
        return "aws.group_az"
    # Several concepts share an outline. Prefer a full preset match, without
    # inventing a semantic role for plain ellipses, rectangles or swimlanes.
    matches = [key for key, preset in candidates.items() if all(style.get(k) == v for k, v in preset.items())]
    if matches:
        return max(matches, key=lambda k: len(candidates[k]))
    return "native:" + name


def appearance_from_drawing(drawing, node_id, page=None):
    cell = cell_index(drawing.select(page).root).get(node_id)
    if not cell or cell.kind != "node" or cell.geom is None:
        raise Problem("Use --node with the ID of a shape on this page. See inspect --styles.")
    width = number(float(cell.geom.get("width", 0)), "width", positive=True)
    height = number(float(cell.geom.get("height", 0)), "height", positive=True)
    return _appearance(_recognize(cell.style), cell.style, width, height)


def _appearance(base, style, w, h):
    baseline = shape_def(base)["style"]  # Also rejects inline stencil XML.
    if base == "native:image" or style.get("image") != baseline.get("image"):
        raise Problem("Rate external images by a short --shape alias")
    appearance = {}
    for name in ("fillColor", "strokeColor", "fontColor", "gradientColor"):
        value = style.get(name)
        if value != baseline.get(name) and re.fullmatch(r"#[0-9A-Fa-f]{6}|none", str(value)):
            appearance[name] = value
    for name in (
        "fontSize",
        "fontStyle",
        "strokeWidth",
        "rounded",
        "arcSize",
        "dashed",
        "spacing",
        "spacingTop",
        "spacingLeft",
        "spacingRight",
        "spacingBottom",
        "opacity",
        "shadow",
        "size",
        "startSize",
        "fixedSize",
        "horizontal",
        "container",
        "collapsible",
        "rotation",
        "flipH",
        "flipV",
    ):
        value = style.get(name)
        if value != baseline.get(name) and re.fullmatch(r"-?\d{1,5}(?:\.\d{1,6})?", str(value)):
            appearance[name] = value
    for name, choices in (
        ("direction", ("east", "south", "west", "north")),
        ("align", ("left", "center", "right")),
        ("verticalAlign", ("top", "middle", "bottom")),
        ("verticalLabelPosition", ("top", "middle", "bottom")),
        ("labelPosition", ("left", "center", "right")),
        ("whiteSpace", ("wrap", "nowrap")),
        ("aspect", ("fixed", "variable")),
    ):
        if style.get(name) in choices and style[name] != baseline.get(name):
            appearance[name] = style[name]
    return {"shape": base, "w": w, "h": h, "style": appearance}


class Feedback:
    def __init__(self, profile):
        self.path = home(profile) / "feedback.sqlite3"

    def add(
        self,
        *,
        context,
        score,
        shape="",
        role="",
        template="",
        instead_of="",
        note="",
        spec=None,
        drawing=None,
        node=None,
        page=None,
    ):
        appearance = None
        if spec is not None or drawing is not None:
            if not node or shape or (spec is not None and drawing is not None):
                raise Problem("Specify one source and --node, or use --shape by itself")
            appearance = (
                appearance_from_spec(spec, node, page)
                if spec is not None
                else appearance_from_drawing(drawing, node, page)
            )
            shape = appearance["shape"]
        elif node or page:
            raise Problem("--node and --page require --from-spec or --from-drawio")
        context = _field(context, "context", required=True)
        shape = _field(shape, "shape")
        role = _field(role, "role", required=bool(shape))
        template = _field(template, "template", required=not shape)
        instead_of = _field(instead_of, "instead-of")
        note = _field(note, "note", limit=300)
        if type(score) is not int or not 1 <= score <= 5:
            raise Problem("Use a score from 1 to 5")
        if not shape and role:
            raise Problem("A role describes a shape. Omit --role for an overall template rating.")
        if instead_of and (not shape or instead_of == shape or score < 4):
            raise Problem(
                "--instead-of describes an explicitly preferred replacement (different shape, score 4 or 5)"
            )
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("""CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL,
                context TEXT NOT NULL, role TEXT NOT NULL,
                shape TEXT NOT NULL, template TEXT NOT NULL, score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
                instead_of TEXT NOT NULL, note TEXT NOT NULL, appearance TEXT)""")
            if "appearance" not in {row[1] for row in con.execute("PRAGMA table_info(feedback)")}:
                con.execute("ALTER TABLE feedback ADD COLUMN appearance TEXT")
            cursor = con.execute(
                """INSERT INTO feedback
                (created, context, role, shape, template, score, instead_of, note, appearance)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    now,
                    context,
                    role,
                    shape,
                    template,
                    score,
                    instead_of,
                    note,
                    json.dumps(appearance) if appearance else None,
                ),
            )
            return {"id": cursor.lastrowid, "file": str(self.path)}

    def events(self, context=None):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            rows = [
                dict(e)
                for e in con.execute("SELECT * FROM feedback ORDER BY id")
                if not context or canonical(e["context"]) == canonical(context)
            ]
            for row in rows:
                value = row.pop("appearance", None)
                if value:
                    row["appearance"] = json.loads(value)
            return rows

    def forget(self, key):
        if not self.path.exists():
            raise Problem("No saved feedback")
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("PRAGMA secure_delete=ON")
            if not con.execute("DELETE FROM feedback WHERE id=?", (key,)).rowcount:
                raise Problem(f"Unknown feedback id {key}")
        return {"removed": key}

    def weights(self, context, role):
        """Smooth towards zero. Preferences are hints scoped to exact context/role."""
        totals = defaultdict(list)
        samples = {}
        if context:
            for e in self.events(context):
                if not e["shape"]:
                    totals[("template", e["template"])].append(e["score"] - 3)
                elif role and canonical(e["role"]) == canonical(role):
                    totals[("shape", e["shape"])].append(e["score"] - 3)
                    if e.get("appearance") and e["score"] >= 4:
                        samples[("shape", e["shape"])] = e["appearance"]
                    if e["instead_of"]:
                        totals[("shape", e["instead_of"])].append(-1)
        result = {
            key: {"adjustment": round(7 * sum(values) / (2 + len(values)), 2), "signals": len(values)}
            for key, values in totals.items()
        }
        for key, sample in samples.items():
            if result[key]["adjustment"] > 0:
                result[key]["appearance"] = sample
        return result

    def report(self, context=None):
        """Keep overall template scores separate from individual symbol choices."""
        events = self.events(context)
        rows, actions = [], []
        groups = defaultdict(list)
        for e in events:
            groups[(canonical(e["context"]), canonical(e["role"]), e["shape"], e["template"])].append(e)
        for (ctx, role, shape, template), group in sorted(groups.items()):
            stats = _stats(group)
            row = {
                "context": ctx,
                "role": role,
                "shape": shape,
                "template": template,
                **stats,
                "evidence": [e["id"] for e in group],
            }
            rows.append(row)
            replacements = defaultdict(list)
            for e in group:
                if e["instead_of"]:
                    replacements[e["instead_of"]].append(e["id"])
            if template:
                for before, ids in sorted(replacements.items()):
                    actions.append(
                        {
                            "action": "try-replacement",
                            "template": template,
                            "context": ctx,
                            "role": role,
                            "from": before,
                            "to": shape,
                            "evidence": ids,
                        }
                    )
                if stats["negative"]:
                    actions.append(
                        {
                            "action": "review-template",
                            "template": template,
                            "context": ctx,
                            "role": role,
                            "shape": shape,
                            "evidence": [e["id"] for e in group if e["score"] <= 2],
                        }
                    )
            elif stats["positive"] >= 2 and stats["mean"] >= 4:
                actions.append(
                    {
                        "action": "consider-new-template",
                        "context": ctx,
                        "role": role,
                        "shape": shape,
                        "evidence": row["evidence"],
                    }
                )
        return {"ratings": len(events), "summary": rows, "suggestions": actions}
