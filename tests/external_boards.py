"""Opt-in external PCB regression, pinned by Git blob SHA; no writes to upstream repos."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace

SOURCES = [
    ("PMW3360 optical sensor breakout", "jfedor2/pmw3360-breakout", "CC0-1.0",
     {"PMW3360.kicad_pcb":"09a2b4501c379fd4ab133e99101f2285a7e270f4"}),
    ("Steppenprobe JTAG/SWD interface", "diegoherranz/steppenprobe", "CERN-OHL-1.2",
     {"steppenprobe.kicad_pcb":"0dc6e20e1832fa1dd1055a7e2b9148a69b426294",
      "steppenprobe.kicad_pro":"d582bc6dbb7c658fa85edffe8228c2152590af11"}),
]
def download(repo,sha):
    req=urllib.request.Request(f"https://api.github.com/repos/{repo}/git/blobs/{sha}",headers={"Accept":"application/vnd.github+json","User-Agent":"Proad-Hackmas-regression"})
    with urllib.request.urlopen(req,timeout=40) as r:
        obj=json.load(r)
    data=base64.b64decode(obj["content"])
    calculated=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
    if calculated!=sha:raise ValueError("Source SHA mismatch")
    return data
def main():
    output=[]
    for name,repo,license_,files in SOURCES:
        result={"name":name,"source":"https://github.com/"+repo,"license":license_,"blobs":files}
        try:
            payload=[{"name":f,"data":base64.b64encode(download(repo,sha)).decode()} for f,sha in files.items()]
            r=workspace.inspect_board(payload,workspace.proad.CAD_PYTHON,workspace.proad.KICAD)
            result.update(status="inspected",bounds=r["board_bounds"],findings=len(workspace.findings(r["drc"])),connectors=r["connectors"],project_settings=r["project_settings"])
        except Exception as e:result.update(status="failed",error=str(e))
        if result.get("status")=="inspected" and result["connectors"]:
            reference=result["connectors"][0]["reference"]
            delta={"dx":0,"dy":0.5}
            try:
                move=workspace.revise_board({"files":payload,"reference":reference,**delta},workspace.proad.CAD_PYTHON,workspace.proad.KICAD)
                result["move"]={"status":"accepted","reference":reference,**delta,"baseline":move["baseline_findings"],"revision":move["revision_findings"],"new":move["drc_changes"]["new"]}
            except workspace.InspectionError as e:
                result["move"]={"status":"rejected","reference":reference,**delta,"reason":str(e)}
                if e.review:result["move"]["new"]=e.review["drc_changes"]["new"]
        output.append(result)
        print(json.dumps(result,indent=2),flush=True)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(output,indent=2))
    return int(any(x["status"]!="inspected" for x in output))
if __name__=="__main__":raise SystemExit(main())
