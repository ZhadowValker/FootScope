# FootScope Lab – a free 2-phone walking lab

FootScope Lab turns **two ordinary phones and one Windows computer** into a simple walking lab. It is for clinics and people who **cannot pay for a gait laboratory** (a room with special cameras that measures how a person walks).

- The two phones film the patient walking from two sides.
- The computer combines both videos into a **3D stick figure** (a moving skeleton made of lines).
- It works out walking speed, step length, how much the knees and hips bend, left vs right differences and more.
- It prints a plain-language report.
- **Nothing is uploaded to the internet.** Videos and reports stay on your computer or your external drive.

> **Safety:** FootScope Lab is a **screening aid, not a diagnosis**. It has not yet been checked against a real gait laboratory with patients. Results can be wrong. A qualified clinician should always look at them.

![Results screen](../docs/images/12a-pc-results-top.jpg)

---

> **Camera box option:** instead of two phones and a Windows PC, FootScope Lab also runs on a **Raspberry Pi 4B with two USB cameras** fixed in the room. See [docs/RASPBERRY-PI.md](../docs/RASPBERRY-PI.md).

## 1. What you need

| Item | Notes |
|---|---|
| A Windows 10 or 11 computer | A graphics card (for example NVIDIA) makes it faster, but is not needed |
| Two phones | Any recent Android phone or iPhone with Chrome or Safari. Charged. |
| Wi-Fi | The phones and the computer on the **same** Wi-Fi. No Wi-Fi? Turn on "Mobile hotspot" in Windows Settings and connect the phones to the computer. |
| Two stands | Tripods, or a stack of books on chairs. The phones must not be held by hand. |
| A printer | To print the calibration board (a black-and-white pattern that tells the computer where the phones are) |
| A walkway | About 6 m (metres) long, with good light and a plain background |
| Optional: an external drive | To keep the videos off the computer's main drive |

---

## 2. Install (once, needs internet)

1. Download FootScope from GitHub (green **Code** button → **Download ZIP**) and unzip it, for example to `C:\FootScope`.
2. Open the folder `lab\windows` and double-click **`Install FootScope Lab.bat`**.
3. Follow the black window. It:
   - installs Python just for FootScope Lab (nothing else on the computer changes),
   - downloads the AI model (about 30 MB) so it later works **without internet**,
   - asks **where to keep videos and reports** – press Enter for the suggestion, or type a folder on your external drive, for example `E:\FootScopeData`,
   - asks Windows for permission so the phones can connect (click **Yes**),
   - puts a **FootScope Lab** icon on the Desktop,
   - runs a **self-test** and says "everything works".

If Windows shows "Windows protected your PC", click **More info → Run anyway** (the installer is not signed yet).

---

## 3. Print the board (once)

1. Start FootScope Lab (Desktop icon). A black window opens – **keep it open** – and the FootScope screen opens in your browser.
2. Go to **Settings → Print the board**. Choose **A3** if you can (A4 also works, closer to the phones).
3. Print at **100 % size** (turn off "fit to page"). Measure the 10 cm line with a ruler.
4. Glue the print to stiff card so it stays flat.

---

## 4. Set up the room

```
                 start line
                     |
                     |   patient walks TOWARD the phones
                     v
                     |
              [board, upright, only for the photos]
                     |
        Phone A  ◣   stop line   ◢  Phone B
     (left phone)                  (right phone)
       each phone about 30–40° off the walking line (60–80° apart)
       upright, 0.5–0.9 m high (knee to hip), on a stand, 4–6 m from the start
```

- Both phones go **in front of the patient**, one on each side, pointing at the walkway. "Left" and "right" are as you stand behind the phones and look down the walkway.
- The patient must be in the picture **from head to toes** for the whole walk.
- Good light, no other people walking through.

These positions come from published research on 2-camera systems (OpenCap, Pose2Sim). See [docs/research/clinical-evidence.md](../docs/research/clinical-evidence.md).

---

## 5. A walk test, step by step

| Step | On the computer | On the phones |
|---|---|---|
| **1 Patient** | Start a new walk test. Enter a **patient code** (not the full name), age, height. Tick that the patient agrees to be filmed. | – |
| **2 Phones** | A QR code and a 4-digit code appear. | Scan the QR code with each phone's camera. The first time, the phone shows a **safety warning** – this is expected; the page shows exactly which buttons to tap. Allow the camera. Choose **Camera A** on the left phone and **Camera B** on the right phone. |
| **3 Board** | Stand the board **upright** on the floor about 2 m in front of the phones, facing between them. Press **Take board photos**. When both say "Board photo OK", **pick the board up**. | Each phone takes a picture of the board. **Do not move the phones after this.** |
| **4 Record** | Press the big red **Record** button (or the Space bar). The computer counts 3-2-1, plays a short **beep** and says "Please walk now". | Both phones record. |
| | The patient walks toward the phones, turns, walks back. Do this **2–3 times** (more steps = more reliable numbers). Press **Stop**. | The phones send their videos to the computer automatically. |
| **5 Results** | After about 1–3 minutes: results, 3D figure, quality notes. Press **Print report** to print or save as PDF. | – |

No second phone, or a video did not arrive? Use **Add videos from files** to choose videos filmed with any camera.

---

## 6. Reading the results

- **Walking speed comes first.** Many other numbers change with speed.
- Each measure shows a **typical range** (normal values for healthy adults from published studies) and whether the result is **in**, **below** or **above** it.
- **Confidence** says how much to trust each measure from two phones: High, Medium or Low.
- **Experimental measures** (knock-knee/bow-leg angle, hip drop, foot angle, trunk lean) are less reliable from two phones and are kept separate.
- **Quality notes** say in plain words what went wrong and what to do, for example "Feet were hard to see – lower the phone a little".
- **Not measured:** twisting of the hip and shin, rolling of the foot in or out, forward tilt of the pelvis, pressure under the foot. Use a clinical exam for those.

---

## 7. How good is it?

Measured so far (details in [docs/RESULTS.md](../docs/RESULTS.md)):

| Test | Result |
|---|---|
| Computer-made walker with known true values, 2 virtual phones, realistic noise | Step length within **2 cm**, cadence (steps per minute) within **2**, speed within **3 %**, at 3 different speeds |
| Real 2-iPhone walk, compared with **OpenCap** (a published research tool from Stanford) on the same videos | Speed identical, step length **6 mm** apart, knee bend range **2.7°** apart, hip swing **1.8°** apart |
| The same walk sent through the whole app (two browser "phones" → upload → results) | Step length 54.8 cm vs OpenCap 54.7 cm |
| Real 4-camera lab sample (Pose2Sim) | Any 2 cameras agree with all 4 within 2–7 cm |

Still to do: a study with real patients against a gait laboratory. Until then, results are **estimates**.

---

## 8. Privacy

- Everything runs on your computer. Nothing is sent to the internet.
- The FootScope screen opens **only on this computer**. Phones can only send videos for the walk test whose code they scanned.
- Use **patient codes** instead of names. You can delete a walk test (videos and results) from the patient page.
- If you keep data on an external drive, protect it (for example with BitLocker To Go) and store it safely.

---

## 9. Problems?

See **Help** inside FootScope Lab. The most common ones:

| Problem | What to do |
|---|---|
| Phone says "Your connection is not private" | Expected the first time. Android: **Advanced → Proceed**. iPhone: **Show Details → visit this website → Visit Website**. |
| Phone cannot find the computer | Same Wi-Fi? Guest Wi-Fi often blocks this – use the computer's Mobile hotspot. Is the black FootScope window open? |
| Board not found | More light, board closer (about 2 m), whole board visible to both phones, or print A3. |
| Results look wrong | Read the Quality notes. Usually: a phone moved after the board photos, feet out of the picture, or too few steps. |

---

## 10. For developers

```bash
cd lab
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q -m "not slow"     # fast tests (no AI model)
pytest -q                   # all tests, incl. the real sample videos (downloads the model once)
footscope-lab selftest      # offline check
footscope-lab serve         # PC screen http://127.0.0.1:8080, phones https://<this PC>:8443
footscope-lab process --video A=a.mp4 --video B=b.mp4 --calibration cameras.json --out results/
```

How it works (engine steps): read videos with exact frame times → line them up (beep, or movement) → place the cameras (board photos) → find body points in each video (MediaPipe Pose, or RTMPose with toes) → combine into 3D (triangulation, with left/right mix-up repair) → find the floor and "up" from the feet and body → smooth (6 Hz filter) → find heel strikes and toe offs → measurements and quality checks → report. Plan and decisions: [docs/PLAN.md](../docs/PLAN.md). Screen design: [docs/design/ux-spec.md](../docs/design/ux-spec.md).

GitHub Actions checks every change on Linux and Windows, including the Windows installer and the real sample videos.

### Credits and licences

- MediaPipe Pose (Google, Apache 2.0) – body point model. Optional RTMPose/rtmlib (OpenMMLab, Apache 2.0).
- three.js (MIT) – 3D view. OpenCV, NumPy, SciPy, PyAV, FastAPI.
- Test sample in `samples/pose2sim_demo`: from the Pose2Sim project, BSD 3-Clause licence.
- Method ideas and accuracy reference: OpenCap (Uhlrich et al. 2023) and Pose2Sim (Pagnon et al.). Research sources are listed in [docs/research/clinical-evidence.md](../docs/research/clinical-evidence.md).
