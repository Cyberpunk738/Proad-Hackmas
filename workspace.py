"""Persistent Sprite orchestration for the existing Proad engineering engine."""
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "engine"))
import proad
from kicad_import import InspectionError, inspect_board, revise_board
from agent import fetch_board, github
from codex_planner import validate_choice

ROOT = Path(os.environ.get("PROAD_WORKSPACE_RUNS", HERE / "workspace-runs")).resolve()
MAX_REQUEST = 9 * 1024 * 1024
OPERATIONS = {"inspect", "move", "generate"}
RUN_ID = re.compile(r"^[a-f0-9]{32}$")
FILES = {"summary.json", "trace.json", "preview.svg", "before.svg", "revision.zip", "design.zip"}
BUSY = threading.Lock()

def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def save_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2))
    temporary.replace(path)

def read_json(path):
    return json.loads(path.read_text())

def event(run, action, **details):
    path = run / "trace.json"
    events = read_json(path) if path.exists() else []
    events.append({"time": stamp(), "action": action, **details})
    save_json(path, events)

def resolve_files(payload):
    repo_path = payload.get("repo_board")
    supplied = payload.get("files")
    if bool(repo_path) == bool(supplied):
        raise ValueError("Choose exactly one board source.")
    if repo_path:
        data = fetch_board(repo_path)
        return [{"name": Path(repo_path).name, "data": base64.b64encode(data).decode()}]
    return supplied

def findings(report):
    return [{**item, "category": k} for k in ("violations", "unconnected_items")
            for item in report.get(k, [])]

def brief(payload):
    text = payload.get("brief", "")
    if not isinstance(text,str) or not text.strip():
        raise ValueError("Enter a supported design brief.")
    proad.brief_spec(text)
    return text

class ConnectedRun(proad.Run):
    planner_name = "codex"
    def choose_model_repair(self, spec, options, room, env, attempt):
        self.guard()
        request=room/"codex-request.json"
        request.write_text(json.dumps({"spec":spec,"options":options,"timeout":45}))
        code=self.command([sys.executable,str(HERE/"codex_planner.py"),str(request)],
                          room,env,attempt,"codex-planner",tool_timeout=50)
        if code:raise ValueError("Connected model could not select a valid move")
        return validate_choice(json.loads((room/"codex-planner.log").read_text()),options)

def execute(run, payload):
    op = payload["operation"]
    summary = {"id": run.name, "operation": op, "status": "running", "created": stamp()}
    save_json(run / "summary.json", summary)
    try:
        event(run, "Plan", operation=op)
        if op == "generate":
            b = brief(payload)
            event(run, "Design, route, verify and export", engine="Proad")
            model_enabled=bool(os.environ.get("PROAD_CODEX_HOME"))
            summary["model_enabled"]=model_enabled
            job = ConnectedRun(run / "engine-run", b, model="codex" if model_enabled else None, timeout=180)
            job.execute()
            summary["engine_status"] = job.status
            summary["verification"] = job.report
            if job.report:
                repairs=job.report.get("repairs", [])
                summary["before_findings"]=repairs[0]["violations_before"] if repairs else 0
                summary["after_findings"]=job.report["drc"]["violations"]
            if job.status != "passed":
                raise RuntimeError("Generation failed: " + job.events[-1].get("message", "unknown error"))
            release = job.directory / "release"
            (run / "preview.svg").write_bytes((release / "board.svg").read_bytes())
            with ZipFile(run / "design.zip", "w", ZIP_DEFLATED) as z:
                for f in release.rglob("*"):
                    if f.is_file(): z.write(f, f.relative_to(release))
            summary["artifact"] = "design.zip"
        else:
            files = resolve_files(payload)
            event(run, "Board received", source="GitHub connector" if payload.get("repo_board") else "Upload")
            result = inspect_board(files, proad.CAD_PYTHON, proad.KICAD)
            event(run, "KiCad inspection complete", findings=len(findings(result["drc"])))
            (run / "before.svg").write_bytes(base64.b64decode(result["preview_svg"]))
            (run / "preview.svg").write_bytes(base64.b64decode(result["preview_svg"]))
            summary.update({"board": result["board"], "connectors": result["connectors"],
                "before_findings": len(findings(result["drc"])), "after_findings": len(findings(result["drc"])),
                "findings": findings(result["drc"]), "board_bounds": result["board_bounds"],
                "project_settings": result["project_settings"], "files": result["files"]})
            if op == "move":
                event(run, "Planning bounded connector move", reference=payload.get("reference"))
                review = revise_board({"files": files, "reference":payload.get("reference"),
                        "dx":payload.get("dx"), "dy":payload.get("dy")}, proad.CAD_PYTHON, proad.KICAD)
                revision = review["revision"]
                (run / "preview.svg").write_bytes(base64.b64decode(revision["preview_svg"]))
                (run / "revision.zip").write_bytes(base64.b64decode(review["archive"]))
                summary.update({"move":review["move"], "after_findings":review["revision_findings"],
                    "drc_changes":review["drc_changes"], "artifact":"revision.zip",
                    "findings":findings(revision["drc"])})
                event(run, "Revision verified", new_findings=review["drc_changes"]["new"])
        summary["status"] = "complete"
        if payload.get("publish_report"):
            try:
                issue = github("/repos/Cyberpunk738/Proad-Hackmas/issues", {"title": "Engineering run " + run.name[:8],
                    "body": "Proad-Hackmas engineering report (explicitly opted in). Candidate is not manufacturing approval.\n\n```json\n" +
                        json.dumps({k:v for k,v in summary.items() if k != "findings"},indent=2)[:50000]+"\n```"})
                summary["issue_url"] = issue.get("html_url")
                event(run, "GitHub report published", issue=summary["issue_url"])
            except (OSError, ValueError) as exc:
                summary["publish_error"]=str(exc)[:300]
                event(run, "GitHub report not published", error=summary["publish_error"])
    except (InspectionError, ValueError, RuntimeError, OSError) as exc:
        summary.update(status="failed", error=str(exc)[:1000])
        if isinstance(exc, InspectionError) and exc.review:
            review=exc.review
            summary["rejected_revision"]={"baseline_findings":review["baseline_findings"],
                "revision_findings":review["revision_findings"],"drc_changes":review["drc_changes"]}
        event(run, "Stopped", error=summary["error"])
    except Exception as exc:
        summary.update(status="failed", error="Unexpected engineering error: "+type(exc).__name__)
        event(run, "Stopped", error=summary["error"])
    finally:
        summary["finished"] = stamp()
        save_json(run / "summary.json", summary)
        event(run, "Finished", status=summary["status"])
    return summary

def start(payload):
    if not isinstance(payload,dict) or payload.get("operation") not in OPERATIONS:
        raise ValueError("Unsupported operation.")
    if not BUSY.acquire(blocking=False):
        raise RuntimeError("One engineering job is already in progress.")
    try:
        ROOT.mkdir(parents=True,exist_ok=True)
        run=ROOT/uuid.uuid4().hex
        run.mkdir(mode=0o700)
        save_json(run/"summary.json", {"id":run.name,"operation":payload["operation"],"status":"queued","created":stamp()})
        def worker():
            try: execute(run,payload)
            finally: BUSY.release()
        threading.Thread(target=worker,daemon=True).start()
        return run.name
    except BaseException:
        BUSY.release()
        raise

def history():
    if not ROOT.exists(): return []
    out=[]
    for folder in ROOT.iterdir():
        if not folder.is_dir() or not RUN_ID.fullmatch(folder.name): continue
        try:
            s=read_json(folder/"summary.json")
            out.append({k:s.get(k) for k in ("id","operation","status","created","board","before_findings","after_findings")})
        except (OSError,ValueError): pass
    return sorted(out,key=lambda s:s.get("created") or "",reverse=True)[:100]

class Handler(BaseHTTPRequestHandler):
    def send(self, data, code=200, mime="application/json", name=None):
        if not isinstance(data,bytes): data=json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
        if name:self.send_header("Content-Disposition",f'attachment; filename="{name}"')
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        path=urlsplit(self.path).path
        static={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}
        if path in static:
            f=HERE/"workspace-web"/static[path]
            return self.send(f.read_bytes(),mime={".html":"text/html; charset=utf-8",".js":"text/javascript",".css":"text/css"}[f.suffix])
        if path=="/api/health":return self.send({"ok":True,"service":"proad-hackmas","busy":BUSY.locked()})
        if path=="/api/history":return self.send(history())
        m=re.fullmatch(r"/api/runs/([a-f0-9]{32})(?:/([a-z.]+))?",path)
        if m:
            run=ROOT/m[1]; name=m[2] or "summary.json"
            f=run/name
            if name not in FILES or not f.is_file():return self.send({"error":"Not found"},404)
            if name=="trace.json":
                trace=read_json(f)
                audit=run/"engine-run"/"audit.jsonl"
                if audit.is_file():
                    for line in audit.read_text().splitlines():
                        try:
                            v=json.loads(line)
                            trace.append({"time":v["time"],"action":v["stage"]+" · "+v["message"]})
                        except (KeyError,ValueError):pass
                    trace.sort(key=lambda e:e["time"])
                return self.send(trace)
            mime="application/json" if name.endswith(".json") else "image/svg+xml" if name.endswith(".svg") else "application/zip"
            return self.send(f.read_bytes(),mime=mime,name=name if name.endswith(".zip") else None)
        return self.send({"error":"Not found"},404)
    def do_POST(self):
        if self.path!="/api/runs":return self.send({"error":"Not found"},404)
        origin=self.headers.get("Origin")
        if origin and urlsplit(origin).netloc!=self.headers.get("Host"):
            return self.send({"error":"Origin mismatch"},403)
        if self.headers.get("Content-Type","").split(";")[0]!="application/json":
            return self.send({"error":"Expected JSON"},415)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_REQUEST: return self.send({"error":"Request size limit"},413)
            job=start(json.loads(self.rfile.read(n)))
            return self.send({"id":job},202)
        except (ValueError,TypeError) as exc:return self.send({"error":str(exc)},400)
        except RuntimeError as exc:return self.send({"error":str(exc)},409)

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    # An interrupted worker cannot silently masquerade as a running job.
    for s in history():
        if s["status"] in ("queued","running"):
            p=ROOT/s["id"]/"summary.json"
            old=read_json(p);old.update(status="interrupted",finished=stamp());save_json(p,old)
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8080"))),Handler).serve_forever()

if __name__=="__main__":main()
