"""Read-only inspection of local KiCad PCB files."""
import base64
import binascii
from collections import Counter
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from kicad_move import connector, move_parameters

MAX_INPUT = 6 * 1024 * 1024
MAX_REQUEST = (MAX_INPUT + 2) // 3 * 4 + 8192
MAX_OUTPUT = 12 * 1024 * 1024
FILE_TYPES = {".kicad_pcb", ".kicad_pro"}


class InspectionError(Exception):
    """An actionable failure to inspect the submitted files."""

    def __init__(self, message, review=None):
        super().__init__(message)
        self.review = review


def decode_files(payload):
    if not isinstance(payload, list) or not 1 <= len(payload) <= len(FILE_TYPES) + 1:
        raise InspectionError("Select one PCB and an optional matching .kicad_pro file.")
    files = {}
    total = 0
    for item in payload:
        if not isinstance(item, dict):
            raise InspectionError("Invalid KiCad file selection.")
        name, data = item.get("name"), item.get("data")
        if (not isinstance(name, str) or not isinstance(data, str)
                or not 1 <= len(name.encode("utf-8", errors="replace")) <= 240
                or re.search(r'[/\\:\x00-\x1f\ud800-\udfff]', name)
                or name.startswith(".")):
            raise InspectionError("Use ordinary KiCad filenames without folder paths.")
        path = Path(name)
        if path.suffix == ".kicad_dru":
            raise InspectionError("Custom .kicad_dru rules require a full check in KiCad. "
                                    "This preview supports a PCB and optional .kicad_pro settings.")
        if path.suffix not in FILE_TYPES or path.suffix in files:
            raise InspectionError("Select a single PCB and only its matching .kicad_pro file.")
        try:
            contents = base64.b64decode(data, validate=True)
            contents.decode("utf-8-sig")
        except (ValueError, UnicodeError, binascii.Error) as exc:
            raise InspectionError("KiCad files must contain valid UTF-8 text.") from exc
        total += len(contents)
        if not contents or total > MAX_INPUT:
            raise InspectionError("Select nonempty files totaling at most 6 MiB.")
        files[path.suffix] = (path, contents)
    if ".kicad_pcb" not in files:
        raise InspectionError("Select a .kicad_pcb board file.")
    stem = files[".kicad_pcb"][0].stem
    if any(path.stem != stem for path, _ in files.values()):
        raise InspectionError("The board and project files must share the same base name.")
    if ".kicad_pro" in files:
        try:
            if not isinstance(json.loads(files[".kicad_pro"][1]), dict):
                raise ValueError("Project settings must be an object")
        except (ValueError, RecursionError) as exc:
            raise InspectionError("KiCad project settings must be a valid .kicad_pro file.") from exc
    return files


def run_tool(command, directory, failure):
    try:
        result = subprocess.run(command, cwd=directory, capture_output=True, text=True,
                                errors="replace", timeout=35, check=False)
    except FileNotFoundError as exc:
        raise InspectionError("Install KiCad CLI and the system Python PCB bindings, then try again.") from exc
    except subprocess.TimeoutExpired as exc:
        raise InspectionError("KiCad took too long to inspect this board. Try a smaller board.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        detail = detail.replace(str(directory), "the inspection folder")[:420]
        raise InspectionError(f"{failure} {detail}".strip())
    return result.stdout.strip()


def read_output(path):
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_OUTPUT:
        raise InspectionError("KiCad did not generate an inspection result within the size limit.")
    return path.read_text(encoding="utf-8")


def write_input(directory, files):
    for path, contents in files.values():
        (directory / path).write_bytes(contents)
    return directory / files[".kicad_pcb"][0]


def file_identities(files):
    return [{"name": path.name, "sha256": hashlib.sha256(data).hexdigest()}
            for path, data in files.values()]


def read_drc(board, kicad):
    output = board.parent / "drc.json"
    run_tool([kicad, "pcb", "drc", "--format", "json", "--units", "mm",
              "--severity-all", "-o", str(output), str(board)],
             board.parent, "KiCad could not run DRC. Check the matching project file in KiCad.")
    report = json.loads(read_output(output))
    if (report.get("coordinate_units") != "mm" or not isinstance(report.get("violations"), list)
            or not isinstance(report.get("unconnected_items"), list)):
        raise InspectionError("KiCad returned an incomplete or unsupported DRC report.")
    return report


def preview(board, files, cad_python, kicad, drc):
    directory = board.parent
    metadata = json.loads(run_tool(
        [cad_python, str(Path(__file__).resolve()), str(board)], directory,
        "KiCad could not read this board. Open it in the installed KiCad version and save a PCB copy."))
    if metadata["copper_layers"] != 2:
        raise InspectionError("This inspection release supports two-layer PCBs. Select a two-layer board.")
    # Page mode 1 preserves KiCad's board coordinates in millimetres at scale 1.
    run_tool([kicad, "pcb", "export", "svg", "--page-size-mode", "1",
              "--exclude-drawing-sheet", "--mode-single", "--layers",
              "B.Cu,F.Cu,B.Silkscreen,F.Silkscreen,Edge.Cuts", "-o", "preview.svg", str(board)],
             directory, "KiCad could not plot this board.")
    plot, view_box = crop_plot(read_output(directory / "preview.svg"), metadata["bounds"])
    return {
        "board": board.name,
        "files": file_identities(files),
        "project_settings": ".kicad_pro" in files,
        "board_bounds": metadata["bounds"],
        "plot_bounds": view_box,
        "preview_svg": base64.b64encode(plot.encode("utf-8")).decode("ascii"),
        "drc": drc if drc is not None else read_drc(board, kicad),
        "connectors": metadata["connectors"],
    }


def inspect_board(payload, cad_python, kicad):
    files = decode_files(payload)
    with tempfile.TemporaryDirectory(prefix="proad-inspect-") as work:
        board = write_input(Path(work), files)
        return preview(board, files, cad_python, kicad, None)


def finding_keys(report):
    for group in ("violations", "unconnected_items"):
        for finding in report[group]:
            items = []
            for item in finding.get("items", []):
                item_id = item.get("uuid")
                if item_id and item_id != "00000000-0000-0000-0000-000000000000":
                    items.append(item_id)
                else:
                    items.append(json.dumps(item, sort_keys=True))
            yield (group, finding.get("type"), finding.get("severity"), bool(finding.get("excluded")),
                   finding.get("description"), tuple(sorted(items)))


def drc_changes(original, revised):
    original_keys, revised_keys = list(finding_keys(original)), list(finding_keys(revised))
    common = Counter(original_keys) & Counter(revised_keys)

    def classify(keys, difference):
        available = common.copy()
        statuses = []
        for key in keys:
            if available[key] > 0:
                available[key] -= 1
                statuses.append("remaining")
            else:
                statuses.append(difference)
        return statuses

    return {
        "original": classify(original_keys, "resolved"),
        "revision": classify(revised_keys, "new"),
        "resolved": len(original_keys) - common.total(),
        "remaining": common.total(),
        "new": len(revised_keys) - common.total(),
    }


def revise_board(payload, cad_python, kicad):
    try:
        reference, delta = move_parameters(payload)
    except ValueError as exc:
        raise InspectionError(str(exc)) from exc
    files = decode_files(payload.get("files"))
    with tempfile.TemporaryDirectory(prefix="proad-revise-") as work:
        directory = Path(work)
        original_dir, candidate_dir = directory / "original", directory / "revision"
        original_dir.mkdir()
        candidate_dir.mkdir()
        original = write_input(original_dir, files)
        candidate = candidate_dir / original.name
        for extension, (path, content) in files.items():
            if extension != ".kicad_pcb":
                (candidate_dir / path).write_bytes(content)
        original_drc = read_drc(original, kicad)
        disabled = {check["key"] for check in original_drc.get("ignored_checks", [])}
        if disabled.intersection({"unconnected_items", "shorting_items", "clearance", "copper_edge_clearance"}):
            raise InspectionError("Enable connectivity and copper clearance checks in KiCad before revising.")
        for attempt in range(4):
            edit = json.loads(run_tool(
                [cad_python, str(Path(__file__).with_name("kicad_move.py")), str(original), str(candidate),
                 reference, json.dumps(delta), str(attempt)], directory, "Connector move unavailable."))
            revised_drc = read_drc(candidate, kicad)
            changes = drc_changes(original_drc, revised_drc)
            if changes["new"] == 0:
                break
        revised_files = {**files, ".kicad_pcb": (Path(candidate.name), candidate.read_bytes())}
        inspected = preview(candidate, revised_files, cad_python, kicad, revised_drc)
        review = {
            "revision": inspected,
            "move": edit,
            "baseline_drc": original_drc,
            "baseline_findings": len(changes["original"]),
            "revision_findings": len(changes["revision"]),
            "drc_changes": changes,
        }
        if changes["new"]:
            raise InspectionError(
                f'No route passed the baseline comparison. The last candidate added '
                f'{changes["new"]} findings. Review them or try a smaller move.', review)
        evidence = {
            "move": edit,
            "original_files": file_identities(files),
            "revised_files": file_identities(revised_files),
            "baseline_findings": review["baseline_findings"],
            "revision_findings": review["revision_findings"],
            "resolved_findings": changes["resolved"],
            "new_findings": changes["new"],
            "drc_changes": changes,
            "baseline_drc": original_drc,
            "revision_drc": revised_drc,
        }
        package = BytesIO()
        with ZipFile(package, "w", ZIP_DEFLATED) as archive:
            for path, data in revised_files.values():
                archive.writestr(path.name, data)
            archive.writestr("proad-revision-report.json", json.dumps(evidence, indent=2))
        return {**review, "archive": base64.b64encode(package.getvalue()).decode("ascii")}


def crop_plot(plot, bounds):
    # Keep coordinates in the original KiCad reference frame, even off the drawing page.
    root = re.search(r"<svg\b[^>]*>", plot)
    if not root:
        raise InspectionError("KiCad did not produce an SVG board preview.")
    x, y, width, height = bounds
    margin = max(1, max(width, height) * 0.06)
    view_box = [x - margin, y - margin, width + 2 * margin, height + 2 * margin]
    vx, vy, vw, vh = view_box
    attributes = {"width": f"{vw}mm", "height": f"{vh}mm", "viewBox": f"{vx} {vy} {vw} {vh}"}
    header = root[0]
    for attribute, value in attributes.items():
        header, replaced = re.subn(rf'(?<!\S){attribute}="[^"]*"', f'{attribute}="{value}"', header, count=1)
        if replaced != 1:
            raise InspectionError("KiCad did not report preview coordinates.")
    return plot[:root.start()] + header + plot[root.end():], view_box


def read_board_metadata(path):
    # The server may run under a Python without the system's SWIG bindings.
    import pcbnew

    board = pcbnew.LoadBoard(path)
    if board is None:
        raise ValueError("No PCB data was loaded.")
    box = board.ComputeBoundingBox()
    bounds = [pcbnew.ToMM(n) for n in (box.GetX(), box.GetY(), box.GetWidth(), box.GetHeight())]
    if not all(math.isfinite(v) for v in bounds) or min(bounds[2:]) <= 0:
        raise ValueError("The board has no viewable geometry.")
    connectors = sorted(
        [{"reference": item.GetReference(), "position": list(pcbnew.ToMM(item.GetPosition())),
          "pads": [list(pcbnew.ToMM(pad.GetPosition())) for pad in item.Pads()]}
         for item in board.GetFootprints() if connector(item)], key=lambda item: item["reference"])
    return {"bounds": bounds, "copper_layers": board.GetCopperLayerCount(), "connectors": connectors}


if __name__ == "__main__":
    try:
        print(json.dumps(read_board_metadata(sys.argv[1])))
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
