"""Repeatable public endpoint, archive integrity, and exposure checks."""
import hashlib
import io
import json
import urllib.error
import urllib.request
import zipfile

DEMO = "https://judge-demo--proad-agent--default--afeez-dev.sprites.app"
PRIVATE = "https://proad-agent-casdu.sprites.app"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(url, method="GET"):
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, data=b"{}" if method=="POST" else None, method=method), timeout=30) as result:
            return result.status, result.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()

def main():
    artifacts={}
    for path in ("/","/app.js","/style.css","/run.json","/before.svg","/after.svg","/design.zip"):
        code, artifacts[path]=request(DEMO+path)
        assert code==200 and artifacts[path], (path,code)
    d=json.loads(artifacts["/run.json"])
    assert d["before"]==1 and d["after"]==0 and d["attempts"]==2
    assert d["drc"]["passed"] and d["erc"]["passed"] and all(d["checks"].values())
    assert d["connector"]["status"]=="verified" and len(d["events"])==49
    assert artifacts["/before.svg"]!=artifacts["/after.svg"]
    with zipfile.ZipFile(io.BytesIO(artifacts["/design.zip"])) as archive:
        assert archive.testzip() is None and len(archive.namelist())==21
        assert hashlib.sha256(archive.read("proad.kicad_pcb")).hexdigest()==d["sha256"]
        assert archive.read("before.svg")==artifacts["/before.svg"]
        assert archive.read("board.svg")==artifacts["/after.svg"]
    for route in ("/api/history","/api/health","/workspace.py","/engine/proad.py","/../workspace.py"):
        assert request(DEMO+route)[0]==404, route
    assert request(DEMO+"/api/runs","POST")[0]==405
    assert request(PRIVATE+"/api/health")[0] in (302,303,401,403)
    print("PASS: seven routes, 49 recorded events, verified design and SHA-256, 21 ZIP entries, restricted public routes, private authentication")

if __name__=="__main__": main()
