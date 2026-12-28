# ClipAI v0.1.0-alpha.2

Windows x64 · Source-only prerelease · Local evaluation

ClipAI turns authorized long recordings into reviewable portrait edits. Start with a manual range or use local transcription to find candidate passages. Check captions and framing, approve the saved revision and export an MP4 with subtitle files.

## What changed

- Fixed five collection failures in the packaged test suite by separating synthetic selection examples from a development benchmark.
- Isolated three tests of excluded diagnostic scripts. All other provider tests can run with mocks.
- Updated setup, test and project documentation. No application behavior or database schema changes from alpha.1.

## Verification and limits

On a prepared Windows machine the alpha.2 source suite collected 181 tests. 177 passed and four skipped, including the optional YuNet test. All 15 Playwright checks passed. Manual playback and full decode passed on a silent synthetic export.

Use the [Windows guide](GUIDE.md) for setup and configuration. A clean Windows installation, audio sync, real speech quality and live providers still need verification. No executables, weights, source recordings, provider access or project license are included. Review [third-party terms](THIRD_PARTY.md) before distribution.

Development is temporarily paused while the founder gains practical clipping experience.
