"""Hybrid routing engine (Engine 6) and deterministic checkpoint generation (Engine 7, part).

The graph is rebuilt from the database for every query, so a segment published, disputed or
suspended a moment ago is reflected in the very next search (FR-056, AC-015). Pilot scale is
a few dozen edges; production would cache per graph version or move to pgRouting (FR-060).

Eligibility is enforced inside the graph, not in the UI (AC-011): an edge only enters the
search graph when it is active, open, public, and the travel mode is VERIFIED for it.
"""
from dataclasses import dataclass, field

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .geo import bearing, classify_turn, haversine, polyline_length, turn_angle
from .models import Landmark, Node, Segment

# Labelled model estimates, not measurements. Used only to express distance as a rough time.
SPEED_KMH = {"walking": 4.5, "bicycle": 12.0, "motorbike": 20.0, "car": 20.0}
MODES = list(SPEED_KMH)


@dataclass
class GraphBuild:
    graph: nx.MultiDiGraph
    nodes: dict
    excluded: dict = field(default_factory=dict)


def build_graph(db: Session, mode: str, include_community: bool = True) -> GraphBuild:
    if mode not in SPEED_KMH:
        raise ValueError(f"Unsupported travel mode '{mode}'")
    nodes = {n.id: n for n in db.scalars(select(Node))}
    g = nx.MultiDiGraph()
    for n in nodes.values():
        g.add_node(n.id, lat=n.lat, lng=n.lng)
    excluded: dict[str, list] = {}

    def skip(reason, seg):
        excluded.setdefault(reason, []).append({"segment_id": seg.id, "name": seg.name, "source_type": seg.source_type})

    for seg in db.scalars(select(Segment)):
        if seg.source_type == "community" and not include_community:
            skip("base_only_search", seg)
            continue
        if seg.status != "active":
            skip(f"not_active:{seg.status}", seg)
            continue
        if seg.closure_status != "open":
            skip("closed", seg)
            continue
        if seg.public_access != "public":
            skip(f"access:{seg.public_access}", seg)
            continue
        if mode in (seg.disputed_modes or []):
            skip(f"mode_disputed:{mode}", seg)
            continue
        if mode not in (seg.verified_modes or []):
            skip(f"mode_not_verified:{mode}", seg)
            continue
        attrs = dict(segment_id=seg.id, name=seg.name, weight=seg.distance_m, source_type=seg.source_type,
                     route_id=seg.route_id)
        g.add_edge(seg.source_node_id, seg.target_node_id, key=seg.id, geometry=seg.geometry, **attrs)
        if not seg.one_way:
            g.add_edge(seg.target_node_id, seg.source_node_id, key=seg.id + ":rev",
                       geometry=list(reversed(seg.geometry)), **attrs)
    return GraphBuild(g, nodes, excluded)


def nearest_node(db: Session, lat: float, lng: float, max_m: float = 150) -> tuple[Node | None, float]:
    best, best_d = None, float("inf")
    for n in db.scalars(select(Node)):
        d = haversine(lat, lng, n.lat, n.lng)
        if d < best_d:
            best, best_d = n, d
    return (best, best_d) if best_d <= max_m else (None, best_d)


def shortest_path(db: Session, origin: str, destination: str, mode: str, include_community: bool = True) -> dict:
    gb = build_graph(db, mode, include_community)
    g = gb.graph
    if origin not in g or destination not in g:
        return {"found": False, "reason": "Origin or destination is not on the pilot graph."}

    def h(u, v):
        a, b = g.nodes[u], g.nodes[v]
        return haversine(a["lat"], a["lng"], b["lat"], b["lng"])

    try:
        path = nx.astar_path(g, origin, destination, heuristic=h, weight="weight")
    except nx.NetworkXNoPath:
        return {"found": False, "reason": f"No permitted {mode} route exists on verified connections.",
                "excluded": summarize_excluded(gb.excluded)}
    edges = []
    for u, v in zip(path, path[1:]):
        k, data = min(g.get_edge_data(u, v).items(), key=lambda kv: kv[1]["weight"])
        edges.append({"from": u, "to": v, **{x: data[x] for x in ("segment_id", "name", "weight", "source_type",
                                                                     "route_id", "geometry")}})
    coords = []
    for e in edges:
        geom = e["geometry"]
        coords.extend(geom if not coords else geom[1:])
    dist = round(sum(e["weight"] for e in edges), 1)
    community_m = round(sum(e["weight"] for e in edges if e["source_type"] == "community"), 1)
    landmarks = {lm.node_id: lm for lm in db.scalars(select(Landmark)) if lm.node_id}
    return {
        "found": True,
        "travel_mode": mode,
        "node_path": path,
        "segments": [{k: v for k, v in e.items() if k != "geometry"} for e in edges],
        "distance_m": dist,
        "community_distance_m": community_m,
        "uses_community_connection": community_m > 0,
        "estimated_minutes": round(dist / 1000 / SPEED_KMH[mode] * 60, 1),
        "estimate_basis": f"model estimate at {SPEED_KMH[mode]} km/h average {mode} speed, not measured",
        "geometry": {"type": "LineString", "coordinates": coords},
        "checkpoints": checkpoints_for_path(path, edges, gb.nodes, landmarks),
        "excluded": summarize_excluded(gb.excluded),
    }


def summarize_excluded(excluded: dict) -> list[dict]:
    out = []
    for reason, segs in excluded.items():
        if reason == "base_only_search":
            continue
        community = [s for s in segs if s["source_type"] == "community"]
        out.append({"reason": reason, "count": len(segs), "community_segments": [s["name"] for s in community]})
    return out


def checkpoints_for_path(path, edges, nodes, landmarks) -> list[dict]:
    """Metro-style stages: start, every real maneuver, landmark pass-bys, community entry, arrival."""
    def name_of(nid, fallback):
        lm = landmarks.get(nid)
        return (lm.canonical_name, lm.id) if lm else (fallback, None)

    cps = []
    run = 0.0
    origin_name, origin_lm = name_of(path[0], "Start")
    first = edges[0]
    cps.append({"sequence": 1, "node_id": path[0], "landmark": origin_name, "landmark_id": origin_lm,
                "action": "start", "next_road": first["name"], "via_community": first["source_type"] == "community",
                "distance_from_previous_m": 0, "distance_along_m": 0,
                "lat": nodes[path[0]].lat, "lng": nodes[path[0]].lng})
    since = 0.0
    for i in range(1, len(path) - 1):
        e_in, e_out = edges[i - 1], edges[i]
        run += e_in["weight"]
        since += e_in["weight"]
        b_in = bearing(e_in["geometry"][-2], e_in["geometry"][-1])
        b_out = bearing(e_out["geometry"][0], e_out["geometry"][1])
        action = classify_turn(turn_angle(b_in, b_out))
        enters_community = e_out["source_type"] == "community" and e_in["source_type"] != "community"
        nid = path[i]
        if action == "continue_straight" and nid not in landmarks and not enters_community:
            continue
        name, lm_id = name_of(nid, f"Junction with {e_out['name']}")
        cps.append({"sequence": len(cps) + 1, "node_id": nid, "landmark": name, "landmark_id": lm_id,
                    "action": action if action != "continue_straight" else "pass",
                    "next_road": e_out["name"], "via_community": e_out["source_type"] == "community",
                    "distance_from_previous_m": round(since), "distance_along_m": round(run),
                    "lat": nodes[nid].lat, "lng": nodes[nid].lng})
        since = 0.0
    run += edges[-1]["weight"]
    since += edges[-1]["weight"]
    dest_name, dest_lm = name_of(path[-1], "Destination")
    cps.append({"sequence": len(cps) + 1, "node_id": path[-1], "landmark": dest_name, "landmark_id": dest_lm,
                "action": "arrive", "next_road": None, "via_community": False,
                "distance_from_previous_m": round(since), "distance_along_m": round(run),
                "lat": nodes[path[-1]].lat, "lng": nodes[path[-1]].lng})
    return cps


def compare(db: Session, origin: str, destination: str, mode: str) -> dict:
    base = shortest_path(db, origin, destination, mode, include_community=False)
    hybrid = shortest_path(db, origin, destination, mode, include_community=True)
    out = {"travel_mode": mode, "base_only": base, "hybrid": hybrid, "comparison": None}
    if base.get("found") and hybrid.get("found"):
        saved = round(base["distance_m"] - hybrid["distance_m"], 1)
        out["comparison"] = {
            "distance_saved_m": saved,
            "distance_saved_pct": round(100 * saved / base["distance_m"], 1) if base["distance_m"] else 0,
            "minutes_saved_estimate": round(base["estimated_minutes"] - hybrid["estimated_minutes"], 1),
            "hybrid_uses_community": hybrid["uses_community_connection"],
            "basis": "Distances are computed on the pilot graph. Minutes are model estimates.",
        }
    return out


def length_of(coords) -> float:
    return polyline_length(coords)
