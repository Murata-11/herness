"""Bounded I/O and shared input checks. Only explicit commands write files."""

from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets"
MAX_FILE = 32 * 1024 * 1024


class Problem(ValueError):
    """A problem that can be corrected by changing the input."""


def read_bytes(path, limit=MAX_FILE):
    if str(path) == "-":
        data = sys.stdin.buffer.read(limit + 1)
    else:
        with Path(path).open("rb") as stream:
            data = stream.read(limit + 1)
    if len(data) > limit:
        raise Problem(f"{path}: input exceeds {limit:,} bytes")
    return data


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Problem(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def load_json(path):
    return json.loads(read_bytes(path).decode("utf-8-sig"), object_pairs_hook=_unique)


def formatted(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def output(path, data, force=False):
    """Publish only complete files. Refuse accidental overwrites by default."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    if str(path) == "-":
        sys.stdout.buffer.write(data)
        return
    path = Path(path)
    if path.exists() and not force:
        raise Problem(f"{path} already exists. Choose another path or use --force.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
        try:
            temp.write(data)
        except BaseException:
            temp.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if force:
            os.replace(tmp, path)
        else:
            try:
                os.link(tmp, path)
            except FileExistsError:
                raise
            except OSError:
                # Removable/network filesystems may lack hard links.
                with path.open("xb") as dest:
                    dest.write(data)
    finally:
        tmp.unlink(missing_ok=True)


def valid_name(value, label="name"):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value):
        raise Problem(f"{label}: use 1–64 ASCII letters, digits, '_' or '-' and start with a letter or digit")
    return value


def clean_text(value, label="text", *, required=False):
    if not isinstance(value, str) or (required and not value.strip()):
        raise Problem(f"{label}: expected {'nonempty ' if required else ''}text")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise Problem(f"{label}: invalid XML character")
    return value


def number(value, label, *, positive=False):
    if type(value) not in (float, int) or not math.isfinite(value) or (positive and value <= 0):
        raise Problem(f"{label}: expected a {'positive ' if positive else ''}finite number")
    return value


def pair(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise Problem(f"{label}: expected [x, y]")
    return tuple(number(v, label) for v in value)


def records(value, label):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise Problem(f"{label}: expected a list of objects")
    return value


def parse_xml(data):
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")
    if "\x00" in data or re.search(r"<!\s*(DOCTYPE|ENTITY)\b", data, re.I):
        raise Problem("Use UTF-8 XML without DTDs or entities")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.fromstring(data, parser=parser)


def xml_bytes(root):
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
