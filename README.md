# Shortcut

**India's community-powered voice map for the routes that maps miss.**

Built by [MONSTER4REX](https://github.com/MONSTER4REX) for *India Runs on Voice* (Scaler x Wispr Flow), Everyday Access track.

> **All demo geography is SYNTHETIC.** The pilot network, landmarks and transport services are invented and drawn near Mani Majra, Chandigarh only for context. The lines do not match real streets. This is not travel guidance.

## The problem

Across Indian towns, the fastest way to get somewhere is often a galli, a service lane or a cut through a market that no map shows. The people who know these routes explain them out loud, by landmark: "Mandir se seedha jao, Sharma medical ke bagal wali gali se left lo." Nobody types that into a map editor. So the knowledge stays local, and visitors, delivery riders, older people and new residents take the long way round.

## What Shortcut does

A local resident describes a shortcut by voice, in Hindi, Punjabi, English or Hinglish:

> "Mandir se seedha jao, Sharma medical store ke bagal wali gali se left lo, phir pehle chowk se right lekar market pahunch jaoge. Bike nikal sakti hai, lekin car nahi."

1. **Understands the description.** Speech becomes ordered checkpoints, landmarks, turns and allowed vehicles.
2. **Asks only what is unclear.** For example, "Which temple: Hanuman Mandir or Shiv Mandir?" It also accepts spoken corrections such as "Left nahi, right lena hai".
3. **Takes the shape from GPS, not from speech.** A recorded walk supplies the geometry. Shortcut checks that the spoken turns match the turns in the trace and rejects poor-quality traces.
4. **Lets the community verify it.** Two independent people must confirm the route and which vehicles can use it. Conflicting claims block it, and two closure reports take it offline.
5. **Changes routing for everyone.** Once verified, the galli becomes a real edge in Shortcut's routing graph. The next traveller gets a shorter route for the right vehicle, and hears it in their language as Delhi Metro style checkpoints.

![Same trip before and after a verified galli: 820 m on base roads, 522 m with the community shortcut](docs/images/before-after.png)

*Left: Shiv Mandir to Main Market on base roads only, 820 m. Right: after two people verify the galli, 522 m (36% shorter) for walking, cycle and bike. Cars are never routed through it.*

## Features in this prototype

| Area | What works |
|---|---|
| Voice input | Browser recording to 16 kHz WAV, Wispr Flow adapter, Sarvam fallback, browser speech recognition, typed fallback. The raw transcript is kept unchanged. |
| Voice to route | Rule-based Hinglish/Hindi/Punjabi extractor (always available), optional schema-constrained LLM. Neither can set coordinates or verification. |
| Landmarks | Aliases in three scripts, informal terms ("chowk", "wali gali"), ambiguity detection |
| GPS evidence | Quality checks, off-network segments kept as recorded (no snapping), junction checks, spoken-turn versus trace check, private raw trace |
| Verification | Independent confirmations, per-vehicle access, conflicts, disputes, closure suspension, admin restore, audit log |
| Routing | Base plus community graph, A*, vehicle-specific eligibility, side-by-side comparison, one-way and private-road handling |
| Navigation | Checkpoint state machine, GPS drift versus real deviation, reroute, arrival, simulated walks |
| Languages | Spoken directions in English, Hindi, Punjabi and Hinglish from fixed templates, so names, order and left/right never change |
| Informal transport | Shared auto and e-rickshaw described by voice, reported fare ranges, walk plus ride journey planning |

## Run it (one command, no keys)

```bash
git clone https://github.com/MONSTER4REX/Shortcut.git
cd Shortcut
docker compose up --build
```

Open **http://localhost:3000**. The first build takes a few minutes. No `.env` file and no API keys are needed. Features that need a key say "key not set", and the app falls back to browser speech recognition, typed text and the rule-based extractor.

The API and its OpenAPI docs are at http://localhost:8000/docs.

### Optional keys

Copy `.env.example` to `.env`, fill in what you have, and run `docker compose up --build` again.

| Variable | Enables | Without it |
|---|---|---|
| `WISPR_API_KEY` | Server-side Wispr Flow transcription (REST, 16 kHz WAV) | "WISPR_API_KEY not set"; browser speech or typing |
| `SARVAM_API_KEY` | Disclosed fallback transcription | "SARVAM_API_KEY not set" |
| `ANTHROPIC_API_KEY` and `LLM_MODEL` | Schema-constrained LLM route extraction (both needed) | Deterministic rule-based extractor |

Keys stay on the server and never reach the browser.

## 3-minute demo

The header has a **demo user** switcher. These are prototype personas, not real logins.

1. **Rahul (traveller)** > Find > *Example* > *Understand & search*. Shiv Mandir to Main Market is 820 m on base roads.
2. **Priya (contributor)** > Contribute > mic (or *Demo text*) > *Understand my route*. Answer "Which temple?", try the correction "Left nahi, right lena hai", then confirm and save. It is saved but not yet routable.
3. Tick consent and try the *SIMULATED poor-quality trace* (rejected). Then *Attach labelled SIMULATED walk trace*. A candidate galli appears in amber. Still not routable.
4. **Arjun**, then **Simran** > Verify > confirm the geometry, public access and vehicles (walk, cycle, bike yes; car no). After the second independent confirmation it is published.
5. **Rahul** > Find again. Walk and bike now take the galli (522 m, 36% shorter). Switch to **Car** and the galli is excluded. *Listen to directions* in Punjabi or Hindi, then *Start navigation* > *Play simulation*. Also try "noisy GPS" and "wrong turn".
6. Verify > report a **closure** as two different users. The next search drops the galli. **Meera (admin)** > More can restore it or reset the demo data.
7. Transport: walk plus shared auto from Shiv Mandir to Railway Station, with a reported fare range. Add an e-rickshaw by voice.

## How it is built

```
apps/web/        Next.js 14 + TypeScript + Tailwind + MapLibre GL, mobile-first web app (port 3000)
services/api/    FastAPI + SQLAlchemy + NetworkX on PostgreSQL/PostGIS (port 8000)
  app/extraction.py    voice-to-route extraction, clarification, correction, search intent
  app/landmarks.py     landmark aliases, informal terms, ambiguity
  app/verification.py  GPS quality, off-network reconstruction, junction checks, independent verification
  app/routing.py       hybrid base + community graph, vehicle eligibility, A*, checkpoints
  app/navigation.py    checkpoint navigation state machine
  app/narration.py     multilingual directions that cannot change route meaning
  app/transport.py     informal transport parsing, fare reconciliation, multi-hop planning
  app/speech.py        Wispr Flow adapter, Sarvam fallback, provider status
  tests/               18 end-to-end API tests
docs/            PRD, architecture, requirements tracker (140 rows), plan, test report
docker-compose.yml   PostGIS + API + web
```

More detail: [architecture](docs/ARCHITECTURE.md), [test report](docs/TEST_REPORT.md), [implementation plan](docs/IMPLEMENTATION_PLAN.md), [requirements tracker](docs/REQUIREMENTS_TRACKER.csv).

## Tests

```bash
cd services/api
pip install -r requirements.txt
pytest                      # SQLite
TEST_DATABASE_URL=postgresql+psycopg://shortcut:shortcut@localhost:5432/shortcut pytest   # against the compose PostGIS
```

All 18 tests pass on both SQLite and PostGIS.

## Honest status

* The Wispr Flow integration follows the official REST docs but has **not been validated live** (no API key yet). Sarvam has not been validated live either.
* The judged surface is a **mobile-first web app**, not the React Native app proposed in the PRD. Web location works only while the page is open; background navigation needs the native app.
* The base road network is a **synthetic fixture**, not imported OpenStreetMap data.
* Identity is a persona switcher, not real authentication.
* Pilot targets in the PRD are goals, not results.

## Next

Live Wispr Flow streaming, OpenStreetMap roads for one Chandigarh/Mohali ward, real sign-in, the native Expo app with background GPS and offline maps, and a recorded-audio accent and noise evaluation. See the [implementation plan](docs/IMPLEMENTATION_PLAN.md).

Basemap © OpenStreetMap contributors.
