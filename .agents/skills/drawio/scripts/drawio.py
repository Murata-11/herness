#!/usr/bin/env python3
"""Create, inspect and refine editable draw.io documents. Python 3.10+."""

from __future__ import annotations

import argparse
import binascii
import os
import sqlite3
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from drawio_tools.build import build
from drawio_tools.common import Problem, formatted, load_json, output
from drawio_tools.delivery import export, library
from drawio_tools.document import Drawing, describe
from drawio_tools.edit import edit
from drawio_tools.icons import SNAPSHOT_HASHES, SOURCES, extract, fetch, icon_shape
from drawio_tools.preferences import Feedback
from drawio_tools.search import PROVIDERS, search_icons, suggest
from drawio_tools.sheet import sheet
from drawio_tools.styles import AWS_GROUPS, EDGES, SHAPES, shape_def
from drawio_tools.templates import read_spec, relabel, save_template, templates
from drawio_tools.validate import check, require_valid
from drawio_tools.zones import zones


def _pairs(values):
    result = {}
    for pair in values:
        key, sep, value = pair.partition("=")
        if not key or not sep or key in result:
            raise Problem(f"Expected a unique NAME=VALUE, got {pair!r}")
        result[key] = value
    return result


def _commands(parser):
    return parser.add_subparsers(required=True, dest="command")


def _destination(parser, default=None):
    parser.add_argument("-o", "--output", default=default, required=default is None, help="output path")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")


def _asset(parser):
    parser.add_argument(
        "--asset",
        action="append",
        default=[],
        metavar="NAME=FILE",
        help="bind asset:NAME to a local SVG/PNG (repeatable)",
    )


def _limit(parser):
    parser.add_argument("--limit", type=int, default=6, help="maximum results per category")


def _sub(group, name, summary):
    return group.add_parser(name, help=summary, description=summary)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--profile",
        default=os.environ.get("DRAWIO_PROFILE", "default"),
        help="local preferences/templates profile (default: default)",
    )
    commands = _commands(p)
    s = _sub(commands, "suggest", "Find diagram, shape, connector and icon candidates")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--context", default="", help="diagram purpose, e.g. architecture")
    s.add_argument("--role", default="", help="element role, e.g. storage")
    s.add_argument("--provider", choices=PROVIDERS)
    _limit(s)
    s = _sub(commands, "catalog", "List all shape and connector presets or inspect one")
    s.add_argument("key", nargs="?")
    s = _sub(commands, "sheet", "Compare shapes, connectors or icons in an editable .drawio sheet")
    s.add_argument("keys", nargs="*", help="IDs to compare. Omit to generate the reference pages")
    s.add_argument("--title", help="heading for a custom selection")
    s.add_argument("--columns", type=int, help="columns in a custom selection (default: 4)")
    _asset(s)
    _destination(s)

    group = _commands(_sub(commands, "template", "List, copy or save JSON templates"))
    _sub(group, "list", "Show built-in and local templates").set_defaults(task="templates")
    s = _sub(group, "init", "Copy a template to editable JSON, default stdout")
    s.set_defaults(task="init")
    s.add_argument("name")
    _destination(s, "-")
    s = _sub(group, "zones", "Lay out empty AWS boundaries for any number of Availability Zones")
    s.set_defaults(task="zones")
    s.add_argument("--az", action="append", required=True, metavar="NAME", help="repeat for each AZ")
    s.add_argument(
        "--subnet",
        action="append",
        default=[],
        metavar="TYPE[=ROLE]",
        help="public or private, repeat in display order",
    )
    s.add_argument(
        "--direction", choices=["LR", "TB"], default="LR", help="LR for AZ rows, TB for AZ columns"
    )
    s.add_argument("--region", default="Region")
    s.add_argument("--vpc", default="VPC")
    _destination(s, "-")
    s = _sub(group, "save", "Save a validated JSON variant as local.NAME in this profile")
    s.set_defaults(task="save")
    s.add_argument("name")
    s.add_argument("source", help="reviewed JSON file")
    for field in ("title", "purpose", "tags"):
        s.add_argument("--" + field)
    _asset(s)

    s = _sub(commands, "build", "Build a template name, JSON path or stdin (-) into .drawio")
    s.add_argument("source")
    s.add_argument("--accent", help="color for explicitly emphasized items (e.g. #904027)")
    s.add_argument("--label", action="append", default=[], metavar="ID=TEXT")
    _asset(s)
    _destination(s)
    s = _sub(commands, "edit", "Apply a JSON patch by cell ID; write only if valid")
    s.add_argument("source")
    s.add_argument("patch")
    s.add_argument("--page")
    _asset(s)
    _destination(s)
    s = _sub(commands, "inspect", "Inspect pages, IDs, labels and connections, including compressed pages")
    s.add_argument("source")
    s.add_argument("--styles", action="store_true")
    s = _sub(commands, "check", "Check graph structure and flag potential layout issues")
    s.add_argument("source")
    s.add_argument("--strict", action="store_true", help="return exit code 1 for warnings too")
    s.add_argument(
        "--visual",
        action="store_true",
        help="review palette, contrast and connector/caption conflicts as non-blocking hints",
    )
    s = _sub(commands, "export", "Render one page via local draw.io Desktop to PNG, SVG or PDF")
    s.add_argument("source")
    s.add_argument("--page", help="page name or ID (required for multiple pages)")
    s.add_argument("--scale", type=float, default=1)
    s.add_argument("--border", type=int, default=16)
    s.add_argument("--desktop", help="absolute path to draw.io executable")
    _destination(s)
    s = _sub(commands, "library", "Package each page as an editable .xml custom library entry")
    s.add_argument("source")
    _destination(s)

    group = _commands(_sub(commands, "icons", "Search built-ins or acquire images from vendor packs"))
    _sub(group, "sources", "Show provider pages, pinned URLs and hashes").set_defaults(task="sources")
    s = _sub(group, "search", "Search native icons or a local pack by name")
    s.set_defaults(task="search")
    s.add_argument("query", nargs="?", default="")
    scope = s.add_mutually_exclusive_group()
    scope.add_argument("--provider", choices=PROVIDERS)
    scope.add_argument("--pack", help="local ZIP or directory")
    s.add_argument(
        "--kind",
        choices=["service", "resource", "group", "icon"],
        help="AWS service tile, resource, group, or other native icon",
    )
    s.add_argument("--format", choices=["svg", "png"], help="file type for --pack")
    _limit(s)
    s = _sub(group, "show", "Display native draw.io style and recommended size")
    s.add_argument("key")
    s.set_defaults(task="show")
    s = _sub(group, "fetch", "Download an official ZIP (uses the network)")
    s.set_defaults(task="fetch")
    s.add_argument("provider", choices=SOURCES)
    s.add_argument("--url", help="new official ZIP on the same host")
    s.add_argument("--sha256", help="expected SHA-256 for a different release")
    _destination(s)
    s = _sub(group, "get", "Copy one exact SVG or PNG member from a local pack")
    s.set_defaults(task="get")
    s.add_argument("member")
    s.add_argument("--pack", required=True)
    _destination(s)

    group = _commands(_sub(commands, "feedback", "Store and review explicit local ratings"))
    s = _sub(group, "add", "Record a shape choice (--shape and --role) or overall --template rating")
    s.set_defaults(task="rate")
    s.add_argument("--context", required=True)
    s.add_argument("--score", type=int, choices=range(1, 6), required=True)
    sources = s.add_mutually_exclusive_group()
    sources.add_argument("--shape", default="", help="shape ID or a short alias")
    sources.add_argument("--from-spec", help="capture visual settings from JSON or a template")
    sources.add_argument("--from-drawio", help="capture visual settings from a saved .drawio file")
    s.add_argument("--node", help="node ID for a selected source")
    s.add_argument("--page", help="page name or ID for a selected source")
    for attr in ("role", "template", "instead-of", "note"):
        s.add_argument("--" + attr, default="")
    for name in ("list", "report"):
        s = _sub(
            group,
            name,
            "Show individual ratings" if name == "list" else "Summarize evidence for template changes",
        )
        s.set_defaults(task="ratings" if name == "list" else "report")
        s.add_argument("--context")
    s = _sub(group, "forget", "Remove an individual rating and its ranking effect")
    s.set_defaults(task="forget")
    s.add_argument("id", type=int)
    return p


def run(a):
    task = getattr(a, "task", a.command)
    if hasattr(a, "limit") and a.limit <= 0:
        raise Problem("--limit must be positive")
    if task == "suggest":
        return suggest(a.query, a.profile, context=a.context, role=a.role, limit=a.limit, provider=a.provider)
    if task == "catalog":
        if not a.key:
            return {
                "shapes": {k: v[0] for k, v in SHAPES.items()},
                "edges": {k: v[0] for k, v in EDGES.items()},
            }
        if a.key in EDGES:
            label, _, use, style = EDGES[a.key]
            return {"kind": a.key, "label": label, "use": use, "style": style}
        return {"shape": a.key, **shape_def(a.key)}
    if task == "templates":
        return list(templates(a.profile))
    if task == "init":
        output(a.output, formatted(read_spec(a.name, a.profile)), a.force)
        return None
    if task == "zones":
        spec = zones(a.az, a.subnet, direction=a.direction, region=a.region, vpc=a.vpc)
        output(a.output, formatted(spec), a.force)
        return None
    if task == "save":
        return save_template(
            a.profile, a.name, a.source, title=a.title, purpose=a.purpose, tags=a.tags, assets=_pairs(a.asset)
        )
    if task in ("build", "edit", "sheet"):
        if task == "sheet":
            drawing = sheet(a.keys, title=a.title, columns=a.columns, assets=_pairs(a.asset))
        elif task == "build":
            spec = read_spec(a.source, a.profile)
            relabel(spec, _pairs(a.label))
            drawing = build(spec, _pairs(a.asset), accent=a.accent)
        else:
            drawing = edit(Drawing.read(a.source), load_json(a.patch), a.page, _pairs(a.asset))
        report = require_valid(drawing)
        output(a.output, drawing.bytes(indent=task != "edit"), a.force)
        return {"file": a.output, **report} if a.output != "-" else None
    if task == "inspect":
        return describe(Drawing.read(a.source), styles=a.styles)
    if task == "check":
        return check(Drawing.read(a.source), visual=a.visual)
    if task == "library":
        doc = Drawing.read(a.source)
        require_valid(doc)
        output(a.output, library(doc), a.force)
        return {"file": a.output, "entries": len(doc.pages)} if a.output != "-" else None
    if task == "export":
        return export(
            a.source,
            a.output,
            selector=a.page,
            scale=a.scale,
            border=a.border,
            desktop=a.desktop,
            force=a.force,
        )
    if task == "sources":
        return {p: {"page": s[0], "zip": s[1], "sha256": SNAPSHOT_HASHES[p]} for p, s in SOURCES.items()}
    if task == "search":
        if a.format and not a.pack:
            raise Problem("Use --format with --pack")
        if a.kind and a.pack:
            raise Problem("Use --kind with native icons only")
        return search_icons(a.query, a.limit, a.provider, a.pack, a.format, kind=a.kind)
    if task == "show":
        if a.key in AWS_GROUPS:
            return {"id": a.key, "kind": "group", "label": AWS_GROUPS[a.key][0], **shape_def(a.key)}
        return icon_shape(a.key)
    if task == "fetch":
        return fetch(a.provider, a.output, url=a.url, sha256=a.sha256, force=a.force)
    if task == "get":
        return extract(a.pack, a.member, a.output, force=a.force)
    store = Feedback(a.profile)
    if task == "rate":
        return store.add(
            context=a.context,
            score=a.score,
            role=a.role,
            shape=a.shape,
            template=a.template,
            instead_of=a.instead_of,
            note=a.note,
            spec=read_spec(a.from_spec, a.profile) if a.from_spec else None,
            drawing=Drawing.read(a.from_drawio) if a.from_drawio else None,
            node=a.node,
            page=a.page,
        )
    if task == "ratings":
        return store.events(a.context)
    if task == "report":
        return store.report(a.context)
    if task == "forget":
        return store.forget(a.id)
    raise Problem("Unknown command")


def main():
    args = parser().parse_args()
    try:
        data = run(args)
        if data is not None:
            sys.stdout.write(formatted(data))
        if args.command == "check" and (data["errors"] or args.strict and data["warnings"]):
            return 1
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
        ET.ParseError,
        sqlite3.Error,
        zipfile.BadZipFile,
        binascii.Error,
        zlib.error,
    ) as exc:
        print(f"drawio: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
