"""Read native draw.io pages, including compressed pages and metadata wrappers."""

from __future__ import annotations

import base64
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass

from .common import MAX_FILE, Problem, parse_xml, read_bytes, xml_bytes
from .styles import style_parts


@dataclass
class Cell:
    outer: ET.Element
    xml: ET.Element

    @property
    def id(self):
        return self.outer.get("id", self.xml.get("id", ""))

    @property
    def parent(self):
        return self.xml.get("parent")

    @property
    def kind(self):
        if self.xml.get("edge") == "1":
            return "edge"
        if self.xml.get("vertex") == "1":
            return "node"
        return "layer" if self.parent is not None else "root"

    @property
    def geom(self):
        return self.xml.find("mxGeometry")

    @property
    def style(self):
        return style_parts(self.xml.get("style", ""))

    @property
    def raw_label(self):
        return self.outer.get("label", self.xml.get("value", ""))

    @property
    def label(self):
        if str(self.style.get("html", 0)) != "1":
            return self.raw_label
        text = re.sub(r"(?i)<br\s*/?>|</(?:div|p|li)>", "\n", self.raw_label)
        return html.unescape(re.sub(r"<[^>]+>", "", text)).rstrip("\n")

    def set_label(self, value):
        if self.outer is self.xml:
            self.xml.set("value", value)
        else:
            self.outer.set("label", value)


def cells(root):
    for outer in root:
        cell = outer if outer.tag == "mxCell" else outer.find("mxCell")
        if cell is not None:
            yield Cell(outer, cell)


def cell_index(root):
    index = {}
    for cell in cells(root):
        if not cell.id or cell.id in index:
            raise Problem(f"missing or duplicate cell id {cell.id!r}")
        index[cell.id] = cell
    return index


@dataclass
class Page:
    wrapper: ET.Element
    model: ET.Element
    index: int
    compressed: bool = False

    @property
    def name(self):
        return self.wrapper.get("name", f"Page-{self.index + 1}")

    @property
    def id(self):
        return self.wrapper.get("id", "")

    @property
    def root(self):
        root = self.model.find("root")
        if root is None:
            raise Problem(f"{self.name}: missing mxGraphModel/root")
        return root

    def make_editable(self):
        if self.compressed:
            self.wrapper.text = None
            self.wrapper.append(self.model)
            self.compressed = False


def _decode_page(text, remaining):
    if text.startswith("<mxGraphModel"):
        data = text.encode("utf-8")
    else:
        raw = base64.b64decode("".join(text.split()), validate=True)
        decoder = zlib.decompressobj(-15)
        data = decoder.decompress(raw, remaining + 1)
        if not decoder.eof or decoder.unused_data:
            raise Problem("Invalid or oversized compressed diagram page")
        data = urllib.parse.unquote_to_bytes(data)
    if len(data) > remaining:
        raise Problem("Expanded document too large")
    model = parse_xml(data)
    if model.tag != "mxGraphModel":
        raise Problem("Expected compressed mxGraphModel")
    return model, len(data)


class Drawing:
    def __init__(self, xml):
        self.xml = xml
        self.pages = []
        if xml.tag == "mxGraphModel":
            self.pages.append(Page(xml, xml, 0))
        elif xml.tag == "mxfile":
            remaining = MAX_FILE
            for i, wrapper in enumerate(xml.findall("diagram")):
                models = wrapper.findall("mxGraphModel")
                if len(models) > 1:
                    raise Problem(f"multiple models in page {i + 1}")
                if models:
                    self.pages.append(Page(wrapper, models[0], i))
                else:
                    text = (wrapper.text or "").strip()
                    if not text:
                        raise Problem(f"empty diagram page {i + 1}")
                    model, size = _decode_page(text, remaining)
                    remaining -= size
                    self.pages.append(Page(wrapper, model, i, True))
        if not self.pages:
            raise Problem("Expected a .drawio mxfile with diagram pages or an mxGraphModel")

    @classmethod
    def read(cls, path):
        return cls(parse_xml(read_bytes(path)))

    def select(self, selector=None):
        if selector is None:
            if len(self.pages) != 1:
                raise Problem("Multiple pages. Select one by name or id with --page.")
            return self.pages[0]
        found = [p for p in self.pages if selector in (p.name, p.id)]
        if len(found) != 1:
            raise Problem(f"Missing or ambiguous page {selector!r}. Inspect page IDs.")
        return found[0]

    def bytes(self, *, indent=False):
        if indent:
            ET.indent(self.xml, space="  ")
        return xml_bytes(self.xml)


def describe(drawing, *, styles=False):
    pages = []
    for page in drawing.pages:
        items = []
        for cell in cells(page.root):
            if cell.kind == "root":
                continue
            item = {"id": cell.id, "type": cell.kind, "parent": cell.parent, "label": cell.label}
            if cell.kind == "edge":
                for attr in ("source", "target"):
                    item[attr] = cell.xml.get(attr)
            if cell.geom is not None:
                item["geometry"] = {k: v for k, v in cell.geom.attrib.items() if k != "as"}
                points = cell.geom.findall("./Array[@as='points']/mxPoint")
                if points:
                    item["points"] = [[p.get("x", "0"), p.get("y", "0")] for p in points]
                for point in cell.geom.findall("mxPoint"):
                    if point.get("as") in ("sourcePoint", "targetPoint", "offset"):
                        item[point.get("as")] = [point.get("x", "0"), point.get("y", "0")]
            style = cell.style
            if cell.kind == "layer":
                item["visible"] = cell.xml.get("visible") != "0"
                item["locked"] = style.get("locked") == "1"
            if not styles:
                style = {
                    k: v
                    for k, v in style.items()
                    if v is None
                    or k
                    in ("shape", "resIcon", "prIcon", "grIcon", "image", "startArrow", "endArrow", "dashed")
                }
            if (style.get("image") or "").startswith("data:"):
                style["image"] = "(embedded)"
            if style:
                item["style"] = style
            items.append(item)
        pages.append({"id": page.id, "name": page.name, "compressed": page.compressed, "cells": items})
    return {"pages": pages}
