# ClipAI

![Version v0.1.0-alpha.2](https://img.shields.io/badge/version-v0.1.0--alpha.2-6546ba)
![Windows x64](https://img.shields.io/badge/platform-Windows_x64-1769aa)
![Manual editing works offline](https://img.shields.io/badge/manual_editing-offline-08775b)

**Find a moment in a long recording, shape it into a vertical clip and review the exact version you export.** ClipAI is a single-user Windows video editor for creators, editors and short-form clipping specialists preparing TikTok videos, Instagram Reels and YouTube Shorts.

A good excerpt can lose its meaning when a cut drops the question, a caption changes a number or a portrait crop hides the demonstration. ClipAI brings the original footage, suggested edits and rendered preview into one workspace so the editor can catch those mistakes before delivery. Manual editing works locally after setup without an account, model or paid AI service.

[Get started](#get-started-on-windows) · [Workflow guide](docs/GUIDE.md) · [Architecture](#architecture) · [Test results](#verification) · [Release notes](docs/RELEASE_NOTES.md)

![Advanced Studio with a landscape source, captioned portrait preview and crop controls](docs/screenshots/studio.png)

*Advanced Studio compares a 960 × 540 source with a 9:16 crop. The screenshots use an original synthetic scene and a manually entered caption.*

## From recording to delivery

| Step | What the editor can do |
| --- | --- |
| Import | Confirm rights, open a local recording or use a supported direct public HTTPS download. ClipAI works on a managed copy. Switch between English and Russian controls. |
| Find a passage | Use Quick Generate to rank candidates from speech, delivery and visual cues. Inspect Local V4 scores, set audience and duration preferences, exclude phrases, or select an exact range in Studio. Suggestions can miss context or return no matches. |
| Shape the edit | Set in/out points, review pause cuts, adjust zoom, warmth, fades and audio, and accept or reject a proposed headline. Reuse a preset to avoid repeating the same setup. |
| Reframe | Fit the full frame, position a crop, follow faces, split a conversation or preserve gameplay with a webcam region. Experimental active-speaker framing requires an optional detector. Check fallback layouts in the preview. |
| Caption | Type cues, import UTF-8 SRT or transcribe locally. Adjust timing and style, review flagged terms and correct the words. Timed words support emphasis. Phrase-only imports retain phrase timing. |
| Compare | Save revisions, branch edits, compare a preset variant with its parent and review the rendered preview before approval. |
| Deliver | Export approved versions individually or in batches within the five job slots. Retrieve MP4, SRT, ASS and a private JSON manifest. Prepare platform text, confirm campaign rules and disclosures, and record observed outcomes manually. |

ClipAI does not post to social networks. The editor decides whether each cut is accurate, authorized and suitable for its audience. Ranking scores cannot predict views or earnings.

![Templates for podcasts, gameplay, educational videos and minimal edits](docs/screenshots/templates.png)

<details>
<summary>Quick Generate · choose a preset, layout, duration and campaign</summary>

![Quick Generate before transcription, with the local model requirement visible](docs/screenshots/generate.png)

The empty preview shows the state before generation. Local speech discovery requires cached model weights.

</details>

## Get started on Windows

Use Windows x64, Python 3.12 x64, Node.js 24 LTS, PowerShell, `tar.exe` and `curl.exe`. Use Edge for browser tests. Extract the source into a writable folder and open PowerShell there. The first setup requires internet access and space for dependencies, managed sources and renders.

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\start.ps1
```

Setup creates local `.venv` and `.tools` directories, installs pinned dependencies, checks the FFmpeg and npm archive hashes, and builds the UI. Pass `-PythonPath` to setup to select a specific Python executable. A fresh installation with empty caches still needs verification.

Open [127.0.0.1:8765](http://127.0.0.1:8765/). Keep the terminal open. On later launches use **Start ClipAI.cmd**. Stop the server with Ctrl+C.

1. Confirm permission and import an authorized local video. Choose **Advanced Studio**.
2. Set **In** and **Out**, choose a framing mode and add a caption. Save the version and select **Preview**.
3. Watch the result, correct the edit if necessary, then choose **Approve version** and **Export MP4**. Open **Jobs** for the files.

**Optional configuration.** For speech discovery, choose a cached model under **Transcription & moments** or permit the first model download. Use `.\scripts\setup.ps1 -IncludeYuNet` for experimental speaker framing. Neither is required for the manual walkthrough.

Leave providers disabled for local work. The [configuration guide](docs/GUIDE.md#optional-groq) covers creating a private `.env`, verifying free-tier access, obtaining project consent and restarting. Groq receives text context only. Gemini can also receive selected stills with separate permission. Never submit sensitive material or commit keys. See [troubleshooting](docs/TROUBLESHOOTING.md).

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript in the browser"] <-->|Loopback HTTP| API["FastAPI / Uvicorn"]
    API <--> DB[("SQLite · projects, revisions, jobs")]
    API --> Source["Managed source + FFprobe"]
    Source --> Analysis["Worker · Whisper, audio and visual evidence"]
    Analysis --> Local["Local V4 ranking"]
    Analysis -.->|Explicit consent| Providers["Gemini or Groq"]
    Providers -.-> Validate["Validate suggestions against evidence"]
    Validate --> Plan["Editable plan"]
    Local --> Plan
    API -->|Manual range and captions| Plan
    Plan --> Preview["FFmpeg preview"]
    Preview --> Review{"Editor review"}
    Review -->|Revise| Plan
    Review -->|Approve saved version| Export["FFmpeg export"]
    Export --> Files["MP4 · SRT · ASS · JSON"]
```

The [backend](backend/) serves the [built frontend](frontend/) and API from the same origin. A persistent queue runs one worker by default. Source-relative timings let revisions reuse measurements while keeping edits separate from the original. See the [module map and data flow](docs/ARCHITECTURE.md).

### Technology stack

| Technology | Role |
| --- | --- |
| Python 3.12, FastAPI, Uvicorn, Pydantic | Local API, worker orchestration, request and edit-plan validation |
| React, React DOM, TypeScript | Bilingual editor, playback, review controls and recoverable browser drafts |
| Node.js, npm, Vite | Frontend dependencies, type-check tooling and production build |
| SQLite | Local project, revision, campaign, usage and job records with versioned migrations |
| FFprobe, FFmpeg, libass | Inspect streams, extract evidence, cut and reframe video, render captions and encode previews and exports |
| Faster Whisper, CTranslate2, ONNX Runtime | CPU INT8 transcription and voice activity detection through Faster Whisper’s ONNX VAD implementation |
| OpenCV, NumPy, optional YuNet | Frame measurements, face detection and experimental motion analysis for speaker framing |
| Google Gen AI SDK, HTTPX | Optional Gemini selection and review, and text-only Groq requests over HTTP |
| pytest, FastAPI TestClient, Playwright, Edge | Backend, media and provider-boundary tests plus browser workflows |
| PowerShell, Git | Local setup, diagnostics, build and test scripts, source versioning and release snapshots |

[Python lockfile](requirements.lock.txt) · [Frontend lockfile](frontend/package-lock.json) · [Third-party inventory](docs/THIRD_PARTY.md)

## Engineering safeguards

- **Revision integrity.** Drafts are scoped to the project and parent revision. Save before closing the tab. Export requires approval of the saved version. Suggested edits, campaigns and pause cuts also require a rendered preview before approval.
- **Recovery.** Interrupted jobs can be requeued on startup. The queue exposes cancellation, waiting and failure states. Check Doctor for missing tools, models and local limits. Provider failures leave manual editing available.
- **Privacy.** Keep the server on loopback. Local request checks provide no multi-user authentication. Treat managed media, SQLite files, drafts, caches and manifests as private. The link importer restricts destinations and rejects redirects. External analysis is opt-in and subject to local request budgets.

## Verification

Run from the project root after setup. Omit `-Browser` to skip Edge.

```powershell
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\scripts\test.ps1 -Browser
```

| v0.1.0-alpha.2 source archive on prepared Windows | Observed result |
| --- | --- |
| TypeScript and Vite | Passed |
| pytest | 181 collected, 177 passed, 4 skipped |
| Playwright | 15 passed |
| Startup and manual workflow | UI and API returned HTTP 200. Import, trim, Cyrillic caption, preview, approval, export and playback passed. |
| Media verification | FFmpeg decoded all 90 frames of a silent three-second 720 × 1280 H.264 export. |

Three checks cover private diagnostic scripts excluded from this snapshot. One requires optional YuNet weights. Provider tests use mocks. This run reused a prepared Python environment and offline npm cache. It establishes neither clean-machine installation nor audio sync. See the [developer handoff](docs/DEVELOPER_HANDOFF.md).

## Project status and development

**v0.1.0-alpha.2 · Active development is temporarily paused** while the founder gains practical clipping experience. The founder sets product priorities and makes release decisions. AI tools assisted with architecture planning, implementation, documentation and tests. A separate QA pass checked the packaged source independently of the development checkout and reproduced missing test imports. The packaging fix moved synthetic examples into a standalone helper and made private diagnostic skips explicit.

The next step is to compare suggestions with independently marked passages on authorized recordings. The [roadmap](docs/ROADMAP.md) covers editorial quality, framing, correction effort and potential commercial pilots. A hosted product remains exploratory. Long sessions, unusual codecs, speech accuracy, live providers and commercial demand still need evaluation.

[Changelog](CHANGELOG.md) · [Known limitations](docs/DEVELOPMENT_STATUS.md) · [Evaluation protocol](docs/BENCHMARK_PROTOCOL.md)

## Licensing

No project license is granted with this snapshot. Distribution terms remain under founder review. Dependencies, external services and optional model weights have separate terms. See [third-party notices and outstanding checks](docs/THIRD_PARTY.md).
