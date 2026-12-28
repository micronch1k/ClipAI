# Third-party review · 0.1.0 alpha

Scope is the source candidate and the prepared Windows environment. This inventory records declared licenses. Binary redistribution and commercial terms still need review.

| Component | Evidence | Release handling |
| --- | --- | --- |
| Python | All 58 requirements.lock.txt versions matched installed distribution metadata. Declarations include MIT, BSD, Apache, ISC, PSF, MPL and mixed licenses. certifi uses MPL-2.0 and tqdm declares MPL-2.0 AND MIT. | Install in .venv. Review wheel contents separately, especially PyAV, OpenCV, NumPy, ONNX Runtime, faster-whisper VAD and native libraries. |
| Frontend | frontend/package-lock.json lists 74 dependencies including platform variants. 34 MIT, 26 Apache-2.0, 12 MPL-2.0, one ISC and one BSD-3-Clause. React and React DOM declare MIT. | Build locally. Preserve applicable notices and review bundled code before shipping dist. |
| Tooling | Local npm 11.6.2 declares Artistic-2.0. The Gyan FFmpeg 9.1 essentials executable reports GPL version 3 or later with ffmpeg -L. | Setup verifies both archive hashes. Keep executables and archives out of source distribution. Review matching source, notices and codec rights before any binary package. See [FFmpeg licensing](https://ffmpeg.org/legal.html). |
| YuNet | [OpenCV March 2023 model](https://huggingface.co/opencv/face_detection_yunet/blob/main/face_detection_yunet_2023mar.onnx) matches SHA-256 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4. [MIT notice](../backend/yunet/LICENSE) retained. | Optional setup download. No weights in the candidate tree. |
| Speech and external services | faster-whisper declares MIT. google-genai declares Apache-2.0. | Check the selected weight repository and provider terms independently. No cached speech weights, keys or service access included. |

Repeat the metadata comparison after lock changes. Inspect the actual package, including transitive binary components, before approving redistribution. No ClipAI license is granted by these dependency notices.
