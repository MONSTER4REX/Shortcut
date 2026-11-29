# Implementation plan

Status as of 29 Nov 2026. See `REQUIREMENTS_TRACKER.csv` for per-requirement status.

## Done (hackathon prototype)

1. Foundation: monorepo, FastAPI, Next.js, PostGIS via Docker Compose, synthetic pilot graph, MapLibre map, health check.
2. Voice: browser recording to 16 kHz WAV, Wispr Flow adapter (unvalidated), Sarvam fallback (unvalidated), browser speech, typed fallback, extraction, clarification, correction, confirmation, persistence.
3. Mapping: landmark aliases, GPS evidence quality, off-network reconstruction, junction validation, description-versus-trace check, verification lifecycle, independent confirmations, conflicts, publication.
4. Routing: base and community graph, mode eligibility, A*, dynamic updates, base-versus-hybrid comparison, rendering.
5. Navigation: template narration in four languages, checkpoint state machine, GPS uncertainty, drift versus deviation, reroute, arrival.
6. Informal transport: parsing, verification by passengers, fare ranges, walk + ride multi-hop planning.
7. Moderation: reports, closure suspension, admin queue, audit log.

## Next milestones

| # | Milestone | Requirements | Depends on |
|---|---|---|---|
| 1 | Validate Wispr Flow live with a real key; add WebSocket streaming | FR-007, FR-086, AC-018 | Wispr API access |
| 2 | Import licensed OSM roads for one Chandigarh/Mohali ward | FR-052, NFR-012 | Overpass/extract, licence attribution |
| 3 | Real authentication and roles (Supabase Auth) | NFR-006, AC-006 | |
| 4 | Alembic migrations, spatial indexes | NFR-009, NFR-011 | |
| 5 | React Native (Expo) client: background GPS, offline cache, native TTS | FR-018, FR-107 | milestone 3 |
| 6 | Noise/VAD and accent evaluation with recorded audio sets | FR-088, FR-089 | consented audio |
| 7 | Landmark contribution and duplicate detection | FR-028, FR-029, FR-077 | |
| 8 | Freshness, reliability, filters, community activity | FR-034, FR-059, FR-079, FR-084, FR-105 | |
| 9 | pgRouting migration | FR-060 | milestone 2 |

## Blocked

* Wispr Flow runtime validation: needs an authorised API key.
* Sarvam fallback validation: needs a key.
