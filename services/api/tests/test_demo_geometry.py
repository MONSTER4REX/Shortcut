"""The demo map must follow real streets: every base segment and every simulated walk lies on OpenStreetMap
geometry from app/data/osm_manimajra.json, and the contributed lanes are real lanes held back from the base map."""
import json

from app import seed as S
from app.geo import polyline_length, project_on_polyline
from conftest import as_user
from test_graph_mutation import publish, search

R = as_user("u_rahul")


def _osm_vertices():
    doc = json.loads(S.DATA_FILE.read_text(encoding="utf-8"))
    assert doc["license"] == "ODbL 1.0" and "OpenStreetMap" in doc["attribution"]
    return {(round(p[0], 6), round(p[1], 6)) for w in doc["ways"] for p in w[5]}


def test_every_base_segment_is_osm_geometry(client):
    verts = _osm_vertices()
    net = S.network()
    base = [e for e in net["edges"] if not e["held_back"]]
    assert len(base) > 150
    for e in base:
        assert all(tuple(p) in verts for p in e["geometry"]), e["id"]
    held = {e["way"] for e in net["edges"] if e["held_back"]}
    assert held == set(S.CROSS_LANES) | {S.TIRCHI_WAY, 130257411}
    # the API serves exactly the base segments, each with real OSM geometry
    feats = client.get("/api/v1/map/network").json()["segments"]["features"]
    assert {f["properties"]["id"] for f in feats} == {e["id"] for e in base}
    assert all(tuple(p) in verts for f in feats for p in f["geometry"]["coordinates"])


def test_landmarks_sit_on_real_junctions():
    nodes = S.network()["nodes"]
    for nid, p in S.NAMED_NODES.items():
        assert nodes[nid] == p


def _max_offset(trace, coords):
    return max(project_on_polyline(p["lng"], p["lat"], coords)[0] for p in trace)


def test_simulated_walks_follow_the_streets():
    assert _max_offset(S.simulated_galli_trace(), S.galli_walk_coords()) < 4
    assert _max_offset(S.simulated_diagonal_trace(), S.tirchi_walk_coords()) < 4
    assert 230 < polyline_length(S.galli_walk_coords()) < 270
    assert 310 < polyline_length(S.tirchi_walk_coords()) < 350


def test_contributed_galli_is_the_real_lane(client):
    rid = publish(client)
    route = client.get(f"/api/v1/routes/{rid}", headers=as_user("u_priya")).json()
    [conn] = route["new_connections"]
    lane = next(e["geometry"] for e in S.network()["edges"] if e["way"] == S.GALLI_WAY)
    geom = conn["geometry"]["coordinates"]
    assert max(project_on_polyline(lng, lat, lane)[0] for lng, lat in geom) < 6


def test_demo_distances(client):
    walk = search(client, "walking")
    assert 380 < walk["base_only"]["distance_m"] < 430
    assert all(s["source_type"] == "base" for s in walk["base_only"]["segments"])
