from conftest import as_user
from test_graph_mutation import SPOKEN, publish, search

R = as_user("u_rahul")


def ex(c, text):
    return c.post("/api/v1/ai/extract-route", json={"text": text}).json()


def test_hindi_and_punjabi_scripts_keep_landmarks(client):
    hi = ex(client, "शिव मंदिर से सीधे जाओ, शर्मा मेडिकल वाली गली से बाएं मुड़ो, फिर पहले चौक से दाएं, मार्केट पहुंच जाओगे। बाइक जा सकती है लेकिन कार नहीं")
    pa = ex(client, "ਸ਼ਿਵ ਮੰਦਰ ਤੋਂ ਸਿੱਧੇ ਜਾਓ, ਸ਼ਰਮਾ ਮੈਡੀਕਲ ਵਾਲੀ ਗਲੀ ਤੋਂ ਖੱਬੇ, ਫਿਰ ਪਹਿਲੇ ਚੌਕ ਤੋਂ ਸੱਜੇ, ਮਾਰਕੀਟ ਪਹੁੰਚ ਜਾਓਗੇ। ਕਾਰ ਨਹੀਂ ਜਾ ਸਕਦੀ")
    for e in (hi, pa):
        assert [c["action"] for c in e["checkpoints"]] == ["start", "turn_left", "turn_right", "arrive"]
        assert e["checkpoints"][1]["landmark_id"] == "lm_sharma_medical"
        assert e["reported_accessibility"]["car"] == "reported_not_allowed"
    assert "hi" in hi["detected_languages"] and "pa" in pa["detected_languages"]


def test_spoken_correction_updates_turn(client):
    e = ex(client, SPOKEN)
    e = client.post("/api/v1/ai/correct-route", json={"extraction": e, "correction": "Left nahi, right lena hai"}).json()
    assert e["checkpoints"][1]["action"] == "turn_right"
    assert e["corrections"][-1]["changes"][0] == {"sequence": 2, "field": "action", "from": "turn_left", "to": "turn_right"}


def test_noisy_transcript_asks_instead_of_inventing(client):
    e = ex(client, "ek ... medical store ke paas se right, phir market pahunch jaoge")
    qs = " ".join(q["question"] for q in e["clarification_questions"])
    assert "could not identify the medical store" in qs
    assert e["requires_clarification"]
    assert all(cp["coordinates"] is None for cp in e["checkpoints"])


def test_empty_transcript_rejected(client):
    assert client.post("/api/v1/ai/extract-route", json={"text": "   "}).status_code == 422


def test_search_intent(client):
    s = client.post("/api/v1/ai/parse-search", json={"text": "Mujhe market jana hai, koi chota rasta batao"}).json()
    assert s["destination"]["landmark_id"] == "lm_main_market" and s["preference"] == "shortest"


def test_translated_playback_preserves_meaning(client):
    publish(client)
    plan = search(client, "walking")
    seqs = {}
    for lang in ("en", "hi", "pa", "hinglish"):
        n = client.post("/api/v1/routes/narrate", headers=R, json={"plan_id": plan["plan_id"], "language": lang}).json()
        seqs[lang] = [(l["action"], l["landmark"]) for l in n["lines"]]
        for l in n["lines"]:
            assert l["landmark"] in l["text"]  # names preserved verbatim
    assert len({tuple(v) for v in seqs.values()}) == 1
    hi = client.post("/api/v1/routes/narrate", headers=R, json={"plan_id": plan["plan_id"], "language": "hi"}).json()
    texts = [l["text"] for l in hi["lines"]]
    acts = [l["action"] for l in hi["lines"]]
    for a, t in zip(acts, texts):
        if a == "turn_left":
            assert "बाएं" in t
        if a == "turn_right":
            assert "दाएं" in t


def _nav(client):
    publish(client)
    plan = search(client, "walking")
    s = client.post("/api/v1/navigation/start", headers=R, json={"plan_id": plan["plan_id"], "language": "hi"}).json()
    return s["session_id"], plan


def test_checkpoint_progression_and_arrival(client):
    sid, plan = _nav(client)
    pts = client.get(f"/api/v1/navigation/{sid}/simulated-trace?scenario=normal", headers=R).json()["points"]
    seen = []
    for p in pts:
        v = client.post(f"/api/v1/navigation/{sid}/location", headers=R, json=p).json()
        seen.append(v["next_checkpoint"])
    assert v["status"] == "arrived"
    assert len(v["completed"]) == len(plan["hybrid"]["checkpoints"])
    progression = [x for x in seen if x is not None]
    assert progression == sorted(progression)


def test_poor_gps_does_not_advance(client):
    sid, _ = _nav(client)
    pts = client.get(f"/api/v1/navigation/{sid}/simulated-trace", headers=R).json()["points"]
    v0 = client.post(f"/api/v1/navigation/{sid}/location", headers=R, json=pts[0]).json()
    far = pts[min(8, len(pts) - 1)]
    v = client.post(f"/api/v1/navigation/{sid}/location", headers=R, json={**far, "accuracy_m": 80}).json()
    assert v["status"] == "gps_uncertain" and v["completed"] == v0["completed"] and v["progress_m"] == v0["progress_m"]


def test_deviation_needs_consecutive_fixes_then_reroute(client):
    sid, _ = _nav(client)
    pts = client.get(f"/api/v1/navigation/{sid}/simulated-trace?scenario=deviation", headers=R).json()["points"]
    statuses = [client.post(f"/api/v1/navigation/{sid}/location", headers=R, json=p).json()["status"] for p in pts]
    i = statuses.index("possible_drift")
    assert statuses[i + 1] == "off_route"
    rr = client.post(f"/api/v1/navigation/{sid}/reroute", headers=R).json()
    assert "rerouted" in rr


def test_informal_transport_contribution_and_multihop(client):
    c = client
    text = "Sabzi mandi se Madhya Marg Stop tak e-rickshaw milta hai, Bus stand hote hue, 20 rupaye lagte hain, subah 7 se raat 9 baje tak, 10 minute wait"
    p = c.post("/api/v1/transport/parse", json={"text": text}).json()
    assert p["transportation_type"] == "e_rickshaw"
    assert [s["name"] for s in p["stops"]] == ["Sabzi Mandi", "Purana Bus Stand", "Madhya Marg Stop"]
    assert p["reported_fares"] == [20] and p["reported_wait_minutes"] == 10
    svc = c.post("/api/v1/transport/contribute", headers=as_user("u_priya"), json={"text": text}).json()["service"]
    assert svc["status"] == "pending_community_verification"
    assert c.post(f"/api/v1/transport/services/{svc['id']}/confirm-fare", headers=as_user("u_priya"), json={"fare": 20}).status_code == 409
    j = c.post("/api/v1/transport/search", json={"origin_landmark_id": "lm_shiv_mandir", "destination_landmark_id": "lm_station"}).json()
    kinds = [l["kind"] for l in j["journey"]["legs"]]
    assert "board" in kinds and "ride" in kinds and kinds[0] == "walk"
    assert j["journey"]["fare_range"] == [15, 20]
    assert j["journey"]["total_minutes"] < j["walking_only"]["estimated_minutes"]


def test_meta_runs_without_keys(client):
    m = client.get("/api/v1/meta").json()
    assert m["providers"]["sarvam"]["message"] == "SARVAM_API_KEY not set"
    assert m["providers"]["sarvam"]["role"] == "primary"
    assert m["providers"]["wispr_flow"]["message"] == "API not publicly available (partners only)"
    wav = b"RIFF0000WAVE" + b"\0" * 2000
    r = client.post("/api/v1/speech/transcribe", files={"file": ("a.wav", wav)}, data={"provider": "auto"})
    assert r.status_code == 503 and "SARVAM_API_KEY not set" in r.json()["detail"]
    assert "Wispr" not in r.json()["detail"]  # auto never tries Wispr without a partner key
    r = client.post("/api/v1/speech/transcribe", files={"file": ("a.wav", wav)}, data={"provider": "wispr_flow"})
    assert r.status_code == 503 and "partners only" in r.json()["detail"]
