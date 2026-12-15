"""Diagram and matrix must track the same changes to a state machine."""

import copy
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from drawio_tools.build import build
from drawio_tools.common import Problem
from drawio_tools.document import cell_index
from drawio_tools.preferences import appearance_from_spec
from drawio_tools.search import suggest
from drawio_tools.templates import read_spec, relabel
from drawio_tools.validate import check


def pages(spec):
    drawing = build(spec)
    return tuple(cell_index(drawing.select(p).root) for p in ("diagram", "matrix"))


class StateMachineTests(unittest.TestCase):
    def test_templates_and_coverage(self):
        for name, count, arrows in (
            ("state-event", 12, 4), ("state-rtos", 12, 4),
            ("state-retry", 12, 5), ("state-hierarchical", 20, 5),
        ):
            with self.subTest(name=name):
                spec = read_spec(name, "test")
                original = copy.deepcopy(spec)
                drawing = build(spec)
                self.assertEqual(spec, original)
                self.assertEqual([p.name for p in drawing.pages], ["状態遷移図", "状態遷移表"])
                report = check(drawing, visual=True)
                self.assertEqual(report["issues"], [])
                for page in report["visual"]:
                    self.assertEqual(page["hints"], [])
                diagram, table = pages(spec)
                self.assertEqual(sum(k.startswith("transition.") for k in diagram), arrows)
                self.assertEqual(sum(k.startswith("cell.") for k in table), count)
                self.assertIn(f"全 {count} 通り", table["page.heading"].label)
                for event in spec["stateMachine"]["events"]:
                    self.assertEqual(table["event." + event["id"]].label, event["label"])
                self.assertIn("stateMachine", spec)
                self.assertFalse({"nodes", "edges", "pages"} & spec.keys())

    def test_relabel_and_change_a_rule_once(self):
        spec = read_spec("state-retry", "test")
        relabel(spec, {"timeout": "応答なし", "pause": "送信保留"})
        rule = next(r for r in spec["stateMachine"]["transitions"] if r.get("target") == "pause")
        rule.update(guard="残数 > 0", action="残数を 1 減らす")
        diagram, matrix = pages(spec)
        self.assertEqual(diagram["pause"].label, "送信保留")
        self.assertEqual(matrix["state.pause"].label, "送信保留")
        self.assertEqual(matrix["event.timeout"].label, "応答なし")
        edge = diagram["transition.waiting.timeout.1"]
        self.assertEqual(edge.xml.get("target"), "pause")
        self.assertEqual(edge.label.replace("\n", " "), "応答なし [残数 > 0] / 残数を 1 減らす")
        self.assertEqual(matrix["cell.waiting.timeout"].label,
                         "[残数 > 0] 送信保留\n残数を 1 減らす\n[残り 0 回] 受付待ち\n失敗を通知")
        self.assertIn("[不一致] 遷移なし\n破棄・期限を維持", matrix["cell.waiting.response"].label)
        self.assertIn("破棄・期限を維持", diagram["note.waiting.response.2"].label)

    def test_unknown_omitted_and_intentional_stay(self):
        spec = read_spec("state-event", "test")
        machine = spec["stateMachine"]
        diagram, matrix = pages(spec)
        self.assertEqual(matrix["cell.stopping.start"].label, "未確定\n保留または拒否")
        self.assertIn("停止処理中 × 開始要求", diagram["note.stopping.start.1"].label)
        self.assertEqual(matrix["cell.stopping.measured"].label, "遷移なし\n値を破棄")
        rule = next(r for r in machine["transitions"] if r.get("status") == "unknown")
        rule.pop("note")
        rule.update(status="stay", action="拒否を通知")
        diagram, matrix = pages(spec)
        self.assertNotIn("未確定", matrix["page.heading"].label)
        self.assertFalse(any(k.startswith("note.") for k in diagram))
        self.assertNotIn("transition.stopping.start.1", diagram)
        self.assertEqual(matrix["cell.stopping.start"].label, "遷移なし\n拒否を通知")
        machine["events"].append({"id": "reset", "label": "初期化"})
        diagram, matrix = pages(spec)
        self.assertIn("未確定 3 通り", matrix["page.heading"].label)
        for state in ("idle", "busy", "stopping"):
            self.assertEqual(matrix[f"cell.{state}.reset"].label, "未確定")
            self.assertIn("初期化", diagram[f"note.{state}.reset.1"].label)

    def test_rtos_partial_view_and_trace(self):
        spec = read_spec("state-rtos", "test")
        relabel(spec, {"ready": "実行候補"})
        diagram, matrix = pages(spec)
        self.assertFalse(any(k.startswith("initial.") for k in diagram))
        self.assertEqual(diagram["ready"].label, "実行候補\n実行可能")
        self.assertEqual(matrix["cell.ready.wait"].label, "対象外")
        self.assertEqual(matrix["cell.blocked.wake"].label, "実行候補")
        self.assertEqual(matrix["trace.2.os"].label, "実行候補")
        self.assertEqual(matrix["trace.2.app"].label, "計測中")
        self.assertEqual(appearance_from_spec(spec, "ready", "diagram")["shape"], "state")

    def test_inherited_fault_and_initial_child(self):
        spec = read_spec("state-hierarchical", "test")
        machine = spec["stateMachine"]
        machine["states"][0]["initial"] = "busy"
        relabel(spec, {"normal": "稼働", "fault": "電源異常"})
        rule = next(r for r in machine["transitions"] if r.get("target") == "halt")
        rule["action"] = "出力を遮断"
        diagram, matrix = pages(spec)
        self.assertEqual(diagram["enter.busy"].parent, "normal")
        self.assertEqual(diagram["enter.busy"].xml.get("target"), "busy")
        self.assertEqual(diagram["transition.halt.recover.1"].xml.get("target"), "normal")
        self.assertIn("[原因解消] 計測中\n再初期化", matrix["cell.halt.recover"].label)
        self.assertNotIn("state.normal", matrix)
        self.assertEqual([v.label for v in diagram.values() if v.xml.get("target") == "halt"],
                         ["電源異常 / 出力を遮断"])
        for state in ("cycle", "busy", "saving"):
            self.assertTrue(matrix["state." + state].label.startswith("稼働\n"))
            self.assertEqual(matrix[f"cell.{state}.fault"].label, "異常停止\n出力を遮断")
        machine["transitions"].append({"source": "saving", "event": "fault", "status": "unknown"})
        diagram, matrix = pages(spec)
        self.assertEqual(matrix["cell.saving.fault"].label, "未確定")
        self.assertIn("記録中 × 電源異常", diagram["note.saving.fault.1"].label)
        self.assertEqual(matrix["cell.busy.fault"].label, "異常停止\n出力を遮断")

        for child in ("busy", "cycle"):
            machine["transitions"].append({"source": child, "event": "fault", "status": "stay"})
        diagram, matrix = pages(spec)
        self.assertNotIn("transition.normal.fault.1", diagram)
        self.assertEqual(matrix["cell.busy.fault"].label, "遷移なし")

    def without_coordinates(self, template):
        spec = read_spec(template, "test")
        model = spec["stateMachine"]
        for state in model["states"]:
            del state["x"], state["y"]
        for rule in model["transitions"]:
            for key in ("exit", "entry", "points", "offset"):
                rule.pop(key, None)
        return spec

    def test_model_without_coordinates(self):
        spec = self.without_coordinates("state-event")
        self.assertEqual(check(build(spec))["issues"], [])
        diagram, matrix = pages(spec)
        self.assertEqual(diagram["enter.idle"].xml.get("target"), "idle")
        self.assertEqual(matrix["cell.busy.stop"].label, "停止処理中\n停止を依頼")

    def test_emphasized_return_uses_a_separate_port(self):
        spec = self.without_coordinates("state-retry")
        diagram, _ = pages(spec)
        success = diagram["transition.waiting.response.1"]
        failure = diagram["transition.waiting.timeout.2"]
        self.assertNotEqual(success.style["entryX"], failure.style["entryX"])
        self.assertNotEqual(success.style["exitX"], failure.style["exitX"])
        self.assertEqual(failure.style["entryY"], "1")

    def test_minimal_model_and_reentry(self):
        spec = {"stateMachine": {
            "initial": "active",
            "states": [{"id": "active", "label": "稼働中"}],
            "events": [{"id": "restart", "label": "再起動"}, {"id": "log", "label": "ログ"}],
            "transitions": [
                {"source": "active", "event": "restart", "target": "active"},
                {"source": "active", "event": "log", "status": "stay", "action": "記録"},
            ],
        }}
        diagram, matrix = pages(spec)
        self.assertEqual(diagram["transition.active.restart.1"].xml.get("target"), "active")
        self.assertEqual(matrix["cell.active.restart"].label, "稼働中（再入）")
        self.assertNotIn("transition.active.log.1", diagram)
        self.assertEqual(matrix["cell.active.log"].label, "遷移なし\n記録")

    def test_bad_definitions_fail_before_emitting_either_page(self):
        cases = [
            ("states", 0, {"id": "busy"}, "duplicate"),
            ("events", 0, {"id": "stop"}, "duplicate"),
            ("events", 0, {"id": "idle"}, "duplicate"),
            ("states", 0, {"parent": "idle"}, "cyclic"),
            ("states", 0, {"parent": "missing"}, "unknown parent"),
            ("transitions", 0, {"source": "missing"}, "unknown source"),
            ("transitions", 0, {"target": "missing"}, "unknown target"),
            ("transitions", 0, {"event": "missing"}, "unknown event"),
            ("transitions", 0, {"status": "stay"}, "unknown field"),
            ("transitions", 0, {"gaurd": "誤記"}, "unknown field"),
            ("transitions", 1, {"status": "other"}, "unknown status"),
            ("transitions", 1, {"event": "start"}, "guards"),
        ]
        for field, index, change, error in cases:
            with self.subTest(field=field, change=change):
                spec = read_spec("state-event", "test")
                spec["stateMachine"][field][index].update(change)
                with self.assertRaisesRegex(Problem, error):
                    build(spec)
        spec = read_spec("state-hierarchical", "test")
        spec["stateMachine"]["initial"] = "cycle"
        with self.assertRaisesRegex(Problem, "direct child"):
            build(spec)
        spec = read_spec("state-retry", "test")
        target = next(r for r in spec["stateMachine"]["transitions"] if r.get("target") == "pause")
        spec["stateMachine"]["transitions"].append(target)
        with self.assertRaisesRegex(Problem, "guards"):
            build(spec)
        with self.assertRaisesRegex(Problem, "stateMachine alone"):
            build({**spec, "nodes": []})

    def test_search_and_existing_lifecycle(self):
        cases = [
            ("状態遷移図", "state"),
            ("スレッドの状態遷移図", "state-event"),
            ("組み込みソフトウェアの状態遷移図", "state-event"),
            ("状態遷移図と状態遷移表", "state-event"),
            ("状態遷移表", "state-event"),
            ("RTOS の実行状態", "state-rtos"),
            ("通信スレッドのタイムアウトと再送", "state-retry"),
            ("階層型の運転モード", "state-hierarchical"),
            ("状態遷移図 共通の異常停止", "state-hierarchical"),
            ("状態遷移図 タイムアウト", "state-retry"),
            ("hierarchical state machine", "state-hierarchical"),
            ("注文の状態遷移", "state"),
        ]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, DRAWIO_SKILL_HOME=tmp):
            for query, expected in cases:
                for context in ("", "state"):
                    with self.subTest(query=query, context=context):
                        result = suggest(query, "test", context=context, limit=1)
                        self.assertEqual(result["templates"][0]["id"], expected)
        self.assertIn("pending", cell_index(build(read_spec("state", "test")).select().root))
