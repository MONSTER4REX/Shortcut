"""Spatial reconstruction (Engine 4) and community verification (Engine 5).

Publication is deterministic application logic. Nothing here uses an AI score:
* GPS evidence must pass explicit quality thresholds (FR-021),
* off-network trace points are kept as-is, never snapped onto existing roads (FR-020),
* new edges must start and end at existing graph junctions (FR-022),
* the spoken turn sequence must agree with the turns the trace actually makes,
* at least two independent people other than the contributor must confirm geometry, public
  access and each travel mode, with no contradicting claim (FR-076, FR-078).
"""
import statistics
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .geo import bearing, classify_turn, haversine, point_at_distance, polyline_length, project_on_polyline, turn_angle
from .models import AuditLog, CommunityRoute, Confirmation, GpsEvidence, Landmark, Node, RouteCheckpoint, RouteReport, Segment, new_id

MODES = ["walking", "bicycle", "motorbike", "car"]
ON_NETWORK_M = 12.0      # a point this close to an existing road is "on" that road
JUNCTION_M = 30.0        # a new edge must end within this distance of an existing node
MERGE_M = 60.0           # a new road meeting an existing one at a shallow angle may run alongside it this far
MIN_INDEPENDENT = 2      # independent confirmations required
QUALITY = {"min_points": 8, "max_median_accuracy_m": 20.0, "max_point_accuracy_m": 35.0, "max_gap_m": 40.0}
CLOSURE_REPORTS_TO_SUSPEND = 2


class VerificationError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def audit(db: Session, entity: str, entity_id: str, action: str, actor: str, **detail):
    db.add(AuditLog(entity=entity, entity_id=entity_id, action=action, actor=actor, detail=detail))


def assess_trace(trace: list[dict], consent: bool) -> dict:
    reasons = []
    n = len(trace)
    acc = [float(p.get("accuracy_m") or 999) for p in trace]
    gaps = [haversine(a["lat"], a["lng"], b["lat"], b["lng"]) for a, b in zip(trace, trace[1:])]
    q = {"points": n, "median_accuracy_m": round(statistics.median(acc), 1) if acc else None,
         "worst_accuracy_m": max(acc) if acc else None, "max_gap_m": round(max(gaps), 1) if gaps else None,
         "length_m": round(sum(gaps), 1), "thresholds": QUALITY}
    if not consent:
        reasons.append("Location consent was not given for this trace.")
    if n < QUALITY["min_points"]:
        reasons.append(f"Only {n} points; at least {QUALITY['min_points']} are needed.")
    if acc and q["median_accuracy_m"] > QUALITY["max_median_accuracy_m"]:
        reasons.append(f"Median GPS accuracy {q['median_accuracy_m']} m is worse than {QUALITY['max_median_accuracy_m']} m.")
    if gaps and q["max_gap_m"] > QUALITY["max_gap_m"]:
        reasons.append(f"Trace has a {q['max_gap_m']} m gap; the limit is {QUALITY['max_gap_m']} m.")
    q["accepted"] = not reasons
    q["reasons"] = reasons
    return q


def _routable_segments(db: Session) -> list[Segment]:
    return [s for s in db.scalars(select(Segment)) if s.status == "active"]


def find_new_connections(db: Session, coords: list[list[float]], trace: list[dict]) -> dict:
    """Locate trace runs that are off the existing network and validate their junctions."""
    segs = _routable_segments(db)
    nodes = list(db.scalars(select(Node)))
    off = []
    for p in trace:
        d = min(project_on_polyline(p["lng"], p["lat"], s.geometry)[0] for s in segs)
        off.append(d > ON_NETWORK_M and float(p.get("accuracy_m") or 999) <= QUALITY["max_point_accuracy_m"])
    runs, cur = [], []
    for i, flag in enumerate(off):
        if flag:
            cur.append(i)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    runs = [r for r in runs if len(r) >= 3]
    connections, problems = [], []

    def nearest(p):
        n = min(nodes, key=lambda n: haversine(p["lat"], p["lng"], n.lat, n.lng))
        return n, haversine(p["lat"], p["lng"], n.lat, n.lng)

    def junction(i: int, step: int) -> tuple:
        """Nearest node to the run's end. A road that merges into an existing one at a shallow angle sits
        within ON_NETWORK_M of it for a few fixes before the junction, so follow the trace along the
        existing road (at most MERGE_M, never into another off-network run) until a junction is in reach."""
        n, d = nearest(trace[i])
        extra, travelled = [], 0.0
        while d > JUNCTION_M:
            j = i + step
            if j < 0 or j >= len(trace) or off[j]:
                break
            travelled += haversine(trace[i]["lat"], trace[i]["lng"], trace[j]["lat"], trace[j]["lng"])
            if travelled > MERGE_M:
                break
            i = j
            extra.append(j)
            n, d = nearest(trace[i])
        return n, d, extra

    for r in runs:
        a, da, before = junction(r[0], -1)
        b, db_, after = junction(r[-1], 1)
        if da > JUNCTION_M or db_ > JUNCTION_M or a.id == b.id:
            problems.append(f"An off-network section ({len(r)} points) does not start and end at two known junctions "
                            f"(distances {round(da)} m and {round(db_)} m).")
            continue
        idx = list(reversed(before)) + r + after
        geom = [[a.lng, a.lat]] + [[trace[i]["lng"], trace[i]["lat"]] for i in idx] + [[b.lng, b.lat]]
        connections.append({"from_node": a.id, "to_node": b.id, "geometry": geom,
                            "distance_m": round(polyline_length(geom), 1), "points": len(r)})
    return {"connections": connections, "problems": problems}


def trace_turns(db: Session, coords: list[list[float]]) -> list[dict]:
    """Maneuvers the trace actually makes at graph nodes it passes, in travel order."""
    passed = []
    for n in db.scalars(select(Node)):
        d, s = project_on_polyline(n.lng, n.lat, coords)
        if d <= 20:
            passed.append((s, n))
    passed.sort(key=lambda t: t[0])
    total = polyline_length(coords)
    out = []
    for s, n in passed:
        if s < 15 or s > total - 15:
            out.append({"node_id": n.id, "s": s, "action": "endpoint"})
            continue
        before, here, after = point_at_distance(coords, s - 15), point_at_distance(coords, s), point_at_distance(coords, s + 15)
        out.append({"node_id": n.id, "s": s, "action": classify_turn(turn_angle(bearing(before, here), bearing(here, after)))})
    return out


def align_checkpoints(db: Session, route: CommunityRoute, extraction: dict, coords: list[list[float]]) -> dict:
    """Give spoken checkpoints coordinates from verified landmarks or from the turns in the evidence."""
    turns = trace_turns(db, coords)
    landmarks = {lm.id: lm for lm in db.scalars(select(Landmark))}
    lm_by_node = {lm.node_id: lm for lm in landmarks.values() if lm.node_id}
    node_s = {t["node_id"]: t for t in turns}
    mismatches, aligned = [], []
    cursor = -1.0
    for cp in extraction["checkpoints"]:
        entry = {"sequence": cp["sequence"], "name": cp["landmark"] or "Unnamed point", "landmark_id": cp.get("landmark_id"),
                 "maneuver_type": cp["action"], "lat": None, "lng": None, "geographical_confidence": "unresolved"}
        lm = landmarks.get(cp.get("landmark_id") or "")
        t = None
        if lm and lm.node_id in node_s:
            t = node_s[lm.node_id]
            entry.update(lat=lm.lat, lng=lm.lng, geographical_confidence="verified_landmark_on_trace")
        elif lm:
            mismatches.append(f"The trace does not pass {lm.canonical_name}, which the description mentions.")
        elif cp["action"] in ("turn_left", "turn_right"):
            t = next((x for x in turns if x["s"] > cursor and x["action"] == cp["action"]), None)
            if t:
                n = db.get(Node, t["node_id"])
                known = lm_by_node.get(n.id)
                entry.update(lat=n.lat, lng=n.lng, geographical_confidence="derived_from_gps_turn",
                             name=f"{known.canonical_name} ({cp['landmark']})" if known else cp["landmark"],
                             landmark_id=known.id if known else None)
            else:
                mismatches.append(f"The description says {cp['action'].replace('_', ' ')} at {cp['landmark']}, "
                                  "but the GPS trace has no such turn after the previous checkpoint.")
        if t:
            if t["s"] + 1 < cursor:
                mismatches.append(f"{entry['name']} appears out of order compared with the trace.")
            cursor = max(cursor, t["s"])
            if cp["action"] in ("turn_left", "turn_right") and t["action"] not in (cp["action"], "endpoint"):
                mismatches.append(f"The description says {cp['action'].replace('_', ' ')} at {entry['name']}, "
                                  f"but the GPS trace makes a {t['action'].replace('_', ' ')} there.")
        aligned.append(entry)
    return {"checkpoints": aligned, "mismatches": mismatches, "trace_turns": turns}


def submit_gps_evidence(db: Session, route: CommunityRoute, extraction: dict, trace: list[dict], source: str,
                        consent: bool, user_id: str) -> dict:
    if route.status not in ("awaiting_geographical_evidence", "awaiting_clarification", "draft"):
        raise VerificationError(f"Route is '{route.status}'; evidence can only be added before verification.")
    if user_id != route.contributor_id:
        raise VerificationError("Only the contributor can attach the original GPS evidence.", 403)
    quality = assess_trace(trace, consent)
    ev = GpsEvidence(id=new_id("ev"), route_id=route.id, submitted_by=user_id, consent_status=consent,
                     evidence_source=source, trace=trace, quality=quality, accepted=quality["accepted"])
    db.add(ev)
    result = {"evidence_id": ev.id, "quality": quality, "connections": [], "problems": [], "mismatches": []}
    if not quality["accepted"]:
        audit(db, "route", route.id, "evidence_rejected", user_id, reasons=quality["reasons"])
        db.commit()
        result["route_status"] = route.status
        return result
    coords = [[p["lng"], p["lat"]] for p in trace]
    found = find_new_connections(db, coords, trace)
    aligned = align_checkpoints(db, route, extraction, coords)
    result.update(problems=found["problems"], connections=found["connections"], mismatches=aligned["mismatches"])
    checks = dict(route.checks or {})
    checks.update(evidence_ok=True, junctions_ok=bool(found["connections"]) and not found["problems"],
                  description_matches_trace=not aligned["mismatches"], evidence_source=source)
    if not found["connections"] and not found["problems"]:
        result["problems"].append("The whole trace follows roads already in the graph, so there is no missing connection to add.")
    route.checks = checks
    route.geometry = coords
    route.updated_at = datetime.now(timezone.utc)
    for old in db.scalars(select(RouteCheckpoint).where(RouteCheckpoint.route_id == route.id)):
        db.delete(old)
    for cp in aligned["checkpoints"]:
        db.add(RouteCheckpoint(route_id=route.id, sequence_number=cp["sequence"], landmark_id=cp["landmark_id"],
                               name=cp["name"], lat=cp["lat"], lng=cp["lng"], maneuver_type=cp["maneuver_type"],
                               geographical_confidence=cp["geographical_confidence"]))
    for old in db.scalars(select(Segment).where(Segment.route_id == route.id, Segment.status == "candidate")):
        db.delete(old)
    if checks["junctions_ok"] and checks["description_matches_trace"] and not result["problems"]:
        for i, c in enumerate(found["connections"], start=1):
            db.add(Segment(id=f"seg_{route.id}_{i}", source_node_id=c["from_node"], target_node_id=c["to_node"],
                           name=(route.title.split(" via ")[-1] if " via " in route.title else "Community connection") + " (community)", geometry=c["geometry"], distance_m=c["distance_m"],
                           source_type="community", public_access="unverified", verified_modes=[],
                           reported_modes=route.reported_access, status="candidate", route_id=route.id,
                           surface="unknown", is_synthetic=route.is_synthetic))
        route.status = "pending_community_verification" if route.contributor_confirmed else "draft"
    else:
        route.status = "awaiting_geographical_evidence"
    audit(db, "route", route.id, "evidence_processed", user_id, source=source, status=route.status,
          problems=result["problems"], mismatches=result["mismatches"])
    db.commit()
    result["route_status"] = route.status
    return result


def evaluate(db: Session, route: CommunityRoute) -> dict:
    """Deterministic decision from independent confirmations. Returns the decision record."""
    confs = [c for c in db.scalars(select(Confirmation).where(Confirmation.route_id == route.id))
             if c.contributor_id != route.contributor_id]
    users = {c.contributor_id for c in confs}
    geo_yes = {c.contributor_id for c in confs if c.geometry_confirmation is True}
    geo_no = {c.contributor_id for c in confs if c.geometry_confirmation is False}
    pub_yes = {c.contributor_id for c in confs if c.public_access_confirmation is True}
    pub_no = {c.contributor_id for c in confs if c.public_access_confirmation is False}
    modes = {}
    for m in MODES:
        allowed = {c.contributor_id for c in confs if (c.accessibility_confirmation or {}).get(m) == "allowed"}
        denied = {c.contributor_id for c in confs if (c.accessibility_confirmation or {}).get(m) == "not_allowed"}
        reported = (route.reported_access or {}).get(m, "unknown")
        if allowed and denied:
            state = "disputed"
        elif len(allowed) >= MIN_INDEPENDENT and reported != "reported_not_allowed":
            state = "verified_allowed"
        elif len(allowed) >= MIN_INDEPENDENT and reported == "reported_not_allowed":
            state = "disputed"  # verifiers contradict the contributor's own restriction
        elif len(denied) >= 1 or reported == "reported_not_allowed":
            state = "not_allowed_or_unverified"
        else:
            state = "unverified"
        modes[m] = {"state": state, "allowed_by": len(allowed), "denied_by": len(denied), "reported": reported}
    checks = route.checks or {}
    blockers = []
    if not route.contributor_confirmed:
        blockers.append("Contributor has not confirmed the extracted route.")
    if not checks.get("evidence_ok"):
        blockers.append("No accepted spatial evidence.")
    if not checks.get("junctions_ok"):
        blockers.append("New connection does not join two known junctions.")
    if not checks.get("description_matches_trace", False):
        blockers.append("Spoken description and GPS trace disagree.")
    if geo_no:
        blockers.append("Someone reported that the geometry is wrong (conflict).")
    if pub_no:
        blockers.append("Someone reported the connection is not public (conflict).")
    if len(geo_yes) < MIN_INDEPENDENT:
        blockers.append(f"Geometry confirmed by {len(geo_yes)} of {MIN_INDEPENDENT} independent people.")
    if len(pub_yes) < MIN_INDEPENDENT:
        blockers.append(f"Public access confirmed by {len(pub_yes)} of {MIN_INDEPENDENT} independent people.")
    verified_modes = [m for m in MODES if modes[m]["state"] == "verified_allowed"]
    if not verified_modes:
        blockers.append("No travel mode is verified by two independent people yet.")
    conflict = bool(geo_no or pub_no)
    return {"independent_confirmers": len(users), "geometry": {"yes": len(geo_yes), "no": len(geo_no)},
            "public_access": {"yes": len(pub_yes), "no": len(pub_no)}, "modes": modes,
            "verified_modes": verified_modes, "disputed_modes": [m for m in MODES if modes[m]["state"] == "disputed"],
            "blockers": blockers, "conflict": conflict, "publishable": not blockers}


def apply_decision(db: Session, route: CommunityRoute, actor: str) -> dict:
    decision = evaluate(db, route)
    segs = list(db.scalars(select(Segment).where(Segment.route_id == route.id)))
    now = datetime.now(timezone.utc)
    route.verified_modes = decision["verified_modes"]
    route.disputed_modes = decision["disputed_modes"]
    if route.status in ("temporarily_unavailable", "rejected", "archived"):
        pass  # suspension/rejection is only lifted by an administrator
    elif decision["conflict"]:
        route.status = "disputed"
        for s in segs:
            s.status = "disputed"
    elif decision["publishable"]:
        first_publish = route.status != "verified_active"
        route.status = "verified_active"
        route.published_at = route.published_at or now
        route.last_confirmed_at = now
        for s in segs:
            s.status = "active"
            s.public_access = "public"
            s.verified_modes = decision["verified_modes"]
            s.disputed_modes = decision["disputed_modes"]
            s.last_verified_at = now
        if first_publish:
            audit(db, "route", route.id, "published", actor, verified_modes=decision["verified_modes"],
                  segments=[s.id for s in segs])
    route.updated_at = now
    db.commit()
    return decision


def confirm(db: Session, route: CommunityRoute, user_id: str, body: dict) -> dict:
    if user_id == route.contributor_id:
        raise VerificationError("A contributor cannot verify their own route. A repeat self-report is not independent evidence.")
    if route.status not in ("pending_community_verification", "verified_active", "disputed"):
        raise VerificationError(f"Route is '{route.status}' and cannot be confirmed yet.")
    dup = db.scalar(select(Confirmation).where(Confirmation.route_id == route.id, Confirmation.contributor_id == user_id))
    if dup:
        raise VerificationError("You have already confirmed this route version. Duplicate confirmations do not count twice.")
    access = {m: v for m, v in (body.get("accessibility") or {}).items() if m in MODES and v in ("allowed", "not_allowed", "unknown")}
    db.add(Confirmation(id=new_id("conf"), route_id=route.id, contributor_id=user_id,
                        evidence_type=body.get("evidence_type") or "on_site_visit",
                        geometry_confirmation=body.get("geometry_correct"),
                        public_access_confirmation=body.get("public_access"),
                        accessibility_confirmation=access, reported_condition=body.get("condition") or ""))
    audit(db, "route", route.id, "confirmation", user_id, access=access, geometry=body.get("geometry_correct"),
          public=body.get("public_access"))
    db.flush()
    return apply_decision(db, route, user_id)


def report(db: Session, route: CommunityRoute | None, segment_id: str | None, user_id: str, report_type: str,
           description: str) -> dict:
    allowed = {"wrong_instructions", "missing_landmark", "closure", "changed_access", "incompatible_mode",
               "stale_transit", "misleading", "private_or_unsafe"}
    if report_type not in allowed:
        raise VerificationError(f"Unknown report type. Use one of {sorted(allowed)}", 422)
    rid = route.id if route else None
    r = RouteReport(id=new_id("rep"), route_id=rid, segment_id=segment_id, reporter_id=user_id,
                    report_type=report_type, description=description)
    db.add(r)
    db.flush()
    outcome = "queued_for_moderation"
    if route and report_type in ("closure", "private_or_unsafe"):
        reporters = {x.reporter_id for x in db.scalars(select(RouteReport).where(
            RouteReport.route_id == route.id, RouteReport.report_type.in_(["closure", "private_or_unsafe"]),
            RouteReport.moderation_status == "open"))}
        if len(reporters) >= CLOSURE_REPORTS_TO_SUSPEND and route.status == "verified_active":
            suspend(db, route, "system", f"{len(reporters)} independent closure/unsafe reports")
            outcome = "temporarily_unavailable"
    audit(db, "report", r.id, "created", user_id, route_id=rid, type=report_type)
    db.commit()
    return {"report_id": r.id, "outcome": outcome}


def suspend(db: Session, route: CommunityRoute, actor: str, reason: str):
    route.status = "temporarily_unavailable"
    route.updated_at = datetime.now(timezone.utc)
    for s in db.scalars(select(Segment).where(Segment.route_id == route.id)):
        s.status = "suspended"
    audit(db, "route", route.id, "suspended", actor, reason=reason)
    db.commit()


def restore(db: Session, route: CommunityRoute, actor: str, reason: str) -> dict:
    route.status = "pending_community_verification"
    for s in db.scalars(select(Segment).where(Segment.route_id == route.id)):
        s.status = "candidate"
    for r in db.scalars(select(RouteReport).where(RouteReport.route_id == route.id, RouteReport.moderation_status == "open")):
        r.moderation_status = "resolved"
    audit(db, "route", route.id, "restored_for_reverification", actor, reason=reason)
    db.flush()
    return apply_decision(db, route, actor)
