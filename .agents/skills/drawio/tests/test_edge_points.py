"""Native free endpoints used by rulers, traces and store borders."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from drawio_tools.build import build
from drawio_tools.common import Problem
from drawio_tools.document import cell_index
from drawio_tools.edit import edit
from drawio_tools.validate import check


class EdgePointTests(unittest.TestCase):
    def test_standalone_polyline_is_not_rerouted_or_cropped(self):
        edge = {
            "id": "wave", "kind": "line",
            "sourcePoint": [16, 32], "targetPoint": [1000, 32],
            "points": [[16, 600], [1000, 600]],
        }
        drawing = build({"nodes": [], "edges": [edge]})
        page = drawing.select()
        cell = cell_index(page.root)["wave"]
        self.assertIsNone(cell.xml.get("source"))
        self.assertIsNone(cell.xml.get("target"))
        self.assertEqual(cell.style["edgeStyle"], "none")
        self.assertEqual(cell.style["endArrow"], "none")
        self.assertGreater(float(page.model.get("pageWidth")), 1000)
        self.assertGreater(float(page.model.get("pageHeight")), 600)
        report = check(drawing, visual=True)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["visual"][0]["segmentsChecked"], 3)

    def test_add_move_attach_and_detach(self):
        drawing = build({"nodes": [{"id": "a"}, {"id": "b"}]})
        edit(drawing, [
            {"op": "add", "edge": {"id": "lead", "source": "a", "targetPoint": [380, 40]}},
            {"op": "set", "id": "lead", "targetPoint": [380, 64], "offset": [0, -12]},
            {"op": "set", "id": "lead", "kind": "line"},
        ])
        cell = cell_index(drawing.select().root)["lead"]
        self.assertEqual(cell.style["edgeStyle"], "none")
        self.assertEqual(cell.xml.get("source"), "a")
        self.assertEqual([p.get("y") for p in cell.geom.findall("mxPoint[@as='targetPoint']")], ["64"])
        with self.assertRaises(Problem):
            edit(drawing, [{"op": "set", "id": "lead", "entry": [1, 0.5]}])
        edit(drawing, [{"op": "set", "id": "lead", "target": "b", "entry": [0, 0.5]}])
        self.assertEqual(cell.xml.get("target"), "b")
        self.assertIsNone(cell.geom.find("mxPoint[@as='targetPoint']"))
        self.assertEqual(cell.style["entryY"], "0.5")
        edit(drawing, [{"op": "set", "id": "lead", "targetPoint": [452, 64]}])
        self.assertIsNone(cell.xml.get("target"))
        self.assertNotIn("entryY", cell.style)
        self.assertEqual(cell.geom.find("mxPoint[@as='offset']").get("y"), "-12")
        self.assertEqual(check(drawing)["issues"], [])

    def test_visual_check_uses_parent_coordinates(self):
        spec = {
            "nodes": [
                {"id": "group", "shape": "group", "x": 320, "y": 180, "w": 240, "h": 160},
                {"id": "user", "parent": "group", "shape": "actor", "label": "User",
                 "x": 100, "y": 24, "w": 36, "h": 56},
            ],
            "edges": [{"id": "guide", "parent": "group", "kind": "line",
                       "sourcePoint": [32, 96], "targetPoint": [208, 96]}],
        }
        hints = check(build(spec), visual=True)["visual"][0]["hints"]
        self.assertIn(("route-caption", ["guide", "user"]), [(h["code"], h["ids"]) for h in hints])

    def test_bad_or_ambiguous_endpoints(self):
        for invalid in (
            {"source": "a"}, {"exit": [0, 0]}, {"target": "a"}, {"entry": [0, 1]},
            {"sourcePoint": [1]}, {"targetPoint": [5, float("inf")]}, {"sourcePoint": ["1", 2]},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(Problem):
                edge = {"sourcePoint": [0, 0], "targetPoint": [2, 2], **invalid}
                build({"nodes": [{"id": "a"}], "edges": [edge]})
        with self.assertRaises(Problem):
            build({"nodes": [], "edges": [{"sourcePoint": [0, 0]}]})
