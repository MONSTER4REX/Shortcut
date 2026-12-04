"""PRD section 16 mandatory graph-mutation test and section 22 demo scenario, end to end through the API.
Streets are real OpenStreetMap geometry; landmarks, access claims and GPS walks are simulated."""
from conftest import as_user

SPOKEN = ("Mandir se seedha jao, Sharma medical store ke bagal wali gali se left lo, phir pehle chowk se right "
          "lekar market pahunch jaoge. Bike nikal sakti hai, lekin car nahi.")
P, A, S, R, ADMIN = (as_user(u) for u in ("u_priya", "u_arjun", "u_simran", "u_rahul", "u_admin"))


def search(c, mode, user=R):
    r = c.post("/api/v1/routes/search", headers=user, json={"origin_landmark_id": "lm_shiv_mandir",
               "destination_landmark_id": "lm_main_market", "travel_mode": mode})
    assert r.status_code == 200, r.text
    return r.json()


def contribute(c, spoken=SPOKEN):
    ex = c.post("/api/v1/ai/extract-route", json={"text": spoken}).json()
    assert ex["requires_clarification"]
    q = ex["clarification_questions"][0]
    assert "temple" in q["question"] and q["options"] == ["Hanuman Mandir", "Shiv Mandir"] or \
        set(q["options"]) == {"Hanuman Mandir", "Shiv Mandir"}
    ex = c.post("/api/v1/ai/clarify-route", json={"extraction": ex, "question_id": q["id"], "answer": "Shiv wala"}).json()
    assert not ex["requires_clarification"]
    assert ex["origin"]["landmark_id"] == "lm_shiv_mandir"
    route = c.post("/api/v1/contributions", headers=P, json={"transcript": spoken, "extraction": ex,
                                                              "speech_provider": "typed_text"}).json()
    return route, ex


def publish(c):
    route, ex = contribute(c)
    rid = route["id"]
    assert c.post(f"/api/v1/contributions/{rid}/confirm", headers=P).json()["status"] == "awaiting_geographical_evidence"
    ev = c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                json={"source": "simulated_fixture", "fixture": "good", "consent": True}).json()
    assert ev["result"]["quality"]["accepted"], ev
    assert ev["route"]["status"] == "pending_community_verification", ev
    body = {"route_id": rid, "geometry_correct": True, "public_access": True,
            "accessibility": {"walking": "allowed", "bicycle": "allowed", "motorbike": "allowed", "car": "not_allowed"}}
    c.post("/api/v1/verification/confirm", headers=A, json=body)
    out = c.post("/api/v1/verification/confirm", headers=S, json=body).json()
    assert out["route"]["status"] == "verified_active", out["decision"]
    return rid




def test_full_graph_mutation_scenario(client):
    c = client
    base = search(c, "walking")
    assert base["hybrid"]["distance_m"] == base["base_only"]["distance_m"]  # nothing community yet
    assert not base["hybrid"]["uses_community_connection"]
    before = base["base_only"]["distance_m"]

    route, ex = contribute(c)
    acts = [(cp["landmark"], cp["action"]) for cp in ex["checkpoints"]]
    assert acts == [("Shiv Mandir", "start"), ("Sharma Medical Store", "turn_left"),
                    ("First chowk", "turn_right"), ("Main Market", "arrive")]
    assert ex["reported_accessibility"]["motorbike"] == "reported_allowed"
    assert ex["reported_accessibility"]["car"] == "reported_not_allowed"
    assert all(cp["coordinates"] is None for cp in ex["checkpoints"]) and ex["geometry"] is None

    rid = route["id"]
    c.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    # voice-only draft: no geometry, not routable
    assert c.get(f"/api/v1/routes/{rid}", headers=R).json()["new_connections"] == []
    assert search(c, "walking")["hybrid"]["distance_m"] == before

    # poor GPS is rejected and creates nothing
    bad = c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                 json={"source": "simulated_fixture", "fixture": "poor", "consent": True}).json()
    assert not bad["result"]["quality"]["accepted"]
    assert bad["route"]["new_connections"] == []

    ev = c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P,
                json={"source": "simulated_fixture", "fixture": "good", "consent": True}).json()
    conns = ev["route"]["new_connections"]
    assert len(conns) == 1 and conns[0]["status"] == "candidate"
    assert ev["route"]["status"] == "pending_community_verification"
    # candidate edge must not route
    assert search(c, "walking")["hybrid"]["distance_m"] == before

    # self confirmation rejected, one independent confirmation is not enough
    body = {"route_id": rid, "geometry_correct": True, "public_access": True,
            "accessibility": {"walking": "allowed", "bicycle": "allowed", "motorbike": "allowed", "car": "not_allowed"}}
    assert c.post("/api/v1/verification/confirm", headers=P, json=body).status_code == 409
    c.post("/api/v1/verification/confirm", headers=A, json=body)
    assert c.post("/api/v1/verification/confirm", headers=A, json=body).status_code == 409  # duplicate
    assert search(c, "walking")["hybrid"]["distance_m"] == before

    out = c.post("/api/v1/verification/confirm", headers=S, json=body).json()
    assert out["route"]["status"] == "verified_active"
    assert set(out["decision"]["verified_modes"]) == {"walking", "bicycle", "motorbike"}

    # second user retrieves the published route and routing now uses it
    walk = search(c, "walking", user=R)
    assert walk["hybrid"]["uses_community_connection"]
    assert walk["hybrid"]["distance_m"] < walk["base_only"]["distance_m"] == before
    assert walk["comparison"]["distance_saved_m"] > 0
    bike = search(c, "motorbike")
    assert bike["hybrid"]["uses_community_connection"]
    car = search(c, "car")
    assert not car["hybrid"]["uses_community_connection"]  # excluded by routing, not by UI
    assert car["hybrid"]["distance_m"] == car["base_only"]["distance_m"]
    assert any("mode_not_verified:car" == e["reason"] for e in car["hybrid"]["excluded"])
    # private roads (OSM access=private) are in the graph but never routed
    assert any(e["reason"] == "access:private" for e in walk["hybrid"]["excluded"])
    assert all(not s["name"].startswith("private") for s in walk["hybrid"]["segments"])

    # checkpoint names carry through to the path
    names = [cp["landmark"] for cp in walk["hybrid"]["checkpoints"]]
    assert names[0] == "Shiv Mandir" and "Sharma Medical Store" in names and names[-1] == "Main Market"

    # closure: two independent reports suspend the edge, next query falls back
    c.post("/api/v1/verification/report-conflict", headers=R, json={"route_id": rid, "report_type": "closure"})
    assert search(c, "walking")["hybrid"]["uses_community_connection"]
    r2 = c.post("/api/v1/verification/report-conflict", headers=A, json={"route_id": rid, "report_type": "closure"}).json()
    assert r2["outcome"] == "temporarily_unavailable"
    after = search(c, "walking")
    assert not after["hybrid"]["uses_community_connection"] and after["hybrid"]["distance_m"] == before


def test_conflicting_access_blocks_mode(client):
    c = client
    route, ex = contribute(c)
    rid = route["id"]
    c.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P, json={"source": "simulated_fixture", "consent": True})
    c.post("/api/v1/verification/confirm", headers=A, json={"route_id": rid, "geometry_correct": True, "public_access": True,
           "accessibility": {"walking": "allowed", "motorbike": "allowed"}})
    out = c.post("/api/v1/verification/confirm", headers=S, json={"route_id": rid, "geometry_correct": True,
                 "public_access": True, "accessibility": {"walking": "allowed", "motorbike": "not_allowed"}}).json()
    assert out["decision"]["verified_modes"] == ["walking"]
    assert "motorbike" in out["decision"]["disputed_modes"]
    assert not search(c, "motorbike")["hybrid"]["uses_community_connection"]
    assert search(c, "walking")["hybrid"]["uses_community_connection"]


def test_geometry_conflict_blocks_publication(client):
    c = client
    route, _ = contribute(c)
    rid = route["id"]
    c.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P, json={"source": "simulated_fixture", "consent": True})
    ok = {"route_id": rid, "geometry_correct": True, "public_access": True, "accessibility": {"walking": "allowed"}}
    c.post("/api/v1/verification/confirm", headers=A, json=ok)
    c.post("/api/v1/verification/confirm", headers=R, json={**ok, "geometry_correct": False})
    out = c.post("/api/v1/verification/confirm", headers=S, json=ok).json()
    assert out["route"]["status"] == "disputed"
    assert not search(c, "walking")["hybrid"]["uses_community_connection"]


def test_description_must_match_trace(client):
    """Contributor says right at Sharma Medical but the evidence turns left: no candidate edge."""
    c = client
    wrong = SPOKEN.replace("gali se left lo", "gali se right lo")
    ex = c.post("/api/v1/ai/extract-route", json={"text": wrong}).json()
    ex = c.post("/api/v1/ai/clarify-route", json={"extraction": ex, "question_id": "cp1", "answer": "Shiv Mandir"}).json()
    route = c.post("/api/v1/contributions", headers=P, json={"transcript": wrong, "extraction": ex}).json()
    rid = route["id"]
    c.post(f"/api/v1/contributions/{rid}/confirm", headers=P)
    ev = c.post(f"/api/v1/contributions/{rid}/gps-evidence", headers=P, json={"source": "simulated_fixture", "consent": True}).json()
    assert ev["result"]["mismatches"]
    assert ev["route"]["new_connections"] == []
    assert ev["route"]["status"] == "awaiting_geographical_evidence"


def test_admin_suspend_and_restore(client):
    c = client
    rid = publish(c)
    assert c.post(f"/api/v1/admin/routes/{rid}/suspend", headers=R).status_code == 403
    c.post(f"/api/v1/admin/routes/{rid}/suspend", headers=ADMIN, json={"decision": "suspend", "reason": "test"})
    assert not search(c, "walking")["hybrid"]["uses_community_connection"]
    out = c.post(f"/api/v1/admin/routes/{rid}/review", headers=ADMIN, json={"decision": "restore"}).json()
    assert out["status"] == "verified_active"
    assert search(c, "walking")["hybrid"]["uses_community_connection"]


def test_privacy_trace_hidden_from_others(client):
    c = client
    rid = publish(c)
    assert c.get(f"/api/v1/routes/{rid}", headers=R).json()["trace_geometry"] is None
    assert c.get(f"/api/v1/routes/{rid}", headers=P).json()["trace_geometry"] is not None


def test_nearby_finds_published_route(client):
    c = client
    assert c.get("/api/v1/routes/nearby", headers=R).json()["routes"] == []
    rid = publish(c)
    out = c.get("/api/v1/routes/nearby", headers=R).json()
    assert [r["id"] for r in out["routes"]] == [rid]
