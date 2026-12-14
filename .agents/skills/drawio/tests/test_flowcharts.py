"""Run with python -B -m unittest discover -s .agents/skills/drawio/tests."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from drawio_tools.build import build
from drawio_tools.document import cell_index
from drawio_tools.search import suggest
from drawio_tools.templates import read_spec, relabel
from drawio_tools.validate import check


class FlowchartTests(unittest.TestCase):
    def test_suggestions(self):
        # Isolate the built-in ranking from saved ratings and local templates.
        cases = [
            ("フローチャート", "", "flowchart-merge"),
            ("送付方法で分岐して合流", "flowchart", "flowchart-merge"),
            ("修正して再提出", "flowchart", "flowchart"),
            ("ログを1件ずつ集計", "flowchart", "flowchart-loop"),
            ("障害の切り分け", "flowchart", "flowchart-triage"),
            ("troubleshooting flowchart", "", "flowchart-triage"),
            ("部門別の差し戻し", "", "swimlane"),
            ("グループのフロー図", "", "flowchart-merge"),
        ]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, DRAWIO_SKILL_HOME=tmp):
            for query, context, expected in cases:
                with self.subTest(query=query):
                    result = suggest(query, "test", context=context, limit=1)
                    self.assertEqual(result["templates"][0]["id"], expected)

    def test_branches_and_return_targets(self):
        cases = {
            "flowchart-merge": {
                "method": {"email": "メール", "post": "郵送"},
                "email": {"record": ""},
                "post": {"record": ""},
            },
            "flowchart": {
                "valid": {"route": "いいえ", "correct": "はい"},
                "correct": {"review": "再提出"},
            },
            "flowchart-loop": {
                "more": {"read": "はい", "output": "いいえ"},
                "add": {"more": "再判定"},
            },
            "flowchart-triage": {
                "exists": {"filtered": "はい", "collect": "いいえ"},
                "filtered": {"clear": "はい", "consult": "いいえ"},
                "clear": {},
                "collect": {},
                "consult": {},
            },
        }
        for template, routes in cases.items():
            with self.subTest(template=template):
                drawing = build(read_spec(template, "test"))
                report = check(drawing, visual=True)
                self.assertEqual(report["issues"], [])
                self.assertEqual(report["visual"][0]["hints"], [])
                cells = cell_index(drawing.select().root)
                for source, expected in routes.items():
                    self.assertIn(source, cells)
                    actual = [
                        (c.xml.get("target"), c.label)
                        for c in cells.values()
                        if c.kind == "edge" and c.xml.get("source") == source
                    ]
                    self.assertCountEqual(actual, expected.items())

    def test_existing_rework_edits_and_accent(self):
        spec = read_spec("flowchart", "test")
        relabel(spec, {"valid": "記入漏れ？", "ok": "漏れなし", "route": "上長へ転送"})
        cells = cell_index(build(spec, accent="#234B72").select().root)
        self.assertEqual(cells["correct"].style["shape"], "rectangle")
        self.assertEqual(cells["valid"].label, "記入漏れ？")
        self.assertEqual(cells["ok"].label, "漏れなし")
        self.assertEqual(cells["route"].label, "上長へ転送")
        accented = {k for k, c in cells.items() if c.style.get("strokeColor") == "#234B72"}
        self.assertEqual(accented, {"return", "resubmit"})
