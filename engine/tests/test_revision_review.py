"""Twenty connector-review cases covering routing, refusal, and DRC comparison."""
from base64 import b64decode, b64encode
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from test_http import CONNECTOR_FIXTURE
from kicad_import import InspectionError, drc_changes, revise_board
from proad import CAD_PYTHON, KICAD


def fixture_variant(path, variant):
    creation = CONNECTOR_FIXTURE
    if variant == "locked":
        creation = creation.replace("p.SaveBoard(sys.argv[1], b)", "connector.SetLocked(True)\np.SaveBoard(sys.argv[1], b)")
    if variant == "collision":
        creation = creation.replace("p.SaveBoard(sys.argv[1], b)", """
obstacle = p.FOOTPRINT(b)
obstacle.SetReference("U3")
obstacle.SetPosition(point(318, 47))
b.Add(obstacle)
foreign_net = p.NETINFO_ITEM(b, "BLOCK")
b.Add(foreign_net)
pad = p.PAD(obstacle)
pad.SetNumber("1")
pad.SetAttribute(p.PAD_ATTRIB_PTH)
pad.SetShape(p.PAD_SHAPE_CIRCLE)
pad.SetSize(point(2, 2))
pad.SetDrillSize(point(1, 1))
pad.SetLayerSet(p.PAD.PTHMask())
pad.SetPosition(point(318, 47))
obstacle.Add(pad)
pad.SetNet(foreign_net)
p.SaveBoard(sys.argv[1], b)
""")
    if variant == "unrouted":
        creation = creation.replace("    b.Add(track)\n    track.SetNet(net)\n", "")
    subprocess.run([CAD_PYTHON, "-c", creation, str(path), "routed"], check=True)
    return {"name": path.name, "data": b64encode(path.read_bytes()).decode()}


class RevisionReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path = Path(cls.temp.name)
        cls.fixtures = {variant: fixture_variant(cls.path / f"{variant}.kicad_pcb", variant)
                        for variant in ("normal", "locked", "unrouted", "collision")}

    def revise(self, dx, dy, variant="normal", reference="J1"):
        return revise_board({"files": [self.fixtures[variant]], "reference": reference,
                             "dx": dx, "dy": dy}, CAD_PYTHON, KICAD)

    def test_twelve_supported_offsets_highlight_exported_geometry(self):
        offsets = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1),
                   (0.25, 0.75), (-0.25, -0.75), (0, 5), (5, 0)]
        for dx, dy in offsets:
            with self.subTest(dx=dx, dy=dy):
                review = self.revise(dx, dy)
                move = review["move"]
                self.assertIn([318, 50], move["before"]["pads"])
                self.assertIn([318 + dx, 50 + dy], move["after"]["pads"])
                self.assertEqual(move["before"]["paths"], [[[318, 50], [332, 50]]])
                self.assertEqual(move["after"]["paths"][0][0], [318 + dx, 50 + dy])
                self.assertEqual(move["after"]["paths"][0][-1], [332, 50])
                self.assertEqual(review["drc_changes"]["new"], 0)
                with ZipFile(BytesIO(b64decode(review["archive"]))) as archive:
                    report = json.loads(archive.read("proad-revision-report.json"))
                    self.assertEqual(report["drc_changes"], review["drc_changes"])
                    self.assertEqual(report["move"], move)

    def test_five_unsupported_moves_leave_no_candidate(self):
        cases = [
            ("zero", 0, 0, "normal", "J1", "at least 0.01"),
            ("beyond limit", 5.01, 0, "normal", "J1", "up to 5"),
            ("unknown connector", 0, 1, "normal", "J99", "uniquely named"),
            ("locked", 0, 1, "locked", "J1", "unlocked"),
            ("unrouted", 0, 1, "unrouted", "J1", "no supported attached"),
        ]
        for label, dx, dy, variant, reference, reason in cases:
            with self.subTest(label=label):
                with self.assertRaisesRegex(InspectionError, reason) as refusal:
                    self.revise(dx, dy, variant, reference)
                self.assertIsNone(refusal.exception.review)

    def test_collision_provides_drc_review_without_archive(self):
        with self.assertRaisesRegex(InspectionError, "No route passed") as failure:
            self.revise(0, -3, "collision")
        review = failure.exception.review
        self.assertNotIn("archive", review)
        self.assertIn("new", review["drc_changes"]["revision"])
        self.assertGreater(review["drc_changes"]["new"], 0)
        self.assertIn([318, 47], review["move"]["after"]["pads"])

    def test_two_drc_comparisons_keep_multiplicity_and_use_uuid_not_position(self):
        a = {"type": "clearance", "severity": "error", "description": "Clearance",
             "items": [{"uuid": "first", "pos": {"x": 1, "y": 2}}]}
        moved = {**a, "items": [{"uuid": "first", "pos": {"x": 5, "y": 6}}]}
        new = {**moved, "items": [{"uuid": "other", "pos": {"x": 5, "y": 6}}]}
        cases = [
            ("duplicates", [a, a], [moved], [], ["remaining", "resolved"], ["remaining"]),
            ("changed item and group", [a], [], [new], ["resolved"], ["new"]),
        ]
        for label, before, after, unconnected, old_states, new_states in cases:
            with self.subTest(label=label):
                changes = drc_changes({"violations": before, "unconnected_items": []},
                                      {"violations": after, "unconnected_items": unconnected})
                self.assertEqual(changes["original"], old_states)
                self.assertEqual(changes["revision"], new_states)
