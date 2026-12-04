"""Second demo contribution: a missing diagonal road ("tirchi sadak") from Sharma Medical Store to Main Market,
open to every vehicle. All geography is the labelled synthetic fixture."""
from conftest import as_user
from test_graph_mutation import publish, search

DIAGONAL = ("Shiv Mandir se seedha Sharma Medical tak jao, wahan se tirchi wali nayi sadak pakdo, "
            "seedha Main Market pahunch jaoge. Sab gaadiyan ja sakti hain.")
P, A, S, R = (as_user(u) for u in ("u_priya", "u_arjun", "u_simran", "u_rahul"))
ALL_ALLOWED = {"walking": "allowed", "bicycle": "allowed", "motorbike": "allowed", "car": "allowed"}


def contribute_diagonal(c, fixture="auto"):
    ex = c.post("/api/v1/ai/extract-route", json={"text": DIAGONAL}).json()
    assert not ex["requires_clarification"] and ex["clarification_questions"] == []
    assert [(cp["landmark"], cp["action"]) for cp in ex["checkpoints"]] == [
        ("Shiv Mandir", "start"), ("Sharma Medical Store", "pass"), ("Main Market", "arrive")]
    assert set(ex["reported_accessibility"].values()) == {"reported_allowed"}
    assert ex["road_label"] == "Tirchi Sadak"
    route = c.post("/api/v1/contributions", headers=P, json={"transcript": DIAGONAL, "extraction": ex}).json()
    assert route["title"] == "Shiv Mandir to Main Market via Tirchi Sadak"
    rid = route["id"]
    c.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    ev = c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                json={"source": "simulated_fixture", "fixture": fixture, "consent": True}).json()
    return rid, ev


def verify(c, rid):
    body = {"route_id": rid, "geometry_correct": True, "public_access": True, "accessibility": ALL_ALLOWED}
    c.post("/api/v1/verification/confirm", headers=A, json=body)
    return c.post("/api/v1/verification/confirm", headers=S, json=body).json()


def test_diagonal_road_end_to_end(client):
    c = client
    base_walk, base_car = search(c, "walking"), search(c, "car")
    assert base_walk["hybrid"]["distance_m"] == base_car["hybrid"]["distance_m"] == 820

    rid, ev = contribute_diagonal(c)
    res = ev["result"]
    assert res["fixture"] == "diagonal"
    assert res["quality"]["accepted"] and not res["problems"] and not res["mismatches"], res
    [conn] = res["connections"]
    assert {conn["from_node"], conn["to_node"]} == {"n_sharma", "n_market"}
    assert 300 < conn["distance_m"] < 350
    assert ev["route"]["status"] == "pending_community_verification"

    out = verify(c, rid)
    assert out["route"]["status"] == "verified_active", out["decision"]
    assert set(out["decision"]["verified_modes"]) == {"walking", "bicycle", "motorbike", "car"}

    for mode in ("walking", "bicycle", "motorbike", "car"):
        r = search(c, mode)
        assert r["hybrid"]["uses_community_connection"], mode
        assert r["hybrid"]["distance_m"] < 450 < r["base_only"]["distance_m"] == 820
        names = [cp["landmark"] for cp in r["hybrid"]["checkpoints"]]
        assert names[0] == "Shiv Mandir" and "Sharma Medical Store" in names and names[-1] == "Main Market"
        assert any("Tirchi Sadak" in (s.get("name") or "") for s in r["hybrid"]["segments"])


def test_diagonal_beats_galli_and_car_differs(client):
    c = client
    publish(c)  # the galli demo first: 522 m for walking, car excluded
    assert search(c, "walking")["hybrid"]["distance_m"] < 530
    assert search(c, "car")["hybrid"]["distance_m"] == 820
    rid, ev = contribute_diagonal(c)
    assert ev["result"]["fixture"] == "diagonal" and not ev["result"]["problems"], ev["result"]
    verify(c, rid)
    walk, car = search(c, "walking"), search(c, "car")
    assert walk["hybrid"]["distance_m"] < 450 and car["hybrid"]["distance_m"] < 450


def test_auto_fixture_keeps_galli_for_galli_story(client):
    from test_graph_mutation import contribute
    route, _ = contribute(client)
    rid = route["id"]
    client.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    ev = client.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                     json={"source": "simulated_fixture", "fixture": "auto", "consent": True}).json()
    assert ev["result"]["fixture"] == "good" and ev["route"]["status"] == "pending_community_verification"


def test_poor_diagonal_rejected_and_unknown_fixture_422(client):
    rid, ev = contribute_diagonal(client, fixture="diagonal_poor")
    assert not ev["result"]["quality"]["accepted"]
    r = client.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                    json={"source": "simulated_fixture", "fixture": "nope", "consent": True})
    assert r.status_code == 422
