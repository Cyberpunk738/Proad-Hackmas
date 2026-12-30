"""Translate a connector and reconnect its straight pad-entry tracks in KiCad."""
import json
import math
import re
import sys


def connector(footprint):
    return (re.fullmatch(r"(?:J|P|CN|X)\d+[A-Za-z]*", footprint.GetReference(), re.I)
            and not footprint.IsLocked() and not footprint.GetParentGroup()
            and len(list(footprint.Pads())) >= 2)


def move_parameters(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("reference"), str):
        raise ValueError("Choose a connector and enter an X or Y offset in millimetres.")
    reference = payload["reference"]
    delta = [payload.get(axis) for axis in ("dx", "dy")]
    if any(type(v) not in (int, float) or not -5 <= v <= 5 for v in delta):
        raise ValueError("Enter a numeric offset of up to 5 mm in each axis.")
    if math.hypot(*delta) < 0.01:
        raise ValueError("Enter a move of at least 0.01 mm.")
    return reference, delta


def points(start, end, strategy):
    """Candidate straight or 45-degree paths with an exact pad and anchor endpoint."""
    x, y = start
    dx, dy = end[0] - x, end[1] - y
    if dx == 0 or dy == 0 or abs(dx) == abs(dy):
        return [start, end]
    step = min(abs(dx), abs(dy))
    sx, sy = (step if dx > 0 else -step), (step if dy > 0 else -step)
    corners = [(x + sx, y + sy), (end[0] - sx, end[1] - sy), (x, end[1]), (end[0], y)]
    return [start, corners[strategy], end]


def move_board(pcb, source, destination, reference, delta, strategy):
    board = pcb.LoadBoard(source)
    if board is None or board.GetCopperLayerCount() != 2:
        raise ValueError("A two-layer PCB is required for connector moves.")
    footprints = [item for item in board.GetFootprints() if item.GetReference() == reference]
    if len(footprints) != 1 or not connector(footprints[0]):
        raise ValueError("Choose a uniquely named, unlocked J, P, CN, or X connector with at least two pads.")
    footprint = footprints[0]
    pads = list(footprint.Pads())
    if any(pad.IsLocked() for pad in pads):
        raise ValueError("The selected connector has a locked pad.")
    offset = pcb.VECTOR2I(*(pcb.FromMM(value) for value in delta))
    start = footprint.GetPosition()
    target = start + offset
    outline = board.GetBoardEdgesBoundingBox()
    if min(outline.GetWidth(), outline.GetHeight()) <= 0 or not all(
            outline.Contains(pad.GetPosition() + offset) for pad in pads):
        raise ValueError("The translated connector pads must fit inside the board outline.")

    connectivity = board.GetConnectivity()
    changed = {}
    for pad in pads:
        if any(other.m_Uuid.AsString() != pad.m_Uuid.AsString()
               for other in connectivity.GetConnectedPads(pad)):
            raise ValueError("This move cannot separate directly touching pads.")
        for track in connectivity.GetConnectedTracks(pad):
            ends = [track.GetStart(), track.GetEnd()]
            track_id = track.m_Uuid.AsString()
            if (track.GetClass() != "PCB_TRACK" or track.IsLocked() or track.GetParentGroup()
                    or track_id in changed
                    or pad.GetPosition() not in ends or track.GetNetCode() != pad.GetNetCode()):
                raise ValueError("The connector needs unlocked, straight tracks ending at pad centres.")
            if not any(track.GetLayer() == layer for layer in (pcb.F_Cu, pcb.B_Cu)):
                raise ValueError("Only front and back copper routing is supported.")
            ends.remove(pad.GetPosition())
            changed[track_id] = (track, tuple(pad.GetPosition() + offset), tuple(ends[0]))
    if not changed:
        raise ValueError("The selected connector has no supported attached traces.")

    before = {
        "pads": [list(pcb.ToMM(pad.GetPosition())) for pad in pads],
        "paths": [[list(pcb.ToMM(track.GetStart())), list(pcb.ToMM(track.GetEnd()))]
                  for track, _, _ in changed.values()],
    }
    footprint.SetPosition(target)
    after_paths = []
    added = 0
    for track, pad_end, anchor in changed.values():
        if pad_end == anchor:
            raise ValueError("The new pad position would consume a routed anchor.")
        route = points(pad_end, anchor, strategy)
        after_paths.append([[pcb.ToMM(x), pcb.ToMM(y)] for x, y in route])
        for a, b in zip(route, route[1:]):
            segment = pcb.PCB_TRACK(board)
            segment.SetStart(pcb.VECTOR2I(*a))
            segment.SetEnd(pcb.VECTOR2I(*b))
            segment.SetLayer(track.GetLayer())
            segment.SetWidth(track.GetWidth())
            board.Add(segment)
            segment.SetNetCode(track.GetNetCode())
            added += 1
        board.Remove(track)
    zones = board.Zones()
    if len(zones):
        board.BuildConnectivity()
        if not pcb.ZONE_FILLER(board).Fill(zones):
            raise ValueError("KiCad could not refill copper zones after the move.")
    if not pcb.SaveBoard(destination, board):
        raise ValueError("KiCad could not save the revised PCB.")
    return {
        "reference": reference, "from_mm": list(pcb.ToMM(start)),
        "to_mm": list(pcb.ToMM(target)), "replaced_segments": len(changed),
        "new_segments": added, "zones_refilled": bool(len(zones)),
        "before": before,
        "after": {"pads": [list(pcb.ToMM(pad.GetPosition())) for pad in pads], "paths": after_paths},
    }


if __name__ == "__main__":
    try:
        import pcbnew

        original, revised, ref, translation, attempt = sys.argv[1:]
        print(json.dumps(move_board(pcbnew, original, revised, ref, json.loads(translation), int(attempt))))
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
