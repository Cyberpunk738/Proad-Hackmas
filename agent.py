"""Proad Hackmas: isolated PCB audit and conservative repair agent."""
import argparse
import base64
import collections
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import urllib.request
import uuid

REPO = "Cyberpunk738/Proad-Hackmas"
ROOT = Path(os.environ.get("PROAD_RUNS_DIR", "runs"))
MAX_BOARD = 10 * 1024 * 1024

def github(path, payload=None):
    connection = os.environ.get("GITHUB_CONNECTION_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", connection):
        raise ValueError("Configure GITHUB_CONNECTION_ID for the Fly.io connector")
    if not path.startswith("/repos/" + REPO + "/"):
        raise ValueError("Repository outside approved scope")
    url = f"http://sprite.internal/v1/gateway/github/{connection}{path}"
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(),
                                 headers={"Accept": "application/vnd.github+json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as res:
        return json.load(res)

def fetch_board(path):
    from urllib.parse import quote
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or p.suffix != ".kicad_pcb":
        raise ValueError("Expected a repository-relative .kicad_pcb file")
    obj = github("/repos/" + REPO + "/contents/" + quote(str(p), safe="/") + "?ref=main")
    if obj.get("encoding") != "base64" or obj.get("size", MAX_BOARD + 1) > MAX_BOARD:
        raise ValueError("Unsupported or oversized board")
    return base64.b64decode(obj["content"])

def children(text):
    """Return spans of immediate child sexpressions, preserving source text."""
    depth, start, quoted, escape = 0, None, False, False
    for i, ch in enumerate(text):
        if quoted:
            if escape: escape = False
            elif ch == "\\": escape = True
            elif ch == '"': quoted = False
            continue
        if ch == '"': quoted = True
        elif ch == '(':
            if depth == 1: start = i
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 1 and start is not None:
                yield start, i + 1
                start = None
            if depth < 0: raise ValueError("Invalid PCB syntax")
    if depth or quoted: raise ValueError("Unbalanced PCB syntax")

def dedupe_segments(board):
    """Remove byte-equivalent segment geometry and attributes, ignoring IDs."""
    if not re.match(r"\s*\(kicad_pcb\b", board):
        raise ValueError("Not a KiCad board")
    seen, remove = set(), []
    for a, b in children(board):
        expr = board[a:b]
        if not re.match(r"\(segment\s", expr): continue
        # Normalize only whitespace outside quoted strings; preserve all non-ID attributes.
        if re.search(r"\blocked\b", expr): continue
        id_spans = [(x, y) for x, y in children(expr) if re.match(r"\((uuid|tstamp)\s", expr[x:y])]
        for x, y in reversed(id_spans): expr = expr[:x] + expr[y:]
        key = tuple(re.findall(r'"(?:\\.|[^"\\])*"|[^\s()]+|[()]', expr))
        if key in seen: remove.append((a, b))
        else: seen.add(key)
    for a, b in reversed(remove): board = board[:a] + board[b:]
    return board, len(remove)

def drc(board, output):
    cmd = ["kicad-cli", "pcb", "drc", "--format", "json", "--output", str(output), str(board)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode or not output.exists():
        raise RuntimeError(f"KiCad DRC failed ({result.returncode}): {result.stderr[-1500:]}")
    report = json.loads(output.read_text())
    if not isinstance(report.get("violations"), list):
        raise ValueError("Unrecognized KiCad report")
    return report

def findings(report):
    out = collections.Counter()
    for group in ("violations", "unconnected_items", "schematic_parity"):
        for item in report.get(group, []):
            out[(group, item.get("type", ""), item.get("severity", ""), item.get("description", ""))] += 1
    return out

def audit(data, repair=False):
    if len(data) > MAX_BOARD: raise ValueError("Board exceeds size limit")
    text = data.decode("utf-8")
    if not re.match(r"\s*\(kicad_pcb\b", text): raise ValueError("Not a KiCad board")
    run_id = uuid.uuid4().hex
    run = ROOT / run_id
    run.mkdir(parents=True, mode=0o700)
    board = run / "input.kicad_pcb"
    board.write_bytes(data)
    trace = []
    def log(action, **details):
        trace.append({"at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "action": action, **details})
        (run / "trace.json").write_text(json.dumps(trace, indent=2))
    log("board_loaded", sha256=hashlib.sha256(data).hexdigest())
    before = drc(board, run / "before.json")
    old = findings(before)
    log("drc_complete", findings=sum(old.values()))
    report = {"run_id": run_id, "original_sha256": hashlib.sha256(data).hexdigest(),
              "before_findings": sum(old.values()), "after_findings": sum(old.values()),
              "repair": "not_requested", "findings": [{"category": k[0], "type": k[1], "severity": k[2],
                   "description": k[3], "count": v} for k, v in old.items()]}
    if repair:
        candidate, removed = dedupe_segments(text)
        report["duplicate_segments"] = removed
        report["repair"] = "no_supported_change"
        if removed:
            dest = run / "candidate.kicad_pcb"
            dest.write_text(candidate)
            log("candidate_created", duplicate_segments_removed=removed)
            after = drc(dest, run / "after.json")
            new = findings(after)
            introduced = new - old
            report["after_findings"] = sum(new.values())
            report["new_findings"] = sum(introduced.values())
            report["repair"] = "rejected" if introduced else "verified_candidate"
            if not introduced: (run / "verified.kicad_pcb").write_text(candidate)
            log("candidate_verified", result=report["repair"], new_findings=sum(introduced.values()))
    (run / "summary.json").write_text(json.dumps(report, indent=2))
    log("finished")
    return report

def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--board", type=Path)
    source.add_argument("--repo-board")
    p.add_argument("--repair", action="store_true")
    p.add_argument("--publish-issue", action="store_true", help="Create audit issue in Proad-Hackmas only")
    a = p.parse_args()
    data = fetch_board(a.repo_board) if a.repo_board else a.board.read_bytes()
    report = audit(data, a.repair)
    if a.publish_issue:
        issue = github("/repos/" + REPO + "/issues", {"title": "PCB audit " + report["run_id"][:8],
            "body": "Automated KiCad review. A candidate is not manufacturing approval.\n\n```json\n" +
            json.dumps(report, indent=2)[:50000] + "\n```"})
        report["issue_url"] = issue.get("html_url")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
