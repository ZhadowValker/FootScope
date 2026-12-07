# FootScope Lab – test results

How we know the walking lab measures what it says. Every number here comes from an automatic test or a recorded check; the tests run again on every change (GitHub Actions).

## 1. Computer-made walker (known true values)

A computer-made person walks with a known speed, cadence (steps per minute), step length, step width and stance time (foot on the ground). Two virtual phones film it the way the real set-up is recommended (both in front, each 40° off the walking line, 1 m high). We add realistic problems: 2 pixels of jitter, 5 % missing points, 2 % left/right leg mix-ups by the AI.

| Walking style | Measured vs true |
|---|---|
| Normal (1.25 m/s, 110 steps/min, 10 cm step width) | step length 68.2 vs 68.2 cm · cadence 110.0 vs 110 · speed 1.251 vs 1.25 m/s · step width 9.9 vs 10 cm |
| Slow (0.9 m/s, 96 steps/min, 14 cm width) | all within the limits below |
| Fast (1.45 m/s, 120 steps/min, 7 cm width) | all within the limits below |

Pass limits (test `test_truth_walker_two_phones`): step length ±2 cm, stride length ±3 cm, cadence ±2 steps/min, speed ±3 %, step width ±2 cm, stance ±5 percentage points, foot angle ±3°. The knee bend range stays within 3° of the noise-free value.

Honest note: heel strike and toe off are found about 1–2 frames (0.02–0.03 s) from the true moment, which is in line with published results for this kind of method. This is why stance % carries about ±4 points.

## 2. Real walk: cross-check with OpenCap

Same two iPhone videos of a person walking toward the cameras (OpenCap test data, `sync_2-cameras`). FootScope Lab's own result compared with OpenCap's published result for the same videos (`benchmarks/opencap_crosscheck.json`):

| Measure | FootScope Lab | OpenCap | Difference |
|---|---|---|---|
| Walking speed | 0.855 m/s | 0.855 m/s | 0 |
| Step length | 55.3 cm | 54.7 cm | 0.6 cm |
| Cadence | 93.1 /min | 95.6 /min | 2.5 |
| Stance (foot on ground) | 69.7 % | 71.4 % | 1.7 points |
| Knee bend range | 55.0° | 57.7° | 2.7° |
| Hip swing range | 39.7° | 41.5° | 1.8° |
| Step width | 6.8 cm | 10.0 cm | 3.2 cm |
| Cameras agree within | 1.4 px | – | – |

The trial is short (about 2 strides per side), so cadence and stance rest on few steps. Step width differs because the two AI models put the heel point in slightly different places; it is a "Medium" confidence measure.

What we learned: in this test data the two camera folders are crossed (camera 0's video sits with camera 1's calibration). FootScope Lab now **detects and fixes this automatically** by checking which pairing gives steady bone lengths and agreeing cameras. It also found "up" from the body because this calibration board lay flat.

## 3. Whole app dress rehearsal

The same walk played through **two headless Chrome browsers acting as phones** (fake cameras showing the real videos): join with the code → choose Camera A/B → PC presses Record (countdown + beep) → browsers record with their built-in recorder at 30 fps → videos sent over HTTPS in pieces → processing → results and report.

- Processing time: 49 s for two 13-second videos on a 4-core computer without a graphics card.
- Step length 54.8 cm (OpenCap 54.7 cm), knee bend range 56°, cameras agree within 2.0 px.

| | |
|---|---|
| ![Phone: choose camera](images/03-phone-role.jpg) | ![Processing](images/11-pc-processing.jpg) |
| ![Results](images/12a-pc-results-top.jpg) | ![3D view](images/12b-3d.jpg) |

![Report](images/13-report-top.jpg)

(Screenshots that show the test person's face are not published.)

## 4. Real 4-camera lab sample (Pose2Sim, BSD licence)

One person balancing on a treadmill, 4 cameras with a lab calibration (`lab/samples/pose2sim_demo`). Stored baseline: `lab/benchmarks/baseline.json`; CI fails if results get worse.

| Check | Result |
|---|---|
| Person found | 100 % of frames in all 4 cameras |
| Any 2 cameras vs all 4 | legs 2–7 cm apart, feet 2–5 cm |
| Cameras agree within (2-camera pairs) | 3–10 px |
| Thigh and shin length over time | steady within 2–4 % |

## 5. Body-point models compared (CI, real 4-camera sample)

| Model | 3D on frames | Cameras agree (2-camera pairs) | Bone length steadiness | Time (CPU) |
|---|---|---|---|---|
| MediaPipe Pose heavy (default without a graphics card) | 89.5 % | 6.4 px | 2.7 % | 33 s |
| RTMPose-m Halpe26, with toe points (default with a graphics card) | 100 % | 6.4 px | 2.3 % | 139 s (much faster on a graphics card) |

Produced by `lab/scripts/compare_backends.py`, run automatically on every change.

## 6. Sync (lining up the videos)

| Test | Result |
|---|---|
| Beep (2–6 kHz chirp) in loud noise with a door bang | found within 2 ms at 4 different delays |
| Recording with no beep | correctly rejected (falls back to movement) |
| Movement matching, computer-made and real video, shifts of −7, 3, 12 frames | recovered within 1 frame |

## 7. Not yet done

- A study with patients against a gait laboratory (talc footprints + tape measure is a cheap first step).
- RTMPose on the real walking videos (only checked on the 4-camera sample so far).
- Testing on real Android phones and iPhones in a clinic.
