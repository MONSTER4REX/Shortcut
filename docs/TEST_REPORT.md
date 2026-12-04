# Test report

Date: 29 Nov 2026. Updated 4 Dec 2026: the base network is now real OpenStreetMap street geometry near Mani Majra (static extract, some lanes held back for the demo). Landmark names, GPS walks, access claims and transport services remain simulated.

## 1. Automated API tests

Command:

```bash
cd services/api
pip install -r requirements.txt
pytest                                   # SQLite
TEST_DATABASE_URL=postgresql+psycopg://shortcut:shortcut@localhost:5432/shortcut pytest   # PostGIS from docker compose
```

Result: 27 passed on SQLite, 27 passed on PostgreSQL 16 + PostGIS 3.4 (4 Dec 2026).

| Area | What is checked |
|---|---|
| Graph mutation (full story) | Base-only Shiv Mandir to Main Market is 407 m. Contribution is saved but not routable, then candidate after GPS evidence, then published after two independent confirmations. Walk, cycle and bike then take the galli (251 m, 38% shorter). Car never does. |
| Verification rules | Self-confirmation and duplicate confirmation rejected. Contradicting mode claims put the mode in dispute. Geometry conflict blocks publication. Description that does not match the trace (spoken left, trace turns right) is flagged. |
| Closures and moderation | Two independent closure reports suspend the edge and the next search drops it. Admin suspend and restore are audited. |
| Privacy | Raw GPS trace is visible only to the contributor and admin. |
| Spatial query | `/routes/nearby` (ST_DWithin on PostGIS, haversine on SQLite). |
| Voice extraction | Hinglish, Hindi (Devanagari) and Punjabi (Gurmukhi) scripts, temple ambiguity question, spoken correction "Left nahi, right lena hai", noisy filler words, empty input rejected, coordinates always null. |
| Search intent | "Mujhe market jana hai, koi chota rasta batao" gives destination, mode and preference. |
| Narration | Checkpoint order, landmark names and left/right preserved in all four languages. |
| Navigation | Checkpoint progression to arrival, poor-accuracy fixes held as uncertain, single off-route fix treated as drift, sustained deviation triggers reroute. |
| Demo geometry | Every base segment and every simulated walk lies on the committed OpenStreetMap geometry; contributed lanes are real lanes held back from the base map; landmarks sit on real junctions. |
| Transport | Parsing of a spoken shared-auto description, fare range reconciliation, walk + ride journey plan. |
| No keys | App works with no SARVAM, WISPR or ANTHROPIC keys. Sarvam says "key not set", Wispr says "API not publicly available (partners only)", and auto transcription never tries Wispr without a key. |

## 2. Browser walkthrough

Run with Playwright (Chromium, phone-size viewport) against `docker compose up` on http://localhost:3000. The full demo story in the README was followed:

* Find: base route 407 m drawn on the map.
* Contribute: demo text, temple clarification, correction, confirm and save. Poor SIMULATED trace rejected, good SIMULATED trace creates an amber candidate.
* Verify as Arjun then Simran: published.
* Find again: hybrid 251 m for walk and bike, car excluded with a reason shown.
* Narration in Punjabi and Hindi, navigation simulation (normal, noisy GPS, wrong turn) reaching arrival.
* Closure reported by two users: galli removed from the next search. Admin restore and demo reset work.
* Transport: walk + shared auto to Madhya Marg Stop, fare Rs 15 to 20, about 19 min against about 20 min walking.

## 3. Docker

`docker compose up --build` with no `.env` file starts db, api and web. The web app is served on port 3000 and the API docs on port 8000. In the build sandbox used during development, outbound package downloads needed a local proxy certificate, so the image build there used a patched copy of the Dockerfiles that is not in this repository. The committed Dockerfiles are the standard ones and need normal internet access to build.

## 4. What is not tested

* Wispr Flow transcription is written against the official REST documentation but has **not been validated live**. Wispr's API page says it is not offered to new partners, so no key was available. Use of Wispr Flow during development (dictation) is not claimed unless the team records it here.
* Sarvam was validated live once by the team (29 Nov 2026, on a team laptop with a real key, through auto mode): a test sentence was transcribed word for word. There is no automated live test and no accent or noise evaluation yet.
* LLM extraction was not exercised in these tests; the rule-based extractor was used throughout.
* Browser speech recognition depends on the browser (Chrome) and was not covered by automated tests.
* No real GPS traces, real users, real streets or real field accuracy were tested. Accent and noise robustness on recorded audio is future work.
* Background location, offline use and native TTS need the native app, which is not built.
