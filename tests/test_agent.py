import unittest
from pathlib import Path
from agent import dedupe_segments, findings, fetch_board

class AgentTests(unittest.TestCase):
    def test_duplicate(self):
        board = Path("fixtures/duplicate-track.kicad_pcb").read_text()
        candidate, count = dedupe_segments(board)
        self.assertEqual(count, 1)
        self.assertEqual(candidate.count("(segment "), 1)
        self.assertEqual(dedupe_segments(candidate)[1], 0)
    def test_different_net(self):
        board = Path("fixtures/duplicate-track.kicad_pcb").read_text()
        second = board.rfind("(net 1)")
        board = board[:second] + board[second:].replace("(net 1)", "(net 2)", 1)
        self.assertEqual(dedupe_segments(board)[1], 0)
    def test_invalid_path(self):
        with self.assertRaises(ValueError): fetch_board("../other.kicad_pcb")
    def test_findings_diff(self):
        item = {"type":"clearance","severity":"error","description":"Clearance"}
        self.assertTrue(findings({"violations":[item]}) - findings({"violations":[]}))
    def test_different_width(self):
        board = Path("fixtures/duplicate-track.kicad_pcb").read_text()
        second = board.rfind("(width 0.3)")
        board = board[:second] + board[second:].replace("(width 0.3)", "(width 0.4)", 1)
        self.assertEqual(dedupe_segments(board)[1], 0)
if __name__ == "__main__": unittest.main()
