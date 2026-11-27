# Model Handoff Prompts

## Google AI Studio — frontend-only

You own `/frontend/**` only. Before coding, read `/docs/ENGINEERING_BLUEPRINT.md` and `/contracts/openapi.yaml`.

Build the React + TypeScript + Vite + Tailwind frontend for Citizen, Collector and Admin roles. Follow the exact API paths, request/response schemas, enums, workflows and permissions in the OpenAPI contract.

Rules:
- Do not create a backend, Node API, database, Firebase, Firestore or Supabase.
- Do not edit `/backend/**`, `/contracts/**` or `/docs/**`.
- Do not invent API fields or endpoint paths.
- Put all network calls in `/frontend/src/services/`; components must not call fetch directly.
- Use `VITE_API_BASE_URL`.
- Provide a mock API adapter that implements the same interfaces and behavior as the real API.
- Backend is authoritative for QR validity, permissions, cooldown, inspections, analysis, recommendations and route decisions.
- UI countdowns/validation are presentation aids only.
- Do not treat QR scans as verified disposal or bin fill.
- Run the build/type check and report missing contract operations instead of implementing backend logic in the browser.

## GPT-6 Astra / Codex — backend-only

You own `/backend/**` only, unless the team explicitly approves a contract change. Read `/docs/ENGINEERING_BLUEPRINT.md` and `/contracts/openapi.yaml` first.

Build the Python + FastAPI backend and PostgreSQL/PostGIS layer to match OpenAPI exactly.

Rules:
- Do not redesign frontend screens.
- Do not invent or rename paths, fields, response shapes or enums.
- Backend owns authentication, permissions, QR validation, five-minute cooldown, inspections, collections, analytics, recommendations and route optimization.
- Enforce cooldown atomically by actor identity + bin ID using server time.
- Derive actor IDs from authenticated identity/session, never request body.
- Preserve inspection and collection history.
- QR interactions are not physical fill measurements.
- Exclude simulated data from real analytics unless explicitly included by the report request.
- Use Alembic migrations and automated tests.
- If the contract is incomplete, stop and propose an agreed contract update rather than silently diverging.

## Human integration owner

1. Approve changes to OpenAPI before implementation.
2. Keep frontend and backend on separate branches.
3. Merge only after type checks, API tests and contract compatibility.
4. Test citizen cooldown, collector inspection/collection, admin monthly plan and Round 3 replanning end-to-end.
