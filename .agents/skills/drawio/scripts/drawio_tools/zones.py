"""Editable AWS boundaries for arbitrary zone counts, without assumed workloads."""

from __future__ import annotations

import math

from .common import Problem, clean_text
from .layout import text_width


def _width(label):
    return 8 * math.ceil((text_width(label, 14) + 56) / 8)


def _subnet(value):
    kind, _, purpose = value.partition("=")
    if kind not in ("public", "private"):
        raise Problem("Use --subnet public or private, optionally followed by =ROLE")
    label = kind.capitalize() + " subnet"
    if purpose.strip():
        label += " / " + clean_text(purpose.strip(), "subnet")
    return kind, label


def zones(azs, subnets=(), *, direction="LR", region="Region", vpc="VPC"):
    """LR runs across the page with one AZ per row. TB transposes those axes."""
    if direction not in ("LR", "TB"):
        raise Problem("direction must be LR or TB")
    if not azs:
        raise Problem("Specify at least one AZ label")
    names = [clean_text(s, "AZ", required=True).strip() for s in azs]
    if len(set(names)) != len(names):
        raise Problem("Give each AZ a distinct label")
    slots = [_subnet(s) for s in subnets]
    horizontal = direction == "LR"
    cols, rows = (max(1, len(slots)), 1) if horizontal else (1, max(1, len(slots)))
    width = max([224, *(_width(title) for _, title in slots)])
    height = 160
    az_w = max(cols * (width + 16) + 16, *(_width(name) for name in names))
    az_h = rows * (height + 16) + 32
    # The 80-unit channel can hold a shared load balancer and its caption.
    body_w = az_w if horizontal else len(names) * (az_w + 80) - 80
    body_h = len(names) * (az_h + 80) - 80 if horizontal else az_h
    vpc_w, vpc_h = max(body_w + 48, _width(vpc)), body_h + 64
    region_w, region_h = max(vpc_w + 48, _width(region)), vpc_h + 64
    nodes = []

    def frame(key, kind, label, x, y, w, h, parent):
        nodes.append(
            {
                "id": key,
                "shape": "aws.group_" + kind,
                "label": label,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "parent": parent,
            }
        )

    frame("cloud", "cloud", "AWS Cloud", 32, 24, region_w + 48, region_h + 64, "area")
    frame("region", "region", region, 24, 40, region_w, region_h, "cloud")
    frame("vpc", "vpc", vpc, 24, 40, vpc_w, vpc_h, "region")
    for i, name in enumerate(names):
        key = f"az-{i + 1}"
        x = 24 if horizontal else 24 + i * (az_w + 80)
        y = 40 + i * (az_h + 80) if horizontal else 40
        frame(key, "az", name, x, y, az_w, az_h, "vpc")
        for j, (kind, label) in enumerate(slots):
            sx = 16 + j * (width + 16) if horizontal else 16
            sy = 32 if horizontal else 32 + j * (height + 16)
            frame(f"{key}-subnet-{j + 1}", kind + "_subnet", label, sx, sy, width, height, key)
    return {
        "name": "AWS Cloud",
        "direction": direction,
        "background": "#FFFFFF",
        "layers": [
            {"id": "area", "name": "所属範囲とリソース"},
            {"id": "shared", "name": "AZ 共通のリソース"},
            {"id": "routes", "name": "通信と関連付け"},
        ],
        "nodes": nodes,
        "edges": [],
    }
