# Development status · 0.1.0 alpha

The local release candidate supports the following workflows. Internal feature versions identify individual engines.

| Area | Available | Review still needed |
| --- | --- | --- |
| Import and editing | Managed local files, restricted direct HTTPS import, manual in/out, drafts and revision branches | Browser codec support, storage pressure, long timelines and unusual source offsets |
| Generation | Quick Generate, Whisper CPU transcription, Local V4 highlights, range edits, preset variants | Missed setups, incomplete endings, false positives and language coverage |
| Composition | Fit, crop, stage, webcam, conversation layouts, optional speaker direction | Tiny faces, reaction timing, scene changes, text occlusion and fallback frequency |
| Captions | UTF-8 SRT, phrase grouping, timed emphasis, review flags and explicit corrections | Names, units, numbers, punctuation and timing seams |
| Delivery | Preview, approval, single and batch MP4, manifests, campaign brief review, metadata and outcomes | Manual compliance checks, actual creator performance and playback on other hardware |
| Providers | Optional Gemini and Groq adapters | Live access, quotas and quality unverified for this candidate. Previous Gemini timeouts remain relevant. |

Manual editing requires no model. Whisper needs a separate initial download for uncached sizes. Experimental speaker direction needs YuNet. A changed shared campaign can require a new revision and approval. Save drafts before closing a tab.

The candidate has no multi-user isolation, hosted service, billing or automatic publishing. No commercial quality or earnings claim has been validated. See the [roadmap](ROADMAP.md) and [handoff](DEVELOPER_HANDOFF.md).
