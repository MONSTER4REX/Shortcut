# Shortcut

**India's community-powered voice map for the routes that maps miss.**

Built by [MONSTER4REX](https://github.com/MONSTER4REX) ,Aditya Sarraf [Sarrafaditya] and Purnoor Kaur [cipherkaur] for *India Runs on Voice* (Scaler x Wispr Flow), Everyday Access track.

> **Simulated demo on real streets.** Every base road is a real OpenStreetMap street near Mani Majra, Chandigarh (© OpenStreetMap contributors, ODbL), committed as static data so the app runs offline. A few real lanes are held back from the base map so the demo can contribute them. Landmark names, reported vehicle access, fares and GPS walks are simulated. This is not travel guidance.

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

![Same trip before and after a verified galli: 407 m on base roads, 251 m with the community galli](docs/images/before-after.png)

*Left: Shiv Mandir to Main Market on base roads only, 407 m round the block. Right: after two people verify the galli, 251 m (38% shorter) for walking, cycle and bike. Cars are never routed through it. Both drawn on real OpenStreetMap streets.*

## Features in this prototype

| Area | What works |
|---|---|
| Voice input | Browser recording to 16 kHz WAV, Sarvam speech-to-text (primary, validated live), browser speech recognition and typing as fallbacks, optional Wispr Flow adapter. The raw transcript is kept unchanged. |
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
| `SARVAM_API_KEY` | Server-side Sarvam transcription of the recorded audio (primary speech-to-text) | "SARVAM_API_KEY not set"; browser speech or typing |
| `WISPR_API_KEY` | Optional Wispr Flow transcription, only for teams with partner API access | "API not publicly available (partners only)" |
| `ANTHROPIC_API_KEY` and `LLM_MODEL` | Schema-constrained LLM route extraction (both needed) | Deterministic rule-based extractor |

Keys stay on the server and never reach the browser.

## 3-minute demo

The header has a **demo user** switcher. These are prototype personas, not real logins.

1. **Rahul (traveller)** > Find > *Example* > *Understand & search*. Shiv Mandir to Main Market is 407 m on base roads, round the block.
2. **Priya (contributor)** > Contribute > mic (or *Demo: galli*) > *Understand my route*. Answer "Which temple?", try the correction "Left nahi, right lena hai", then confirm and save. It is saved but not yet routable.
3. Tick consent and try the *SIMULATED poor-quality trace* (rejected). Then *Attach labelled SIMULATED walk trace*. A candidate galli appears in amber. Still not routable.
4. **Arjun**, then **Simran** > Verify > confirm the geometry, public access and vehicles (walk, cycle, bike yes; car no). After the second independent confirmation it is published.
5. **Rahul** > Find again. Walk and bike now take the galli (251 m, 38% shorter). Switch to **Car** and the galli is excluded. *Listen to directions* in Punjabi or Hindi, then *Start navigation* > *Play simulation*. Also try "noisy GPS" and "wrong turn".
6. Verify > report a **closure** as two different users. The next search drops the galli. **Meera (admin)** > More can restore it or reset the demo data.
7. Second story, a slanted lane for every vehicle: **Priya** > Contribute > *Demo: tirchi sadak* ("Sabzi Mandi se seedha Gupta Dairy tak jao, wahan se tirchi wali nayi sadak pakdo, seedha Hanuman Mandir pahunch jaoge. Sab gaadiyan ja sakti hain.") > *Understand my route* (no questions) > save. Tick consent > *Attach labelled SIMULATED walk trace* (it picks the matching walk). **Arjun** and **Simran** verify with all four vehicles allowed. **Rahul** > Find Sabzi Mandi to Hanuman Mandir: every mode, car included, now takes the 228 m Tirchi Sadak (338 m in total instead of 739 m, 54% shorter). The galli from story 1 stays closed to cars.
8. Transport: walk plus shared auto from Shiv Mandir to Madhya Marg Stop, with a reported fare range. Add an e-rickshaw by voice.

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
  app/speech.py        Sarvam speech-to-text (primary), optional Wispr Flow adapter, provider status
  app/data/            static OpenStreetMap street extract for the demo area (ODbL)
  tests/               27 end-to-end API tests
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

All 27 tests pass on both SQLite and PostGIS.

## Honest status

* **Sarvam** is the speech-to-text service the app uses. It was validated live on 29 Nov 2026 with a real key: a test sentence was transcribed word for word.
* **Wispr Flow** currently does not offer its API to new partners, so we could not get a key. The adapter, written against Wispr's public REST docs, stays in the code and switches on only if a partner key is set. It has not been validated live. We do not claim runtime use of Wispr Flow.
* The judged surface is a **mobile-first web app**, not the React Native app proposed in the PRD. Web location works only while the page is open; background navigation needs the native app.
* The base road network is a **static OpenStreetMap extract** of a few blocks (`services/api/app/data/osm_manimajra.json`, 106 ways), not a live import. Some real lanes are deliberately held back to stage the demo. Landmark names on it are invented.
* Identity is a persona switcher, not real authentication.
* Pilot targets in the PRD are goals, not results.

## Next

Wispr Flow streaming if partner API access opens up, a full OpenStreetMap import for one Chandigarh/Mohali ward with real landmark names, real sign-in, the native Expo app with background GPS and offline maps, and a recorded-audio accent and noise evaluation. See the [implementation plan](docs/IMPLEMENTATION_PLAN.md).

Basemap © OpenStreetMap contributors.
