"""SYNTHETIC PILOT FIXTURE. Not real geography, not travel guidance.

A small invented neighbourhood placed near Mani Majra, Chandigarh so the map has context.
Lines do NOT follow real streets. Every row created here carries is_synthetic=True and the
UI labels it. It exists to prove the graph-mutation scenario of PRD section 16:

* a longer base-only route from Shiv Mandir to Main Market (south loop, 820 m),
* a missing public galli (Sharma Medical Store -> Chhota Chowk) that is NOT in the base
  graph and must be contributed, evidenced and verified before it routes,
* a second missing road, a diagonal "tirchi sadak" from Sharma Medical Store to Main Market, that
  every vehicle can use once verified (simulated_diagonal_trace),
* a car-eligible alternative (the base loops), a one-way segment and a private gated road
  that must never be used.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .geo import LocalFrame, polyline_length
from .models import Landmark, LandmarkAlias, Node, Segment, TransportService, User
from .text import normalize

ORIGIN = (30.7160, 76.8420)  # lat, lng reference of the synthetic frame
FRAME = LocalFrame(*ORIGIN)
ALL = ["walking", "bicycle", "motorbike", "car"]

# id: (x metres east, y metres north)
NODES = {
    "n_mandir": (0, 0),
    "n_sharma": (100, 0),
    "n_chowk": (100, 120),
    "n_market": (400, 120),
    "n_north_w": (0, 350),
    "n_hanuman": (400, 350),
    "n_south_w": (0, -150),
    "n_mandi": (400, -150),
    "n_gate": (200, -60),
    "n_busstand": (1200, 120),
    "n_east": (1600, 120),
    "n_station": (1600, -600),
}

# (id, from, to, name, modes, one_way, access)
SEGMENTS = [
    ("s_mandir_lane", "n_mandir", "n_sharma", "Mandir Lane", ALL, False, "public"),
    ("s_market_road", "n_chowk", "n_market", "Market Road", ALL, False, "public"),
    ("s_gurdwara_w", "n_mandir", "n_north_w", "Gurdwara Road (west)", ALL, False, "public"),
    ("s_gurdwara_n", "n_north_w", "n_hanuman", "Gurdwara Road", ALL, False, "public"),
    ("s_hanuman_market", "n_hanuman", "n_market", "Hanuman Mandir Road", ALL, False, "public"),
    ("s_railway_w", "n_mandir", "n_south_w", "Railway Road (west)", ALL, False, "public"),
    ("s_railway", "n_south_w", "n_mandi", "Railway Road", ALL, False, "public"),
    ("s_mandi_market", "n_mandi", "n_market", "Mandi Road (one-way north)", ALL, True, "public"),
    ("s_gate_1", "n_mandir", "n_gate", "Green Enclave internal road (private, gated)", ALL, False, "private"),
    ("s_gate_2", "n_gate", "n_market", "Green Enclave internal road (private, gated)", ALL, False, "private"),
    ("s_market_east", "n_market", "n_busstand", "Bus Stand Road", ALL, False, "public"),
    ("s_east", "n_busstand", "n_east", "Industrial Area Road", ALL, False, "public"),
    ("s_station", "n_east", "n_station", "Station Road", ALL, False, "public"),
]

# id, canonical name, type, node, aliases [(alias, lang)]
LANDMARKS = [
    ("lm_shiv_mandir", "Shiv Mandir", "temple", "n_mandir",
     [("shiv mandir", "hi"), ("shiv temple", "en"), ("शिव मंदिर", "hi"), ("ਸ਼ਿਵ ਮੰਦਰ", "pa")]),
    ("lm_hanuman_mandir", "Hanuman Mandir", "temple", "n_hanuman",
     [("hanuman mandir", "hi"), ("hanuman temple", "en"), ("हनुमान मंदिर", "hi"), ("ਹਨੂਮਾਨ ਮੰਦਰ", "pa")]),
    ("lm_sharma_medical", "Sharma Medical Store", "shop", "n_sharma",
     [("sharma medical store", "hi"), ("sharma medical", "hi"), ("sharma chemist", "en"),
      ("शर्मा मेडिकल", "hi"), ("ਸ਼ਰਮਾ ਮੈਡੀਕਲ", "pa")]),
    ("lm_chhota_chowk", "Chhota Chowk", "chowk", "n_chowk",
     [("chhota chowk", "hi"), ("chota chowk", "hi"), ("छोटा चौक", "hi"), ("ਛੋਟਾ ਚੌਕ", "pa")]),
    ("lm_main_market", "Main Market", "market", "n_market",
     [("main market", "en"), ("market", "en"), ("bazaar", "hi"), ("bazar", "hi"), ("मार्केट", "hi"),
      ("बाज़ार", "hi"), ("बाजार", "hi"), ("ਮਾਰਕੀਟ", "pa"), ("ਬਾਜ਼ਾਰ", "pa")]),
    ("lm_sabzi_mandi", "Sabzi Mandi", "market", "n_mandi",
     [("sabzi mandi", "hi"), ("sabji mandi", "hi"), ("vegetable market", "en"), ("सब्ज़ी मंडी", "hi"),
      ("ਸਬਜ਼ੀ ਮੰਡੀ", "pa")]),
    ("lm_bus_stand", "Purana Bus Stand", "bus_stand", "n_busstand",
     [("purana bus stand", "hi"), ("bus stand", "en"), ("bus adda", "hi"), ("old bus stand", "en"),
      ("पुराना बस स्टैंड", "hi"), ("बस अड्डा", "hi"), ("ਬੱਸ ਅੱਡਾ", "pa")]),
    ("lm_station", "Railway Station", "station", "n_station",
     [("railway station", "en"), ("station", "en"), ("rail station", "en"), ("रेलवे स्टेशन", "hi"),
      ("स्टेशन", "hi"), ("ਰੇਲਵੇ ਸਟੇਸ਼ਨ", "pa")]),
]

USERS = [
    ("u_priya", "Priya (contributor)", "contributor", "hi", "walking"),
    ("u_arjun", "Arjun (verifier)", "verifier", "pa", "motorbike"),
    ("u_simran", "Simran (verifier)", "verifier", "pa", "bicycle"),
    ("u_rahul", "Rahul (traveller)", "traveller", "en", "walking"),
    ("u_admin", "Meera (admin)", "admin", "en", "car"),
]


def node_lnglat(node_id: str) -> list[float]:
    return list(FRAME.to_lnglat(*NODES[node_id]))


def xy_to_lnglat(x: float, y: float) -> list[float]:
    return list(FRAME.to_lnglat(x, y))


def seed(db: Session) -> bool:
    if db.scalar(select(User).limit(1)) is not None:
        return False
    for uid, name, role, lang, mode in USERS:
        db.add(User(id=uid, display_name=name, role=role, preferred_language=lang, preferred_travel_mode=mode))
    lm_by_node = {lm[3]: lm[0] for lm in LANDMARKS}
    for nid in NODES:
        lng, lat = node_lnglat(nid)
        db.add(Node(id=nid, lat=lat, lng=lng, source_type="base", landmark_id=lm_by_node.get(nid)))
    for sid, a, b, name, modes, one_way, access in SEGMENTS:
        coords = [node_lnglat(a), node_lnglat(b)]
        db.add(Segment(id=sid, source_node_id=a, target_node_id=b, name=name, geometry=coords,
                       distance_m=round(polyline_length(coords), 1), source_type="base",
                       public_access=access, verified_modes=list(modes), one_way=one_way,
                       surface="paved", status="active"))
    for lid, name, ltype, nid, aliases in LANDMARKS:
        lng, lat = node_lnglat(nid)
        db.add(Landmark(id=lid, canonical_name=name, landmark_type=ltype, lat=lat, lng=lng, node_id=nid,
                        locality="Synthetic Pilot Ward (near Mani Majra, Chandigarh)"))
        for alias, lang in aliases + [(name, "en")]:
            db.add(LandmarkAlias(landmark_id=lid, alias_name=alias, language=lang, normalized_name=normalize(alias)))
    db.add(TransportService(
        id="ts_auto_station", contributor_id="u_arjun", transportation_type="shared_auto",
        name="Shared auto: Main Market - Purana Bus Stand - Railway Station",
        stops=[{"seq": 1, "name": "Main Market", "landmark_id": "lm_main_market", "node_id": "n_market"},
               {"seq": 2, "name": "Purana Bus Stand", "landmark_id": "lm_bus_stand", "node_id": "n_busstand"},
               {"seq": 3, "name": "Railway Station", "landmark_id": "lm_station", "node_id": "n_station"}],
        reported_fares=[{"amount": 15, "source": "u_arjun", "at": "2026-11-20"},
                        {"amount": 20, "source": "u_simran", "at": "2026-11-24"},
                        {"amount": 15, "source": "u_priya", "at": "2026-11-27"}],
        operating_window="07:00-21:00 (reported)", reported_wait_minutes=8,
        verification_status="verified_active", is_synthetic=True))
    db.commit()
    return True


JITTER = [1.5, -1.0, 0.5, -2.0, 1.0, 0.0, -0.5, 2.0, -1.5, 0.8]


def _as_trace(pts: list[tuple[float, float]], quality: str) -> list[dict]:
    """Turn local (x, y) metres into phone-like fixes. Small deterministic jitter imitates GPS noise.
    quality='poor' returns a sparse, low-accuracy trace that must be rejected."""
    out = []
    for i, (x, y) in enumerate(pts):
        j = JITTER[i % len(JITTER)]
        lng, lat = FRAME.to_lnglat(x + j, y - j / 2)
        out.append({"lng": lng, "lat": lat, "accuracy_m": 6 + abs(j), "t": i * 8})
    if quality == "poor":
        out = [dict(p, accuracy_m=65.0) for p in out[::6]]
    return out


def simulated_galli_trace(quality: str = "good") -> list[dict]:
    """LABELLED SIMULATED FIXTURE: a pedestrian walk Shiv Mandir -> Sharma Medical -> galli -> Chhota Chowk
    -> Main Market, as a phone would record it."""
    pts: list[tuple[float, float]] = []
    pts += [(x, 0) for x in range(0, 101, 10)]           # Mandir Lane, heading east
    pts += [(100, y) for y in range(10, 121, 10)]        # the missing galli, heading north
    pts += [(x, 120) for x in range(110, 401, 15)]       # Market Road, heading east
    return _as_trace(pts, quality)


# Control points of the missing diagonal road (a cubic curve) from Sharma Medical Store to Main Market.
DIAGONAL_CURVE = [(100, 0), (170, 60), (315, 88), (400, 120)]


def _cubic(p: list[tuple[float, float]], t: float) -> tuple[float, float]:
    u = 1 - t
    return tuple(u ** 3 * p[0][i] + 3 * u * u * t * p[1][i] + 3 * u * t * t * p[2][i] + t ** 3 * p[3][i]
                 for i in range(2))


def simulated_diagonal_trace(quality: str = "good") -> list[dict]:
    """LABELLED SIMULATED FIXTURE: a walk Shiv Mandir -> Sharma Medical -> the missing diagonal road
    ("tirchi sadak") curving north-east -> Main Market. About 325 m of new road, joining the network at
    Sharma Medical Store and merging into Market Road just before Main Market."""
    pts: list[tuple[float, float]] = [(x, 0) for x in range(0, 101, 10)]   # Mandir Lane, heading east
    pts += [_cubic(DIAGONAL_CURVE, i / 32) for i in range(1, 33)]         # the diagonal, about 10 m apart
    return _as_trace(pts, quality)


# Named simulated GPS fixtures. "good"/"poor" keep their original meaning (the galli walk).
FIXTURES = {
    "good": lambda: simulated_galli_trace("good"),
    "poor": lambda: simulated_galli_trace("poor"),
    "galli": lambda: simulated_galli_trace("good"),
    "diagonal": lambda: simulated_diagonal_trace("good"),
    "diagonal_poor": lambda: simulated_diagonal_trace("poor"),
}


def simulated_trace(fixture: str) -> list[dict]:
    if fixture not in FIXTURES:
        raise KeyError(fixture)
    return FIXTURES[fixture]()
