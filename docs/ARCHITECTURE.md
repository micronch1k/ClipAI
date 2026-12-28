# Architecture · 0.1.0 alpha

ClipAI runs on one trusted Windows desktop. Uvicorn binds to loopback. FastAPI serves the Vite build and /api/v1 on the same origin. Host, origin and X-ClipAI checks limit browser requests. They do not authenticate local users. Never expose the port to a network.

## From source to export

1. frontend/src/main.tsx owns project and editor state. Quick.tsx and Analysis.tsx expose generation and Studio controls. drafts.ts handles unsaved work in the current tab. Save explicitly to persist a revision.
2. backend/main.py handles local ingest, probing, revisions and render requests. links.py restricts remote imports. Managed copies isolate originals. core.py opens data/clipai.db in WAL mode and applies 001.sql then 002.sql by user_version. CLIPAI_DATA in the process environment redirects the whole store.
3. queue.py claims persistent jobs on worker threads, one by default. A server file lock protects the data root. Startup requeues interrupted running jobs and settles pending pause and cancellation states. Keep retries idempotent.
4. analysis.py builds cached speech, audio and visual evidence. local.py ranks structural candidates. selection.py and groq.py handle optional external selection. Manual plans bypass recognition and provider calls.
5. automatic.py creates editable plans. framing.py, panels.py and the opt-in speaker.py resolve crops. media.py validates Plan, groups captions and renders. review.py and caption_review.py support review and corrections. Preview and export share the plan. Check the saved revision and campaign before approval.
6. brief.py and business.py handle campaign rules and outcomes. Jobs write video, captions and a manifest under data/<project>/<job>/. Treat the database, caches, manifests and browser drafts as private.

## Extension points

- Add ranking signals in local.py with fixed evidence fixtures. Version any affected cache keys. Keep timing in source milliseconds until mapping through edits.
- Extend automatic presets alongside frontend/src/Presets.tsx. Give new Plan fields backward-compatible defaults. Test old plans, variants and fresh approval separately.
- Keep provider consent, budgets, schema validation and evidence checks at the selection boundary. Never silently switch providers. Use fakes in tests.
- Add schema changes through a new numbered SQL file and a guarded init step. Test a restored copy before upgrades. No migration is required for this candidate.
