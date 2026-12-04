# Shortcut architecture

## Deployment shape

```
browser (mobile-first web)            docker compose
   |  http://localhost:3000            +------------------------------------------+
   v                                   | web  Next.js 14 standalone  :3000         |
 Next.js pages + MapLibre  --/api/v1-->|      rewrites /api/v1/* -> api:8000       |
                                       | api  FastAPI + SQLAlchemy + NetworkX :8000|
                                       | db   PostgreSQL 16 + PostGIS 3.4          |
                                       +------------------------------------------+
         optional, server side only: Sarvam STT (primary), Wispr Flow REST (partners only), Anthropic Messages API
```

The browser only ever talks to port 3000. Provider keys live in the API container's environment.

## Contribution (write) flow

```
mic -> 16 kHz WAV (browser, noise suppression)  or browser speech  or typed text
   -> POST /speech/transcribe (Sarvam; Wispr Flow only with a partner key)   [raw transcript kept unchanged]
   -> POST /ai/extract-route   rule-based extractor | LLM (json_schema output) -> validate()
        validate(): coordinates/geometry forced null, landmarks re-resolved against the alias index,
        ambiguity -> clarification questions, access claims stay "reported"
   -> POST /ai/clarify-route, /ai/correct-route (structured edits, dependent text regenerated)
   -> POST /contributions + /confirm             status: awaiting_geographical_evidence
   -> POST /contributions/{id}/gps-evidence
        assess_trace(): points, median accuracy, max gap, consent
        find_new_connections(): off-network runs kept as recorded (no snapping), ends must sit on junctions
        align_checkpoints(): spoken turns must match the turns the trace makes
        -> candidate segment (status=candidate, not routable)   status: pending_community_verification
   -> POST /verification/confirm (other users only, once each)
        evaluate(): >=2 independent geometry + public-access confirmations, per-mode >=2 allowed and
        no contradiction, no conflict -> publish: segment active with verified modes
   -> POST /verification/report-conflict: 2 independent closure reports -> suspended
```

## Traveller (read) flow

```
voice/text "Mujhe market jana hai, koi chota rasta batao"
   -> POST /ai/parse-search (destination, origin, mode, preference)
   -> POST /routes/search  -> routing.compare(): base-only graph vs base+community graph, same mode
        build_graph(): edge enters only if active, open, public, mode verified, mode not disputed
        A* (haversine heuristic) -> path, GeoJSON, checkpoints from bearings
   -> MapLibre renders both lines; /routes/narrate renders checkpoints per language
   -> POST /navigation/start, /location (state machine), /reroute, /complete
```

Traveller searches never rerun contribution verification.

## Graph and evidence boundaries

* `road_segments.source_type` = base | community. Base rows come from a static OpenStreetMap extract (`app/data/osm_manimajra.json`); demo rows stay labelled `is_synthetic`.
* `status`: candidate | active | disputed | suspended | rejected. Only `active` is ever added to the search graph.
* `reported_modes` (what someone said), `verified_modes` (two independent confirmations), `disputed_modes` (contradicted) are separate columns. Routing reads only verified minus disputed.
* `public_access` must be `public`. The private gated road in the fixture is shorter and is never used.
* The raw GPS trace is private to the contributor and admins. Only the derived new connection is public.

## Engines and modules

| Engine | Module |
|---|---|
| 1 Speech intelligence | `app/speech.py`, `apps/web/lib/audio.ts`, `apps/web/lib/speech.ts` |
| 2 Voice-to-route | `app/extraction.py` |
| 3 Landmark intelligence | `app/landmarks.py` |
| 4 Spatial reconstruction | `app/verification.py` (assess_trace, find_new_connections, align_checkpoints) |
| 5 Community verification | `app/verification.py` (confirm, evaluate, report, suspend, restore) |
| 6 Hybrid routing | `app/routing.py` |
| 7 Checkpoint navigation | `app/navigation.py`, `app/routing.py::checkpoints_for_path` |
| 8 Multilingual output | `app/narration.py` |
| 9 Informal transport | `app/transport.py` |
| 10 Route freshness | partial: fare staleness in `transport.py`, closure reports in `verification.py` |

## Data model

See `services/api/app/models.py`. It follows PRD section 13: users, voice_contributions, landmarks, landmark_aliases, geographical_nodes, road_segments, community_routes, route_checkpoints, gps_evidence, community_confirmations, transport_services (stops embedded as JSON), route_reports, navigation_sessions, plus audit_log and route_plans.

## Architecture decisions (ADRs)

1. **Mobile-first web instead of React Native for the hackathon build.** Judges run the app with Docker in a browser. Native requirements (background GPS, offline cache, native TTS) are tracked as gaps. Web geolocation works in the foreground only.
2. **Synthetic base graph instead of OSM import.** Guarantees a reproducible graph-mutation demo with no network access at build time. OSM import (FR-052) is the next milestone.
3. **Geometry as GeoJSON arrays + PostGIS functions at query time** instead of GeoAlchemy columns, so the same code runs on SQLite for tests. `/routes/nearby` uses `ST_DWithin` on PostgreSQL. Spatial indexes are a scale-up task.
4. **Tables created with `create_all` at startup** instead of Alembic migrations. Acceptable for a prototype with a reset button; Alembic is a tracked gap.
5. **Graph rebuilt per query.** Pilot graph is tiny; guarantees publication and suspension take effect immediately.
6. **Deterministic extractor always available.** The LLM is optional and its output passes through the same validator; it can never set coordinates or verification.
7. **Narration from templates, not machine translation.** Preserves order, names and left/right by construction. Templates need native-speaker review.
8. **Demo personas instead of auth.** Needed to show independent verification in one browser. Real auth (Supabase Auth or equivalent) is a tracked gap.

## Provider dependencies and fallbacks

| Dependency | Use | If missing, costly or down |
|---|---|---|
| Sarvam STT | primary STT, validated live 29 Nov 2026 | browser speech, then typing; recording is never lost |
| Wispr Flow REST API | optional STT; API currently partners only, adapter unvalidated | Sarvam, browser speech or typing |
| Browser Web Speech API | no-key STT in Chrome | typing |
| Anthropic Messages API | schema-constrained extraction | rule-based extractor |
| Browser speechSynthesis | TTS | on-screen text |
| OSM raster tiles | basemap only | plain background; routing unaffected |
