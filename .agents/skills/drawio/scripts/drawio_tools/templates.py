"""Named JSON examples and explicitly saved, profile-local variations."""

from __future__ import annotations

from pathlib import Path

from .build import build
from .common import ASSETS, Problem, clean_text, formatted, load_json, output, records, valid_name
from .preferences import home
from .validate import require_valid

BUILTINS = ASSETS / "templates"


def _directory(profile):
    return home(profile) / "templates"


def template_path(name, profile):
    if name.startswith("local."):
        return _directory(profile) / (valid_name(name[6:], "template") + ".json")
    return BUILTINS / (valid_name(name, "template") + ".json")


def templates(profile):
    for prefix, folder in (("", BUILTINS), ("local.", _directory(profile))):
        for p in sorted(folder.glob("*.json")):
            spec = load_json(p)
            if not isinstance(spec, dict):
                raise Problem(f"{p}: expected a JSON template object")
            yield {
                "id": prefix + p.stem,
                "label": spec.get("title", spec.get("name", p.stem)),
                "use": spec.get("purpose", ""),
                "terms": spec.get("tags", ""),
            }


def read_spec(source, profile):
    if source == "-" or Path(source).is_file() or source.endswith(".json"):
        return load_json(source)
    path = template_path(source, profile)
    if not path.is_file():
        raise Problem(f"Cannot find {source!r}. Use 'template list', a JSON file, or '-' for stdin.")
    return load_json(path)


def save_template(profile, name, source, *, title=None, purpose=None, tags=None, assets=None):
    path = template_path("local." + name, profile)
    spec = load_json(source)
    if not isinstance(spec, dict):
        raise Problem("Expected a JSON document")
    for key, value in (("title", title), ("purpose", purpose), ("tags", tags)):
        if value is not None:
            spec[key] = value
        if key in spec:
            clean_text(spec[key], key)
    report = require_valid(build(spec, assets))
    output(path, formatted(spec))
    return {"id": "local." + name, "file": str(path), "warnings": report["warnings"]}


def relabel(spec, labels):
    """Quick single-page title/label substitutions without placeholder languages."""
    if not labels:
        return
    if not isinstance(spec, dict):
        raise Problem("Expected a JSON object with nodes or pages")
    pages = records(spec.get("pages", [spec]), "pages")
    if len(pages) != 1:
        raise Problem("For multi-page diagrams edit the JSON or use edit --page")
    page = pages[0]
    nodes = records(page.get("nodes"), "nodes")
    edges = records(page.get("edges", []), "edges")
    rows = [row for n in nodes for row in n.get("rows", []) if isinstance(row, dict)]
    mapping = {item.get("id"): item for item in nodes + edges + rows}
    for key, label in labels.items():
        if key not in mapping:
            raise Problem(f"unknown label id {key!r}")
        mapping[key]["label"] = label
