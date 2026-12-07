# FootScope Lab – Project Plan v2

> **Goal:** a free, private, 2-phone "walking lab" that runs on one clinic PC, so people who cannot pay for a gait lab still get an honest movement and foot check.
>
> v1 of this plan was red-teamed by a review agent and checked against the research (`docs/research/clinical-evidence.md`) and the screen design (`docs/design/ux-spec.md`). This v2 records what changed and why.

## 1. Who it is for

| Person | Needs |
|---|---|
| Clinician (podiatrist, physio, community health worker) | Quick set-up, one button to record, a report they can explain |
| Patient | Short session, shorts or tight clothes, nothing uploaded |
| Clinic with little money | Phones they already have + one Windows PC. No paid software. No internet needed after install |

## 2. Decisions taken in v2 (changes from v1)

| # | Decision | Why |
|---|---|---|
| D1 | PC screen only on `http://127.0.0.1:8080` (this computer only). Phones join on `https://<PC address>:8443` with a **session code** from the QR | Patient videos cannot be reached by other devices on the Wi-Fi. Localhost needs no certificate warning |
| D2 | Phones placed **both in front**, each **30–40° off the walking line** (60–80° apart), 0.5–0.9 m high, person **walks toward** the phones, portrait | OpenCap and Pose2Sim evidence (research §5). Overrides the side/end placement in the first UX draft |
| D3 | Calibration: printed **ChArUco board standing upright** about 2 m in front of the phones (A4/A3/A2 sizes); floor and "up" found from the patient's feet and body; import a file as an option. *(Changed during S4: a sheet lying flat on the floor is only ~10 pixels tall from a phone 4 m away at hip height.)* | Works with any printer; height and lean of the board do not matter |
| D4 | Sync: PC plays a **chirp** (2–6 kHz, 0.3 s) at start and end; phones record with audio clean-up off. Cross-checked with movement matching | Under 1 frame; second chirp measures drift |
| D5 | Measures in two tiers: **core** (speed, cadence, step/stride length & width, stance/swing/double support, symmetry, knee & hip bend) and **experimental** (knock-knee, pelvis drop, foot angle, trunk lean, ankle) | Two phones + AI cannot yet measure the experimental ones reliably (research §1.7) |
| D6 | Not reported at all: twisting/rotation angles, foot roll in/out, front-back pelvic tilt | Not reliable from video (research §1.7) |
| D7 | Keypoint model: **MediaPipe Pose heavy** by default (CPU, heel + toe). **RTMPose (Halpe26)** as an option, made default only if it wins the benchmark | MediaPipe works everywhere offline; RTMPose weights must be bundled first |
| D8 | Engine is a **command-line program first**; the server is a thin layer on top | Testable, scriptable, debuggable |
| D9 | Patient = **code**, not name, by default. Consent tick-box, delete button | Health data privacy (research §6.3) |
| D10 | Every number has a confidence label and a stride count. Every report carries the safety banner, software version and quality flags | Research §6.2 |
| D11 | Uploads are resumable chunks with checksum; the phone keeps the video until the PC confirms | Never lose a recording |
| D12 | Benchmarks stored in `lab/benchmarks/baseline.json`; CI fails if results get worse | "Results speak", Karpathy loop |

## 3. Architecture

```
 Phone A ─┐   https://PC:8443 (session code)      ┌── PC screen http://127.0.0.1:8080
 Phone B ─┼── record on PC signal, chirp, upload ─┤
          │                                       │
          ▼                                       ▼
   ┌──────────────── FootScope Lab server (FastAPI, Python) ─────────────────┐
   │ sessions store (data folder, may be an external drive)                    │
   │ job runner ──► ENGINE: media → sync → calibrate → keypoints → 3D →        │
   │                clean → events → metrics → quality → report                │
   └───────────────────────────────────────────────────────────────────────────┘
```

Engine modules (`lab/footscope_lab/`): `media` (frames + timestamps + audio, PyAV), `sync` (chirp + movement), `calibration` (cameras, Qualisys import, ChArUco, floor markers), `keypoints` (MediaPipe / RTMPose), `triangulate` (weighted DLT + left/right fix), `clean` (gap fill + Butterworth 6 Hz), `events` (Zeni + foot-speed refinement), `metrics`, `quality`, `report`, `pipeline`, `store`, `server`, `synth` (truth walker).

World coordinates in the engine: metres, **Z up**, floor Z = 0 (the research doc writes Y up; formulas are the same with the axes renamed).

## 4. How we prove it works

| Test | Data | Pass bar |
|---|---|---|
| A1 Calibration import | Pose2Sim sample (Qualisys file) | 2-camera reprojection < 10 px |
| A5/A6 Real 3D | Pose2Sim 4-camera sample | 4-camera median reprojection ≤ baseline; 2 vs 4 cameras ≤ 70 mm legs |
| A7 Bone lengths | Pose2Sim sample | thigh/shank length varies < 5 % |
| A8 Movement sync | Sample shifted by known frames | within 1 frame |
| A9 Chirp sync | Synthetic audio with noise | within 2 ms; no chirp → rejected |
| A10 Truth walker | 2 virtual phones, 2 px noise, 5 % missing, 2 % swaps | step length ±2 cm, cadence ±2 /min, speed ±3 %, stance ±5 points, knee range ±3° |
| A12 End-to-end | Upload → process → report through the server API | report produced |
| A14 Repeatable | Run twice | identical numbers |

## 5. Sprints (agile, each ends with green CI)

| Sprint | Outcome | Status |
|---|---|---|
| S0 Plan | Plan v2, research, UX spec, Kanban, CI | done |
| S1 Baseline | Engine end-to-end on sample data (CLI) | done (baseline stored) |
| S2 Truth | Truth walker, sync, metric tests, real-walk cross-check with OpenCap | done |
| S3 Capture | Server, phone page, pairing, chirp, upload, PC screens | done (dress rehearsal with browser phones) |
| S4 Calibration for clinics | Upright ChArUco board (A4–A2), floor and "up" from the feet, camera self-check, crossed-video fix. A4 floor markers moved to later: a sheet lying flat is too small in the picture from 4 m | done (v0.1) |
| S5 Windows | Installer, data folder on external drive, certificate, firewall rule, self-test | done, checked by CI on Windows |
| S6 Hardening | Plain-language docs, error messages, release | in progress |
| Later | RTMPose default if better, native phone apps, pressure plate, validation study | |

## 6. Risks and answers

| Risk | Answer |
|---|---|
| Clinic Wi-Fi blocks phone ↔ PC | Firewall rule at install, connection test page, Windows Mobile Hotspot as plan B, "add videos from files" as plan C |
| Phones need HTTPS for the camera | Self-signed certificate with all PC addresses; phone shows the exact taps to accept it once |
| Uneven phone frame rates | Real per-frame timestamps; keypoints resampled to one timeline |
| Left/right leg mix-ups | Per-camera swap test + over-time continuity check |
| Numbers read as a diagnosis | Banner on every screen and page; experimental tier hidden by default |
| Accuracy unproven on patients | Marked "not yet validated"; a validation study is a later phase (talc footprints + tape measure as a cheap check) |
