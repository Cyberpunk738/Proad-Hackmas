"""Publish only a deliberately selected, generated demonstration run."""
import argparse
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
def prepare(run, destination, connector_run=None):
    run=Path(run).resolve()
    summary=json.loads((run/"summary.json").read_text())
    if summary.get("operation")!="generate" or summary.get("status")!="complete":
        raise ValueError("Only successful generated designs can be published")
    v=summary["verification"]
    requirements=v["requirements"]
    if requirements.get("circuit")!="temperature" or v["drc"]["violations"] or v["erc"]["violations"]:
        raise ValueError("The demo must be a verified generated temperature sensor")
    release=run/"engine-run"/"release"
    required={"before.svg":release/"before.svg","after.svg":release/"board.svg",
              "design.zip":run/"design.zip"}
    if not all(p.is_file() for p in required.values()):raise ValueError("Missing demo artifacts")
    events=[]
    for line in (run/"engine-run"/"audit.jsonl").read_text().splitlines():
        e=json.loads(line)
        # Only fixed engineering event labels, never paths, prompt text or tool stderr.
        events.append({"sequence":e["sequence"],"time":e["time"],"stage":e["stage"],"message":e["message"]})
    repairs=[{k:r[k] for k in ("ref","obstacle","from_mm","to_mm","violation","planner","violations_before")
               if k in r} for r in v.get("repairs",[])]
    connector=None
    if connector_run:
        p=Path(connector_run)
        cs=json.loads((p/"summary.json").read_text())
        trace=json.loads((p/"trace.json").read_text())
        if cs.get("status")=="complete" and cs.get("board")=="duplicate-track.kicad_pcb" and any(
             e.get("source")=="GitHub connector" for e in trace):
            connector={"board":cs["board"],"status":"verified","findings":cs["before_findings"]}
        else:raise ValueError("Not a verified connector fixture run")
    payload={"run_id":summary["id"],"created":summary["created"],"engine":"KiCad 9.0.8",
             "runtime":"Fly.io Sprites","before":summary["before_findings"],"after":summary["after_findings"],
             "requirements":requirements,"repairs":repairs,"events":events,"connector":connector,
             "checks":v["checks"],"erc":v["erc"],"drc":v["drc"],"attempts":v["attempt"],
             "sha256":v["board_sha256"]}
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    for name,path in required.items():shutil.copyfile(path,destination/name)
    (destination/"run.json").write_text(json.dumps(payload,indent=2))
    return payload
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run");p.add_argument("destination");p.add_argument("--connector-run")
    a=p.parse_args();r=prepare(a.run,a.destination,a.connector_run);print("Prepared recorded run",r["run_id"],"with",len(r["events"]),"events")
