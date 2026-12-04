"""Shortcut API: FastAPI app exposing the contribution (write) and traveller (read) flows."""
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import config, extraction, narration, navigation, routing, speech, transport, verification
from .db import Base, SessionLocal, engine, get_db, is_postgres
from .geo import haversine, project_on_polyline
from .landmarks import LandmarkIndex
from .models import (AuditLog, CommunityRoute, Confirmation, GpsEvidence, Landmark, NavigationSession, Node, RouteCheckpoint,
                     RoutePlan, RouteReport, Segment, TransportService, User, VoiceContribution, new_id)
from .seed import FIXTURES, ORIGIN, is_current, seed, simulated_trace

app = FastAPI(title="Shortcut API", version="0.1.0",
              description="Community voice map for the routes that maps miss. Prototype; demo data is synthetic.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
API = "/api/v1"
SYNTHETIC_NOTICE = ("SIMULATED DEMO ON REAL STREETS: base roads are real OpenStreetMap streets near Mani Majra, "
                    "Chandigarh (\u00a9 OpenStreetMap contributors). A few real lanes are held back from the base map "
                    "so the demo can contribute them. Landmark names, reported access, fares and GPS walks are "
                    "simulated. Not travel guidance.")


def wait_for_database(attempts: int = 60, delay_s: float = 2.0) -> None:
    """On a first `docker compose up` Postgres initialises, restarts once, then accepts connections.
    Retry instead of crashing so a fresh clone starts in one go."""
    for attempt in range(1, attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:  # database not ready yet
            if attempt == attempts:
                raise
            print(f"Waiting for database ({attempt}/{attempts}): {type(exc).__name__}", flush=True)
            time.sleep(delay_s)


@app.on_event("startup")
def startup():
    wait_for_database()
    for attempt in range(1, 6):
        try:
            Base.metadata.create_all(engine)
            if config.SEED_DEMO_DATA:
                with SessionLocal() as db:
                    stale = not seed(db) and not is_current(db)
                if stale:  # an older demo fixture is still in the database volume: reload it
                    print("Demo data is from an older fixture; reloading it.", flush=True)
                    Base.metadata.drop_all(engine)
                    Base.metadata.create_all(engine)
                    with SessionLocal() as db:
                        seed(db)
            return
        except Exception as exc:  # e.g. database restarted mid-setup
            if attempt == 5:
                raise
            print(f"Database setup failed, retrying ({attempt}/5): {type(exc).__name__}", flush=True)
            engine.dispose()
            time.sleep(2)
            wait_for_database()


# ------------------------------------------------------------------ helpers
def current_user(x_demo_user: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    """Prototype identity: the UI picks a demo persona and sends it in X-Demo-User.
    Real authentication (Supabase Auth or equivalent) is a tracked gap, see docs/REQUIREMENTS_TRACKER.csv."""
    user = db.get(User, x_demo_user or "u_rahul")
    if not user:
        raise HTTPException(401, "Unknown demo user")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    return user


def get_route(db: Session, route_id: str) -> CommunityRoute:
    r = db.get(CommunityRoute, route_id)
    if not r:
        raise HTTPException(404, "Route not found")
    return r


def landmark_node(db: Session, landmark_id: str) -> str:
    lm = db.get(Landmark, landmark_id)
    if not lm or not lm.node_id:
        raise HTTPException(422, "That landmark has no verified location on the graph yet.")
    return lm.node_id


def route_view(db: Session, r: CommunityRoute, viewer: User) -> dict:
    segs = list(db.scalars(select(Segment).where(Segment.route_id == r.id)))
    cps = list(db.scalars(select(RouteCheckpoint).where(RouteCheckpoint.route_id == r.id).order_by(RouteCheckpoint.sequence_number)))
    contribution = db.get(VoiceContribution, r.contribution_id)
    contributor = db.get(User, r.contributor_id)
    owner = viewer.id == r.contributor_id or viewer.role == "admin"
    return {
        "id": r.id, "title": r.title, "status": r.status, "version": r.version,
        "contributor": contributor.display_name if contributor else None, "is_mine": viewer.id == r.contributor_id,
        "origin": r.origin_name, "destination": r.destination_name, "source_language": r.source_language,
        "description": contribution.transcription if contribution and (owner or contribution.consent.get("publish_transcript")) else None,
        "extraction": contribution.extraction if contribution and owner else None,
        "speech_provider": contribution.speech_provider if contribution else None,
        "extractor": contribution.extractor if contribution else None,
        "reported_access": r.reported_access, "verified_modes": r.verified_modes, "disputed_modes": r.disputed_modes,
        "contributor_confirmed": r.contributor_confirmed, "checks": r.checks,
        "new_connections": [{"segment_id": s.id, "status": s.status, "distance_m": s.distance_m,
                             "geometry": {"type": "LineString", "coordinates": s.geometry},
                             "verified_modes": s.verified_modes} for s in segs],
        # the raw GPS trace is private movement data: only the contributor and admins see it (FR-097, AC-019)
        "trace_geometry": {"type": "LineString", "coordinates": r.geometry} if r.geometry and owner else None,
        "checkpoints": [{"sequence": c.sequence_number, "name": c.name, "landmark_id": c.landmark_id, "lat": c.lat,
                         "lng": c.lng, "maneuver_type": c.maneuver_type, "geographical_confidence": c.geographical_confidence}
                        for c in cps],
        "verification": verification.evaluate(db, r),
        "published_at": r.published_at, "last_confirmed_at": r.last_confirmed_at, "is_synthetic": r.is_synthetic,
        "audio_playback": "not available: the prototype does not store audio (FR-037 deferred)",
    }


# ------------------------------------------------------------------ meta
@app.get(f"{API}/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ok", "database": engine.dialect.name, "time": datetime.now(timezone.utc).isoformat()}


@app.get(f"{API}/meta")
def meta(db: Session = Depends(get_db)):
    return {
        "synthetic_notice": SYNTHETIC_NOTICE, "map_center": {"lat": ORIGIN[0], "lng": ORIGIN[1]},
        "providers": speech.status(), "languages": narration.LANGS, "modes": routing.MODES,
        "users": [{"id": u.id, "name": u.display_name, "role": u.role, "preferred_language": u.preferred_language,
                   "preferred_travel_mode": u.preferred_travel_mode} for u in db.scalars(select(User))],
        "landmarks": [{"id": l.id, "name": l.canonical_name, "type": l.landmark_type, "lat": l.lat, "lng": l.lng}
                      for l in db.scalars(select(Landmark))],
        "database": "postgresql+postgis" if is_postgres() else engine.dialect.name,
    }


@app.get(f"{API}/map/network")
def network(db: Session = Depends(get_db)):
    feats = []
    for s in db.scalars(select(Segment)):
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": s.geometry},
                      "properties": {"id": s.id, "name": s.name, "source_type": s.source_type, "status": s.status,
                                     "public_access": s.public_access, "verified_modes": ",".join(s.verified_modes or []),
                                     "one_way": s.one_way, "route_id": s.route_id, "distance_m": s.distance_m}})
    lms = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [l.lng, l.lat]},
            "properties": {"id": l.id, "name": l.canonical_name, "type": l.landmark_type}}
           for l in db.scalars(select(Landmark)) if l.lat is not None]
    return {"segments": {"type": "FeatureCollection", "features": feats},
            "landmarks": {"type": "FeatureCollection", "features": lms}}


# ------------------------------------------------------------------ speech + AI
@app.post(f"{API}/speech/transcribe")
async def transcribe(file: UploadFile = File(...), language: str = Form("hi"), provider: str = Form("auto"),
                     db: Session = Depends(get_db)):
    audio = await file.read()
    vocab = sorted({l.canonical_name for l in db.scalars(select(Landmark))})
    try:
        return speech.transcribe(audio, language, provider, vocab)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except speech.ProviderUnavailable as e:
        raise HTTPException(503, f"Speech provider unavailable: {e}. Your recording was not lost: retry, "
                                 "use browser speech, or type the route.")


class ExtractIn(BaseModel):
    text: str
    language: str = "hi"


class ClarifyIn(BaseModel):
    extraction: dict
    question_id: str
    answer: str


class CorrectIn(BaseModel):
    extraction: dict
    correction: str


@app.post(f"{API}/ai/extract-route")
def extract_route(body: ExtractIn, db: Session = Depends(get_db)):
    try:
        return extraction.extract(body.text, LandmarkIndex(db))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post(f"{API}/ai/clarify-route")
def clarify_route(body: ClarifyIn, db: Session = Depends(get_db)):
    try:
        return extraction.clarify(body.extraction, body.question_id, body.answer, LandmarkIndex(db))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post(f"{API}/ai/correct-route")
def correct_route(body: CorrectIn, db: Session = Depends(get_db)):
    return extraction.correct(body.extraction, body.correction, LandmarkIndex(db))


@app.post(f"{API}/ai/parse-search")
def parse_search(body: ExtractIn, db: Session = Depends(get_db)):
    return extraction.parse_search(body.text, LandmarkIndex(db))


# ------------------------------------------------------------------ contributions
class ContributionIn(BaseModel):
    transcript: str
    extraction: dict
    speech_provider: str = "typed_text"
    source_language: str = "hi"
    consent: dict = Field(default_factory=lambda: {"process_audio": True, "store_audio": False, "publish_transcript": True})


def _title(ex: dict) -> str:
    o = (ex.get("origin") or {}).get("name") or "?"
    d = (ex.get("destination") or {}).get("name") or "?"
    gali = next((c["landmark"] for c in ex["checkpoints"] if c.get("road_type") == "gali" and c.get("landmark")
                 and c["action"] != "start"), None)
    if gali:
        return f"{o} to {d} via {gali} galli"
    return f"{o} to {d}" + (f" via {ex['road_label']}" if ex.get("road_label") else "")


def _clean_extraction(ex: dict) -> dict:
    """Client-supplied extraction is re-validated: no coordinates, geometry or verified fields survive."""
    ex = dict(ex)
    ex["geometry"] = None
    ex["verified_accessibility"] = None
    ex["checkpoints"] = [dict(c, coordinates=None) for c in ex.get("checkpoints", [])]
    if ex.get("road_label") not in (None, extraction.DIAGONAL_LABEL):
        ex["road_label"] = None
    for c in ex["checkpoints"]:
        if c.get("action") not in extraction.ACTIONS:
            raise HTTPException(422, f"Invalid action {c.get('action')}")
    ex["reported_accessibility"] = {m: v if v in ("unknown", "reported_allowed", "reported_not_allowed") else "unknown"
                                    for m, v in (ex.get("reported_accessibility") or {}).items() if m in routing.MODES}
    return extraction.refresh(ex)


@app.post(f"{API}/contributions")
def create_contribution(body: ContributionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.consent.get("process_audio", False) and body.speech_provider not in ("typed_text",):
        raise HTTPException(422, "Consent to process the recording is required.")
    ex = _clean_extraction(body.extraction)
    vc = VoiceContribution(id=new_id("vc"), contributor_id=user.id, transcription=body.transcript,
                           normalized_transcription=" ".join(body.transcript.split()),
                           detected_languages=ex.get("detected_languages", []), source_language=body.source_language,
                           speech_provider=body.speech_provider, consent=body.consent, extraction=ex,
                           extractor=ex.get("extractor", "rule_based"))
    db.add(vc)
    db.flush()  # FK order: the contribution row must exist before the route row
    r = CommunityRoute(id=new_id("rt"), contributor_id=user.id, contribution_id=vc.id, title=_title(ex),
                       origin_name=(ex.get("origin") or {}).get("name") or "",
                       destination_name=(ex.get("destination") or {}).get("name") or "",
                       status="awaiting_clarification" if ex["requires_clarification"] else "draft",
                       reported_access=ex["reported_accessibility"], source_language=body.source_language,
                       is_synthetic=True)
    db.add(r)
    verification.audit(db, "route", r.id, "contribution_saved", user.id, provider=body.speech_provider,
                       extractor=vc.extractor)
    db.commit()
    return route_view(db, r, user)


@app.get(f"{API}/contributions/{{route_id}}")
def get_contribution(route_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return route_view(db, get_route(db, route_id), user)


class PatchIn(BaseModel):
    extraction: dict


@app.patch(f"{API}/contributions/{{route_id}}")
def patch_contribution(route_id: str, body: PatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    if r.contributor_id != user.id:
        raise HTTPException(403, "Only the contributor can edit this contribution")
    if r.status not in ("draft", "awaiting_clarification", "awaiting_geographical_evidence"):
        raise HTTPException(409, "Route is already under verification; submit a report or new contribution instead.")
    vc = db.get(VoiceContribution, r.contribution_id)
    previous = vc.extraction
    ex = _clean_extraction(body.extraction)
    vc.extraction = ex
    r.reported_access = ex["reported_accessibility"]
    r.title = _title(ex)
    r.version += 1
    r.contributor_confirmed = False
    r.status = "awaiting_clarification" if ex["requires_clarification"] else "draft"
    verification.audit(db, "route", r.id, "edited", user.id, previous_version=r.version - 1, previous=previous)
    db.commit()
    return route_view(db, r, user)


@app.post(f"{API}/contributions/{{route_id}}/confirm")
def confirm_contribution(route_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    if r.contributor_id != user.id:
        raise HTTPException(403, "Only the contributor confirms their own extraction")
    ex = db.get(VoiceContribution, r.contribution_id).extraction
    if ex.get("requires_clarification"):
        raise HTTPException(409, "Answer the open clarification questions before confirming.")
    r.contributor_confirmed = True
    checks = r.checks or {}
    ready = checks.get("evidence_ok") and checks.get("junctions_ok") and checks.get("description_matches_trace")
    r.status = "pending_community_verification" if ready else "awaiting_geographical_evidence"
    verification.audit(db, "route", r.id, "contributor_confirmed", user.id)
    db.commit()
    return route_view(db, r, user)


class EvidenceIn(BaseModel):
    source: str = "simulated_fixture"  # simulated_fixture | device_gps
    fixture: str = "good"  # good | poor (galli walk) | diagonal | diagonal_poor | auto | auto_poor
    trace: list[dict] | None = None
    consent: bool = False


@app.post(f"{API}/contributions/{{route_id}}/gps-evidence")
def gps_evidence(route_id: str, body: EvidenceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    ex = db.get(VoiceContribution, r.contribution_id).extraction
    fixture = None
    if body.source == "simulated_fixture":
        fixture = body.fixture
        if fixture in ("auto", "auto_poor"):  # the walk that matches the description
            fixture = pick_fixture(ex)
            if body.fixture == "auto_poor":
                fixture = "poor" if fixture == "good" else "diagonal_poor"
        if fixture not in FIXTURES:
            raise HTTPException(422, f"Unknown simulated fixture '{body.fixture}'. Choose one of: auto, auto_poor, {', '.join(FIXTURES)}.")
        trace = simulated_trace(fixture)
    elif body.source == "device_gps" and body.trace:
        trace = [p for p in body.trace if {"lat", "lng"} <= set(p)]
    else:
        raise HTTPException(422, "Provide a device GPS trace or choose the labelled simulated fixture.")
    try:
        result = verification.submit_gps_evidence(db, r, ex, trace, body.source, body.consent, user.id)
    except verification.VerificationError as e:
        raise HTTPException(e.status, str(e))
    result["fixture"] = fixture
    return {"result": result, "route": route_view(db, r, user)}


def pick_fixture(ex: dict) -> str:
    """Choose the simulated walk that matches what was described. A galli, a left/right turn or Chhota Chowk
    means the galli walk; a straight description or a "tirchi" road means the slanted-lane walk."""
    cps = ex.get("checkpoints", [])
    galli = any(c.get("road_type") == "gali" or c.get("action") in ("turn_left", "turn_right")
                or c.get("landmark_id") == "lm_chhota_chowk" for c in cps)
    if ex.get("road_label") == extraction.DIAGONAL_LABEL or not galli:
        return "diagonal"
    return "good"


@app.get(f"{API}/users/me/contributions")
def my_contributions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CommunityRoute).where(CommunityRoute.contributor_id == user.id)
                      .order_by(CommunityRoute.created_at.desc()))
    return [{"id": r.id, "title": r.title, "status": r.status, "version": r.version, "created_at": r.created_at,
             "verified_modes": r.verified_modes} for r in rows]


# ------------------------------------------------------------------ landmarks
@app.get(f"{API}/landmarks/search")
def landmark_search(q: str, db: Session = Depends(get_db)):
    idx = LandmarkIndex(db)
    hits = idx.resolve_name(q)
    if not hits:
        for m in idx.find_mentions(q):
            if m.kind == "ambiguous":
                return {"query": q, "ambiguous": True, "results": m.candidates}
    return {"query": q, "ambiguous": len(hits) > 1, "results": [idx.describe(h) for h in hits]}


@app.get(f"{API}/landmarks/{{landmark_id}}")
def landmark_get(landmark_id: str, db: Session = Depends(get_db)):
    lm = db.get(Landmark, landmark_id)
    if not lm:
        raise HTTPException(404, "Landmark not found")
    return LandmarkIndex.describe(lm)


# ------------------------------------------------------------------ route discovery
class SearchIn(BaseModel):
    destination_landmark_id: str
    origin_landmark_id: str | None = None
    origin_lat: float | None = None
    origin_lng: float | None = None
    travel_mode: str = "walking"


@app.post(f"{API}/routes/search")
def route_search(body: SearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.origin_landmark_id:
        origin = landmark_node(db, body.origin_landmark_id)
    elif body.origin_lat is not None and body.origin_lng is not None:
        n, d = routing.nearest_node(db, body.origin_lat, body.origin_lng)
        if not n:
            raise HTTPException(422, f"You are {round(d)} m from the nearest pilot junction; the pilot area does not cover your location.")
        origin = n.id
    else:
        raise HTTPException(422, "Origin is required (landmark or location).")
    dest = landmark_node(db, body.destination_landmark_id)
    try:
        result = routing.compare(db, origin, dest, body.travel_mode)
    except ValueError as e:
        raise HTTPException(422, str(e))
    plan = RoutePlan(id=new_id("plan"), user_id=user.id, request=body.model_dump(), result=result)
    db.add(plan)
    db.commit()
    return {"plan_id": plan.id, **result, "synthetic_notice": SYNTHETIC_NOTICE}


@app.post(f"{API}/routes/compare")
def route_compare(body: SearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return route_search(body, user, db)


@app.get(f"{API}/routes/nearby")
def nearby(lat: float = ORIGIN[0], lng: float = ORIGIN[1], radius_m: float = 2000, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """Verified community connections near a point. Uses PostGIS ST_DWithin when running on PostgreSQL."""
    if is_postgres():
        rows = db.execute(text(
            "SELECT DISTINCT route_id FROM road_segments WHERE source_type='community' AND status='active' AND "
            "ST_DWithin(ST_SetSRID(ST_GeomFromGeoJSON(json_build_object('type','LineString','coordinates',geometry)::text),4326)::geography,"
            " ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography, :r)"), {"lat": lat, "lng": lng, "r": radius_m}).scalars()
        ids = set(rows)
        method = "postgis_st_dwithin"
    else:
        ids = {s.route_id for s in db.scalars(select(Segment).where(Segment.source_type == "community", Segment.status == "active"))
               if project_on_polyline(lng, lat, s.geometry)[0] <= radius_m}
        method = "python_haversine"
    routes = [route_view(db, db.get(CommunityRoute, i), user) for i in ids if i]
    return {"method": method, "routes": routes}


@app.get(f"{API}/routes/community")
def community_routes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """All community routes with their lifecycle status (for Explore and the verification queue)."""
    rows = db.scalars(select(CommunityRoute).order_by(CommunityRoute.created_at.desc()))
    return [route_view(db, r, user) for r in rows]


@app.get(f"{API}/routes/{{route_id}}")
def route_get(route_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return route_view(db, get_route(db, route_id), user)


@app.get(f"{API}/routes/{{route_id}}/checkpoints")
def route_checkpoints(route_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return route_view(db, get_route(db, route_id), user)["checkpoints"]


@app.get(f"{API}/routes/{{route_id}}/geometry")
def route_geometry(route_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [c["geometry"] for c in route_view(db, get_route(db, route_id), user)["new_connections"]]


class NarrateIn(BaseModel):
    plan_id: str | None = None
    option: str = "hybrid"
    route_id: str | None = None
    language: str = "en"


@app.post(f"{API}/routes/narrate")
def narrate(body: NarrateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.plan_id:
        plan = db.get(RoutePlan, body.plan_id)
        if not plan:
            raise HTTPException(404, "Plan not found")
        res = plan.result[body.option if body.option in ("hybrid", "base_only") else "hybrid"]
        if not res.get("found"):
            raise HTTPException(409, res.get("reason", "No route"))
        modes = [plan.result["travel_mode"]]
        return narration.narrate(res["checkpoints"], body.language, verified_modes=modes)
    if body.route_id:
        r = get_route(db, body.route_id)
        view = route_view(db, r, user)
        cps = [{"sequence": c["sequence"], "landmark": c["name"], "action": c["maneuver_type"]} for c in view["checkpoints"]]
        excluded = [m for m in routing.MODES if m not in r.verified_modes]
        return narration.narrate(cps, body.language, verified_modes=r.verified_modes, excluded_modes=excluded)
    raise HTTPException(422, "plan_id or route_id required")


# ------------------------------------------------------------------ navigation
class NavStartIn(BaseModel):
    plan_id: str
    option: str = "hybrid"
    language: str = "en"


class LocationIn(BaseModel):
    lat: float
    lng: float
    accuracy_m: float | None = None
    language: str | None = None


def _nav(db: Session, sid: str, user: User) -> NavigationSession:
    s = db.get(NavigationSession, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Navigation session not found")
    return s


@app.post(f"{API}/navigation/start")
def nav_start(body: NavStartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    plan = db.get(RoutePlan, body.plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    res = plan.result.get(body.option)
    if not res or not res.get("found"):
        raise HTTPException(409, "That option has no route to navigate.")
    route = {"geometry": res["geometry"], "checkpoints": res["checkpoints"], "destination_node": res["node_path"][-1]}
    state = navigation.initial_state(route)
    s = NavigationSession(id=new_id("nav"), user_id=user.id, plan_id=plan.id, option=body.option,
                          travel_mode=plan.result["travel_mode"], route=route, state={**state, "language": body.language})
    db.add(s)
    db.commit()
    return {"session_id": s.id, "route": route, "view": navigation.view(route, state, body.language)}


@app.post(f"{API}/navigation/{{sid}}/location")
def nav_location(sid: str, body: LocationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _nav(db, sid, user)
    lang = body.language or s.state.get("language", "en")
    new = navigation.update(s.route, s.state, body.lat, body.lng, body.accuracy_m, lang)
    new["language"] = lang
    s.state = new
    if new["status"] == "arrived":
        s.session_status = "arrived"
    db.commit()
    return navigation.view(s.route, new, lang)


@app.get(f"{API}/navigation/{{sid}}/simulated-trace")
def nav_sim(sid: str, scenario: str = "normal", user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _nav(db, sid, user)
    return {"label": "SIMULATED movement generated along the planned route for testing; not real GPS",
            "scenario": scenario, "points": navigation.simulated_trace(s.route, scenario)}


@app.post(f"{API}/navigation/{{sid}}/reroute")
def nav_reroute(sid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _nav(db, sid, user)
    fix = s.state.get("last_fix")
    if not fix:
        raise HTTPException(409, "No position yet.")
    n, d = routing.nearest_node(db, fix["lat"], fix["lng"], max_m=200)
    if not n:
        return {"rerouted": False, "reason": "No verified junction near your position. Please return to the route."}
    res = routing.shortest_path(db, n.id, s.route["destination_node"], s.travel_mode, include_community=True)
    if not res.get("found"):
        return {"rerouted": False, "reason": res.get("reason")}
    route = {"geometry": res["geometry"], "checkpoints": res["checkpoints"], "destination_node": res["node_path"][-1]}
    lang = s.state.get("language", "en")
    state = {**navigation.initial_state(route), "language": lang}
    s.route, s.state = route, state
    db.commit()
    return {"rerouted": True, "from_junction": n.id, "distance_to_junction_m": round(d), "route": route,
            "view": navigation.view(route, state, lang)}


class CompleteIn(BaseModel):
    arrived_confirmed: bool = True
    feedback: str = ""


@app.post(f"{API}/navigation/{{sid}}/complete")
def nav_complete(sid: str, body: CompleteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _nav(db, sid, user)
    s.session_status = "completed" if body.arrived_confirmed else "not_arrived"
    s.completed_at = datetime.now(timezone.utc)
    s.state = {**s.state, "status": "completed", "feedback": body.feedback}
    db.commit()
    return {"session_id": s.id, "status": s.session_status}


@app.post(f"{API}/navigation/{{sid}}/stop")
def nav_stop(sid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _nav(db, sid, user)
    s.session_status = "stopped"
    s.state = {**s.state, "status": "stopped"}
    db.commit()
    return {"session_id": s.id, "status": "stopped"}


# ------------------------------------------------------------------ verification
class ConfirmIn(BaseModel):
    route_id: str
    geometry_correct: bool | None = None
    public_access: bool | None = None
    accessibility: dict[str, str] = Field(default_factory=dict)
    evidence_type: str = "on_site_visit"
    condition: str = ""


class ReportIn(BaseModel):
    route_id: str | None = None
    segment_id: str | None = None
    report_type: str
    description: str = ""


@app.post(f"{API}/verification/confirm")
def verify_confirm(body: ConfirmIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_route(db, body.route_id)
    try:
        decision = verification.confirm(db, r, user.id, body.model_dump())
    except verification.VerificationError as e:
        raise HTTPException(e.status, str(e))
    return {"decision": decision, "route": route_view(db, r, user)}


@app.post(f"{API}/verification/report-conflict")
def verify_report(body: ReportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_route(db, body.route_id) if body.route_id else None
    try:
        out = verification.report(db, r, body.segment_id, user.id, body.report_type, body.description)
    except verification.VerificationError as e:
        raise HTTPException(e.status, str(e))
    return {**out, "route": route_view(db, r, user) if r else None}


@app.get(f"{API}/verification/{{route_id}}/status")
def verify_status(route_id: str, db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    return {"route_id": r.id, "status": r.status, **verification.evaluate(db, r)}


# ------------------------------------------------------------------ informal transport
class TransportIn(BaseModel):
    text: str
    parsed: dict | None = None
    speech_provider: str = "typed_text"
    source_language: str = "hi"


class TransportSearchIn(BaseModel):
    origin_landmark_id: str
    destination_landmark_id: str


class FareIn(BaseModel):
    exists: bool = True
    fare: float | None = None


def service_view(s: TransportService) -> dict:
    return {"id": s.id, "type": s.transportation_type, "name": s.name, "stops": s.stops,
            "fare": transport.reconcile_fares(s.reported_fares), "operating_window": s.operating_window,
            "reported_wait_minutes": s.reported_wait_minutes, "status": s.verification_status,
            "unresolved_stops": s.unresolved, "is_synthetic": s.is_synthetic, "booking": "none: information only"}


@app.post(f"{API}/transport/parse")
def transport_parse(body: TransportIn, db: Session = Depends(get_db)):
    return transport.parse_transport(body.text, LandmarkIndex(db))


@app.post(f"{API}/transport/contribute")
def transport_contribute(body: TransportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    parsed = transport.parse_transport(body.text, LandmarkIndex(db))
    if len(parsed["stops"]) < 2 or not parsed["transportation_type"]:
        raise HTTPException(422, {"message": "Need a vehicle type and at least two stops.", "parsed": parsed})
    vc = VoiceContribution(id=new_id("vc"), contributor_id=user.id, kind="transport", transcription=body.text,
                           source_language=body.source_language, speech_provider=body.speech_provider,
                           detected_languages=parsed["detected_languages"], extraction=parsed, extractor="rule_based")
    db.add(vc)
    svc = transport.save_service(db, user.id, parsed, vc.id)
    return {"parsed": parsed, "service": service_view(svc)}


@app.get(f"{API}/transport/services")
def transport_services(db: Session = Depends(get_db)):
    return [service_view(s) for s in db.scalars(select(TransportService))]


@app.get(f"{API}/transport/services/{{sid}}")
def transport_service(sid: str, db: Session = Depends(get_db)):
    s = db.get(TransportService, sid)
    if not s:
        raise HTTPException(404, "Service not found")
    return service_view(s)


@app.post(f"{API}/transport/services/{{sid}}/confirm-fare")
def transport_confirm(sid: str, body: FareIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(TransportService, sid)
    if not s:
        raise HTTPException(404, "Service not found")
    try:
        out = transport.confirm_service(db, s, user.id, body.exists, body.fare)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {**out, "service": service_view(s)}


@app.post(f"{API}/transport/search")
def transport_search(body: TransportSearchIn, db: Session = Depends(get_db)):
    o, d = landmark_node(db, body.origin_landmark_id), landmark_node(db, body.destination_landmark_id)
    walk_only = routing.shortest_path(db, o, d, "walking", include_community=True)
    return {"journey": transport.plan_journey(db, o, d),
            "walking_only": {k: walk_only.get(k) for k in ("found", "distance_m", "estimated_minutes", "geometry")},
            "synthetic_notice": SYNTHETIC_NOTICE}


@app.get(f"{API}/transport/nearby-stops")
def nearby_stops(lat: float = ORIGIN[0], lng: float = ORIGIN[1], db: Session = Depends(get_db)):
    nodes = {n.id: n for n in db.scalars(select(Node))}
    out = []
    for s in db.scalars(select(TransportService)):
        for st in s.stops:
            n = nodes.get(st.get("node_id") or "")
            if n:
                out.append({"stop": st["name"], "service": s.name, "status": s.verification_status,
                            "distance_m": round(haversine(lat, lng, n.lat, n.lng))})
    return sorted(out, key=lambda x: x["distance_m"])


# ------------------------------------------------------------------ admin
class ReviewIn(BaseModel):
    decision: str  # restore | reject | archive
    reason: str = ""


@app.get(f"{API}/admin/moderation/queue")
def moderation_queue(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    routes = [route_view(db, r, admin) for r in db.scalars(select(CommunityRoute))
              if r.status in ("disputed", "under_moderation", "temporarily_unavailable")]
    reports = [{"id": r.id, "route_id": r.route_id, "type": r.report_type, "description": r.description,
                "reporter": r.reporter_id, "status": r.moderation_status, "created_at": r.created_at}
               for r in db.scalars(select(RouteReport).order_by(RouteReport.created_at.desc()))]
    return {"routes": routes, "reports": reports}


@app.post(f"{API}/admin/routes/{{route_id}}/suspend")
def admin_suspend(route_id: str, body: ReviewIn | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    verification.suspend(db, r, admin.id, (body.reason if body else "") or "admin decision")
    return route_view(db, r, admin)


@app.post(f"{API}/admin/routes/{{route_id}}/review")
def admin_review(route_id: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = get_route(db, route_id)
    if body.decision == "restore":
        verification.restore(db, r, admin.id, body.reason)
    elif body.decision in ("reject", "archive"):
        r.status = "rejected" if body.decision == "reject" else "archived"
        for s in db.scalars(select(Segment).where(Segment.route_id == r.id)):
            s.status = "rejected"
        verification.audit(db, "route", r.id, body.decision, admin.id, reason=body.reason)
        db.commit()
    else:
        raise HTTPException(422, "decision must be restore, reject or archive")
    return route_view(db, r, admin)


@app.get(f"{API}/admin/audit")
def admin_audit(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [{"entity": a.entity, "entity_id": a.entity_id, "action": a.action, "actor": a.actor, "detail": a.detail,
             "at": a.created_at} for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(200))]


@app.post(f"{API}/admin/reset-demo")
def reset_demo(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Drop everything and reload the demo fixture (demo convenience)."""
    db.rollback()  # release this request's own table locks, or DROP waits on itself in PostgreSQL
    db.close()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    return {"reset": True}
