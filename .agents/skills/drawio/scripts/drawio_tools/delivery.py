"""Optional Desktop rendering and custom library output."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from copy import deepcopy
from pathlib import Path

from .common import Problem, number, output
from .document import Drawing, cells


def desktop_binary(explicit=None):
    if explicit:
        path = shutil.which(explicit)
        if not path:
            raise Problem(f"draw.io executable not found: {explicit}")
        return path
    for name in ("drawio", "draw.io", "draw.io.exe"):
        path = shutil.which(name)
        if path:
            return path
    for path in (
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "draw.io/draw.io.exe",
        Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs/draw.io/draw.io.exe",
        Path("/Applications/draw.io.app/Contents/MacOS/draw.io"),
    ):
        if path.is_file():
            return str(path)
    raise Problem(
        "Install draw.io Desktop or pass --desktop PATH. The .drawio file is usable without export."
    )


def export(source, destination, *, selector=None, scale=1, border=16, desktop=None, force=False):
    destination = Path(destination)
    fmt = destination.suffix.lower().lstrip(".")
    if fmt not in ("png", "svg", "pdf"):
        raise Problem("Use a .png, .svg or .pdf destination")
    if destination.exists() and not force:
        raise Problem(f"{destination} exists. Choose a different path or use --force.")
    number(scale, "scale", positive=True)
    if border < 0:
        raise Problem("border must be nonnegative")
    drawing = Drawing.read(source)
    page = drawing.select(selector)
    binary = desktop_binary(desktop)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        tmp = Path(directory).resolve() / ("export." + fmt)
        args = [
            binary,
            "--export",
            "--format",
            fmt,
            "--output",
            str(tmp),
            "--page-index",
            str(page.index + 1),
            "--scale",
            str(scale),
            "--border",
            str(border),
        ]
        if fmt == "pdf":
            args.append("--crop")
        if fmt == "svg":
            args.extend(("--embed-svg-images", "--embed-svg-fonts", "false"))
        args.append(str(Path(source).resolve(strict=True)))
        kwargs = {}
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            kwargs["startupinfo"] = startup
        try:
            result = subprocess.run(args, capture_output=True, timeout=90, check=False, **kwargs)
        except subprocess.TimeoutExpired as exc:
            raise Problem("Desktop export timed out. Check the Desktop installation and display.") from exc
        if result.returncode or not tmp.exists() or not tmp.stat().st_size:
            log = (result.stderr or result.stdout).decode("utf-8", "replace")[-600:]
            raise Problem(f"Desktop export failed ({result.returncode}). {log}")
        data = tmp.read_bytes()
        if not {
            "svg": b"<svg" in data[:2048],
            "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            "pdf": data.startswith(b"%PDF-"),
        }[fmt]:
            raise Problem(f"Desktop did not return a {fmt} file")
        output(destination, data, force)
    return {"file": str(destination), "page": page.name, "bytes": len(data)}


def library(drawing):
    """Create one uncompressed mxlibrary entry per page."""
    entries = []
    for page in drawing.pages:
        boxes = []
        # Desktop loads only the first layer of a library item. Merge top-level
        # siblings on a copy so cross-layer edges and their endpoints survive.
        model = deepcopy(page.model)
        root = model.find("root")
        index = list(cells(root))
        layers = {c.id: c for c in index if c.kind == "layer"}
        primary = next(iter(layers))
        # XML may list every edge after the vertices, including background
        # guides. Preserve layer order and each parent's drawing order.
        if len(layers) > 1:
            order = {key: i for i, key in enumerate(layers, 1)}
            ranks = {
                c.outer: 0 if c.kind in ("root", "layer") else order.get(c.parent, len(layers) + 1)
                for c in index
            }
            root[:] = sorted(root, key=lambda elem: ranks.get(elem, 0))
        for cell in index:
            if cell.kind == "layer":
                if cell.id != primary:
                    root.remove(cell.outer)
                continue
            if cell.parent in layers:
                if layers[cell.parent].xml.get("visible") == "0":
                    cell.xml.set("visible", "0")
                cell.xml.set("parent", primary)
            if cell.kind == "node" and cell.parent in layers and cell.geom is not None:
                boxes.append([float(cell.geom.get(k, 0)) for k in ("x", "y", "width", "height")])
        layers[primary].xml.attrib.pop("visible", None)
        if not boxes:
            raise Problem(f"{page.name}: library entries need at least one shape")
        x, y, w, h = zip(*boxes, strict=True)
        entries.append(
            {
                "title": page.name,
                "w": max(1, math.ceil(max(a + b for a, b in zip(x, w, strict=True)) - min(x))),
                "h": max(1, math.ceil(max(a + b for a, b in zip(y, h, strict=True)) - min(y))),
                "xml": ET.tostring(model, encoding="unicode").strip(),
            }
        )
    root = ET.Element("mxlibrary")
    root.text = json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
    # Some import paths check for the literal prefix before parsing XML.
    return ET.tostring(root, encoding="utf-8") + b"\n"
