import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import workspace

class WorkspaceTests(unittest.TestCase):
    def test_source_is_exclusive(self):
        with self.assertRaises(ValueError): workspace.resolve_files({})
        with self.assertRaises(ValueError): workspace.resolve_files({"repo_board":"x.kicad_pcb","files":[{}]})
    def test_repo_source(self):
        with patch.object(workspace,"fetch_board",return_value=b"pcb"):
            files=workspace.resolve_files({"repo_board":"fixtures/x.kicad_pcb"})
            self.assertEqual(files[0]["name"],"x.kicad_pcb")
            self.assertEqual(base64.b64decode(files[0]["data"]),b"pcb")
    def test_inspection_persists_summary(self):
        with tempfile.TemporaryDirectory() as d:
            run=Path(d)
            result={"board":"board.kicad_pcb","preview_svg":base64.b64encode(b"<svg/>").decode(),
                    "drc":{"violations":[],"unconnected_items":[]},"connectors":[],"board_bounds":[],
                    "project_settings":False,"files":[]}
            with patch.object(workspace,"inspect_board",return_value=result):
                s=workspace.execute(run,{"operation":"inspect","files":[{"name":"board.kicad_pcb","data":"eA=="}]})
            self.assertEqual(s["status"],"complete")
            self.assertEqual(workspace.read_json(run/"summary.json")["before_findings"],0)
            self.assertEqual(workspace.read_json(run/"trace.json")[-1]["status"],"complete")
    def test_rejected_revision_no_download(self):
        with tempfile.TemporaryDirectory() as d:
            run=Path(d)
            result={"board":"board.kicad_pcb","preview_svg":base64.b64encode(b"<svg/>").decode(),
                    "drc":{"violations":[],"unconnected_items":[]},"connectors":[],"board_bounds":[],
                    "project_settings":False,"files":[]}
            with patch.object(workspace,"inspect_board",return_value=result),patch.object(workspace,"revise_board",side_effect=workspace.InspectionError("Rejected")):
                s=workspace.execute(run,{"operation":"move","files":[{}],"reference":"J1","dx":1,"dy":0})
            self.assertEqual(s["status"],"failed")
            self.assertFalse((run/"revision.zip").exists())
    def test_unknown_operation(self):
        with self.assertRaises(ValueError):workspace.start({"operation":"shell"})
if __name__=="__main__":unittest.main()
