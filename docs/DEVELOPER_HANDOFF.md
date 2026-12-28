# Developer handoff · 0.1.0 alpha

Start with [the README](../README.md), [architecture](ARCHITECTURE.md), [status](DEVELOPMENT_STATUS.md) and [roadmap](ROADMAP.md). See [testing and diagnostics](GUIDE.md#testing-and-diagnostics) for checks that work with this snapshot.

## Reproduce the baseline

1. Inspect git status and preserve unrelated changes. Use Windows x64, Python 3.12 and Node 24. From the root run the following in PowerShell. Omit -IncludeYuNet for a model-free setup. The real speaker inference test then skips if weights are absent.

~~~powershell
.\scripts\setup.ps1 -IncludeYuNet
.\scripts\doctor.ps1
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\scripts\test.ps1 -Browser
.\scripts\start.ps1
~~~

The public ZIP includes synthetic cases in `scripts/selection_examples.py`. Expect three private diagnostic tests to skip (two Gemini and one Groq), plus one YuNet test for model-free setup.

2. The test script builds TypeScript and Vite before pytest. Edge tests launch a separate loopback server on port 8766 with synthetic video, blank provider keys and a new data/qa directory. If shared Windows temp cleanup fails, in a fresh PowerShell session set both TEMP and TMP to a new writable directory before testing. Never point pytest temporary storage at an existing project.
3. Open http://127.0.0.1:8765/. Import an authorized recording, make a manual clip, add a caption, preview, approve and export. Check playback and reopen the saved revision. For local generation use a cached Whisper model. Confirm an edited draft cannot silently replace an approved export.
4. Stop the server before backing up the complete data directory including SQLite sidecars. To test upgrades, set the process variable CLIPAI_DATA to a separate restored copy. Restore the matching code and backup together for rollback. Never test migrations on the only copy.

## Next change

Start with a held-out editorial baseline. Compare manual timestamps to local.py candidates. Record whether rejection came from transcription, boundaries, ranking or presentation before changing weights. Use tests/test_smart_selection.py for offline evidence cases, tests/test_caption_review.py for grouping and frontend/smoke.spec.cjs for playback and UI review. Verify existing revisions keep their original behavior.

Keep dependencies project-local. Never stage keys, weights, private reports or media. Leave live providers disabled during QA. Obtain explicit free-tier confirmation and project consent before any Gemini request, including probes. Do not publish or change licensing without founder approval. Run the test suite and record evidence before changing release status.
