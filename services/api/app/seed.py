"""DEMO FIXTURE ON REAL STREET GEOMETRY. The streets are real, the story on top of them is simulated.

Every base road below is a real OpenStreetMap street near Mani Majra, Chandigarh, read from
data/osm_manimajra.json (fetched once from the Overpass API and committed, so the app needs no
network and no keys; (c) OpenStreetMap contributors, ODbL). Lines on the map therefore follow
the streets on the basemap.

What is simulated, and labelled as such in the UI:
* the base graph is a deliberately incomplete subset of OSM: a few real lanes are held back
  (HELD_BACK) so the demo can show them being contributed by voice and GPS, the way lanes that
  maps miss would be. Held-back lanes are real streets, so a contributed lane never invents a road;
* landmark names (Shiv Mandir, Sharma Medical Store, Main Market...) are invented and pinned to
  real junctions. They do not describe real businesses or temples there;
* access rules reported for the contributed lanes ("bike yes, car no"), fares, timings and the
  GPS walks are simulated. Real OSM attributes kept as-is: one-way flags and access=private.

Demo stories (distances are computed from the geometry by tests/test_demo_geometry.py):
1. Galli: Shiv Mandir -> Main Market. Base roads only go round the block (about 420 m). The
   contributed galli (Sharma Medical Store -> Chhota Chowk) makes it about 250 m for walk, cycle
   and motorbike; cars are never routed through it.
2. Tirchi Sadak: Sabzi Mandi -> Hanuman Mandir. Base roads loop north-west (about 720 m). The
   contributed slanted road from Gupta Dairy makes it about 330 m for every vehicle.
"""
import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .geo import LocalFrame, polyline_length
from .models import Landmark, LandmarkAlias, Node, Segment, TransportService, User
from .text import normalize

DATA_FILE = Path(__file__).parent / "data" / "osm_manimajra.json"
ALL = ["walking", "bicycle", "motorbike", "car"]
LOCALITY = "Simulated pilot ward on real OSM streets (near Mani Majra, Chandigarh)"

# Private service lanes that dead-end inside a housing block; dropped so they do not split the
# slanted lane used in story 2. Every other fetched way is kept.
DROPPED_WAYS = {1280154688, 1280154689}

# Real OSM lanes held back from the base graph. They are the "missing" connections of the demo:
# the cross lanes of the block between the two parallel lanes, and the slanted lane (OSM way
# 130257429). Way 130257411 is only held back between the two parallel lanes.
CROSS_LANES = [130257207, 130257239, 130257300, 130257255, 130257257, 130257305, 130257242]
GALLI_WAY = 130257257
TIRCHI_WAY = 130257429
HELD_BACK_WAYS = set(CROSS_LANES) | {TIRCHI_WAY}
HELD_BACK_PIECES = {(130257411, (76.843748, 30.714853), (76.842861, 30.715045))}

# Landmark nodes pinned to real junctions (lng, lat). Names are invented.
NAMED_NODES = {
    "n_mandir": (76.84302, 30.715526),     # west lane, 3rd cross lane from the north
    "n_sharma": (76.842738, 30.714672),    # west lane at the galli
    "n_chowk": (76.843625, 30.714476),     # east lane at the galli
    "n_market": (76.843443, 30.71392),     # east lane, one block further south
    "n_hanuman": (76.843451, 30.713159),   # main road junction at the north-east end of the slanted lane
    "n_dairy": (76.841803, 30.711777),     # south-west end of the slanted lane
    "n_mandi": (76.842422, 30.710944),     # south end of the lane leading to the slanted lane
    "n_busstand": (76.846005, 30.717451),  # main road, north-east of the blocks
    "n_station": (76.854697, 30.710794),   # far east end of Madhya Marg
}

ROAD_NAMES = {"tertiary": "Main road", "secondary": "Arterial road", "residential": "Residential lane",
              "service": "Service lane", "living_street": "Galli (living street)"}
# Descriptive names for the lanes the demo talks about. They are descriptions, not official names.
WAY_NAMES = {130257190: "West lane", 1415880110: "East lane", 675919536: "East lane", 130257477: "Lane to Sabzi Mandi",
             391158534: "Main road (south)", 130257411: "Cross lane", 130257507: "Main road (east)"}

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
    ("lm_gupta_dairy", "Gupta Dairy", "shop", "n_dairy",
     [("gupta dairy", "hi"), ("gupta doodh dairy", "hi"), ("dairy", "en"), ("गुप्ता डेयरी", "hi"),
      ("ਗੁਪਤਾ ਡੇਅਰੀ", "pa")]),
    ("lm_sabzi_mandi", "Sabzi Mandi", "market", "n_mandi",
     [("sabzi mandi", "hi"), ("sabji mandi", "hi"), ("vegetable market", "en"), ("सब्ज़ी मंडी", "hi"),
      ("ਸਬਜ਼ੀ ਮੰਡੀ", "pa")]),
    ("lm_bus_stand", "Purana Bus Stand", "bus_stand", "n_busstand",
     [("purana bus stand", "hi"), ("bus stand", "en"), ("bus adda", "hi"), ("old bus stand", "en"),
      ("पुराना बस स्टैंड", "hi"), ("बस अड्डा", "hi"), ("ਬੱਸ ਅੱਡਾ", "pa")]),
    ("lm_station", "Madhya Marg Stop", "bus_stand", "n_station",
     [("madhya marg stop", "en"), ("madhya marg", "en"), ("madhya marg stand", "hi"), ("मध्य मार्ग", "hi"),
      ("ਮੱਧ ਮਾਰਗ", "pa")]),
]

USERS = [
    ("u_priya", "Priya (contributor)", "contributor", "hi", "walking"),
    ("u_arjun", "Arjun (verifier)", "verifier", "pa", "motorbike"),
    ("u_simran", "Simran (verifier)", "verifier", "pa", "bicycle"),
    ("u_rahul", "Rahul (traveller)", "traveller", "en", "walking"),
    ("u_admin", "Meera (admin)", "admin", "en", "car"),
]

ORIGIN = (30.7140, 76.8428)  # lat, lng: map centre of the demo area
FRAME = LocalFrame(*ORIGIN)


# ------------------------------------------------------------------ OSM network
@lru_cache(maxsize=1)
def osm_ways() -> tuple:
    doc = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return tuple(w for w in doc["ways"] if w[0] not in DROPPED_WAYS)


def _pt(p) -> tuple[float, float]:
    return (round(p[0], 6), round(p[1], 6))


@lru_cache(maxsize=1)
def network() -> dict:
    """Split every OSM way at shared vertices (junctions) and way ends. Returns nodes and edges.
    Junctions are found over ALL kept ways, held-back lanes included, so a contributed lane always
    meets an existing node of the base graph."""
    uses: dict[tuple, int] = {}
    for w in osm_ways():
        g = [_pt(p) for p in w[5]]
        for i, p in enumerate(g):
            uses[p] = uses.get(p, 0) + (2 if i in (0, len(g) - 1) else 1)
    junctions = {p for p, n in uses.items() if n >= 2}
    named = {v: k for k, v in NAMED_NODES.items()}
    missing = set(named) - junctions
    if missing:
        raise RuntimeError(f"Named demo nodes are not OSM junctions: {missing}")
    ordered = sorted(junctions, key=lambda p: (p[1], p[0]))
    node_id = {p: named.get(p, f"j{i:03d}") for i, p in enumerate(ordered)}
    edges = []
    for wid, highway, name, oneway, access, geom in osm_ways():
        g = [_pt(p) for p in geom]
        cur, k = [g[0]], 0
        for p in g[1:]:
            cur.append(p)
            if p in junctions:
                held = wid in HELD_BACK_WAYS or any(wid == hw and {cur[0], cur[-1]} == {a, b}
                                                    for hw, a, b in HELD_BACK_PIECES)
                edges.append({"id": f"s{wid}_{k}", "way": wid, "from": node_id[cur[0]], "to": node_id[cur[-1]],
                              "geometry": [list(c) for c in cur], "highway": highway,
                              "name": name or WAY_NAMES.get(wid) or ROAD_NAMES.get(highway, "Road"),
                              "one_way": oneway in ("yes", "1", "true"),
                              "access": "private" if access in ("private", "no") else "public", "held_back": held})
                cur, k = [p], k + 1
    return {"nodes": {node_id[p]: p for p in ordered}, "edges": edges}


def node_lnglat(node_id: str) -> list[float]:
    return list(network()["nodes"][node_id])


def seed(db: Session) -> bool:
    if db.scalar(select(User).limit(1)) is not None:
        return False
    net = network()
    for uid, name, role, lang, mode in USERS:
        db.add(User(id=uid, display_name=name, role=role, preferred_language=lang, preferred_travel_mode=mode))
    lm_by_node = {lm[3]: lm[0] for lm in LANDMARKS}
    for nid, (lng, lat) in net["nodes"].items():
        db.add(Node(id=nid, lat=lat, lng=lng, source_type="base", landmark_id=lm_by_node.get(nid)))
    for e in net["edges"]:
        if e["held_back"]:
            continue
        db.add(Segment(id=e["id"], source_node_id=e["from"], target_node_id=e["to"], name=e["name"],
                       geometry=e["geometry"], distance_m=round(polyline_length(e["geometry"]), 1),
                       source_type="base", public_access=e["access"], verified_modes=list(ALL), one_way=e["one_way"],
                       surface="unknown", status="active"))
    for lid, name, ltype, nid, aliases in LANDMARKS:
        lng, lat = net["nodes"][nid]
        db.add(Landmark(id=lid, canonical_name=name, landmark_type=ltype, lat=lat, lng=lng, node_id=nid,
                        locality=LOCALITY))
        for alias, lang in aliases + [(name, "en")]:
            db.add(LandmarkAlias(landmark_id=lid, alias_name=alias, language=lang, normalized_name=normalize(alias)))
    db.add(TransportService(
        id="ts_auto_station", contributor_id="u_arjun", transportation_type="shared_auto",
        name="Shared auto: Main Market - Purana Bus Stand - Madhya Marg Stop",
        stops=[{"seq": 1, "name": "Main Market", "landmark_id": "lm_main_market", "node_id": "n_market"},
               {"seq": 2, "name": "Purana Bus Stand", "landmark_id": "lm_bus_stand", "node_id": "n_busstand"},
               {"seq": 3, "name": "Madhya Marg Stop", "landmark_id": "lm_station", "node_id": "n_station"}],
        reported_fares=[{"amount": 15, "source": "u_arjun", "at": "2026-11-20"},
                        {"amount": 20, "source": "u_simran", "at": "2026-11-24"},
                        {"amount": 15, "source": "u_priya", "at": "2026-11-27"}],
        operating_window="07:00-21:00 (reported)", reported_wait_minutes=8,
        verification_status="verified_active", is_synthetic=True))
    db.commit()
    return True


def is_current(db: Session) -> bool:
    """False when the database holds an older demo fixture (for example the earlier invented grid kept
    in a docker volume), so startup can reload it."""
    n = db.get(Node, "n_mandir")
    want = NAMED_NODES["n_mandir"]
    return n is not None and abs(n.lng - want[0]) < 1e-6 and abs(n.lat - want[1]) < 1e-6 \
        and db.get(Landmark, "lm_gupta_dairy") is not None


# ------------------------------------------------------------------ simulated GPS walks
JITTER = [1.5, -1.0, 0.5, -2.0, 1.0, 0.0, -0.5, 2.0, -1.5, 0.8]


def _edge_geometry(a: str, b: str, way: int | None = None) -> list[list[float]]:
    """Geometry of the OSM piece between two adjacent nodes, oriented a -> b (held-back pieces included)."""
    for e in network()["edges"]:
        if way is not None and e["way"] != way:
            continue
        if (e["from"], e["to"]) == (a, b):
            return e["geometry"]
        if (e["from"], e["to"]) == (b, a):
            return list(reversed(e["geometry"]))
    raise KeyError((a, b, way))


def _path(node_ids: list[str], ways: list[int | None]) -> list[list[float]]:
    coords: list[list[float]] = []
    for (a, b), w in zip(zip(node_ids, node_ids[1:]), ways):
        g = _edge_geometry(a, b, w)
        coords.extend(g if not coords else g[1:])
    return coords


def _resample(coords: list[list[float]], step_m: float = 9.0) -> list[tuple[float, float]]:
    """Local (x, y) metres every step_m along the real street geometry, like a phone fixing every few seconds."""
    pts = [FRAME.to_xy(*c) for c in coords]
    out = [pts[0]]
    carry = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        seg = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        d = step_m - carry
        while d <= seg:
            t = d / seg
            out.append((ax + t * (bx - ax), ay + t * (by - ay)))
            d += step_m
        carry = seg - (d - step_m)
    if out[-1] != pts[-1]:
        out.append(pts[-1])
    return out


def _as_trace(pts: list[tuple[float, float]], quality: str) -> list[dict]:
    """Phone-like fixes along the street. Small deterministic jitter imitates GPS noise.
    quality='poor' returns a sparse, low-accuracy trace that must be rejected."""
    out = []
    for i, (x, y) in enumerate(pts):
        j = JITTER[i % len(JITTER)]
        lng, lat = FRAME.to_lnglat(x + j, y - j / 2)
        out.append({"lng": lng, "lat": lat, "accuracy_m": 6 + abs(j), "t": i * 7})
    if quality == "poor":
        out = [dict(p, accuracy_m=65.0) for p in out[::6]]
    return out


def _between(lane_nodes: list[str], start: str, end: str) -> list[str]:
    i, j = lane_nodes.index(start), lane_nodes.index(end)
    return lane_nodes[i:j + 1] if i <= j else list(reversed(lane_nodes[j:i + 1]))


def lane_nodes(way: int) -> list[str]:
    """Node ids along one OSM way, in the way's own order."""
    es = [e for e in network()["edges"] if e["way"] == way]
    return [es[0]["from"]] + [e["to"] for e in es]


GALLI_STORY = ["n_mandir", "n_sharma", "n_chowk", "n_market"]
TIRCHI_STORY = ["n_mandi", "n_dairy", "n_hanuman"]


def galli_walk_coords() -> list[list[float]]:
    """Shiv Mandir south along the west lane -> Sharma Medical -> the held-back cross lane (the galli)
    -> Chhota Chowk -> south along the east lane -> Main Market. Every metre is a real OSM street."""
    west = _between(lane_nodes(130257190), "n_mandir", "n_sharma")
    east = _between(lane_nodes(1415880110), "n_chowk", "n_market")
    nodes = west + east
    ways = [130257190] * (len(west) - 1) + [GALLI_WAY] + [1415880110] * (len(east) - 1)
    return _path(nodes, ways)


def tirchi_walk_coords() -> list[list[float]]:
    """Sabzi Mandi north-west to Gupta Dairy, then the held-back slanted lane (OSM way 130257429)
    north-east to Hanuman Mandir."""
    return _path(TIRCHI_STORY, [130257477, TIRCHI_WAY])


def simulated_galli_trace(quality: str = "good") -> list[dict]:
    """LABELLED SIMULATED FIXTURE: a walk along real streets, as a phone would record it."""
    return _as_trace(_resample(galli_walk_coords()), quality)


def simulated_diagonal_trace(quality: str = "good") -> list[dict]:
    """LABELLED SIMULATED FIXTURE: a walk along the real slanted lane ("tirchi sadak")."""
    return _as_trace(_resample(tirchi_walk_coords()), quality)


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
