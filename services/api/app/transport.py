"""Informal transport (Engine 9): shared autos, e-rickshaws, tempos and local buses.

Digitises services from speech without any booking marketplace (FR-074). Fares and timings are
reported values with source and date; reconciliation gives a range, never a guarantee.
Multi-hop planning searches a time-weighted layered graph: walking on verified segments plus
ride edges between verified stops of verified services.
"""
import re
import statistics
from datetime import date, datetime, timezone

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .extraction import detect_languages
from .landmarks import LandmarkIndex
from .models import Confirmation, Landmark, TransportService, new_id
from .routing import SPEED_KMH, build_graph
from .text import normalize

RIDE_KMH = 15.0  # model estimate for shared autos in mixed traffic
TYPE_WORDS = [
    ("e_rickshaw", ["e rickshaw", "erickshaw", "e-rickshaw", "battery rickshaw", "toto", "ई रिक्शा", "ई-रिक्शा", "ਈ ਰਿਕਸ਼ਾ"]),
    ("tempo", ["tempo", "vikram", "टेम्पो", "ਟੈਂਪੂ"]),
    ("shared_auto", ["shared auto", "sharing auto", "auto", "ऑटो", "ਆਟੋ"]),
    ("local_bus", ["local bus", "mini bus", "minibus", "bus", "बस", "ਬੱਸ"]),
]
FARE_RE = re.compile(r"(?:₹|rs\.?|inr)\s*(\d{1,4})|(\d{1,4})\s*(?:rupaye|rupay|rupees|rupee|rs|रुपये|रुपए|ਰੁਪਏ)", re.I)
HOURS_RE = re.compile(r"(?:subah|morning|सुबह|ਸਵੇਰੇ)?\s*(\d{1,2})\s*(?:baje|am|बजे|ਵਜੇ)?\s*(?:se|to|से|ਤੋਂ)\s*"
                      r"(?:raat|shaam|evening|night|रात|शाम|ਰਾਤ)\s*(\d{1,2})", re.I)
WAIT_RE = re.compile(r"(\d{1,2})\s*(?:minute|min|मिनट|ਮਿੰਟ)", re.I)


def parse_transport(text: str, index: LandmarkIndex) -> dict:
    raw = text or ""
    t = normalize(raw)
    ttype = None
    padded = f" {t} "
    for kind, words in TYPE_WORDS:
        for w in words:
            w = normalize(w)
            if f" {w} " in padded and not (w == "bus" and (" bus stand " in padded or " bus adda " in padded)
                                           and padded.count(" bus ") == padded.count(" bus stand ") + padded.count(" bus adda ")):
                ttype = kind
                break
        if ttype:
            break
    mentions = [m for m in index.find_mentions(t) if m.kind in ("known", "ambiguous", "unknown_named")]
    stops = []
    for m in mentions:
        if m.kind == "known" and any(s.get("landmark_id") == m.landmark_id for s in stops):
            continue
        stops.append({"name": m.canonical or m.text, "landmark_id": m.landmark_id, "_said": m.text,
                      "status": "resolved" if m.kind == "known" else m.kind,
                      "candidates": [c["name"] for c in m.candidates]})
    # "X se Y tak, Z hote hue": move via-stops between origin and destination
    via = [s for s in stops if re.search(rf"{re.escape(s['_said'])}\s+(?:hote hue|hote huye|via|ho ke|होते हुए)", t)]
    ends = [s for s in stops if s not in via]
    if len(ends) >= 2 and via:
        stops = [ends[0]] + via + ends[1:]
    for i, s in enumerate(stops, start=1):
        s["seq"] = i
        s.pop("_said", None)
    fares = [int(a or b) for a, b in FARE_RE.findall(raw)]
    hours = HOURS_RE.search(raw)
    wait = WAIT_RE.search(raw)
    questions = []
    if not ttype:
        questions.append("Which vehicle is it: shared auto, e-rickshaw, tempo or local bus?")
    if len(stops) < 2:
        questions.append("Where does the service start and where does it go?")
    for s in stops:
        if s["status"] == "ambiguous":
            questions.append(f"Which one do you mean: {' or '.join(s['candidates'])}?")
        elif s["status"] == "unknown_named":
            questions.append(f"I don't know '{s['name']}' yet. It will need a verified location before it can be used.")
    if not fares:
        questions.append("About how much is the fare?")
    return {"intent": "contribute_transport", "detected_languages": detect_languages(raw), "transportation_type": ttype,
            "stops": stops, "reported_fares": fares,
            "operating_window": f"{hours.group(1)}:00-{int(hours.group(2)) + 12 if int(hours.group(2)) < 12 else hours.group(2)}:00 (reported)" if hours else None,
            "reported_wait_minutes": int(wait.group(1)) if wait else None, "clarification_questions": questions,
            "requires_clarification": any(not q.startswith("I don't know") for q in questions if "fare" not in q)}


def reconcile_fares(reports: list[dict]) -> dict:
    if not reports:
        return {"range": None, "median": None, "reports": 0, "confidence": "unknown", "latest": None}
    amounts = [r["amount"] for r in reports]
    latest = max(r.get("at") or "" for r in reports)
    stale = False
    try:
        stale = (date.today() - date.fromisoformat(latest[:10])).days > 90
    except ValueError:
        pass
    return {"range": [min(amounts), max(amounts)], "median": statistics.median(amounts), "reports": len(amounts),
            "latest": latest, "confidence": "low (single report)" if len(amounts) < 2 else ("stale" if stale else "reported range"),
            "basis": "independent passenger/operator reports; not an official fare"}


def save_service(db: Session, user_id: str, parsed: dict, contribution_id: str | None) -> TransportService:
    landmarks = {lm.id: lm for lm in db.scalars(select(Landmark))}
    stops = []
    unresolved = []
    for s in parsed["stops"]:
        lm = landmarks.get(s.get("landmark_id") or "")
        stops.append({"seq": s["seq"], "name": s["name"], "landmark_id": s.get("landmark_id"),
                      "node_id": lm.node_id if lm else None})
        if not lm:
            unresolved.append(s["name"])
    today = date.today().isoformat()
    svc = TransportService(
        id=new_id("ts"), contributor_id=user_id, contribution_id=contribution_id,
        transportation_type=parsed["transportation_type"] or "unknown",
        name=f"{(parsed['transportation_type'] or 'service').replace('_', ' ').title()}: " + " - ".join(s["name"] for s in stops),
        stops=stops, reported_fares=[{"amount": f, "source": user_id, "at": today} for f in parsed["reported_fares"]],
        operating_window=parsed.get("operating_window"), reported_wait_minutes=parsed.get("reported_wait_minutes"),
        verification_status="pending_community_verification", unresolved=unresolved)
    db.add(svc)
    db.commit()
    return svc


def confirm_service(db: Session, svc: TransportService, user_id: str, exists: bool, fare: float | None) -> dict:
    if user_id == svc.contributor_id:
        raise ValueError("Contributors cannot confirm their own service report.")
    if db.scalar(select(Confirmation).where(Confirmation.service_id == svc.id, Confirmation.contributor_id == user_id)):
        raise ValueError("You already confirmed this service.")
    db.add(Confirmation(id=new_id("conf"), service_id=svc.id, contributor_id=user_id, evidence_type="passenger_report",
                        geometry_confirmation=exists, reported_fare=fare))
    if fare:
        svc.reported_fares = list(svc.reported_fares) + [{"amount": fare, "source": user_id, "at": date.today().isoformat()}]
    db.flush()
    confs = list(db.scalars(select(Confirmation).where(Confirmation.service_id == svc.id)))
    yes = {c.contributor_id for c in confs if c.geometry_confirmation}
    no = {c.contributor_id for c in confs if c.geometry_confirmation is False}
    if no and yes:
        svc.verification_status = "disputed"
    elif no and not yes:
        svc.verification_status = "reported_discontinued"
    elif len(yes) >= 2 and not svc.unresolved and all(s.get("node_id") for s in svc.stops):
        svc.verification_status = "verified_active"
        svc.last_verified_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": svc.verification_status, "confirmations": len(yes), "unresolved_stops": svc.unresolved}


def plan_journey(db: Session, origin: str, destination: str) -> dict:
    """Fastest (model-estimated) walking + shared transport journey between two graph nodes."""
    walk = build_graph(db, "walking", True).graph
    g = nx.DiGraph()
    walk_min = 60 / (SPEED_KMH["walking"] * 1000)
    for u, v, d in walk.edges(data=True):
        w = d["weight"] * walk_min
        if not g.has_edge(("w", u), ("w", v)) or g[("w", u)][("w", v)]["minutes"] > w:
            g.add_edge(("w", u), ("w", v), minutes=w, kind="walk", meters=d["weight"], name=d["name"], geometry=d["geometry"])
    car = build_graph(db, "car", False).graph
    services = [s for s in db.scalars(select(TransportService)) if s.verification_status == "verified_active"]
    for s in services:
        stops = [x for x in sorted(s.stops, key=lambda x: x["seq"]) if x.get("node_id")]
        fares = reconcile_fares(s.reported_fares)
        wait = s.reported_wait_minutes or 10
        for a, b in zip(stops, stops[1:]):
            for x, y in ((a, b), (b, a)):
                try:
                    path = nx.shortest_path(car, x["node_id"], y["node_id"], weight="weight")
                    meters = sum(min(e["weight"] for e in car.get_edge_data(p, q).values())
                                 for p, q in zip(path, path[1:]))
                    geom = []
                    for p, q in zip(path, path[1:]):
                        seg = min(car.get_edge_data(p, q).values(), key=lambda e: e["weight"])["geometry"]
                        geom.extend(seg if not geom else seg[1:])
                except nx.NetworkXNoPath:
                    continue
                g.add_edge(("s", s.id, x["node_id"]), ("s", s.id, y["node_id"]), minutes=meters / 1000 / RIDE_KMH * 60,
                           kind="ride", meters=meters, name=s.name, geometry=geom)
        for x in stops:
            g.add_edge(("w", x["node_id"]), ("s", s.id, x["node_id"]), minutes=wait, kind="board", meters=0,
                       name=f"Board {s.name} at {x['name']}", service_id=s.id, fare=fares["median"], fare_range=fares["range"],
                       stop=x["name"], wait=wait)
            g.add_edge(("s", s.id, x["node_id"]), ("w", x["node_id"]), minutes=0, kind="alight", meters=0,
                       name=f"Get off at {x['name']}", stop=x["name"])
    src, dst = ("w", origin), ("w", destination)
    if src not in g or dst not in g:
        return {"found": False, "reason": "Origin or destination is not reachable on verified connections."}
    try:
        path = nx.dijkstra_path(g, src, dst, weight="minutes")
    except nx.NetworkXNoPath:
        return {"found": False, "reason": "No journey found with verified walking connections and services."}
    legs = []
    for u, v in zip(path, path[1:]):
        e = g[u][v]
        kind = "walk" if e["kind"] == "walk" else ("ride" if e["kind"] == "ride" else e["kind"])
        if legs and legs[-1]["kind"] == kind and kind in ("walk", "ride"):
            legs[-1]["meters"] += e["meters"]
            legs[-1]["minutes"] += e["minutes"]
            legs[-1]["geometry"].extend(e["geometry"][1:])
            continue
        legs.append({"kind": kind, "name": "Walk" if kind == "walk" else e["name"], "meters": e["meters"], "minutes": e["minutes"],
                     "geometry": list(e.get("geometry") or []), "fare": e.get("fare"), "fare_range": e.get("fare_range"),
                     "stop": e.get("stop"), "wait": e.get("wait")})
    legs = [dict(l, meters=round(l["meters"]), minutes=round(l["minutes"], 1)) for l in legs]
    fare_lo = sum(l["fare_range"][0] for l in legs if l["kind"] == "board" and l.get("fare_range"))
    fare_hi = sum(l["fare_range"][1] for l in legs if l["kind"] == "board" and l.get("fare_range"))
    return {"found": True, "legs": legs, "total_minutes": round(sum(l["minutes"] for l in legs), 1),
            "walking_m": sum(l["meters"] for l in legs if l["kind"] == "walk"),
            "transfers": max(0, sum(1 for l in legs if l["kind"] == "board") - 1),
            "fare_range": [fare_lo, fare_hi] if fare_hi else None,
            "basis": "Times are model estimates (walking 4.5 km/h, rides 15 km/h, reported waits). Fares are reported ranges."}
