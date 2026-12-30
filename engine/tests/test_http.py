"""Exercise the same local HTTP requests made by the workspace."""
from base64 import b64decode, b64encode
import hashlib
from io import BytesIO
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from proad import CAD_PYTHON, EXAMPLE


CONNECTOR_FIXTURE = """
import pcbnew as p
import sys
b = p.BOARD()
net = p.NETINFO_ITEM(b, "GND")
b.Add(net)
point = lambda x, y: p.VECTOR2I(p.FromMM(x), p.FromMM(y))
edge = p.PCB_SHAPE(b)
edge.SetShape(p.SHAPE_T_RECT)
edge.SetStart(point(310, 40))
edge.SetEnd(point(340, 60))
edge.SetLayer(p.Edge_Cuts)
edge.SetWidth(p.FromMM(0.1))
b.Add(edge)
for ref, x in [("J1", 318), ("J2", 332)]:
    part = p.FOOTPRINT(b)
    part.SetReference(ref)
    part.SetPosition(point(x, 50))
    b.Add(part)
    pad = p.PAD(part)
    pad.SetNumber("1")
    pad.SetAttribute(p.PAD_ATTRIB_PTH)
    pad.SetShape(p.PAD_SHAPE_CIRCLE)
    pad.SetSize(point(2,2))
    pad.SetDrillSize(point(1,1))
    pad.SetLayerSet(p.PAD.PTHMask())
    pad.SetPosition(point(x,50))
    part.Add(pad)
    pad.SetNet(net)
if len(sys.argv) > 2:
    connector = next(f for f in b.GetFootprints() if f.GetReference() == "J1")
    mounting = p.PAD(connector)
    mounting.SetAttribute(p.PAD_ATTRIB_NPTH)
    mounting.SetShape(p.PAD_SHAPE_CIRCLE)
    mounting.SetSize(point(1, 1))
    mounting.SetDrillSize(point(1, 1))
    mounting.SetLayerSet(p.PAD.PTHMask())
    mounting.SetPosition(point(318, 54))
    connector.Add(mounting)
    track = p.PCB_TRACK(b)
    track.SetStart(point(318, 50))
    track.SetEnd(point(332, 50))
    track.SetWidth(p.FromMM(0.3))
    track.SetLayer(p.F_Cu)
    b.Add(track)
    track.SetNet(net)
p.SaveBoard(sys.argv[1], b)
"""

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1",0))
            port = reserved.getsockname()[1]
        self.origin = f"http://127.0.0.1:{port}"
        process = subprocess.Popen([sys.executable,str(ROOT/"proad.py"),"serve","--port",str(port),
                                    "--output",work.name],
                                   stdout=subprocess.PIPE,text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(self.shutdown,process)
        self.assertIn(self.origin,process.stdout.readline())

    @staticmethod
    def shutdown(process):
        process.terminate()
        process.wait(timeout=5)

    def request(self, path, payload=None, method="GET", origin=None):
        headers = {"Content-Type":"application/json"}
        if origin:
            headers["Origin"] = origin
        request = Request(self.origin+path,data=payload,headers=headers,method=method)
        with urlopen(request,timeout=5) as response:
            return response.read()

    def start(self):
        data = json.dumps({"brief":EXAMPLE}).encode()
        record = self.request("/api/runs",data,"POST",self.origin)
        return "/api/runs/"+json.loads(record)["id"]

    def wait(self, path):
        deadline = time.monotonic()+30
        seen = set()
        while time.monotonic() < deadline:
            run = json.loads(self.request(path))
            seen.add(run["stage"])
            if run["status"] not in ("queued","running"):
                return run,seen
            time.sleep(0.04)
        self.fail("Run failed to finish before the test deadline.")

    def test_workspace_endpoints_and_export(self):
        self.assertEqual(json.loads(self.request("/health")),{"status":"ok"})
        self.assertIn(b'href="/workspace"',self.request("/"))
        self.assertIn(b"Design workspace",self.request("/workspace"))
        self.assertTrue(self.request("/app.js"))
        self.assertIn(b"<svg",self.request("/example-board.svg"))
        path = self.start()
        result,stages = self.wait(path)
        self.assertEqual(result["status"],"passed",result["events"])
        self.assertEqual(stages,{"Design","Route","Verify"})
        self.assertEqual(result["report"]["attempt"],2)
        self.assertIn(b"<svg",self.request(path+"/board"))
        self.assertIn(b"<svg",self.request(path+"/before"))
        self.assertTrue(result["report"]["preview_3d"])
        self.assertIn("PinHeader", result["report"]["parts"]["J1"]["footprint"])
        self.assertTrue(self.request(path+"/model").startswith(b"glTF"))
        self.assertIn(b"Tool finished",self.request(path+"/trace"))
        with ZipFile(BytesIO(self.request(path+"/download"))) as export:
            self.assertIn("proad.kicad_pcb",export.namelist())
            self.assertIn("audit.jsonl",export.namelist())
            self.assertTrue(export.read("board.glb").startswith(b"glTF"))
            self.assertIn("repair-source-drc.json",export.namelist())
            self.assertIsNone(export.testzip())

    def test_stop_during_routing_withholds_package(self):
        path = self.start()
        deadline = time.monotonic()+15
        while time.monotonic()<deadline:
            result = json.loads(self.request(path))
            if any(event["message"]=="Tool started" and event.get("tool")=="route" for event in result["events"]):
                break
            time.sleep(0.02)
        else:
            self.fail("Router did not start.")
        self.request(path+"/stop",b"","POST",self.origin)
        result,_ = self.wait(path)
        self.assertEqual(result["status"],"cancelled")
        with self.assertRaises(HTTPError) as failure:
            self.request(path+"/download")
        self.assertEqual(failure.exception.code,409)
        with self.assertRaises(HTTPError) as failure:
            self.request(path+"/model")
        self.assertEqual(failure.exception.code,409)

    def test_inspection_keeps_off_page_board_and_finding_coordinates(self):
        # Independent connector fixture outside the stock drawing sheet, with one open net.
        with tempfile.TemporaryDirectory() as folder:
            board = Path(folder) / "connectors.kicad_pcb"
            subprocess.run([CAD_PYTHON, "-c", CONNECTOR_FIXTURE, str(board)], check=True)
            source = board.read_bytes()
            payload = json.dumps([{"name": board.name, "data": b64encode(source).decode()}]).encode()
            with urlopen(Request(self.origin + "/api/inspect", data=payload, method="POST",
                                 headers={"Origin": self.origin}), timeout=30) as response:
                inspection = json.load(response)
            self.assertEqual(source, board.read_bytes())
        self.assertIn(b'href="/inspect"', self.request("/workspace"))
        self.assertIn(b"KiCad inspection", self.request("/inspect"))
        self.assertFalse(inspection["project_settings"])
        self.assertEqual(inspection["files"][0]["sha256"], hashlib.sha256(source).hexdigest())
        self.assertGreater(inspection["plot_bounds"][0], 300)
        self.assertIn(b'cx="318.0000" cy="50.0000"', b64decode(inspection["preview_svg"]))
        unconnected = inspection["drc"]["unconnected_items"]
        self.assertEqual(len(unconnected), 1)
        self.assertEqual({item["pos"]["x"] for item in unconnected[0]["items"]}, {318, 332})

    def test_connector_revision_exports_a_rerouted_board_with_matching_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            board = Path(folder) / "connectors.kicad_pcb"
            subprocess.run([CAD_PYTHON, "-c", CONNECTOR_FIXTURE, str(board), "routed"], check=True)
            original = board.read_bytes()
            inputs = [{"name": board.name, "data": b64encode(original).decode()}]
            payload = json.dumps({"files": inputs, "reference": "J1", "dx": 0, "dy": 1}).encode()
            request = Request(self.origin + "/api/revise", data=payload, method="POST",
                              headers={"Origin": self.origin})
            with urlopen(request, timeout=45) as response:
                revised = json.load(response)
            self.assertEqual(revised["move"]["to_mm"], [318, 51])
            self.assertEqual(revised["move"]["replaced_segments"], 1)
            with ZipFile(BytesIO(b64decode(revised["archive"]))) as archive:
                pcb = archive.read(board.name)
                report = json.loads(archive.read("proad-revision-report.json"))
                self.assertEqual(hashlib.sha256(pcb).hexdigest(), report["revised_files"][0]["sha256"])
                self.assertEqual(report["new_findings"], 0)
                self.assertEqual(report["revision_drc"]["unconnected_items"], [])
                self.assertIn(b"(at 318 51", pcb)
            self.assertEqual(board.read_bytes(), original)

    def test_inspection_rejects_mismatched_settings_and_cross_origin_requests(self):
        payload = json.dumps([
            {"name": "board.kicad_pcb", "data": b64encode(b"(kicad_pcb)").decode()},
            {"name": "different.kicad_pro", "data": b64encode(b"{}").decode()},
        ]).encode()
        with self.assertRaises(HTTPError) as blocked:
            self.request("/api/inspect", payload, "POST", "http://example.org")
        self.assertEqual(blocked.exception.code, 403)
        with self.assertRaises(HTTPError) as mismatch:
            self.request("/api/inspect", payload, "POST", self.origin)
        self.assertEqual(mismatch.exception.code, 422)
        self.assertIn("same base name", json.load(mismatch.exception)["error"])
        mismatch.exception.close()
        blocked.exception.close()

    def test_other_origins_cannot_start_runs(self):
        with self.assertRaises(HTTPError) as failure:
            self.request("/api/runs",b'{}',"POST","http://example.org")
        self.assertEqual(failure.exception.code,403)


if __name__ == "__main__":
    unittest.main()
