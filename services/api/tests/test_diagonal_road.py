"""Second demo contribution: a slanted lane ("tirchi sadak") from Gupta Dairy to Hanuman Mandir, open to every
vehicle. The lane is a real OpenStreetMap street (way 130257429) held back from the base map; the walk, the
landmark names and the access claims are simulated."""
from conftest import as_user
from test_graph_mutation import publish, search

DIAGONAL = ("Sabzi Mandi se seedha Gupta Dairy tak jao, wahan se tirchi wali nayi sadak pakdo, "
            "seedha Hanuman Mandir pahunch jaoge. Sab gaadiyan ja sakti hain.")
P, A, S, R = (as_user(u) for u in ("u_priya", "u_arjun", "u_simran", "u_rahul"))
ALL_ALLOWED = {"walking": "allowed", "bicycle": "allowed", "motorbike": "allowed", "car": "allowed"}


def search_tirchi(c, mode, user=R):
    r = c.post("/api/v1/routes/search", headers=user, json={"origin_landmark_id": "lm_sabzi_mandi",
               "destination_landmark_id": "lm_hanuman_mandir", "travel_mode": mode})
    assert r.status_code == 200, r.text
    return r.json()


def contribute_diagonal(c, fixture="auto"):
    ex = c.post("/api/v1/ai/extract-route", json={"text": DIAGONAL}).json()
    assert not ex["requires_clarification"] and ex["clarification_questions"] == []
    assert [(cp["landmark"], cp["action"]) for cp in ex["checkpoints"]] == [
        ("Sabzi Mandi", "start"), ("Gupta Dairy", "pass"), ("Hanuman Mandir", "arrive")]
    assert set(ex["reported_accessibility"].values()) == {"reported_allowed"}
    assert ex["road_label"] == "Tirchi Sadak"
    route = c.post("/api/v1/contributions", headers=P, json={"transcript": DIAGONAL, "extraction": ex}).json()
    assert route["title"] == "Sabzi Mandi to Hanuman Mandir via Tirchi Sadak"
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
    base_walk, base_car = search_tirchi(c, "walking"), search_tirchi(c, "car")
    assert base_walk["hybrid"]["distance_m"] == base_car["hybrid"]["distance_m"]
    before = base_walk["hybrid"]["distance_m"]
    assert 700 < before < 780

    rid, ev = contribute_diagonal(c)
    res = ev["result"]
    assert res["fixture"] == "diagonal"
    assert res["quality"]["accepted"] and not res["problems"] and not res["mismatches"], res
    [conn] = res["connections"]
    assert {conn["from_node"], conn["to_node"]} == {"n_dairy", "n_hanuman"}
    assert 200 < conn["distance_m"] < 250
    assert ev["route"]["status"] == "pending_community_verification"

    out = verify(c, rid)
    assert out["route"]["status"] == "verified_active", out["decision"]
    assert set(out["decision"]["verified_modes"]) == {"walking", "bicycle", "motorbike", "car"}

    for mode in ("walking", "bicycle", "motorbike", "car"):
        r = search_tirchi(c, mode)
        assert r["hybrid"]["uses_community_connection"], mode
        assert r["hybrid"]["distance_m"] < 360 < before == r["base_only"]["distance_m"]
        names = [cp["landmark"] for cp in r["hybrid"]["checkpoints"]]
        assert names[0] == "Sabzi Mandi" and "Gupta Dairy" in names and names[-1] == "Hanuman Mandir"
        assert any("Tirchi Sadak" in (s.get("name") or "") for s in r["hybrid"]["segments"])


def test_tirchi_open_to_cars_while_galli_is_not(client):
    c = client
    publish(c)  # the galli demo first: shorter for walking, car excluded
    walk, car = search(c, "walking"), search(c, "car")
    assert walk["hybrid"]["uses_community_connection"] and walk["hybrid"]["distance_m"] < 260
    assert not car["hybrid"]["uses_community_connection"] and car["hybrid"]["distance_m"] > 400
    rid, ev = contribute_diagonal(c)
    assert ev["result"]["fixture"] == "diagonal" and not ev["result"]["problems"], ev["result"]
    verify(c, rid)
    assert search_tirchi(c, "car")["hybrid"]["uses_community_connection"]
    assert not search(c, "car")["hybrid"]["uses_community_connection"]  # the galli stays closed to cars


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
