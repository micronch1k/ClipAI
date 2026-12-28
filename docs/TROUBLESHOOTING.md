# Troubleshooting

- Startup failed or lock busy. One server may own the data directory. Check http://127.0.0.1:8765/api/v1/health and close the original server before restarting. CLIPAI_PORT controls the port. CLIPAI_DATA is an optional process environment variable. Keep the directory local and private.
- Doctor missing H.264, AAC, ass or FFprobe. Run scripts/setup.ps1. Check archive checksums before substituting binaries. The render graph uses modern FFmpeg features. Test other versions before relying on them.
- Browser cannot play a source. Edge may lack its container or codec even if FFmpeg can decode it. Try a short Fit preview, or prepare an authorized H.264/AAC copy. Inspect a failed render's data/<project>/<job>.log locally.
- A missing model causes WAITING_FOR_INPUT. Choose an already cached model or start a new job with first download enabled. Check internet access, write access to data/models and required runtime libraries. Never share private content for troubleshooting.
- Empty transcript. Check the source audio track and language. VAD may miss faint speech. No-audio sources still support manual clipping. Edit low-confidence words before approval.
- 401/403 or unsupported schema. Check model access, region and key locally. 429 or budget reached. Check the actual AI Studio limits. Do not enable billing to resolve a queue error. Resume after verifying capacity. Completed windows are cached. Failed or incomplete outputs never grant approval.
- Missing project files. Restore from your local backup or re-import the original. Preserve data/clipai.db, associated WAL files and project folders together when backing up with the server stopped. Do not expose this application on the LAN or internet.
- Git dubious ownership in this workspace. The sandbox created the local repository. If you trust this checkout, run Git with a command-scoped -c safe.directory=<absolute-project-path> option instead of altering global settings.


- HTTP 504. A timed-out Gemini request can still consume budget. Use Find offline highlights or Auto Edit Range without an upload. Resume a waiting external job only when you intend to submit the outstanding evidence again.
- A PLANNED preview is waiting for a free processing slot. A failed job retains its diagnostic. Fix the settings and render a new version for invalid timing, zoom or caption errors. Resume an unchanged job only for a transient failure.
- A webcam can be marked on a paused source frame. If it moves between shots, switch to stage. Use the preview warning and the parent comparison before approving.
- Offline speech smoke test. Only with an authorized two-minute Russian speech fixture at data/qa/v2/source.mp4 and a cached multilingual small model, run .\.venv\Scripts\python.exe -m scripts.browser --speech. This runs in its own database with the Gemini key disabled. It writes the local test outputs under data/qa/v2.
