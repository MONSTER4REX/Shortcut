# Shortcut

**India's community-powered voice map for the routes that maps miss.**

Built for *India Runs on Voice* (Scaler x Wispr Flow), Everyday Access track.

A local resident describes a shortcut out loud, in Hindi, Punjabi, English or Hinglish:

> "Mandir se seedha jao, Sharma medical store ke bagal wali gali se left lo, phir pehle chowk se right lekar market pahunch jaoge. Bike nikal sakti hai, lekin car nahi."

Shortcut turns that into ordered checkpoints, asks only what is unclear ("Which temple: Hanuman Mandir or Shiv Mandir?"), accepts spoken corrections ("Left nahi, right lena hai"), and saves a pending contribution. The geometry comes from GPS evidence, not from speech. Once two independent people confirm it, the galli becomes a real edge in Shortcut's own routing graph. Another traveller then gets a shorter route, hears it in their own language, and follows Delhi Metro style checkpoints. A car never gets routed through a bike-only galli, and a closure report takes the edge out of the next search.

> **All demo geography is SYNTHETIC.** The pilot network, landmarks and transport services are invented and drawn near Mani Majra, Chandigarh only for context. The lines do not match real streets. This is not travel guidance.

## Run it (one command, no keys)

```bash
git clone https://github.com/MONSTER4REX/Shortcut.git
cd Shortcut
docker compose up --build
```

Open **http://localhost:3000**. The first build takes a few minutes. No `.env` file and no API keys are needed: features that need a key say "key not set" and the app falls back to browser speech recognition, typed text and the rule-based extractor.

The API and its OpenAPI docs are also exposed at http://localhost:8000/docs.

### Optional keys

Copy `.env.example` to `.env` and fill in what you have, then `docker compose up --build` again.

| Variable | Enables | Without it |
|---|---|---|
| `WISPR_API_KEY` | Server-side Wispr Flow transcription (REST, 16 kHz WAV) | "WISPR_API_KEY not set"; browser speech or typing |
| `SARVAM_API_KEY` | Disclosed fallback transcription | "SARVAM_API_KEY not set" |
| `ANTHROPIC_API_KEY` | Schema-constrained LLM route extraction | Deterministic rule-based extractor |

Keys stay on the server and never reach the browser.

## 3-minute demo story

The header has a **demo user** switcher (prototype personas, not real login).

1. **Rahul (traveller)** > Find > "Example" > *Understand & search*. Shiv Mandir to Main Market is 820 m on base roads only.
2. **Priya (contributor)** > Contribute > mic (or *Demo text*) > *Understand my route*. Answer "Which temple?", try the correction "Left nahi, right lena hai", confirm and save. It is saved but not routable.
3. Tick consent, *Try a SIMULATED poor-quality trace* (rejected), then *Attach labelled SIMULATED walk trace*. A candidate galli appears in amber. Still not routable.
4. **Arjun** then **Simran** > Verify > confirm geometry, public access and modes (walk, cycle, bike yes; car no). After the second independent confirmation it is published.
5. **Rahul** > Find again: walking and bike now take the galli (522 m, 36% shorter). Switch to **Car**: routing excludes the galli. *Listen to directions* in Punjabi or Hindi, then *Start navigation* > *Play simulation* (also try "noisy GPS" and "wrong turn").
6. Verify > report a **closure** as two different users. The next search drops the galli. **Meera (admin)** > More can restore it or reset the demo data.
7. Transport: walk + shared auto from Shiv Mandir to Railway Station with a reported fare range. Contribute an e-rickshaw by voice.

## What is inside

```
apps/web/        Next.js 14 + TypeScript + Tailwind + MapLibre GL, mobile-first web app (port 3000)
services/api/    FastAPI + SQLAlchemy + NetworkX, the ten engines (port 8000)
  app/extraction.py    voice-to-route extraction, clarification, correction, search intent
  app/landmarks.py     landmark aliases, informal terms, ambiguity
  app/verification.py  GPS quality, off-network reconstruction, junction checks, independent verification
  app/routing.py       hybrid base + community graph, mode eligibility, A*, checkpoints
  app/navigation.py    deterministic checkpoint navigation state machine
  app/narration.py     multilingual instructions that cannot change route meaning
  app/transport.py     informal transport parsing, fare reconciliation, multi-hop planning
  app/speech.py        Wispr Flow adapter, Sarvam fallback, provider status
  tests/               18 end-to-end API tests
docs/            PRD, architecture, requirements tracker (all 108 FRs), plan, test report
docker-compose.yml   PostGIS + API + web
```

## Tests

```bash
cd services/api
pip install -r requirements.txt
pytest                      # SQLite
TEST_DATABASE_URL=postgresql+psycopg://shortcut:shortcut@localhost:5432/shortcut pytest   # against the compose PostGIS
```

## Honest status

* Wispr Flow runtime integration is written against the official REST docs but **not validated live** (no API key yet). Development use of Wispr Flow (dictating prompts and docs) is not claimed in this repository unless the team records it in `docs/TEST_REPORT.md`.
* The judged surface is a **mobile-first web app**, not the React Native app proposed in the PRD. Web location works in the foreground only; background navigation needs the native app.
* The base graph is a **synthetic fixture**, not imported OpenStreetMap data.
* Identity is a persona switcher, not real authentication.
* Pilot targets in the PRD are goals, not results.

Full traceability: [`docs/REQUIREMENTS_TRACKER.csv`](docs/REQUIREMENTS_TRACKER.csv). Basemap © OpenStreetMap contributors.
