"""Checkpoint navigation state machine (Engine 7). Deterministic, no LLM.

States: navigating -> (gps_uncertain | possible_drift | off_route) -> navigating ... -> arrived -> completed
Rules (FR-044, FR-047, FR-049):
* a fix worse than ACCURACY_LIMIT_M never advances progress,
* progress along the route may only move forward by a plausible amount per fix,
* one fix far from the route is treated as drift; DEVIATION_FIXES consecutive good fixes far
  from the route confirm a deviation,
* a checkpoint is reached only when progress passes it AND the fix is near it.
"""
import math

from .geo import LocalFrame, bearing, haversine, point_at_distance, polyline_length, project_on_polyline
from .narration import instruction, message

ACCURACY_LIMIT_M = 25.0
ON_ROUTE_M = 30.0
DEVIATION_FIXES = 2
CHECKPOINT_RADIUS_M = 25.0
MAX_JUMP_M = 120.0


def initial_state(route: dict) -> dict:
    return {"status": "navigating", "reached": [1], "next_index": 1, "progress_m": 0.0, "off_count": 0,
            "last_fix": None, "events": [], "fixes": 0}


def view(route: dict, state: dict, lang: str) -> dict:
    cps = route["checkpoints"]
    total = polyline_length(route["geometry"]["coordinates"])
    nxt = cps[state["next_index"]] if state["next_index"] < len(cps) else None
    current = cps[state["next_index"] - 1]
    return {
        "status": state["status"],
        "current_checkpoint": current["sequence"],
        "next_checkpoint": nxt["sequence"] if nxt else None,
        "completed": state["reached"],
        "instruction": instruction(nxt, lang) if nxt and state["status"] == "navigating" else None,
        "remaining_m": round(max(0.0, total - state["progress_m"])),
        "progress_m": round(state["progress_m"]),
        "total_m": round(total),
        "events": state["events"][-6:],
    }


def update(route: dict, state: dict, lat: float, lng: float, accuracy_m: float | None, lang: str) -> dict:
    """Apply one location fix. Returns the new state (the input state is not mutated)."""
    s = {**state, "events": list(state["events"]), "reached": list(state["reached"])}
    s["fixes"] += 1
    coords = route["geometry"]["coordinates"]
    cps = route["checkpoints"]
    if s["status"] in ("arrived", "completed", "stopped"):
        return s
    acc = float(accuracy_m) if accuracy_m is not None else math.inf
    if acc > ACCURACY_LIMIT_M:
        s["status"] = "gps_uncertain"
        s["events"].append({"type": "gps_uncertain", "accuracy_m": acc, "text": message("uncertain", lang)})
        return s
    dist, along = project_on_polyline(lng, lat, coords)
    if dist > ON_ROUTE_M:
        s["off_count"] += 1
        if s["off_count"] >= DEVIATION_FIXES:
            s["status"] = "off_route"
            s["events"].append({"type": "off_route", "distance_m": round(dist), "text": message("off", lang)})
        else:
            s["status"] = "possible_drift"
            s["events"].append({"type": "possible_drift", "distance_m": round(dist), "text": message("drift", lang)})
        s["last_fix"] = {"lat": lat, "lng": lng}
        return s
    s["off_count"] = 0
    if along > s["progress_m"] + MAX_JUMP_M:
        s["status"] = "possible_drift"
        s["events"].append({"type": "implausible_jump", "jump_m": round(along - s["progress_m"]), "text": message("drift", lang)})
        return s
    s["progress_m"] = max(s["progress_m"], along)
    s["status"] = "navigating"
    s["last_fix"] = {"lat": lat, "lng": lng}
    while s["next_index"] < len(cps):
        cp = cps[s["next_index"]]
        cp_along = cp.get("distance_along_m")
        if cp_along is None:
            cp_along = project_on_polyline(cp["lng"], cp["lat"], coords)[1]
        near = haversine(lat, lng, cp["lat"], cp["lng"]) <= CHECKPOINT_RADIUS_M
        if s["progress_m"] >= cp_along - 10 and (near or s["progress_m"] > cp_along + CHECKPOINT_RADIUS_M):
            s["reached"].append(cp["sequence"])
            s["next_index"] += 1
            s["events"].append({"type": "checkpoint_reached", "sequence": cp["sequence"],
                                "text": message("reached", lang, n=cp["sequence"], lm=cp["landmark"])})
            if cp["action"] == "arrive":
                s["status"] = "arrived"
                s["events"].append({"type": "arrived", "text": instruction(cp, lang, with_distance=False)})
                break
            nxt = cps[s["next_index"]] if s["next_index"] < len(cps) else None
            if nxt:
                s["events"].append({"type": "next_instruction", "text": message("next", lang, txt=instruction(nxt, lang))})
        else:
            break
    return s


def simulated_trace(route: dict, scenario: str = "normal") -> list[dict]:
    """LABELLED SIMULATION: generated walk along the planned geometry for testing navigation without
    travelling. scenario: normal | noisy (weak fixes + one jump) | deviation (leaves the route)."""
    coords = route["geometry"]["coordinates"]
    total = polyline_length(coords)
    pts = []
    step = 12.0
    n = int(total // step) + 1
    jitter = [1.2, -0.8, 0.4, -1.5, 0.9]
    for i in range(n + 1):
        d = min(total, i * step)
        lng, lat = point_at_distance(coords, d)
        fr = LocalFrame(lat, lng)
        j = jitter[i % len(jitter)]
        lng2, lat2 = fr.to_lnglat(j, -j)
        pts.append({"lat": lat2, "lng": lng2, "accuracy_m": 6.0, "label": "simulated"})
    if scenario == "noisy":
        for k in range(3, len(pts), 7):
            pts[k] = {**pts[k], "accuracy_m": 60.0}
        if len(pts) > 12:
            fr = LocalFrame(pts[10]["lat"], pts[10]["lng"])
            lng, lat = fr.to_lnglat(70, 70)
            pts.insert(11, {"lat": lat, "lng": lng, "accuracy_m": 15.0, "label": "simulated_jump"})
    if scenario == "deviation" and len(pts) > 8:
        k = len(pts) // 2
        base = pts[k]
        fr = LocalFrame(base["lat"], base["lng"])
        # leave the route at a right angle (to the left of travel), so the detour cannot run along the route
        ahead = point_at_distance(coords, min(total, k * step + 12))
        behind = point_at_distance(coords, max(0.0, k * step - 12))
        heading = math.radians(bearing(behind, ahead) - 90)
        detour = []
        for i, off in enumerate([20, 45, 70, 90]):
            lng, lat = fr.to_lnglat(off * math.sin(heading), off * math.cos(heading))
            detour.append({"lat": lat, "lng": lng, "accuracy_m": 7.0, "label": "simulated_deviation"})
        pts = pts[:k] + detour
    return pts
