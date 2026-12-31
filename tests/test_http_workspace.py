"""Real HTTP upload/inspection with KiCad installed; no GitHub writes or model calls."""
import base64
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

import workspace

class HttpWorkspaceTests(unittest.TestCase):
    def test_http_inspect_and_history(self):
        with tempfile.TemporaryDirectory() as d, patch.object(workspace, "ROOT", Path(d)):
            server=ThreadingHTTPServer(("127.0.0.1",0), workspace.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            def get(p): return json.load(urlopen(base+p,timeout=10))
            def post(payload, **headers):
                return json.load(urlopen(Request(base+"/api/runs", data=json.dumps(payload).encode(),headers={"Content-Type":"application/json",**headers}),timeout=10))
            try:
                self.assertTrue(get("/api/health")["ok"])
                with self.assertRaises(HTTPError) as exc: post({"operation":"shell"})
                self.assertEqual(exc.exception.code,400)
                with self.assertRaises(HTTPError) as exc: post({"operation":"inspect"},Origin="https://untrusted.example")
                self.assertEqual(exc.exception.code,403)
                board=Path(__file__).resolve().parents[1]/"fixtures"/"duplicate-track.kicad_pcb"
                run=post({"operation":"inspect","files":[{"name":board.name,"data":base64.b64encode(board.read_bytes()).decode()}]})["id"]
                for _ in range(100):
                    status=get("/api/runs/"+run)
                    if status["status"] not in ("queued","running"): break
                    time.sleep(.2)
                self.assertEqual(status["status"],"complete",status)
                self.assertEqual(status["before_findings"],2)
                self.assertIn(b"<svg",urlopen(base+"/api/runs/"+run+"/preview.svg").read())
                self.assertEqual(get("/api/history")[0]["id"],run)
                self.assertTrue(any(e["action"]=="KiCad inspection complete" for e in get("/api/runs/"+run+"/trace.json")))
                with self.assertRaises(HTTPError) as exc: urlopen(base+"/api/runs/"+run+"/design.zip")
                self.assertEqual(exc.exception.code,404)
            finally: server.shutdown();server.server_close();thread.join()

if __name__=="__main__": unittest.main()
