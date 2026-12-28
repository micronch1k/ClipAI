# Windows workflow guide

From the project folder in PowerShell, run the following. On an already prepared checkout only the last command is necessary. Double-click **Start ClipAI.cmd** to start a prepared copy and open the browser after the server is ready. Keep that console open while working.

~~~powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\start.ps1
~~~

Open [ClipAI](http://127.0.0.1:8765/). Use Ctrl+C in the startup console to stop. If unsigned scripts are restricted, use a process-scoped invocation such as `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1`. Do not change the system execution policy.

### Clean setup

Use 64-bit Python 3.12 and Node 24 LTS, tar.exe and curl.exe. The setup script can use a compatible Codex runtime on PATH or an existing Python launcher. Pass -PythonPath with an absolute python.exe if necessary. Install nothing globally with these scripts. They create .venv and .tools, check FFmpeg 9.1 and npm 11.6.2 archives against SHA-256, install pinned wheels and npm packages, then type-check and build React. The first setup needs network access. Run .\scripts\build.ps1 after frontend changes. Keep frontend/dist for offline launch. Microsoft Edge is needed for the optional browser test.

For experimental active-speaker framing, use `.\scripts\setup.ps1 -IncludeYuNet` during setup. This downloads a checksum-verified face detector from OpenCV on Hugging Face. Default setup omits it. Existing local copies remain usable. The experimental path can fall back to the standard layout.

## Automatic editing

1. Confirm rights in Library and import a local video. In Advanced Studio, open Transcription & moments to select a language and cached Whisper size. On an empty cache explicitly permit the model download. Use multilingual small for Russian if available. The UI prefers the configured model when cached, then small, then another cached model.
2. Choose Podcast Viral, Gaming and Streamer, Educational Creator or Clean Minimal. Customize preset stores non-secret choices for this project in this browser. The cross-project zoom switch applies to future automatic edits. For fixed webcams, pause on a representative source frame, enable manual region reuse, choose Select from current source frame and drag a rectangle. Use stage when the camera moves between corners or disappears. Stage preserves the entire screen over a blurred surround.
3. For Gemini, read the privacy section below, authorize this project and choose **Auto Generate Clips**. Text-first discovery compares overlapping windows and may return no results. Review and stills require separate choices. For local-only use choose **Find offline highlights** to compare structural cues across the source, or set In and Out and choose **Auto Edit Range** to work on a known passage. Local V4 shows heuristic points and observed cues. Audience and duration preferences work without consent. The optional campaign topics and excluded phrases are comma-separated and matched against normalized transcript words. Check free-text rules manually. Before Gemini selection, review the local estimate of uncached windows and remaining budgets. If needed, run a full local transcription first, then request selection again. The range snaps to intersecting spoken words and processes only intersecting two-minute chunks. The SRT covers the processed chunks.
4. Watch the status and open **Review edit** for the desired clip. Each qualifying result receives an editable version and a real queued MP4 preview. If processing pauses at a budget, earlier available drafts remain accessible. Inspect the source, play the preview, correct words and boundaries and verify the proposed framing. The automatic genre confidence is heuristic. Hook suggestions stay off until accepted. Save and preview every changed version before approving.
5. Use **Approve version** and **Export MP4**. Jobs includes the video, subtitles and manifest for each render. To compare a variation, open an approved V2 edit, select a different preset and click **Create variant with preset**. Replanning uses cached source measurements and corrected cues. Review the new pacing, framing, caption styling and hook independently. Compare with parent revision shows both previews. Adjust warmth, edge fade, zoom events and timing under Timing, overlays & audio. Exporting never publishes.

## Manual edit

1. In Library, confirm your permissions. Import a local video or an authorized, directly downloadable public HTTPS link. The importer excludes redirects, private destinations, signed URLs and web pages. No extraction from streaming platforms. The managed copy consumes additional disk space.
2. Use the source player, Set in / Set out or seconds fields. Fit preserves the frame. Crop provides manual position and optional emphasis at the playhead. Follow face and Auto split revert to Fit when samples are unreliable. Check the reported layout in Jobs.
3. Add source-relative captions by hand, import a UTF-8 SRT, or use Transcription & moments. Choose tiny if already cached, or explicitly enable the first Hugging Face download for the chosen model. Whisper uses multilingual CPU INT8 and VAD. Select en or ru if automatic detection is unreliable. The example configuration selects base. Tiny trades accuracy for speed. Optional larger models can consume considerable disk and RAM.
4. Use Replace captions from transcript to fill the selected interval, or Review on a recommendation. This replaces the current cue list. Save a version first if keeping an earlier edit. Verify speaker framing, words, punctuation and boundaries. Review measured pause cuts and restore any important pauses. Word highlighting requires word timings. Phrase SRT imports stay phrase-level. A proposed headline must be explicitly accepted.
5. Save version, Preview, watch the vertical result and approve the exact version. Use Export MP4. The approval gate requires a rendered preview for suggested clips, campaigns or pause cuts. To compare edits, save a version and branch from it with the version menu. Editor changes are held as drafts per project and parent revision, including a separate New clip draft. After reloading, reopen the project in the same tab and check the Revision menu for draft markers. Use Save version before closing the tab or whenever the memory-only warning appears. Discard draft requires confirmation. Cancel keeps the changes. Saving from an older parent asks before branching. A changed plan must pass the normal approval workflow again.
6. Download video.mp4, text.srt, text.ass and manifest.json from Jobs. Files live in data/<project ID>/<job ID>/. The manifest includes private edit details and may contain campaign notes. Share only intended deliverables. Project storage deletion removes managed sources, jobs, outputs, revisions and outcomes. Export backups first.

### Optional Groq

For text selection only, verify free access and obtain project permission first. Copy the example as described below, set GROQ_API_KEY locally and set GROQ_FREE_TIER_CONFIRMED=true only after verification. Restart, select Groq and review the consent prompt before sending transcript and campaign context. Leave disabled for private material.

### Optional Gemini

Skip this section for manual editing. Keep .env local. **Never enter a key in .env.example, commit credentials or paste them into chat.** The following command only creates the local file if missing.

~~~powershell
if (!(Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
~~~

Open .env in a local editor. Set GEMINI_API_KEY and GEMINI_MODEL. Verify your project's actual [limits](https://aistudio.google.com/rate-limit), billing status and [model pricing](https://ai.google.dev/gemini-api/docs/pricing) in [Google AI Studio](https://aistudio.google.com/). Use a project without billing. Only after confirming Free Tier set GEMINI_FREE_TIER_CONFIRMED=true. The local flag is a user declaration. Neither it nor a successful models.get verifies your remaining credits. Restart the app. Only with project consent, the optional metadata check contacts Google.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.model_check
~~~

Google can process free-tier submissions to improve services under the [terms](https://aistudio.google.com/docs/terms). Do not submit sensitive or unauthorized material. Running Auto Generate Clips with project consent sends transcript windows, numeric evidence, audience details and campaign fields to Google. Second review consumes additional requests. Stills require both ALLOW_GEMINI_IMAGE_UPLOADS=true and explicit review permission. No video or raw audio goes to Gemini. Platform suggestions have separate confirmation. The app does not switch providers or activate billing.

The example limits are local safeguards. They use rolling 60-second and 24-hour windows and a cumulative project request limit. Changing .env requires restart. Open Doctor to see actual usage and local limits. Resume a waiting job only when the cause is resolved. Missing key, quota or network do not block manual edits.

## Campaigns and feedback

Create or attach a campaign inside the editor before analysis. Enter the actual offer rules, eligible platforms, duration, disclosure, editing restrictions and date verified. Check any specific offer and [Whop terms](https://whop.com/content-rewards-terms-of-service/) yourself. A local check does not establish eligibility. Save the edit after changing the campaign. Write separate platform text and verify every suggested claim. Use the approved version checkboxes for batches of up to five available slots. Outcomes records actual observations per completed export. The review score measures editorial potential only. Changing the weight profile requires a new analysis selection. The original baseline stays available.

## Testing and diagnostics

- See [development handoff](DEVELOPER_HANDOFF.md) for the latest verified build and limitations.
- After setup, run `.\.venv\Scripts\python.exe -m pytest --collect-only -q` from the extracted root. Run `.\scripts\test.ps1 -Browser` for the offline build, pytest and Edge suite. Omit `-Browser` if Edge is unavailable. Tests need no keys, private media or model downloads.
- The source ZIP includes synthetic selection examples. Two Gemini tests and one Groq test skip because the private diagnostic scripts are excluded. Other provider tests use mocks. One additional inference test skips without optional YuNet weights.
- Run .\.venv\Scripts\python.exe -m scripts.benchmark for a generated ten-minute no-audio benchmark.
- See [architecture](ARCHITECTURE.md), [status](DEVELOPMENT_STATUS.md), [troubleshooting](TROUBLESHOOTING.md) and [editorial evaluation](BENCHMARK_PROTOCOL.md).


## Campaign Intelligence V1

In Studio, open **Campaign & batch**, name the profile and paste the original instructions, one requirement per line. For example:

```text
Duration: 18–30 seconds
Preferred topics: camera, exposure
Excluded phrases: betting, casino
Captions required
Disclosure: #ad
Verify logo placement
```

Use **Review extracted rules**, inspect manual items, then **Confirm proposed fields**. Check all editable values, including existing fields absent from the brief. Use **Create & attach** for a separate campaign. Updating a shared profile affects every attached project. Run **Find offline highlights** with an overlapping duration range. Review excluded ranges and check each draft. Add the disclosure to each populated platform description. Verify manual requirements yourself before preview and approval. If rules change, save and review a new revision before exporting. No automatic publishing.
