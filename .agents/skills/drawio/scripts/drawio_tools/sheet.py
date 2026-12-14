"""Make a visual comparison in draw.io itself, using editable shapes and edges."""

from __future__ import annotations

import math

from .build import build
from .common import Problem
from .icons import icon_index, icon_kind
from .layout import text_width
from .styles import AWS_GROUPS, EDGES, INK, SHAPES, shape_def

# Short labels make the intended role visible without becoming template data.
SAMPLES = {
    "terminal": "開始",
    "process": "内容を確認",
    "decision": "在庫あり？",
    "io": "入力を受信",
    "document": "請求書",
    "manual": "数量を入力",
    "delay": "回答待ち",
    "subprocess": "在庫照会",
    "connector": "A",
    "hexagon": "初期設定",
    "lane": "経理",
    "service": "注文受付",
    "database": "注文 DB",
    "queue": "通知キュー",
    "cloud": "連携先",
    "zone": "本社ネットワーク",
    "component": "在庫管理",
    "entity": "注文",
    "row": "PK   order_id",
    "class": "商品",
    "state": "発送待ち",
    "lifeline": "受付",
    "usecase": "履歴を見る",
    "note": "締切は営業日の\n17 時まで",
    "text": "処理の流れ",
    **{key: preset[0] for key, preset in AWS_GROUPS.items()},
}

REFERENCE = (
    (
        "steps",
        "業務の流れと判断",
        4,
        "terminal process decision io document manual delay subprocess connector hexagon event lane",
    ),
    ("systems", "システムの構成と境界", 4, "actor service queue database cloud component zone group"),
    (
        "models",
        "データ構造と UML",
        4,
        "entity row class component initial state final usecase lifeline activation note text",
    ),
    ("links", "接続線と矢印", 4, " ".join((*EDGES, "er", "er", "er"))),
    (
        "icons",
        "製品とインフラのアイコン",
        4,
        "aws.api_gateway aws.lambda aws.dynamodb aws.s3 "
        "azure.virtual_machine azure.function_apps azure.sql_database azure.storage_accounts "
        "gcp.cloud_run gcp.compute_engine gcp.bigquery gcp.cloud_storage "
        "k8s.pod k8s.svc net.router net.server",
    ),
    ("aws-groups", "AWS の境界", 4, " ".join(AWS_GROUPS)),
    (
        "aws-resources",
        "AWS のリソース",
        4,
        " ".join(key for key, row in icon_index().items() if icon_kind(row) == "resource"),
    ),
)


def _caption(key):
    if key in EDGES:
        return EDGES[key][0]
    if key in SHAPES:
        return SHAPES[key][0]
    if key in icon_index():
        return icon_index()[key]["label"]
    return key.split(":")[-1]


def _text(key, label, x, y, w, h, size, *, bold=False, align="center", color=INK):
    return dict(
        id=key,
        shape="text",
        x=x,
        y=y,
        w=w,
        h=h,
        label=label,
        style=dict(align=align, fontSize=size, fontStyle=int(bold), fontColor=color),
    )


def _symbol(nodes, key, ref, x, y, assets):
    preset = shape_def(key, assets=assets)
    w, h = min(232, preset["w"]), min(112, preset["h"])
    sample = dict(id=ref, shape=key, label=SAMPLES.get(key, ""), x=x - w / 2, y=y - h / 2, w=w, h=h)
    if key == "entity":
        sample["rows"] = [{"key": "PK", "label": "order_id"}, {"key": "FK", "label": "customer_id"}]
    elif key == "class":
        sample["rows"] = ["− price : int", "+ total()"]
    elif key in ("text", "row", "note"):
        sample["style"] = {"align": "center"}
    nodes.append(sample)
    if key == "group":
        for side, label in enumerate(("入力", "出力")):
            nodes.append(
                dict(
                    id=f"{ref}-{side}",
                    parent=ref,
                    shape="service",
                    label=label,
                    x=12 + side * 112,
                    y=30,
                    w=96,
                    h=52,
                )
            )
    if key == "lane":
        nodes.append(
            dict(id=ref + "-step", parent=ref, shape="process", label="支払う", x=92, y=30, w=120, h=52)
        )


def _connector(nodes, edges, key, ref, x, y, er_end):
    for suffix, pos, label in (("-a", x - 112, "A"), ("-b", x + 68, "B")):
        nodes.append(
            dict(
                id=ref + suffix,
                shape="service",
                x=pos,
                y=y - 19,
                w=44,
                h=38,
                label=label,
                style={"fillColor": "#F3F3F0", "strokeColor": "#787C77"},
            )
        )
    edge = dict(id=ref, source=ref + "-a", target=ref + "-b", kind=key)
    if key == "er":
        edge["cardinality"] = ["1", er_end]
    edges.append(edge)


def _page(page_id, title, columns, keys, assets):
    if columns < 1 or not keys:
        raise Problem("Use at least one column and one item")
    columns = min(columns, len(keys))
    labels = [_caption(key) for key in keys]
    width = max(276, math.ceil(max(text_width(name, 16) for name in keys + labels)) + 44)
    row_height = 166 if all(key in EDGES for key in keys) else 208
    page_width = max(width * columns + 56, math.ceil(text_width(title, 20)) + 104)
    page_height = 106 + row_height * math.ceil(len(keys) / columns)
    nodes = [_text("heading", title, 44, 24, page_width - 88, 44, 20, bold=True, align="left")]
    edges = []
    er_ends = iter(("1", "0..1", "1..*", "0..*") if page_id == "links" else ())
    for i, (key, label) in enumerate(zip(keys, labels, strict=True)):
        ref = f"sample-{i + 1}"
        x = 28 + width * (i % columns + 0.5)
        y = 92 + row_height * (i // columns + 0.5)
        if key in EDGES:
            er_end = next(er_ends, "0..*") if key == "er" else None
            if er_end:
                label = f"ER 多重度（1 対 {er_end}）"
            _connector(nodes, edges, key, ref, x, y - 36, er_end)
        else:
            _symbol(nodes, key, ref, x, y - 36, assets)
        top = y + row_height / 2 - 72
        caption = AWS_GROUPS[key][1].split()[0] if key in AWS_GROUPS else label
        nodes.append(_text(ref + "-title", caption, x - width / 2 + 4, top, width - 8, 26, 15, bold=True))
        identifier = _text(ref + "-key", key, x - width / 2 + 4, top + 26, width - 8, 22, 14, color="#545953")
        identifier["style"]["fontFamily"] = "Consolas, Menlo, monospace"
        nodes.append(identifier)
    return dict(
        id=page_id,
        name=title,
        width=page_width,
        height=page_height,
        background="#FFFFFF",
        nodes=nodes,
        edges=edges,
    )


def sheet(keys=(), *, title=None, columns=None, assets=None):
    if not keys:
        if title is not None or columns is not None:
            raise Problem("Specify item IDs when using --title or --columns")
        pages = [_page(pid, name, count, items.split(), assets) for pid, name, count, items in REFERENCE]
        return build({"pages": pages}, assets)
    return build(
        _page(
            "selection", title or "図形と接続線の比較", 4 if columns is None else columns, list(keys), assets
        ),
        assets,
    )
