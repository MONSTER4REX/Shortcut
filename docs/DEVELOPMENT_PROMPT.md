# SHORTCUT | Master Development Kickoff Prompt

Copy this prompt into your AI coding agent or application builder and attach `Shortcut_Master_PRD.md` to the same conversation or place both files in the repository root. The PRD is the authoritative requirements source.

---

Act as the senior full-stack engineer, geospatial systems architect, Voice AI engineer, product designer and QA lead responsible for building Shortcut, an India-first prototype for the India Runs on Voice hackathon by Scaler × Wispr Flow, in the Everyday Access domain.

Read the complete attached `Shortcut_Master_PRD.md` before modifying or generating code. All 108 FRs, 12 NFRs and 20 acceptance tests remain in scope according to their priorities. Do not substitute similar features for the specified functionality. Do not reduce the product to a navigation chatbot, ordinary map app, shared-auto booking app or a visual prototype. Build a real, runnable, testable product in incremental vertical slices.

## 1. Product intent and boundaries

Shortcut is a community-generated, voice-native hyperlocal navigation network for India. Local residents know legitimate public gallis, neighbourhood shortcuts, market entrances, pedestrian connections and informal transport routes that may be missing or inaccurately represented by conventional maps. Shortcut turns their spoken knowledge into structured, verified geographical data that other people can use.

The central feature is voice-to-spatial contribution, not voice search alone. A contributor speaks a complete route from start to destination in a regional language or code-mixed speech. AI extracts origin, destination, local landmarks, ordered turns, checkpoints, public-road descriptions and reported vehicle compatibility. It asks targeted follow-up questions and reads back the result. The contributor confirms or corrects it without drawing the entire route manually. A voice-only contribution can be saved from anywhere as a draft. Optional consented GPS evidence and other verified spatial evidence establish actual geometry. Voice supplies meaning, GPS/evidence supplies geometry. Never invent coordinates or assume a connection exists.

Once sufficient spatial evidence and independent confirmation support public accessibility, the backend publishes the route into a centralized, independently maintained geographical graph. Another user can discover that route and choose either to listen to directions in their preferred language (and optionally the consented original audio), or start GPS-aware, Delhi Metro-style checkpoint navigation. Checkpoints are distinctive landmarks and maneuver points, automatically identified. Progress updates dynamically as the user moves. If GPS is uncertain, pause unsupported instructions. If a verified deviation occurs, use the independent graph to rejoin or recalculate where supported.

Use a hybrid graph containing licensed OpenStreetMap base data and independently verified community edges. MapLibre renders custom GeoJSON. Do not confuse rendering a line with adding a routable edge. Google Maps and standard OpenRouteService cannot reliably navigate a missing edge merely because waypoints are supplied. Do not promise to modify Google Maps or override its routing decisions. Shortcut must navigate its own verified edges. Optional external handoff only for supported segments. Never bypass genuinely closed, private, unsafe or legally restricted roads. Vehicle selection (walking, bicycle, motorbike, car) must change actual graph eligibility.

Retain the original RaastaLok functionality: voice-based shared-auto, e-rickshaw, tempo and local bus contributions; pickup/drop-off, intermediate stops, fares, operating windows, waiting-time reports and transfer locations; connected multimodal graph; affordable multi-hop journeys. No compulsory driver booking marketplace or payments. Implement P1 according to the PRD after the central P0 vertical slice, but never delete this module.

## 2. Technology and Wispr Flow requirement

Use the PRD's proposed stack unless the existing repository or platform imposes an explicitly documented constraint:

- Mobile: React Native, TypeScript, Expo development build (Android-first proposed); MapLibre React Native and Expo Location.
- Web/admin if needed: Next.js, TypeScript, Tailwind, MapLibre GL JS.
- Backend: Python FastAPI, Pydantic, SQLAlchemy, Alembic, OpenAPI.
- Database: PostgreSQL + PostGIS, persistent evidence, landmarks, routes, checkpoint order, edge accessibility and provenance.
- Graph: NetworkX directed graph or multigraph with A*/Dijkstra; optional pgRouting later. OpenStreetMap licensed data for base graph; OpenRouteService is an optional conventional reference.
- Geometry: Shapely, PyProj, GeoJSON/GPX; licensed geocoding and appropriate spatial indexes.
- AI: schema-constrained LLM extraction with strict Pydantic validation. Deterministic validation and verification authority; LLM never directly approves geographical edges.
- STT: Wispr Flow Voice Interface API as preferred runtime speech provider, subject to authorized API credentials and validated languages. Use current official docs at https://api-docs.wisprflow.ai/introduction before writing integration. Use documented REST/WebSocket interfaces only. Never invent authentication, payloads, response fields or availability. A provider abstraction may use authorized Sarvam AI or BHASHINI fallback when access or language support is unavailable; identify actual provider and track Wispr integration as blocked/unvalidated. No fake transcription demo.
- Wispr Flow development workflow: use Wispr Flow to dictate build prompts, requirements, bug reports and technical documentation; record actual use separately from runtime API evidence. Do not claim it was used if it was not. It is not a router or TTS engine.
- Speech: supported noise suppression and VAD; preserve Indian accents, mixed languages and local landmark names. Translation/TTS via tested IndicTrans2, Sarvam or BHASHINI options. Never assume unverified language support or provider confidence fields.
- Auth/storage: Supabase Auth or equivalent, protected object storage for consented audio/evidence; SQLite for cached mobile data if implemented. Redis/background jobs only when necessary.
- Tooling: Git, Docker Compose for local services if suitable, automated tests and environment-based configuration. No committed credentials. Prefer simple modular architecture over premature microservices.

If a builder cannot generate native mobile code, do not silently redefine the product. Document the constraint and implement a mobile-first web vertical slice only if needed, with the native requirements tracked and explicit limitations of web location/background navigation.

## 3. Voice interaction requirements

Start with tested Hindi, English, Punjabi and Hinglish; expand to other Indian languages only after verifying support. Input and output language are independent. Users can say a continuous sentence rather than separate commands for every field. Example synthetic input: “Mandir se seedha jao, Sharma medical store ke bagal wali gali se left lo, phir pehle chowk se right lekar market pahunch jaoge. Bike nikal sakti hai, lekin car nahi.”

1. Assistant: “Tell me about a local route or shortcut that existing maps do not show.”
2. Record audio with visible state and consent. Transcribe and extract ordered semantic information.
3. Ask targeted questions such as “Which temple are you referring to?” or “Could you repeat the shop name?” when unresolved. Do not discard valid fields.
4. Present extracted route, reported access and unresolved fields. Read them back in preferred language; allow spoken correction (“Left nahi, right lena hai”).
5. Confirm and persist pending contribution. Geometry and access stay unverified until evidence is sufficient.
6. Publish only verified public connections; dynamically update graph.
7. A traveller asks “Mujhe market jana hai, koi chota rasta batao.” Resolve destination, origin and mode; compute base-only and hybrid alternatives; compare actual supported metrics.
8. Provide separate Listen to Directions and Start Navigation actions. Speak supported instructions at appropriate checkpoints, not an unrestricted LLM route. If confidence drops, say so instead of issuing unsupported maneuvers.

Handle traffic/horns, noisy markets, accents and code switching; preserve local names and left/right semantics. Low-confidence extraction triggers targeted clarification, not guesswork. Support permission denial, lost connectivity, provider errors, editable transcript and retry. Require confirmation of critical turns and restrictions. Never record or publish unrelated private conversations. Do not require interacting with a screen while operating vehicles; use safe pedestrian traces or clearly labelled simulated playback for testing.

## 4. Start work immediately in phases

First inspect the repository, package manifests, configuration, available tools and existing work. Do not overwrite working code blindly. If starting empty, establish a suitable monorepo with apps/mobile, apps/web (when needed), services/api, shared contracts, tests, docs and fixtures. Adapt structure to existing project constraints; explain decisions. Read current official documentation for external services before implementing their adapters.

Create these persistent working artifacts:

- `docs/PRD.md`: copy authoritative requirements unchanged or link to supplied source; never replace it with a summary.
- `docs/ARCHITECTURE.md`: contribution write flow, traveller read flow, graph and evidence boundaries, provider dependencies, data model, API contracts and ADRs.
- `docs/REQUIREMENTS_TRACKER.csv` or `.json`: all FR-001 through FR-108, NFR-001 through NFR-012 and AC-001 through AC-020 with priority (where specified), status, files, tests, evidence, limitations. Do not mark a feature done without real evidence.
- `docs/IMPLEMENTATION_PLAN.md`: ordered milestones and dependencies, scope, acceptance criteria, blocked items.
- `docs/TEST_REPORT.md`: actual commands/results, passing/failing cases, provider limitations and simulated versus real data.
- `README.md`, `.env.example` (names only), migration scripts, reproducible setup and clearly labelled fixture loading instructions.

Phase 1: establish backend, frontend, database migrations, graph fixture, map and health check. Implement typed domain models and API contracts. Provide reproducible local setup; verify it runs.

Phase 2: implement audio capture, Wispr provider adapter, authorized fallback, schema-constrained extraction, clarification/correction and persistent draft submission. Keep raw available transcription separate from normalized extraction.

Phase 3: implement landmarks/aliases, evidence upload, candidate geometry, verification lifecycle, independent confirmations, conflict checks and publication. Require valid spatial evidence and permissions. Add no arbitrary AI verification score.

Phase 4: implement real directed base/community routing, edge insertion and invalidation, mode constraints and base-versus-hybrid comparison. Render custom geometry. Ensure published edge actually participates in search.

Phase 5: implement multilingual route playback, checkpoint sequencing, GPS progression, uncertainty, deviation detection and navigation. Add reporting/suspension. Use deterministic navigation state machine.

Phase 6: implement informal transit graph, speech contributions, verified stops, multi-hop planning, fare estimates/reconciliation and freshness.

Phase 7: improve moderation, low-connectivity caching, UI accessibility, robustness, integration tests and demo preparation. Track remaining P1/P2 requirements.

Begin with the foundation and a functional end-to-end vertical slice, not a long conceptual plan alone. Make actual code changes if you have repository tools. Run tests after changes and report real outcomes. If credentials are missing, build validated adapters and use labelled test fixtures; never claim live integration. If a capability is blocked, continue independent work and record the blocker. Do not demand an answer for nonessential preferences; choose reversible defaults and document them. Ask only for essential information such as user-provided authorized credentials through a secure channel when needed.

## 5. Mandatory proof and test cases

Create a clearly labelled synthetic pilot graph with a base-only longer path, an initially unresolved community edge, and a separate car-eligible alternative. Demonstrate these using actual backend algorithms:

- Voice description -> schema extraction -> clarification/correction -> confirmation -> persisted pending contribution.
- Pending edge must not route.
- Supported evidence and independent verification -> publication -> graph mutation; second user retrieves the published route.
- Eligible mode selects the new connection when it is optimal; incompatible mode excludes it. Compare base-only and hybrid route using actual calculated distances or labelled model estimates.
- Translated playback retains names, sequence, left/right and restrictions.
- GPS or labelled simulated trace advances ordered checkpoints; ambiguous GPS does not falsely advance.
- Confirmed closure/suspension removes the edge from subsequent routing.
- Voice-only description cannot invent a polyline, coordinates or legal accessibility.
- Noisy/ambiguous transcript results in clarification rather than fake data.
- Conflicting accessibility and duplicate self-confirmation cannot silently activate edges.
- Informal transport speech becomes service/stop/fare data and real multi-hop search when Phase 6 is implemented.

Synthetic geography must be unmistakably marked and separate from live navigation. Do not collect or use unsafe movement traces. Do not label an untested feature as operational. Verify real provider usage and distinguish simulated provider inputs from live audio. No hardcoded routing answer, fake live GPS, fake evidence, or false claims of user impact.

## 6. Interface expectations

Build a polished, mobile-first India-oriented interface with Find a Route, Contribute a Route, Explore Nearby and Local Transport. Include language selection, big mic, route preview, interactive map with visually distinct community connections, route comparison, Listen/Start Navigation buttons, checkpoint progress, contribution history and reporting. Admin view is a later tracked feature. Use a coherent, readable, accessible design. Do not spend the first sprint on decorative screens at the expense of working data flows. Text fallback should complement the primary voice experience.

## 7. Output and work protocol

At each milestone, provide a concise summary of what you actually changed, relevant requirement IDs, files, commands executed, test results, remaining limitations and next implementation task. Update the persistent tracker. Do not mark requirements implemented simply because an interface exists. Never silently substitute another feature or expand scope with booking, wallets, social networking or unrelated AI chat. Prioritize a working proof of the central graph mutation and voice-to-navigation pipeline. Consult the full PRD for all edge cases, role permissions, API entities and acceptance criteria.

Competition participation and current hackathon rules must be independently verified; this project can also be developed outside the event. Treat all pilot adoption and performance numbers in the PRD as unvalidated goals. Do not claim that the product has launched, acquired users or achieved those targets.

Start by inspecting the available repository, reading the full PRD, creating the traceability register and implementing the first runnable foundation milestone now.
