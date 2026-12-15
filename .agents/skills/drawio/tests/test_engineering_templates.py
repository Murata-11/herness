"""Check what the ten engineering examples communicate in the generated mxGraph."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from drawio_tools.build import build
from drawio_tools.delivery import library
from drawio_tools.document import cell_index
from drawio_tools.search import suggest
from drawio_tools.templates import read_spec, relabel, templates
from drawio_tools.validate import check

EXAMPLES = {
    "timing-signal": "信号 タイミング",
    "timeline-rtos": "RTOS 実行時間図",
    "sequence-alt": "シーケンス alt",
    "packet-layout": "パケット ビット割付",
    "memory-map": "メモリマップ",
    "fault-tree": "故障の木 FTA",
    "c4-context": "C4 コンテキスト",
    "deployment-edge": "配置図 実行環境",
    "dfd-trust": "DFD 信頼境界",
    "mqtt-pubsub": "MQTT 購読",
}


def example(name, **labels):
    spec = read_spec(name, "test")
    relabel(spec, labels)
    return build(spec)


def cells(name):
    return cell_index(example(name).select().root)


def links(index):
    return {
        key: (c.xml.get("source"), c.xml.get("target"))
        for key, c in index.items() if c.kind == "edge" and c.xml.get("source")
    }


def box(cell):
    return tuple(float(cell.geom.get(key, 0)) for key in ("x", "y", "width", "height"))


def tick(index, i):
    x, _, w, _ = box(index[f"tick-{i}"])
    return x + w / 2


def point(edge, name):
    pt = edge.geom.find(f"mxPoint[@as='{name}Point']")
    return float(pt.get("x")), float(pt.get("y"))


class EngineeringTemplateTests(unittest.TestCase):
    def test_discovery_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, DRAWIO_SKILL_HOME=tmp):
            installed = {t["id"]: t for t in templates("test")}
            for name, query in EXAMPLES.items():
                with self.subTest(name=name):
                    self.assertTrue(installed[name]["use"])
                    self.assertIn(query, installed[name]["terms"])
                    self.assertEqual(suggest(query, "test", limit=1)["templates"][0]["id"], name)
                    report = check(example(name), visual=True)
                    self.assertEqual(report["issues"], [])
                    self.assertEqual(report["visual"][0]["hints"], [])
            for query, expected in (("シーケンス図", "sequence"), ("RTOS timeline", "timeline-rtos"),
                                    ("RTOS の実行状態", "state-rtos")):
                with self.subTest(query=query):
                    self.assertEqual(suggest(query, "test", limit=1)["templates"][0]["id"], expected)

    def test_library_preserves_layer_order_when_collapsing_guides(self):
        drawing = example("timeline-rtos")
        original = drawing.bytes(indent=True)
        entry, = json.loads(ET.fromstring(library(drawing)).text)
        merged = cell_index(ET.fromstring(entry["xml"]).find("root"))
        self.assertEqual(drawing.bytes(indent=True), original)
        self.assertEqual(sum(c.kind == "layer" for c in merged.values()), 1)
        order = list(merged)
        self.assertLess(order.index("g-5"), order.index("sample"))
        self.assertLess(order.index("sample"), order.index("title"))
        self.assertEqual(point(merged["g-5"], "source"), (tick(merged, 5), 132))

    def test_signal_edges_and_data_window(self):
        c = cells("timing-signal")
        for name, rise, fall in (("req-wave", 1, 5), ("ack-wave", 4, 6)):
            wave = c[name]
            steps = wave.geom.findall("Array[@as='points']/mxPoint")
            self.assertEqual([float(p.get("x")) for p in steps], [tick(c, i) for i in (rise, rise, fall, fall)])
            self.assertGreater(float(steps[0].get("y")), float(steps[1].get("y")))
            self.assertEqual(wave.style["edgeStyle"], "none")
        self.assertEqual([point(c["measure"], end)[0] for end in ("source", "target")], [tick(c, 1), tick(c, 4)])
        self.assertIn("3 µs", c["readout"].label)
        x, _, w, _ = box(c["bus-1"])
        self.assertEqual((x, x + w), (tick(c, 2), tick(c, 6)))
        self.assertEqual([c[f"bus-{i}"].label for i in range(3)], ["無効", "0x3A", "無効"])

    def test_rtos_single_core(self):
        c = cells("timeline-rtos")
        order = ["save-first", "tx-first", "sample", "tx-back", "save-back", "idle"]
        boundaries = [0, 2, 4, 6, 7, 9, 10]
        for i, key in enumerate(order):
            x, _, w, _ = box(c[key])
            self.assertEqual((x, x + w), (tick(c, boundaries[i]), tick(c, boundaries[i + 1])))
            self.assertNotEqual(c[key].style.get("dashed"), "1")
        for key, start, end in (("tx-pause", 4, 6), ("save-pause", 2, 7)):
            x, _, w, _ = box(c[key])
            self.assertEqual((x, x + w), (tick(c, start), tick(c, end)))
            self.assertEqual(c[key].style["dashed"], "1")
        ms = tick(c, 1) - tick(c, 0)
        self.assertEqual((box(c["tx-first"])[2] + box(c["tx-back"])[2]) / ms, 3)
        self.assertEqual((tick(c, 7) - box(c["tx-first"])[0]) / ms, 5)

    def test_sequence_has_one_result_per_branch(self):
        c = cells("sequence-alt")
        self.assertEqual(links(c), {
            "read": ("ui", "reader"), "query": ("reader", "device"), "answer": ("device", "reader"),
            "ok": ("reader", "ui"), "timeout": ("reader", "ui"),
        })
        separator = point(c["else-line"], "source")[1]
        top, height = box(c["reader"])[1::2]
        for key in links(c):
            style = c[key].style
            self.assertEqual(style["entryY"], style["exitY"])
            self.assertEqual(style.get("dashed") == "1", key in ("answer", "ok", "timeout"))
            self.assertEqual(top + height * float(style["exitY"]) > separator, key == "timeout")
        for key in ("ok-condition", "timeout-condition"):
            self.assertIn("50 ms", c[key].label)

    def test_packet_covers_all_bits_in_wire_order(self):
        c = cells("packet-layout")
        left, _, bit, _ = box(c["pos-0"])
        row = box(c["offset-0"])[3]
        fields = (("version", 4), ("kind", 4), ("device-id", 8), ("counter", 16),
                  ("temp", 16), ("flags", 8), ("unused", 8))
        cursor = 0
        for key, length in fields:
            r, col = divmod(cursor, 16)
            self.assertEqual(c[f"offset-{r}"].label, f"+{2 * r} バイト")
            y = box(c[f"offset-{r}"])[1]
            self.assertEqual(box(c[key]), (left + bit * col, y, bit * length, row))
            self.assertEqual(c[f"{key}-size"].label, f"{length} bit")
            self.assertEqual(c[f"{key}-label"].parent, key)
            cursor += length
        self.assertEqual(cursor, 64)
        self.assertIn("0 固定", c["unused-label"].label)
        payload = bytes.fromhex(c["caption"].label.split("（")[0].removeprefix("受信例"))
        self.assertEqual((len(payload), int.from_bytes(payload[4:6], "big"), payload[-1]), (8, 231, 0))
        self.assertIn("23.1 °C", c["caption"].label)

    def test_flash_offsets_and_sizes(self):
        c = cells("memory-map")
        offsets = [int(c[f"offset-{i}"].label, 16) for i in range(5)]
        self.assertEqual(offsets, [0, 0x020000, 0x080000, 0x0E0000, 0x100000])
        scale = box(c["boot"])[3] / (128 * 1024)
        for i, key in enumerate(("boot", "slot-a", "slot-b", "cfg")):
            size = offsets[i + 1] - offsets[i]
            self.assertEqual(c[f"{key}-size"].label, f"{size // 1024} KiB")
            self.assertEqual(box(c[key])[1::2], (box(c["boot"])[1] + offsets[i] * scale, size * scale))
        self.assertIn(f"0x{offsets[-1] - 1:06X}", c["caption"].label)

    def test_fault_tree_is_a_or_b_and_c(self):
        c = cells("fault-tree")
        self.assertEqual((c["or-gate"].label, c["and-gate"].label), ("OR", "AND"))
        self.assertCountEqual(links(c).values(), [
            ("top", "or-gate"), ("or-gate", "event-A"), ("or-gate", "both"),
            ("both", "and-gate"), ("and-gate", "event-B"), ("and-gate", "event-C"),
        ])
        for event in "ABC":
            self.assertEqual(c[f"event-{event}"].parent, c[f"desc-{event}"].parent)

    def test_context_relabel_preserves_direction_and_actor_captions(self):
        drawing = example("c4-context", operator="保守担当者", product="稼働モニター", admin="運用管理者")
        c = cell_index(drawing.select().root)
        self.assertEqual(c["product"].label, "稼働モニター")
        self.assertEqual(check(drawing, visual=True)["visual"][0]["hints"], [])
        self.assertEqual(links(c), {
            "read-history": ("operator", "monitor"), "config": ("admin", "monitor"),
            "readings": ("telemetry", "monitor"), "request": ("monitor", "notify"),
        })

    def test_deployment_owns_runtimes_and_artifacts(self):
        c = cells("deployment-edge")
        for device, runtime, filename in (
            ("probe", "RTOS", "sensor.bin"), ("gw", "Linux", "collector"), ("server", "Java VM", "ingest.jar"),
        ):
            self.assertEqual(c[device + "-runtime"].parent, device)
            self.assertEqual(c[device + "-file"].parent, device + "-runtime")
            self.assertEqual(c[device + "-env"].label, runtime)
            self.assertEqual(c[device + "-file-name"].label, filename)
        self.assertEqual(links(c), {"serial": ("probe", "gw"), "remote": ("gw", "server")})
        for key, label in (("serial", "RS-485"), ("remote", "HTTPS")):
            self.assertEqual(c[key].label, label)
            self.assertEqual(c[key].style["endArrow"], "none")

    def test_trust_boundary_and_store_borders(self):
        c = cells("dfd-trust")
        self.assertEqual(links(c), {
            "incoming": ("gateway", "inspect"), "accepted": ("inspect", "convert"),
            "normalized": ("convert", "history"), "bad": ("inspect", "rejected"),
        })
        self.assertTrue(all(c[key].label for key in links(c)))
        boundary = point(c["trust-line"], "source")[0]
        self.assertLess(box(c["gateway"])[0] + box(c["gateway"])[2], boundary)
        self.assertLess(boundary, box(c["inspect"])[0])
        self.assertEqual(c["trust-line"].style["dashed"], "1")
        for store in ("history", "rejected"):
            _, _, w, h = box(c[store])
            for i, y in enumerate((0, h)):
                line = c[f"{store}-border-{i}"]
                self.assertEqual(line.parent, store)
                self.assertEqual((point(line, "source"), point(line, "target")), ((0, y), (w, y)))

    def test_mqtt_subscriptions_reverse_the_delivery_direction(self):
        c = cells("mqtt-pubsub")
        routes = links(c)
        for key, topic_filter in (("A", "site/A/temp"), ("B", "site/+/temp")):
            publish, subscribe, deliver = (prefix + key for prefix in ("publication-", "subscription-", "delivery-"))
            self.assertEqual(routes[publish], ("pub-" + key, "broker"))
            self.assertEqual(c[publish].label, f"site/{key}/temp")
            self.assertEqual(routes[subscribe], ("sub-" + key, "broker"))
            self.assertEqual(routes[deliver], routes[subscribe][::-1])
            self.assertEqual(c[subscribe].label, topic_filter)
            self.assertEqual(c[subscribe].style["dashed"], "1")
            for line in (publish, deliver):
                self.assertNotEqual(c[line].style.get("dashed"), "1")
