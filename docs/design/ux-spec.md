# FootScope Lab – UX specification (v0.1)

> Status: draft for S0 review (red-team before S3/S4 build).
> Covers: the PC app "Lab" (`https://localhost:8443`) and the phone page "Camera" (opened by QR code).
> Builds on: `docs/PLAN.md` (scope, pipeline), the existing 2D app `index.html` (tokens, Looks, plain language, voice prompts).
> Audience: developers writing vanilla HTML/CSS/JS (no framework), testers, translators.

Conventions used in this file

- `pc.pair.title` – a string id. Every user-facing string has an id and lives in one file (see section 7 and 8).
- "Quoted text" – exact UI copy (English source). `{name}` – a placeholder filled in at run time.
- **MUST / SHOULD / MAY** – requirement strength.
- Sizes are CSS px at 100 % zoom. Colours are CSS variables defined in section 4.

Words used in this spec (and in the UI)

| UI word | Meaning | Never say in UI |
|---|---|---|
| Walk test | One patient visit: phones set up, board photo, one or more recorded walks, one report | session, trial, capture |
| Walk | One recording (patient walks the walkway 2–3 times, both ways) | trial, take, clip |
| Camera A / Camera B | The two phones. A = side view, B = front view | cam0, device 1 |
| Board | The printed ChArUco board (a chessboard with small printed codes; it lets the computer work out where each phone stands and how big things really are) | target, pattern, marker |
| Board photo | One picture of the board taken by each phone (calibration) | calibration, extrinsics |
| Beep | The sound the PC plays so both videos can be lined up in time | sync signal |
| Body points | Joints and foot points the computer finds in each video (hip, knee, ankle, heel, toe…) | keypoints, landmarks |
| 3D figure | The moving stick figure made from both videos | skeleton, mesh |
| Typical range | Values usually seen in people of the same age without walking problems | normal, norm |

---

> **Update after plan v2 (product owner):** phone placement follows the research (`docs/research/clinical-evidence.md` §5): **both phones in front of the walkway, one on each side, each 30–40° off the walking line, upright (portrait), 0.5–0.9 m high; the patient walks toward the phones.** Camera A = left phone, Camera B = right phone (seen from behind the phones). The board is photographed **standing upright** about 2 m in front of the phones. Where this spec says "side/front", "sideways" or "board flat in the middle of the walkway", the v0.1 app follows this note instead.

## 1. Design principles

1. **One obvious next step.** Every screen has exactly one primary (filled) button, labelled with a verb that says what happens ("Take board photos", not "Next"). Everything else is secondary or tucked under "More". A clinician who only ever presses the big teal button must reach a report.
2. **The PC leads, the phones follow.** All decisions are made on the PC; phones only need taps for things that physically happen at the phone (allow camera, place phone, take board photo if asked). Phones mirror the PC state and recover by themselves. Any action that can be done on a phone (Record, Stop) can also be done on the PC.
3. **Say what is wrong, why, and what to do – in that order, in plain words.** Every error and warning = one sentence of fact + one sentence of action + a button for the action. Never show a code, stack trace or HTTP status to the user (codes go into the saved error file). Technical terms appear once, explained in brackets.
4. **Never lose a recording.** Videos are kept on the phone until the PC confirms it has them (checksum). Uploads resume after Wi-Fi drops. Processing failures keep the videos and offer "Try again". Nothing is deleted without a confirm dialog that names what will be deleted.
5. **Readable across a bright room.** High contrast (WCAG AA, aim for AAA on body text), base text 18 px on PC and 17 px on phones, status shown with icon + word + colour (never colour alone), touch targets ≥ 48 px (primary 56 px PC, 64 px phone). The Record screen is readable from 3 m.
6. **Honest numbers.** Every measurement shows its typical range and how sure we are. Every screen with results and every printed page carries "Screening aid, not a diagnosis" and "Not yet validated". Low-confidence numbers are greyed and labelled, not hidden.
7. **Works offline, on old hardware, in many languages.** No network calls outside the clinic Wi-Fi, all fonts/libraries bundled, no animation needed to understand anything, all strings in one translatable file, pictures carry placement instructions for low-literacy users.

---

## 2. Information architecture and user flows

### 2.1 Site map

```
PC  (https://localhost:8443)                       PHONE (opened from QR code)
----------------------------------------------     -----------------------------------------
#/setup            First-run wizard (once)          http://<pc-ip>:8080/j/<code>
#/home             Patients (start page)              Landing: "a warning comes next" (http)
#/patient/<id>     Patient page (tests, history)    https://<pc-ip>:8443/cam?s=<code>
#/test/<id>/patient    1 Patient details            Camera app (one page, state machine):
#/test/<id>/phones     2 Connect phones               Join (permissions)
#/test/<id>/board      3 Board photos                 Choose role (A / B)
#/test/<id>/record     4 Record                       Place the phone
#/test/<id>/processing 5 Processing                   Board photo
#/test/<id>/results    6 Results (per walk)           Waiting (ready)
#/test/<id>/report     Report (print preview)         Recording
#/test/<id>/upload     Add videos from files          Uploading
#/settings         Settings (tabs)                    Done
#/help             Help and troubleshooting           + overlays: Turn sideways, Lost connection,
                                                        Phone moved, Low battery, Camera blocked
```

Rules

- PC routes are hash routes (`location.hash`), one `index.html`, one `app.js`, screens are `<section data-route>` shown/hidden (same pattern as the 2D app's `.screen.active`).
- All state lives on the server. Reloading any PC or phone page MUST restore the same screen and state from the server (`GET /api/test/<id>`, phone: `GET /api/cam/state` with its stored token).
- The walk-test stepper (top of PC session screens) shows: **1 Patient · 2 Phones · 3 Board · 4 Record · 5 Results**. Done steps are clickable; future steps are not (they show a tooltip "Finish step {n} first").

### 2.2 Phone state machine (server is the source of truth)

```
 LANDING --(cert ok)--> JOIN --(permissions ok)--> ROLE --(A or B chosen)--> PLACE
                                                                              |
     +------------------------------------------------------------------------+
     v
 BOARD_PHOTO --(PC: board found)--> READY <-----------------------------+
                                     |  (PC or any phone presses Record)   |
                                     v                                      |
                                  RECORDING --(Stop / 90 s max)--> UPLOADING --(PC: received + checksum ok)--> DONE
                                                                                                    |
                                                         (auto after 5 s, or "Record another walk") +

 Overlays that can appear in any state (they do not change the state):
   PORTRAIT  ("Turn the phone sideways")          only in PLACE, BOARD_PHOTO, READY, RECORDING
   OFFLINE   ("Lost connection to the PC")        any state; RECORDING continues locally
   MOVED     ("This phone moved")                 READY; sends state CAL_INVALID to PC
   BATTERY   ("Battery low – plug in")            any state, at <= 15 %
```

### 2.3 First-time setup (once per clinic PC)

```
[Download FootScope-Lab.zip]
        |
        v
[Unzip] --> [Double-click "Install FootScope Lab"]
        |
        |-- Windows says "Windows protected your PC" --> click "More info" --> "Run anyway"
        |-- Windows asks "Allow this app to make changes?" --> "Yes"  (needed for firewall + certificate)
        v
Installer window (plain text, progress lines):
   1 Checking this computer ........ ok  (graphics card found / not found – both fine)
   2 Copying program files ......... ok
   3 Getting body-point models ..... ok  (needs internet ONCE; ~300 MB)
   4 Making the security certificate (lets phones use their camera over Wi-Fi) ... ok
   5 Allowing phones through the Windows firewall ... ok
   6 Desktop shortcut "Start FootScope Lab" ... ok
        |
        |-- No internet at step 3 --> "Could not download the models. Connect to the internet
        |                              and double-click the installer again. Nothing is lost."
        v
[Double-click "Start FootScope Lab"]  --> black window: "FootScope Lab is running. Do not close
        |                                   this window. To stop, close this window."
        v
Browser opens https://localhost:8443 (certificate already trusted on this PC by the installer)
        |
        v
#/setup  First-run wizard (4 steps, each skippable except Data folder)
   1 Welcome + language
   2 Data folder ---- Inside this PC (default)  |  On an external drive
   |                     |                          |-- drive picked --> marker file written
   |                     |                          |-- drive too small (< 20 GB free) --> warning, can continue
   3 Clinic details (name, examiner, units)  -- optional
   4 Print the board (A3 best, A4 OK) --> [Print board] or [I'll print it later]
        |
        v
[Try a phone now] (opens a practice walk test with no patient)  or  [Go to patients]

First time on EACH phone (inside the first walk test, see 2.5):
   Scan QR --> landing page explains the warning --> phone shows "not private" warning
   --> Android: "Advanced" > "Proceed to 192.168.x.x"  /  iPhone: "Show Details" > "visit this website" > "Visit Website"
   --> Allow camera and microphone --> done. Next time the phone goes straight in.
```

### 2.4 Daily walk test – happy path (PC + phones side by side)

```
PC                                               PHONE A                     PHONE B
--                                               -------                     -------
Start "Start FootScope Lab"
#/home  [Start a new walk test]
  |
1 Patient: pick existing or add new
  [Continue to phones]
  |
2 Phones: QR code + code "4821" shown  -------->  scan QR                    scan QR
                                                  landing -> Continue        landing -> Continue
                                                  Allow camera+mic           Allow camera+mic
  status cards: A connected, B connected  <-----  Choose role: A (side)      Choose role: B (front)
  Sound check: [Play test beep] ------------->   "Beep heard" tick          "Beep heard" tick
  [Continue to board photos]                      Place the phone (diagram)  Place the phone
                                                  [Phone is in place]        [Phone is in place]
  |
3 Board: lay board in middle of walkway
  [Take board photos] ------------------------>  takes photo automatically  takes photo automatically
  "Board found" x2  <-------------------------    "Board found"              "Board found"
  "Now pick up the board" [Board is picked up]
  |
4 Record: both previews, framing OK chips
  [Record]  (or Record on either phone) ------->  RECORDING                  RECORDING
  PC: 3-2-1, BEEP, voice "Please walk now"
  patient walks 2-3 lengths, both ways
  [Stop] -------------------------------------->  stop, end beep recorded   stop
  "Receiving videos" A 100% B 64% <-----------    UPLOADING -> DONE          UPLOADING -> DONE
  |
5 Processing (automatic): Sync > Board > Body points > 3D > Measurements
  |
6 Results: summary + 3 findings > table > 3D > quality > details
  [Print report]   [Record another walk]   [Finish walk test]
```

Target time from "Start a new walk test" to first walk recorded: under 5 minutes for a returning user with phones already accepted.

### 2.5 Phone joining (detailed, including certificate)

```
Scan QR (phone's camera app or Google Lens)
   QR = http://192.168.1.20:8080/j/4821     (plain http on purpose: no warning yet)
        |
        v
Landing page (http)  -- page silently tries fetch("https://192.168.1.20:8443/ping")
        |-- succeeds (certificate already accepted) --> redirect to https .../cam?s=4821
        |-- fails --> show "A safety warning comes next" with pictures for THIS phone type
        |             (Android Chrome / Samsung Internet / iPhone Safari – detected from user agent,
        |              tabs to switch if detection is wrong)
        v
   [Continue]  --> https://192.168.1.20:8443/cam?s=4821
        |
        v
Browser warning page (not ours)  --> user taps the steps shown on the landing page
        |-- user taps "Back to safety" by mistake --> lands back on landing page, which shows
        |       "You pressed 'Back to safety'. That is OK – try again and choose the other option."
        v
Join screen (https): [Allow camera and microphone]
        |-- permission denied --> "Camera blocked" screen with per-browser steps + [Try again]
        |-- code expired / wrong --> "This code has ended. Scan the new code on the PC screen."
        |-- iPhone: also asks motion permission (to notice if the phone moves) -- optional
        v
Choose role --> Place the phone --> (waits for PC to ask for board photo)

QR cannot be scanned (old phone without QR scanner):
   PC shows under the QR: "No QR scanner? In the phone's browser type: 192.168.1.20:8080 and code 4821"
   http://192.168.1.20:8080 (no code) shows a big 4-digit code field.
```

### 2.6 Error and recovery paths

#### A. Phone disconnects (Wi-Fi drop, screen locked, browser closed)

```
PC card for Camera B: chip "Not connected" (red) + text "Camera B lost connection 4 s ago"
        |
        +-- in Phones / Board steps --> nothing blocks except Continue; card shows
        |       "Wake the phone and open the FootScope page again. It will reconnect by itself."
        |
        +-- before Record --> Record button replaced by reason line:
        |       "Waiting for Camera B" + link [Record with Camera A only]
        |
        +-- DURING recording -->
              PC toast (stays): "Camera B lost connection. It keeps recording on the phone and
                                 will send the video when it is back."
              Phone B (local): keeps recording until it gets Stop or reaches 90 s, then
                               keeps the video in the phone's storage (IndexedDB).
              On reconnect -> phone uploads automatically -> PC card "Video received".
              If not back within 2 min after Stop -> PC dialog:
                 "Camera B's video has not arrived."
                 [Wait longer]  [Record again]  [Continue with Camera A only]

Phone side: overlay "Lost connection to the PC. Trying again…" with attempt counter,
            Wi-Fi name hint, and [Try again now]. Reconnects every 2 s, then every 10 s.
```

#### B. Upload fails or is slow

```
Upload = chunks of 1 MB, each acknowledged; resume from last good chunk.
        |
        +-- Wi-Fi drop --> phone: "Sending paused – waiting for Wi-Fi" (auto-resume)
        +-- 3 failed retries of the same chunk -->
        |     phone: "Could not send the video." [Try again]  [Save video to this phone]
        |     PC card: "Video not received yet" [Ask the phone to try again]
        +-- "Save video to this phone" --> downloads walk-B-<date>.webm/.mp4
        |     PC: "Add it from files instead" link opens #/test/<id>/upload with the
        |         Camera B slot highlighted.
        +-- checksum mismatch --> automatic re-send of the whole file (once), then as above.
        +-- PC disk full --> PC dialog "The data folder is full ({free} left)."
                             [Open Settings > Data folder]; phone keeps the video.
```

#### C. Person out of frame / framing not OK (before and during recording)

```
Before Record: PC checks low-res preview frames from each phone (1 frame/s).
   Framing chip per camera: OK | "Patient not seen" | "Feet cut off" | "Head cut off"
                          | "Too dark" | "Walkway not fully in view"
   Record stays available; if any chip is not OK the button label stays "Record" but a
   line above says: "Camera B: feet are cut off. Tilt the phone down a little."
   (No blocking - patient may simply not be standing on the walkway yet.)

After processing: quality warnings, e.g.
   "Camera B lost the left foot for 2 seconds – re-record if possible."
   with [Record another walk] next to it.
```

#### D. Only one phone available

```
Phones step: after 1 phone has joined, link under the QR:
   "Only one phone today? [Continue with one camera]"
        |
        v
Dialog: "With one camera we cannot build the 3D figure.
         You will get side-view measurements only: walking speed, cadence (steps per minute),
         step length and knee bend. Knock-knee / bow-leg, step width and foot angle need two cameras."
         [Continue with one camera]  [Wait for a second phone]
        |
        v
Single-camera mode: Camera A only (role screen shows A only), board photo still needed
(for real distances). Results table shows "Needs 2 cameras" in grey for missing rows.
Report header says "One camera (side view only)".
Also offered: "For a quick check without the PC, use FootScope Quick Check on the phone."
```

#### E. Processing fails

```
Processing step shows red icon + plain message + action buttons (see 3.P6 error table).
   Examples:
   Sync failed      -> automatic fallback to movement matching; only fails if that fails too:
                       "Could not line up the two videos in time." [Record again] [Try again]
   Board not found  -> "The board was not found in Camera B's photo." [Take new board photos]
                       (only valid if phones have not moved; otherwise [Record again])
   No person found  -> "No person was found in Camera A's video." [Watch the video] [Record again]
   Unknown error    -> "Something went wrong while processing. Your videos are safe."
                       [Try again] [Save error file] (zip of logs into data folder /support)
Videos are never deleted on failure. The walk shows "Needs attention" on Home.
```

#### F. Other recovery paths

| Situation | Where shown | Copy (id) | Action |
|---|---|---|---|
| Data drive unplugged at start | Full-screen blocking page on PC | `pc.drive.missing.*` | [Try again] [Choose another folder] |
| Phone moved after board photo (motion sensor or image check) | Phone overlay + PC card | `phone.moved.*`, `pc.card.moved` | [Take new board photos] |
| PC speakers off / beep not heard in sound check | Phones step | `pc.pair.sound.fail` | [Play again] [Use a clap instead] |
| Two phones choose the same role | Phone role screen | `phone.role.taken` | Tile disabled, [Swap roles] |
| Battery ≤ 15 % | Phone overlay + PC chip | `phone.battery.low` | Dismiss, plug in |
| Phone page goes to background during recording (iPhone) | On return | `phone.err.background` | Video up to that moment is kept; [Send what was recorded] |
| Lab server not running (phone or PC browser cannot connect) | Browser error page (not ours) | Help page + desktop shortcut | Double-click "Start FootScope Lab" |
| Old browser without MediaRecorder | Phone Join | `phone.join.unsupported` | Use the phone's camera app, then "Add videos from files" on PC |

---

## 3. Screen-by-screen specification

### 3.0 Shared layout

**PC shell** (designed for 1366 × 768, works from 1024 × 640 and at 200 % zoom)

```
+-----------------------------------------------------------------------------------+
| [logo] FootScope Lab   | Patient: Mary K., 67 (ID 0042) |  Help   Look   Settings | 64 px top bar
+-----------------------------------------------------------------------------------+
| 1 Patient  —  2 Phones  —  3 Board  —  4 Record  —  5 Results                    | 56 px stepper (walk test only)
+--------------------------------------------------------+--------------------------+
|                                                        |  CAMERAS (side panel,    |
|  MAIN (max 820 px when side panel shown, else 1200 px) |  360 px; on Phones,      |
|                                                        |  Board, Record only)     |
|                                                        |  [Camera A card]         |
|                                                        |  [Camera B card]         |
+--------------------------------------------------------+--------------------------+
| Disclaimer line: "Screening aid, not a diagnosis. Not yet validated." (14 px, mute)| footer
+-----------------------------------------------------------------------------------+
```

- Below 1024 px width (or 200 % zoom) the side panel moves under the main content; nothing scrolls horizontally.
- Primary button sits bottom-right of the main region in an "action bar" (`.actions`), secondary to its left, "Back" (ghost) far left.
- Top bar "Look" opens the same Look sheet pattern as the 2D app (Clinic / High contrast / Dark).

**Camera status card** (component used on Phones, Board, Record, Processing)

```
+--------------------------------------------+
| (A) Camera A · Side          iPhone        |   role badge 32 px circle with letter
| [preview 320x180, 1 fps, or placeholder]   |
| [Connected] [Battery 76%] [Framing OK]     |   status chips (icon + word)
| [Board photo OK] [Beep heard]              |
| helper text line (what to do, if anything) |
+--------------------------------------------+
```

Chip vocabulary (icon + text; colour per section 4):

| Field | States (id → text) |
|---|---|
| Connection | `chip.conn.waiting` "Waiting for phone" (neutral) · `chip.conn.ok` "Connected" (ok) · `chip.conn.lost` "Not connected" (bad) |
| Battery | `chip.batt` "Battery {pct}%" (ok > 30, warn 16–30, bad ≤ 15) · `chip.batt.charging` "Charging {pct}%" · `chip.batt.na` "Battery not shown" (neutral; iPhones do not report it) |
| Framing | `chip.frame.ok` "Framing OK" · `chip.frame.noperson` "Patient not seen" (neutral before record) · `chip.frame.feet` "Feet cut off" (warn) · `chip.frame.head` "Head cut off" (warn) · `chip.frame.dark` "Too dark" (warn) · `chip.frame.checking` "Checking framing…" |
| Board | `chip.board.none` "No board photo yet" · `chip.board.ok` "Board photo OK" · `chip.board.bad` "Board not found" · `chip.board.moved` "Phone moved – new board photo needed" |
| Sound | `chip.beep.ok` "Beep heard" · `chip.beep.no` "Beep not heard" |
| Activity | `chip.rec` "Recording {mm:ss}" (rec) · `chip.up` "Sending {pct}%" (info) · `chip.up.paused` "Sending paused" (warn) · `chip.up.ok` "Video received" (ok) · `chip.up.fail` "Video not received" (bad) |

**Phone shell**

- Full-screen, no browser chrome control possible: request `navigator.wakeLock.request('screen')` on Join; if not supported show `phone.join.autolock` hint.
- Portrait for Landing, Join, Role. Landscape for Place, Board photo, Waiting, Recording (camera fills screen, controls in a 30 %-wide column on the right – thumb side; mirrored for left-handed is not needed in 0.1).
- Top strip (always): role badge "(A) Camera A · Side", connection dot + word, battery. Height 48 px.
- One primary button per screen, min-height 64 px, full width of the control column.

---

### PC screens

#### 3.P0 First-run wizard (`#/setup`)

Purpose: get the clinic from "installed" to "ready to test" in 4 short steps.
Layout: centred card 640 px wide, step dots on top ("Step 2 of 4"), Back (ghost) + primary at bottom.

| Step | Heading | Body / components | Primary | Secondary |
|---|---|---|---|---|
| 1 | "Welcome to FootScope Lab" (`pc.setup.welcome.title`) | "FootScope Lab turns two phones and this computer into a simple walking lab. Videos and results stay on this computer. Nothing is sent to the internet." (`pc.setup.welcome.body`) Language select "Language" (`pc.setup.lang`) | "Start set-up" (`pc.setup.welcome.cta`) | – |
| 2 | "Where should FootScope keep its files?" (`pc.setup.data.title`) | Two radio cards: "Inside this computer" – "{path} · {free} free" (`pc.setup.data.internal`) / "On an external drive (USB disk)" – "Choose this if this computer is shared or short of space. The drive must be plugged in every time you use FootScope." (`pc.setup.data.external`). External shows drive list (`<select>` of removable drives with label and free space) + "Refresh list" (`pc.setup.data.refresh`). Help: "Each walk uses about 200 MB (megabytes). 20 GB (gigabytes) holds about 100 walks." (`pc.setup.data.help`) | "Use this folder" (`pc.setup.data.cta`) | – (cannot skip) |
| 3 | "About your clinic" (`pc.setup.clinic.title`) | Fields: "Clinic name (printed on reports)" (`pc.setup.clinic.name`), "Your name (examiner)" (`pc.setup.clinic.examiner`), "Units" radio: "Metric (cm, m)" / "Imperial (inches, feet)" (`pc.setup.clinic.units.*`). Note: "You can change these later in Settings." (`pc.setup.later`) | "Save and continue" (`common.save_continue`) | "Skip" (`common.skip`) |
| 4 | "Print the board" (`pc.setup.board.title`) | Picture of the board on the floor. "The board is a printed chessboard with small codes. Each phone takes one photo of it so the computer knows where the phones are and how big things really are." (`pc.setup.board.body`) Paper choice "A3 paper (best)" / "A4 paper (OK for small rooms)" (`pc.setup.board.a3`, `.a4`). Tips list: "Print at 100 % size (turn off 'Fit to page')." "Glue or tape it to stiff card so it lies flat." "Keep it clean and uncreased." (`pc.setup.board.tip1..3`) | "Print the board" (`pc.setup.board.print`) | "I'll print it later" (`pc.setup.board.later`) |
| Done | "You are ready" (`pc.setup.done.title`) | "Next: connect two phones. Do a practice walk test without a patient first – it takes about 5 minutes." (`pc.setup.done.body`) | "Try a practice walk test" (`pc.setup.done.practice`) | "Go to patients" (`pc.setup.done.home`) |

States: data step loading "Looking for drives…" (`pc.setup.data.loading`); error "That folder cannot be written to. Choose another folder or check the drive is not write-protected." (`pc.setup.data.err.write`); warning when < 20 GB free "Only {free} free. That is about {n} walks." (`pc.setup.data.warn.space`).
Printing: opens `board-a3.pdf` / `board-a4.pdf` (generated at install) in a new tab with the browser's print dialog. After print a check: "Measure one black square with a ruler. It should be {mm} mm. If not, print again at 100 % size." (`pc.setup.board.check`).

#### 3.P0b Data drive missing (blocking page, any route)

Heading "The FootScope data drive is not plugged in" (`pc.drive.missing.title`). Body: "FootScope keeps its files on the drive called {label} ({path}). Plug it in, then press Try again." (`pc.drive.missing.body`). Primary "Try again" (`common.try_again`). Secondary "Choose another folder" (`pc.drive.missing.choose`) → Settings > Data folder. Shown whenever the marker file `.footscope-data` cannot be found; the server also searches all drive letters for the marker (drive letters change).

#### 3.P1 Home / Patients (`#/home`)

Purpose: find a patient or start a walk test in one click; see what is processing or needs attention.

Layout regions:
```
+-----------------------------------------------------------+
| H1 "Patients"                [Start a new walk test] (primary, 56 px) |
| Search field (full width)                                 |
| "Needs your attention" strip (only if any)                |
| Patients table                                            |
+-----------------------------------------------------------+
```

Components and copy

- H1 "Patients" (`pc.home.title`).
- Primary "Start a new walk test" (`pc.home.new`).
- Search: label "Find a patient" (`pc.home.search.label`), placeholder "Name or patient ID" (`pc.home.search.ph`). Filters as you type (no Enter needed). Result count read by screen readers: "{n} patients found" (`pc.home.search.count`).
- Attention strip: cards for walks in states processing / needs attention / not received. E.g. "Mary K. – Walk 1 is processing (45 %)" (`pc.home.att.processing`), "John D. – Walk 2 needs attention: Camera B video not received" (`pc.home.att.problem`) with "Open" (`common.open`).
- Table columns: "Name" · "Patient ID" · "Age" · "Last walk test" · "Status" (`pc.home.col.*`). Row click opens patient page; the whole row is a link (keyboard focusable). Status chips: "Report ready" (ok), "Processing {pct}%" (info), "Needs attention" (warn), "Not finished" (neutral) (`pc.home.status.*`).
- Sorting: by "Last walk test" (newest first) by default; column headers are buttons.
- Privacy toggle in table header: "Show names" / "Show IDs only" (`pc.home.privacy`) – remembered per PC.

States

- Empty (first use): illustration (simple line SVG of two phones + walkway) + "No patients yet." "Press 'Start a new walk test' to add your first patient. Not sure how it works? Try a practice walk test first." (`pc.home.empty`) + secondary "Try a practice walk test" (`pc.setup.done.practice`).
- Loading: 5 skeleton rows (grey bars, no shimmer animation).
- No search results: "No patient matches '{q}'." + "Add '{q}' as a new patient" (`pc.home.search.none`, `pc.home.search.add`).
- Error (server not reachable from this tab): banner "Cannot reach FootScope Lab. Is the black FootScope window still open? If not, double-click 'Start FootScope Lab' on the desktop." (`pc.err.server`) + "Try again".

Patient page (`#/patient/<id>`): heading = name, sub-line "ID {id} · {age} years · {sex}" ; buttons "Start a new walk test" (primary), "Edit details" (`pc.patient.edit`); list of walk tests (date, walks, status, "Open results", "Print report"); "Compare with an earlier walk test" (`pc.patient.compare`, MAY – v0.2). "Delete patient" in a "More" menu with confirm: "Delete {name} and all {n} walk tests? Videos and reports will be removed from the data folder. This cannot be undone." (`pc.patient.delete.confirm`) buttons "Delete patient" (danger) / "Cancel".

#### 3.P2 New walk test – step 1 Patient (`#/test/<id>/patient`)

Purpose: identify the patient and collect the 3 facts the measurements need (age, height, walking aid).

Layout: two columns on wide screens: left = form; right = "What you need" checklist.

Form (labels above fields, 48 px fields):
| Field | Label (id) | Required | Help text |
|---|---|---|---|
| Choose existing | "Patient" (`pc.pat.choose`) toggle buttons "New patient" / "Existing patient" | – | existing → search box |
| Name | "Name" (`pc.pat.name`) | Name OR ID | "Leave empty to use the ID only." (`pc.pat.name.help`) |
| ID | "Patient ID (optional)" (`pc.pat.id`) | | "Your clinic's number for this patient." |
| Age | "Age (years)" (`pc.pat.age`) | yes | "Used to pick the typical ranges for this age." (`pc.pat.age.help`) |
| Sex | "Sex (optional)" (`pc.pat.sex`): Female / Male / Prefer not to say | | "Some typical ranges differ slightly by sex." |
| Height | "Height" (`pc.pat.height`) cm or ft/in per Settings | strongly recommended | "Used to compare step length with body size." (`pc.pat.height.help`) |
| Walking aid | "Walking aid during the test" (`pc.pat.aid`): None / Stick / Crutches / Frame / Other | | |
| Footwear | "Feet during the test" (`pc.pat.feet`): Barefoot (best) / Socks / Shoes | | "Barefoot gives the best foot measurements." |
| Notes | "Notes (optional)" (`pc.pat.notes`) | | |

Right column "What you need" (`pc.pat.need.title`): checklist (not interactive, icons): "Two phones, charged" · "Clinic Wi-Fi (same as this PC)" · "The printed board" · "A clear walkway of about 6 m (metres)" · "Patient in shorts, barefoot if possible" (`pc.pat.need.1..5`).

Actions: Back "Cancel" (`common.cancel`), primary "Continue to phones" (`pc.pat.cta`).
Validation (on Continue, not while typing): "Enter a name or a patient ID." (`pc.pat.err.nameid`), "Enter the age in years (1–110)." (`pc.pat.err.age`). Errors appear under the field in `--bad` with an icon, focus moves to the first error, and a summary at the top lists all errors with links.
Missing height → no error, but inline warn note: "Without height, step length cannot be compared with body size." (`pc.pat.warn.height`).

#### 3.P3 Step 2 Connect phones (`#/test/<id>/phones`)

Purpose: get two phones joined, roles set, beep heard.

Layout:
```
+-------------------------------------------------+-----------------------+
| H1 "Connect two phones"                          | [Camera A card]       |
| 1 "Connect both phones to the Wi-Fi: {ssid}"     | [Camera B card]       |
| 2 "Open the camera app on each phone and         |                       |
|    point it at this code."                       |                       |
|   +-----------+   Code 4821 (48 px)              |                       |
|   |  QR 280px |   "No QR scanner? In the phone's |                       |
|   +-----------+    browser type 192.168.1.20:8080 |                       |
|                    then the code."               |                       |
| 3 "The first time, the phone shows a safety      |                       |
|    warning. That is expected." [Show me how]     |                       |
| Sound check box                                  |                       |
| links: Only one phone today? · Phones can't connect? |                  |
|                         [Back]  [Continue to board photos] |              |
+-------------------------------------------------+-----------------------+
```

Copy
- H1 "Connect two phones" (`pc.pair.title`).
- Step 1 "Connect both phones to the same Wi-Fi as this computer: {ssid}" (`pc.pair.s1`). If SSID unknown: "…to the same Wi-Fi as this computer." 
- Step 2 "Open the camera on each phone and point it at this code. Tap the link that appears." (`pc.pair.s2`). Under QR: "Code {code}" (`pc.pair.code`), "No QR scanner? In the phone's internet browser type {host} and then the code." (`pc.pair.manual`).
- Step 3 "The first time, the phone shows a safety warning such as 'Your connection is not private'. This is expected – the connection only goes to this computer." (`pc.pair.s3`) + "Show me how" (`pc.pair.howto`) opens a dialog with two columns of numbered pictures: Android (Chrome): "1 Tap 'Advanced'. 2 Tap 'Proceed to {ip} (unsafe)'." iPhone (Safari): "1 Tap 'Show Details'. 2 Tap 'visit this website'. 3 Tap 'Visit Website'." (`pc.pair.howto.android.*`, `pc.pair.howto.ios.*`).
- Sound check (appears when ≥ 1 phone is connected): heading "Sound check" (`pc.pair.sound.title`), text "The computer plays a beep at the start of each walk so the two videos can be lined up. Turn the computer's sound up." (`pc.pair.sound.body`), button "Play test beep" (`pc.pair.sound.play`). Result per camera on its card (`chip.beep.*`). If any phone did not hear: "Camera B did not hear the beep. Turn the computer's volume up, or move the speaker closer to the walkway." (`pc.pair.sound.fail`) + "Play again" + "Use a clap instead" (`pc.pair.sound.clap`) → sets sync mode "clap": at Record the PC voice says "Clap your hands once, now" instead of beeping.
- Links: "Only one phone today?" (`pc.pair.one`) → dialog D in 2.6. "Phones can't connect?" (`pc.pair.trouble`) → dialog with checklist: "Is the phone on the same Wi-Fi ({ssid})? Guest Wi-Fi often blocks phones from reaching computers." / "Try another address: {list of PC addresses as radio buttons}" (changes QR) / "No Wi-Fi in the clinic? Turn on 'Mobile hotspot' in Windows Settings and connect the phones to it." / "Is the black FootScope window still open?" (`pc.pair.trouble.1..4`).
- Actions: "Back" (`common.back`), primary "Continue to board photos" (`pc.pair.cta`).

States
- Waiting (0 phones): both cards "Waiting for phone" with placeholder picture of a phone and "Scan the code with this phone" (`pc.card.waiting`). Continue disabled-looking but still focusable; activating it shows inline reason "Connect at least one phone first." (`pc.pair.err.none`). (Rule: never a silent disabled button.)
- 1 phone: card A filled. Continue enabled → if pressed with 1 phone: dialog D ("Only one phone").
- Role conflict handled on phones; PC shows "Both phones chose Camera A. Ask one phone to tap 'Swap roles'." (`pc.pair.err.samerole`) – should not happen because the server refuses duplicate roles.
- Cert regenerated (Settings) → banner "The security certificate was renewed. Each phone will show the safety warning once more." (`pc.pair.certnew`).
- Success: both cards Connected + Beep heard → green line "Both phones are connected." (`pc.pair.ok`) and primary button gets focus.

#### 3.P4 Step 3 Board photos (`#/test/<id>/board`)

Purpose: place phones, take one board photo per phone, then remove the board.

Layout: left = 3 numbered instruction panels with pictures (top view of room); right = camera cards with board photo thumbnails.

Panels and copy
1. "Place the phones" (`pc.board.p1.title`): top-view diagram (same SVG as phone Place screen, section 3.F3). Text: "Camera A: to the side of the walkway, level with the middle, about 3.5 m away. Camera B: past the end of the walkway, about 1 m to one side, facing back along it. Both phones sideways, about 1 m high (hip height), not in anyone's hand." (`pc.board.p1.body`). Status: "Both phones say 'in place'" tick appears when both phones pressed "Phone is in place".
2. "Lay the board on the floor" (`pc.board.p2.title`): "Put the board flat in the middle of the walkway. The arrow printed on the board points to Camera B. Make sure no one stands on it or in front of it." (`pc.board.p2.body`).
3. "Take the photos" (`pc.board.p3.title`): primary "Take board photos" (`pc.board.cta`). Both phones capture a full-resolution frame from the same camera stream used for recording, send it, PC checks it (target < 3 s).

After success: panel 4 replaces the primary area: "Now pick up the board" (`pc.board.pickup.title`) "Take the board off the floor so the patient cannot trip on it. Do not move the phones from now on." (`pc.board.pickup.body`) primary "The board is picked up" (`pc.board.pickup.cta`) → goes to Record.

States
- Checking: spinner on each card "Checking photo…" (`pc.board.checking`).
- Success per camera: thumbnail with detected corners drawn in teal + chip "Board photo OK" + quality text "Good – {n} of {total} corners found" (`pc.board.ok`).
- Board not found: chip "Board not found" + reason (one of): "The board is not in the picture. Turn the phone so the board is in view." / "The picture is too dark. Turn on the room lights." / "The board is too small in the picture. Move the board or phone closer, or use the A3 board." / "Part of the board is covered or in strong sunlight." (`pc.board.err.notseen|dark|small|glare`). Button "Take board photos again" (`pc.board.retry`).
- Inconsistent (both found, but the two phones disagree about the floor, e.g. board moved between shots): "The two photos do not match. Keep the board still and take the photos again." (`pc.board.err.mismatch`).
- Reuse option (only if a calibration from today exists and preview images match it): link "Phones not moved since the last walk test? Use the earlier board photos" (`pc.board.reuse`).
- Phone not in landscape: card helper "Turn Camera B sideways." (`pc.card.portrait`).

#### 3.P5 Step 4 Record (`#/test/<id>/record`)

Purpose: one button to record the walk with both phones, readable from across the room.

Layout:
```
+----------------------------------------------------------+-----------------------+
| Walk 1                              Voice prompts [on]   | [Camera A card + big  |
|                                                          |  preview 320x180]     |
|   Big status text (48 px): "Ready to record"             | [Camera B card + big  |
|   Instruction box (24 px):                               |  preview]             |
|   "Ask the patient to: stand at the start line,          |                       |
|    walk at their usual speed to the end, turn,           |                       |
|    and walk back. Do this 2 times (4 lengths)."          |                       |
|                                                          |                       |
|        [ (●) Record ]   (red, 96 px tall, 360 px wide)   |                       |
|        "or press the Space bar"                          |                       |
|   reason line (only when something is not ready)         |                       |
+----------------------------------------------------------+-----------------------+
```

Sequence after Record (PC drives, phones follow):
1. t = 0: PC sends `start` to phones; button becomes "Starting…" (`pc.rec.starting`). Phones confirm "recording" within 2 s, else toast "Camera B did not start. Check the phone." (`pc.rec.err.nostart`) and recording continues with the other camera.
2. t ≈ 1 s: big countdown "3 · 2 · 1" (96 px, 1 s each; with reduced motion just the numbers change).
3. Beep (two-tone chirp, 0.3 s, volume from Settings). Status text "Walk now" (`pc.rec.walk`); voice "Please walk now. Walk to the end, turn, and walk back." (`voice.walk`). Voice rate 0.9, after the beep (never overlapping it).
4. During recording: status "Recording" with red dot (pulse 1 Hz; static with reduced motion), timer "0:23" (96 px, tabular numbers), button becomes "Stop" (`pc.rec.stop`) – same size, dark ink with white square icon. Helper: "Stop when the patient has walked {n} lengths." (`pc.rec.stophint`). Optional lengths counter tapped by clinician is not in 0.1.
5. Stop: PC plays end beep, voice "Thank you. You can stop now." (`voice.stop`), phones stop 1 s after the end beep (the end beep gives a second sync point to correct clock drift).
6. Auto-stop at 90 s with voice "Recording finished." and toast "Recording stopped after 90 seconds." (`pc.rec.autostop`).
7. Status "Receiving videos" (`pc.rec.receiving`) with per-camera progress bars on the cards, then automatic move to Processing when both received.

Copy
- Heading "Walk {n}" (`pc.rec.title`).
- Status idle "Ready to record" (`pc.rec.ready`).
- Instruction (`pc.rec.instr`): "Ask the patient to stand at the start line, walk at their usual speed to the end, turn, and walk back. Do this 2 times (4 lengths)."
- Record button "Record" (`pc.rec.cta`), hint "or press the Space bar" (`pc.rec.key`).
- Voice toggle "Voice prompts" (`pc.rec.voice`) – switch, default on.
- Reason lines (replace the hint, Record still clickable where marked):
  - "Waiting for Camera B to connect." + link "Record with Camera A only" (`pc.rec.why.conn`) – Record not clickable.
  - "Camera A needs a board photo first." + link "Go to board photos" (`pc.rec.why.board`) – not clickable.
  - "Camera B: feet are cut off. Tilt the phone down a little." (`pc.rec.why.frame`) – clickable (framing may fix itself when the patient stands at the start).
  - "Camera A battery is low ({pct}%). Plug it in if you can." (`pc.rec.why.batt`) – clickable.
- Escape hatch below: "Recording from the phones' own camera app instead? Add videos from files" (`pc.rec.files`).

States: idle / starting / countdown / recording / stopping / receiving / error (see reason lines and 2.6 A/B). Space bar toggles Record/Stop only on this screen and only when focus is not in a text field; a second press within 1 s is ignored (prevents double-press stop).

#### 3.P5b Add videos from files (`#/test/<id>/upload`)

Purpose: fallback when the phone page cannot record or send.

Layout: two drop zones side by side, "Camera A – Side video" and "Camera B – Front video" (`pc.upl.a`, `pc.upl.b`), each: dashed border 2 px, 200 px tall, icon, "Drag the video here or" + button "Choose file" (`pc.upl.choose`). Below: "Board photos (optional)" two small zones (`pc.upl.board`). Help box "How to record with the phone's camera app" (`pc.upl.howto`): "1 Put both phones in place and take a photo of the board with each. 2 Pick up the board. 3 Start video recording on both phones. 4 Press 'Play beep' below. 5 Let the patient walk. 6 Press 'Play beep' again, then stop both phones. 7 Copy the videos to this computer (USB cable or Bluetooth) and add them here." Button "Play beep" (`pc.upl.beep`).
Primary "Process these videos" (`pc.upl.cta`).
States: file accepted → thumbnail, name, length "0:42", "Remove" (`common.remove`). Wrong type → "This file is not a video. Choose a .mp4, .mov or .webm file." (`pc.upl.err.type`). Over 2 GB → "This video is very large. It may take a long time to process." (warn, `pc.upl.warn.size`). No board photos → note "Without board photos we use the earlier board photos from {date}, or show measurements without real distances." (`pc.upl.noboard`).

#### 3.P6 Processing (`#/test/<id>/processing`)

Purpose: show progress, keep the clinician free to do something else, explain failures.

Layout:
```
H1 "Working out the results"                       Walk 1 · Mary K.
Overall bar (16 px tall) + "About 4 minutes left" + "{pct}%"
Step list (5 rows, each 56 px):
 [icon] 1 Line up the videos (sync)           Done
 [icon] 2 Measure the room (board)            Done
 [icon] 3 Find body points                    63 %   (sub-bar)
 [icon] 4 Build the 3D figure                 Waiting
 [icon] 5 Work out the measurements           Waiting
Info box: "You can leave this page. Processing continues and the patient list shows when it is ready."
[Start the next patient]  (secondary)   [Record another walk] (secondary)
```

Step labels with bracket explanations (`pc.proc.step.1..5`):
1. "Line up the videos (sync – matching the two videos in time using the beep)"
2. "Measure the room (calibrate – working out where each phone stands, using the board photos)"
3. "Find body points (joints such as hip, knee, ankle, heel and toe, in every frame)"
4. "Build the 3D figure (combine both views into one moving stick figure)"
5. "Work out the measurements (steps, speed, angles, left vs right)"

Step status words: "Waiting" / "Working…" / "Done" / "Done, with a warning" / "Failed" (`pc.proc.state.*`), each with icon. Time estimate "About {min} minutes left" (`pc.proc.eta`), "Less than a minute left" (`pc.proc.eta.short`), computed from the step durations; hidden for the first 10 s ("Estimating time…", `pc.proc.eta.unknown`).
When done: sound "ding" (if voice prompts on) + automatic move to Results; screen reader announcement "Results are ready." (`pc.proc.done`).
GPU note (info, once): "No graphics card in use – processing will take longer (about {min} minutes)." (`pc.proc.cpu`).

Error table (each shows on the failed step row + a box below the list; videos are always kept):

| Engine code | Message (id) | Buttons |
|---|---|---|
| `E_INPUT_UNREADABLE` | "Camera {cam}'s video could not be opened. It may be damaged." (`err.input`) | "Record again" · "Add video from files" |
| `E_SYNC` | "Could not line up the two videos in time. The beep was not heard and the movement did not match." (`err.sync`) | "Record again" · "Try again" |
| `E_BOARD_NOT_FOUND` | "The board was not found in Camera {cam}'s photo." (`err.board`) | "Take new board photos" (if phones not moved) · "Record again" |
| `E_BOARD_POOR` | "The board photos are not good enough to measure distances." (`err.boardpoor`) | "Take new board photos" · "Continue without real distances" |
| `E_NO_PERSON` | "No person was found in Camera {cam}'s video." (`err.noperson`) | "Watch the video" · "Record again" |
| `E_TOO_FEW_STEPS` | "Only {n} steps were seen. We need at least 4 steps from each foot." (`err.fewsteps`) | "Record again" (hint: "Ask the patient to walk more lengths.") |
| `E_DISK_FULL` | "The data folder is full ({free} left)." (`err.disk`) | "Open Settings" |
| `E_GPU` (auto-recovered) | info only: `pc.proc.cpu` | – |
| other | "Something went wrong while processing. Your videos are safe." (`err.unknown`) | "Try again" · "Save error file" → toast "Error file saved to {path}. Send it to your FootScope helper." (`err.saved`) |

#### 3.P7 Results (`#/test/<id>/results`)

See section 5 for content hierarchy and rules. Screen-level spec:

Layout: single column, max 1100 px, sticky "jump bar" under the stepper: "Summary · Measurements · 3D view · Quality · Details" (`pc.res.jump.*`). Walk switcher (tabs) when > 1 walk: "Walk 1 · Walk 2 (best quality)" (`pc.res.walk`, `pc.res.walk.best`).
Action bar (sticky bottom): primary "Print report" (`pc.res.print`), secondary "Record another walk" (`pc.res.again`), "Finish walk test" (`pc.res.finish`), More menu: "Export data (CSV, JSON)" (`pc.res.export`), "Open walk folder" (`pc.res.folder`), "Delete this walk" (`pc.res.delete`).
States:
- Loading: "Loading results…" with skeleton of summary card.
- Partial (single camera): banner "One camera only – some measurements need two cameras." (`pc.res.single`).
- Quality "Not reliable": the summary card is replaced by a warn card "These results are not reliable. {main reason}. Please record again." (`pc.res.unreliable`) with "Record another walk" as primary; the measurements are still visible below, greyed, under the heading "Measurements (not reliable)".
- Clinician note: textarea "Your notes for the report" (`pc.res.notes`) autosaves ("Saved" `common.saved`).

#### 3.P8 Report (`#/test/<id>/report`)

Purpose: print preview of the A4 report (section 6) with a few choices.
Layout: left 280 px options panel, right = A4 page previews at 70 % (scrollable).
Options: "Include" checkboxes: "3D pictures" / "Knee angle graph" / "Quality details" / "Explanations of terms (glossary)" (`pc.rep.inc.*`); "Examiner" field (prefilled); "Paper size" A4 / Letter (`pc.rep.paper`); "Show patient name" / "ID only" (`pc.rep.privacy`).
Buttons: primary "Print" (`pc.rep.print`) → `window.print()`; secondary "Save as PDF" (`pc.rep.pdf`) – same print dialog with hint "Choose 'Save as PDF' as the printer." (`pc.rep.pdf.hint`); "Back to results".
States: generating pictures (3D snapshots rendered offscreen) "Preparing pictures…" (`pc.rep.preparing`).

#### 3.P9 Settings (`#/settings`)

Layout: left vertical tab list (keyboard: arrow keys), right panel. Changes save immediately with toast "Saved" except where marked "needs confirm".

| Tab (id) | Contents |
|---|---|
| "Data folder" (`pc.set.data`) | Current folder path, drive label, "{free} free of {total}" bar, "{n} walks stored". Buttons "Open folder" · "Change folder…" (needs confirm: "Move existing files to the new folder?" Move / Keep them where they are / Cancel). Option "Delete videos older than [never / 3 months / 1 year], keep the measurements and reports" (`pc.set.data.prune`). "Export everything (zip)" (`pc.set.data.export`). |
| "Clinic and report" (`pc.set.clinic`) | Clinic name, address (2 lines), logo upload (PNG/JPG ≤ 1 MB, shown at 24 mm high), default examiner, units, paper size, date format preview. |
| "Recording" (`pc.set.rec`) | Video quality: "Automatic (recommended)" / "Standard (720p – older phones)" / "High (1080p)" (`pc.set.rec.q.*`); Longest walk: 60 / 90 / 120 s; Voice prompts on/off; Voice volume slider + "Test voice"; Beep volume slider + "Play test beep"; Sync method: "Beep (recommended)" / "Clap" / "Movement only (less exact)"; Walk instruction: lengths 2 / 4 / 6. |
| "Phones and network" (`pc.set.net`) | "Address phones use: {ip}" with radio list when several network adapters; "Wi-Fi name: {ssid}"; Security certificate: "Valid until {date}" + "Make a new certificate" (needs confirm: "Every phone will see the safety warning again."); Advanced (collapsed): "Install the certificate on a phone so the warning never appears" with download link and per-OS steps. |
| "Board" (`pc.set.board`) | Print A3 / Print A4, "Printed square size check: {mm} mm", board type info. |
| "Look" (`pc.set.look`) | Clinic (default) / High contrast (bright rooms) / Dark (dim rooms); text size: Normal / Large (+12.5 %) / Extra large (+25 %). |
| "Language" (`pc.set.lang`) | Language list (only bundled languages), "Help translate FootScope" link to docs. |
| "Privacy" (`pc.set.privacy`) | "Show names on screen" / "Show IDs only"; "Ask for a password when FootScope opens" (MAY – v0.2). |
| "About" (`pc.set.about`) | Version, engine version, "Graphics card: {name} / none (using processor)", models list, licences, "Not yet validated – screening aid, not a diagnosis.", "Save error file". |

#### 3.P10 Help (`#/help`)

Searchable list of short troubleshooting articles, each = question heading + 3–5 numbered steps + picture. Required articles: "The phone shows 'Your connection is not private'", "The phone cannot find the computer", "No sound / beep not heard", "The board is not found", "A phone's video did not arrive", "Processing is very slow", "The data drive is not found", "How to place the phones", "How to print the board", "Results look wrong". Ids `help.<slug>.title` / `help.<slug>.body`.

---

### Phone screens

All phone screens: `lang` set, `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`, base font 17 px, headings 26 px, primary button 64 px, max one primary.

#### 3.F0 Landing (http, before certificate)

Purpose: prepare the user for the browser warning; detect if it is already accepted.
Layout (portrait): logo, H1, picture strip, numbered steps, primary at bottom.
- H1 "This phone will be a camera for FootScope" (`phone.land.title`).
- Lead "Next you will see a safety warning. It is expected: the phone is talking only to the clinic computer, not the internet." (`phone.land.lead`).
- Platform tabs "Android" / "iPhone" (`phone.land.tab.*`), preselected by user agent.
- Android steps (with screenshots-style SVG illustrations): "1 Tap 'Advanced'." "2 Tap 'Proceed to {ip} (unsafe)'." (`phone.land.android.1..2`). Samsung Internet variant: "1 Tap 'Advanced'. 2 Tap 'Proceed to website'."
- iPhone steps: "1 Tap 'Show Details'." "2 Tap 'visit this website'." "3 Tap 'Visit Website' again to confirm." (`phone.land.ios.1..3`).
- Primary "Continue" (`phone.land.cta`).
- Returned from warning with "Back to safety": note "You chose 'Back to safety'. That is OK. Tap Continue and choose the other option." (`phone.land.back`) (detected via `?r=1` added when the landing page is reloaded within 2 min).
- Checking state (≤ 1.5 s): "Checking this phone…" (`phone.land.checking`); if HTTPS ping succeeds → redirect without showing steps.
- Manual entry variant (no code in URL): H1 "Enter the code shown on the computer" (`phone.land.code.title`), 4 large digit inputs (`inputmode="numeric"`, 56 px), primary "Join" (`phone.land.code.cta`), error "That code is not in use. Check the computer screen." (`phone.land.code.err`).

#### 3.F1 Join (https)

Purpose: get camera + microphone (+ motion on iPhone) permission and keep the screen awake.
- H1 "Allow the camera and microphone" (`phone.join.title`).
- Body "FootScope needs the camera to film the walk and the microphone to hear the start beep. Videos go only to the clinic computer." (`phone.join.body`).
- Primary "Allow camera and microphone" (`phone.join.cta`) → `getUserMedia({video:{facingMode:'environment', width:1920, height:1080}, audio:true})`; on iOS the same tap also calls `DeviceMotionEvent.requestPermission()`.
- Hint (if Wake Lock unsupported): "Tip: set the phone's screen to stay on (Settings > Display > Screen timeout / Auto-Lock > Never) during the test." (`phone.join.autolock`).
States
- Loading: "Starting camera…" (`phone.join.loading`).
- Denied: H1 "The camera is blocked" (`phone.join.denied.title`), body per browser: Chrome: "Tap the lock or settings icon next to the address, then Permissions > Camera and Microphone > Allow. Then tap Try again." iPhone: "Open Settings > Safari > Camera > Allow, and Microphone > Allow. Then come back and tap Try again." (`phone.join.denied.android`, `.ios`) + "Try again".
- Camera in use by another app: "Another app is using the camera. Close it and tap Try again." (`phone.join.busy`).
- Unsupported (no MediaRecorder): "This phone's browser cannot record here. Use the phone's own camera app and add the video on the computer instead." (`phone.join.unsupported`) + "Show me how" (opens the same steps as `pc.upl.howto`).
- Session ended: "This code has ended. Scan the new code on the computer screen." (`phone.join.expired`).
- Success → Role screen; PC card turns "Connected".

#### 3.F2 Choose role

Purpose: decide which phone is A (side) and which is B (front).
- H1 "Which camera is this phone?" (`phone.role.title`).
- Two tiles (each 50 % height, full width, 2 px border, picture of the position on a mini top-view, big letter badge 56 px):
  - "Camera A – Side" / "Stands to the side of the walkway" (`phone.role.a`, `phone.role.a.sub`)
  - "Camera B – Front" / "Stands past the end of the walkway, facing the patient" (`phone.role.b`, `phone.role.b.sub`)
- Suggested tile (the free one; A for the first phone) has a "Suggested" chip (`phone.role.suggested`) and gets focus.
- Taken tile: greyed, "Already used by {device}" (`phone.role.taken`) + small button "Swap roles" (`phone.role.swap`) – swapping asks the other phone nothing; the server swaps and both phones update.
- Single-camera mode: only A shown, sub-text "One-camera test" (`phone.role.single`).
- Tapping a tile is the action (no extra Continue).

#### 3.F3 Place the phone

Purpose: put the phone in the right place, sideways, level, about 1 m high, not hand-held.
Layout (landscape): left 70 % = live camera with overlays; right 30 % = steps + primary. In portrait: overlay "Turn the phone sideways" (`phone.portrait`) with a rotating-phone SVG (static arrow with reduced motion).

Diagram (SVG, shown first as a 2-second intro card and then reachable via "Show the room plan" `phone.place.plan`): top view of the room.

```
          START                       board                       END
            o-------------------------[####]-------------------------o      ~1.5 m     [B]>  faces back
            |<---------------------------- 6 m ------------------------>|   past end,   (Camera B)
                                         ^                                  ~1 m to side
                                         |  3.5 m
                                         |
                                        [A]  Camera A, faces the walkway
```

SVG description for the illustrator/developer: 360 × 220 viewBox, walkway = light grey rectangle 6 m long with START and END labels and tape marks at both ends; board = small black/white checker square in the middle with an arrow pointing to B; Camera A = phone icon (landscape) with letter A and a 60° view cone (translucent teal) centred on the board; Camera B = phone icon with letter B and view cone pointing back along the walkway; the phone being set up is highlighted (thicker outline, label "This phone"); distances as dimension lines with labels "about 3.5 m", "about 1.5 m", "about 1 m"; patient = small circle-and-arrow on START. Side-view inset (100 × 80): phone on a stack of books / tripod at "about 1 m – hip height".

Steps (right column, role-specific):
- A: "1 Put this phone to the side of the walkway, level with the middle, about 3.5 m away." "2 Turn it sideways. Rest it on something steady about 1 m high (hip height) – a tripod, or books on a chair. Do not hold it." "3 Point it so the whole walkway is in view, from start line to end line." (`phone.place.a.1..3`)
- B: "1 Put this phone past the end of the walkway, about 1.5 m past the end line and about 1 m to one side." "2 Turn it sideways. Rest it on something steady about 1 m high. Do not hold it." "3 Point it back along the walkway so the start line is in view." (`phone.place.b.1..3`)
Live checks (chips over the camera view, top-left): "Level" from DeviceOrientation (`phone.place.level.ok` "Level" / `phone.place.level.tilt` "Tilted – straighten the phone"), shown as the same level line as the 2D app; "Steady" (no motion for 2 s, `phone.place.steady`); "Sideways" (`phone.place.landscape`). Overlay guide: two horizontal dotted lines marking where the floor and head height should fall (role-specific, 15 % from bottom, 10 % from top).
Primary "Phone is in place" (`phone.place.cta`) – enabled always; if not level, tapping shows "The phone is tilted. Straighten it, or tap again to continue anyway." (`phone.place.warn.tilt`).
After tap: screen moves to Board photo (waiting state) and the PC card shows "In place".

#### 3.F4 Board photo

Purpose: one photo of the board, taken by PC command (default) or by tap.
- Header text over camera: "Board photo" (`phone.cal.title`).
- Waiting for PC: "Lay the board in the middle of the walkway. Then press 'Take board photos' on the computer – or tap the button below." (`phone.cal.wait`). Secondary button "Take board photo now" (`phone.cal.cta`).
- Capture: white flash border 150 ms (none with reduced motion – a tick icon instead), phone vibrates 50 ms (Android), text "Photo taken. Checking…" (`phone.cal.checking`).
- Success: green chip "Board found" (`phone.cal.ok`), text "Keep this phone exactly where it is until the end of the test." (`phone.cal.keep`). Auto-advance to Waiting after 2 s.
- Not found: chip "Board not found" + same reason copy as PC (`pc.board.err.*`), "Take board photo again" (`phone.cal.retry`).

#### 3.F5 Waiting (ready)

Purpose: idle, ready to record; framing feedback; remote Record.
Layout (landscape): camera view full; right column: status block + Record button.
- Status heading "Ready" (`phone.wait.title`), text "Waiting for the Record button on the computer." (`phone.wait.body`).
- Framing chip from PC (same vocabulary as `chip.frame.*`) + helper e.g. "Feet cut off – tilt the phone down a little." (`phone.wait.frame.feet`), "Head cut off – tilt the phone up a little." (`.head`), "Too dark – turn on more lights." (`.dark`).
- Button "Record" (`phone.wait.rec`) – red, 64 px – starts recording on ALL phones via the PC. Visible only when all phones are READY; otherwise text "Waiting for Camera B." (`phone.wait.other`).
- Small link "Redo board photo" (`phone.wait.redo`) (confirm "Take a new board photo? Lay the board down again first." `phone.wait.redo.confirm`).
- Battery saver: after 60 s idle the camera preview is covered by a black panel with the status text only ("Ready – tap to show the camera", `phone.wait.dim`) to save battery; the camera stream keeps running so recording starts instantly.
- Moved overlay (motion > threshold or PC image check fails): "This phone moved. The board photo must be taken again." (`phone.moved.title`/`.body`) + "Take new board photo" (`phone.moved.cta`).

#### 3.F6 Recording

- Whole screen gets a 6 px red border; top-left red dot + "Recording" (`phone.rec.title`) + timer "0:23".
- Centre text (large, semi-transparent dark plate): "Do not touch this phone." (`phone.rec.donttouch`).
- Beep check: chip appears when the start beep is detected by the phone's microphone (WebAudio band-pass + threshold): "Beep heard" (`chip.beep.ok`). If not heard within 4 s after the PC beep time: "Beep not heard – the videos will be lined up by movement." (`phone.rec.nobeep`) (info only).
- Button "Stop" (`phone.rec.stop`) – stops all phones via the PC; requires press-and-hold 1 s ("Hold to stop", `phone.rec.hold`) with a filling ring, to prevent accidental bumps.
- Offline during recording: overlay is NOT shown full-screen (would invite touching); instead a top banner "No connection – still recording" (`phone.rec.offline`).
- Vibrate 200 ms on start and stop (Android; iPhone has no vibration API – visual only).

#### 3.F7 Uploading

- H1 "Sending the video to the computer" (`phone.up.title`).
- Progress bar (16 px), "{pct}% · {sent} of {total} MB" (`phone.up.progress`), "About {sec} seconds left" (`phone.up.eta`).
- Note "Keep this page open and the phone near the Wi-Fi." (`phone.up.keep`).
States: paused "Sending paused – waiting for Wi-Fi…" (`phone.up.paused`); failed "Could not send the video." (`phone.up.fail`) + primary "Try again" + secondary "Save video to this phone" (`phone.up.save`) → toast "Saved to Downloads as {file}. Add it on the computer with 'Add videos from files'." (`phone.up.saved`); checking "Checking the video…" (`phone.up.verify`).

#### 3.F8 Done

- Large tick icon, H1 "Video sent" (`phone.done.title`), body "The computer has the video. Leave the phone where it is for the next walk." (`phone.done.body`).
- Auto-return to Waiting after 5 s (countdown text "Back to ready in {s} s", `phone.done.auto`).
- When the PC finishes the walk test: H1 "All done – thank you" (`phone.done.end.title`), body "You can take the phone down now. To use it again, scan the code on the computer." (`phone.done.end.body`); camera released (`track.stop()`).

#### 3.F9 Phone overlays (any state)

| Overlay | Heading (id) | Body (id) | Action |
|---|---|---|---|
| Lost connection | "Lost connection to the computer" (`phone.off.title`) | "Trying again… ({n}). Check this phone is on the Wi-Fi '{ssid}' and the FootScope window on the computer is open." (`phone.off.body`) | "Try again now" (`phone.off.retry`) |
| Turn sideways | "Turn the phone sideways" (`phone.portrait`) | – | auto-dismiss on rotate |
| Battery low | "Battery low ({pct}%)" (`phone.battery.low`) | "Plug the phone in if you can. Recording uses a lot of battery." (`phone.battery.body`) | "OK" |
| Page was in background | "The recording was interrupted" (`phone.err.background.title`) | "The phone left this page while recording. The video up to that moment is kept." (`phone.err.background.body`) | "Send what was recorded" |
| Storage full | "This phone is out of space" (`phone.err.storage.title`) | "Delete some photos or videos, then try again." | "Try again" |

---

## 4. Visual system

### 4.1 Tokens (CSS custom properties)

Token names match `index.html` so the 2D app and Lab can share `tokens.css`. Lab ships three Looks: **Clinic** (default, light), **High contrast** (bright rooms, sunlight), **Dark** (dim rooms). Print always uses Clinic values.

```css
/* lab/web/css/tokens.css */
:root, html[data-theme="clinic"] {
  /* surfaces */
  --bg:#F3F6F5;          /* page */
  --surface:#FFFFFF;     /* cards */
  --surface2:#E9F0EE;    /* tracks, inactive tabs, chip neutral bg */
  --line:#DAE4E1;        /* dividers, decorative card borders (not relied on) */
  --field-border:#84948F;/* inputs, checkboxes, range track edges: 3.2:1 on white (non-text UI min 3:1) */
  --cardb:#DAE4E1;       /* decorative card border */
  /* text */
  --ink:#13211E;         /* 15.9:1 on #fff, 14.6:1 on --bg  (AAA) */
  --mute:#4F5F5B;        /* 6.6:1 on #fff, 6.1:1 on --bg  (AA, AAA large) */
  /* brand / action */
  --accent:#0B6E6E;      /* primary buttons, focus: 6.1:1 with white text */
  --accent-hover:#095858;
  --accent-ink:#FFFFFF;
  --accent-soft:#DCEFEC; /* secondary button bg */
  --accent-soft-ink:#095858; /* 6.6:1 on --accent-soft */
  --link:#095858;
  --focus:#0B6E6E;       /* 3 px outline + 2 px offset */
  /* status (text colour on matching bg >= 4.5:1; icon always present) */
  --ok:#166534;   --okbg:#DCFCE7;    /* 6.5:1 */
  --warn:#92400E; --warnbg:#FEF0C7;  /* 6.2:1 */
  --bad:#B91C1C;  --badbg:#FEE2E2;   /* 5.3:1 */
  --info:#1D4ED8; --infobg:#DBEAFE;  /* 5.5:1 */
  --neutral:#4F5F5B; --neutralbg:#E9F0EE;
  --rec:#C81E1E;  --rec-ink:#FFFFFF; /* Record button 5.6:1 */
  /* body sides – never the only cue: always with "L"/"R" letter and line style */
  --left:#1D4ED8;   /* blue, solid line  – 6.7:1 on white */
  --right:#B45309;  /* amber-brown, dashed line – 5.0:1 on white */
  --range:#DCFCE7;  --range-edge:#166534; /* typical-range band */
  /* shape, depth */
  --r:16px; --rb:12px; --ri:10px; --bw:1px;
  --shadow:0 1px 2px rgba(19,33,30,.06),0 8px 24px -12px rgba(19,33,30,.18);
  /* type */
  --font:'Figtree',system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;
  --fh:var(--font);
  --hw:700;
  color-scheme:light;
}
html[data-theme="contrast"] {
  --bg:#FFFFFF; --surface:#FFFFFF; --surface2:#EDEDED; --line:#000000; --field-border:#000000; --cardb:#000000; --bw:2px;
  --ink:#000000; --mute:#2B2B2B; --accent:#00504F; --accent-hover:#003B3A; --accent-soft:#FFFFFF;
  --accent-soft-ink:#00504F; --link:#00504F; --focus:#000000;
  --ok:#0B4D24; --warn:#6B2F05; --bad:#8E1010; --info:#123A9E; --rec:#A10F0F;
  --shadow:none;
}
html[data-theme="dark"] {
  --bg:#0B1218; --surface:#131E28; --surface2:#1C2A36; --line:#3A4F62; --field-border:#7D93A8; --cardb:#24364A;
  --ink:#E6EEF5; --mute:#A2B4C4; --accent:#5ED0C8; --accent-hover:#7ADBD4; --accent-ink:#04201E;
  --accent-soft:#163A3A; --accent-soft-ink:#9FE6E0; --link:#7ADBD4; --focus:#7ADBD4;
  --ok:#4ADE80; --okbg:rgba(74,222,128,.14); --warn:#FBBF24; --warnbg:rgba(251,191,36,.14);
  --bad:#F87171; --badbg:rgba(248,113,113,.15); --info:#93C5FD; --infobg:rgba(147,197,253,.14);
  --rec:#EF4444; --rec-ink:#FFFFFF; --left:#93C5FD; --right:#FDBA74;
  --range:rgba(74,222,128,.18); --range-edge:#4ADE80;
  --shadow:none; color-scheme:dark;
}
```

Contrast rule for developers: any new text/background pair MUST be checked (≥ 4.5:1 text, ≥ 3:1 large text ≥ 24 px or bold ≥ 18.66 px, ≥ 3:1 UI component boundaries and chart marks). Add the pair to `tests/contrast.test.js` (simple WCAG luminance calc) so CI checks it.

Text size setting (Settings > Look): sets `html{font-size:100% | 112.5% | 125%}`; all sizes below are in `rem`, so everything scales.

### 4.2 Type scale

Font: **Figtree** (same as the 2D app), bundled as `woff2` in `lab/web/fonts/` (400, 600, 700) – no Google Fonts call (offline). Fallback `system-ui` / Segoe UI on Windows, Noto Sans for non-Latin scripts (section 8). Numbers in tables, timers, progress: `font-variant-numeric: tabular-nums`.

| Token | PC size / line-height | Phone size | Weight | Use |
|---|---|---|---|---|
| `--t-display` | 6rem (96 px) / 1 | 4rem (64 px) | 700 | Record timer, countdown |
| `--t-h1` | 2rem (32 px) / 1.15 | 1.625rem (26 px) | 700 | Screen heading (one per screen) |
| `--t-h2` | 1.5rem (24 px) / 1.2 | 1.375rem (22 px) | 700 | Card / section headings |
| `--t-h3` | 1.25rem (20 px) / 1.3 | 1.125rem (18 px) | 600 | Sub-sections, table group titles |
| `--t-body` | 1.125rem (18 px) / 1.5 | 1.0625rem (17 px) | 400 | All running text, labels, buttons |
| `--t-small` | 0.9375rem (15 px) / 1.45 | 0.9375rem (15 px) | 400 | Help text, captions, chips |
| `--t-tiny` | 0.875rem (14 px) | 0.875rem | 400 | Footer disclaimer, axis labels – minimum size anywhere on screen |
| Print body | 10.5 pt | – | 400 | Report (min 8 pt for footnotes) |

Line length max 70ch for running text. Headings are sentence case ("Connect two phones", not Title Case). No ALL CAPS except the 1-letter role badges.

### 4.3 Spacing and layout

4-px base scale: `--s1:4px --s2:8px --s3:12px --s4:16px --s5:24px --s6:32px --s7:48px --s8:64px`.
- Card padding `--s5` (PC), `--s4` (phone). Gap between cards `--s4`. Section gap `--s7`.
- Form: label→field `--s2`, field→next label `--s4`.
- Touch/click targets: ≥ 48 × 48 px everywhere, ≥ 8 px gap between targets. Primary buttons: PC 56 px tall, min 200 px wide; phone 64 px tall, full width of the control column. Record button PC 96 px tall.
- PC breakpoints: ≥ 1280 two columns + side panel; 1024–1279 narrower side panel (300 px); < 1024 single column.

### 4.4 Components

Every component is plain HTML + a CSS class; JS only toggles classes/attributes.

**Buttons** (`<button class="btn">`)

| Variant | Class | Look | Use |
|---|---|---|---|
| Primary | `.btn` | `--accent` bg, `--accent-ink` text, 700 weight | one per screen |
| Secondary | `.btn.sec` | `--accent-soft` bg, `--accent-soft-ink` text, 1 px `--accent` border in High contrast | other actions |
| Ghost | `.btn.ghost` | transparent, `--link` text, underline on hover | Back, Cancel, inline links-as-buttons |
| Danger | `.btn.danger` | `--bad` bg, white text | only inside confirm dialogs |
| Record | `.btn.rec` | `--rec` bg, white text, circle icon; Stop state `.btn.rec.stop` = `--ink` bg, square icon | Record screen, phone Waiting/Recording |
States: hover = `--accent-hover`; active = `transform:scale(.985)`; focus = 3 px `--focus` outline + 2 px offset (never removed); busy = label replaced by "Working…" + 20 px spinner, `aria-busy="true"`, still focusable; "disabled" is avoided – use `aria-disabled="true"` + explanation on activation (see 3.P3). Icon+label buttons: icon 20 px, gap 8 px, label always visible (icon-only buttons only for close "×"-type actions, with `aria-label` and a 48 px hit area).

**Cards** `.card`: `--surface`, `--bw` solid `--cardb`, radius `--r`, `--shadow`. Status cards add a 4 px left border in the status colour (`.card.is-warn` etc.).

**Status chips** `<span class="chip ok"><svg>…</svg>Connected</span>`: height 32 px (PC) / 30 px (phone), radius 999 px, padding 0 12 px, `--t-small` 600, icon 16 px. Colour pairs: `.ok` (`--ok`/`--okbg`, icon check-circle), `.warn` (`--warn`/`--warnbg`, icon alert-triangle), `.bad` (`--bad`/`--badbg`, icon x-circle), `.info` (`--info`/`--infobg`, icon arrow-up-circle or spinner), `.neutral` (`--neutral`/`--neutralbg`, icon clock), `.rec` (`--rec` text on `--badbg`, icon filled dot). Chips that change live sit in a container with `aria-live="polite"`.

**Progress**
- Bar: `<div class="progress" role="progressbar" aria-valuenow="45" aria-valuemin="0" aria-valuemax="100" aria-label="Camera B sending">` with inner `<i style="width:45%">`. Height 12 px (cards), 16 px (Processing / phone upload); track `--surface2`, fill `--accent`; text percentage always shown next to it.
- Indeterminate (unknown duration): striped static bar + text "Working…" (no moving stripes when reduced motion).
- Step list (Processing): row = 32 px status icon + label + right-aligned state word; current row bold with sub-bar.
- Screen-reader updates throttled: announce at 25 / 50 / 75 / 100 % only.

**Toasts** `#toasts` region, bottom-centre (PC) / top (phone, so the thumb does not cover it), max 2 visible, 480 px wide.
- Info/success: `role="status"`, auto-hide after 6 s (paused on hover/focus).
- Warning/error: `role="alert"`, stays until closed ("Close" button) or the problem is solved.
- Toasts never carry the only copy of important information – the related card/screen shows it too.

**Dialogs**: native `<dialog>` with `showModal()`, focus on the first action, Esc = Cancel, title in `<h2>`, max 560 px, buttons right-aligned (primary right). Destructive confirm: primary = danger button with the exact action ("Delete patient"), never "OK".

**Range bar** (results table, see section 5): `<div class="rangebar" role="img" aria-label="…">` 200 × 28 px; track `--surface2` 10 px high, typical band `--range` with 2 px `--range-edge` ends; markers: Left = 14 px circle `--left` with "L" label above; Right = 14 px diamond `--right` with "R" label below; single value = 14 px `--ink` circle. Values outside the drawn scale clamp at the end with a small arrow. Scale = typical range ± 60 % of its width.

**Form fields**: 48 px high, 1 px `--field-border` border (2 px in High contrast), label always visible above (no placeholder-only labels), help text below in `--mute`, error text below in `--bad` with icon and `aria-describedby`.

**Stepper** (walk test): `<nav aria-label="Walk test steps"><ol>` items with number circle + label; current `aria-current="step"`; done items show a check icon and are links.

**Camera card**: see 3.0; built from card + chips + preview `<img>` (refreshed every 1 s from `/api/cam/<id>/preview.jpg`; `alt="Live view from Camera A"`).

**3D viewer**: canvas in a card, 16:9, controls bar under it (not overlaid): Play/Pause, speed select (0.25×, 0.5×, 1×), frame slider with step-event ticks, view buttons "Side" / "Front" / "Top" / "Turn freely" (`pc.res.3d.view.*`), toggles "Show foot paths", "Show videos" (puts the two original videos beside the 3D view, synced). three.js bundled locally (`lab/web/vendor/three.module.js`). Left side drawn in `--left` solid, right in `--right` dashed-look (dotted segment texture) plus "L"/"R" labels at the feet; floor grid 50 cm squares; walkway outline.

### 4.5 Iconography

- Inline SVG only (no icon fonts, no emoji – the 2D app's emoji buttons such as the speaker icon are not reused). One sprite file `lab/web/icons.svg` with `<symbol id="i-…" viewBox="0 0 24 24">`, used as `<svg class="ic" aria-hidden="true"><use href="#i-check"/></svg>` (sprite inlined at the top of `index.html` so `<use>` works offline and in print).
- Style: 24 × 24 grid, 2 px stroke, round caps and joins, `fill:none; stroke:currentColor` (filled only for the record dot), matching the "Look" icon in `index.html`.
- Icons always sit next to a text label; decorative icons `aria-hidden="true"`.
- Required set: `logo` (existing stick-figure mark), `phone`, `phone-landscape`, `qr`, `wifi`, `wifi-off`, `battery`, `battery-low`, `plug`, `camera`, `board` (checker), `record` (filled circle), `stop` (square), `play`, `pause`, `check`, `check-circle`, `alert-triangle`, `x-circle`, `info`, `clock`, `upload`, `download`, `printer`, `folder`, `drive-usb`, `settings`, `help`, `search`, `user`, `plus`, `arrow-left`, `arrow-right`, `refresh`, `volume`, `volume-off`, `level`, `rotate`, `cube` (3D), `ruler`, `footprints`, `trash`, `more`.
- Illustrations (placement plans, certificate steps): line drawings in the same stroke style, two colours max (`--ink` + `--accent`), text inside as real `<text>` from the strings file so they translate.

### 4.6 Motion

- Purpose only: feedback for a tap (≤ 100 ms), state change (≤ 200 ms fade/slide of 8 px), progress. Easing `cubic-bezier(.2,.0,.0,1)`.
- Nothing flashes more than 3 times per second (WCAG 2.3.1). The recording dot pulses once per second (opacity 1 → .4).
- No auto-rotating 3D: the viewer starts paused on the first heel strike; Play is a user choice.
- `@media (prefers-reduced-motion: reduce)` – no transitions, no pulse, countdown numbers swap without scaling, phone "turn sideways" picture is static (as in the 2D app: `*{animation:none!important;transition:none!important}`).
- Skeleton loaders are static grey blocks (no shimmer).

### 4.7 Sound and voice

- Beep: two-tone chirp 2–4 kHz, 300 ms, generated with WebAudio (no file). Different short "ding" (1 kHz, 150 ms) for "results ready". All sound is redundant with on-screen text.
- Voice prompts: `speechSynthesis` on the PC (the PC faces the room), rate 0.9, never overlapping a beep, texts from `voice.*` strings. If no voice exists for the chosen language, voice prompts are switched off with a note in Settings "No voice is installed for {language} on this computer. Prompts are shown on screen only." (`pc.set.rec.novoice`).
- Phones are silent (they record audio); feedback on phones = vibration (Android) + visual.

---

## 5. Results page – content hierarchy

Order is fixed; each block is a `<section>` with an `<h2>` and an anchor for the jump bar.

### 5.1 Header (always visible at top)

"Mary K. · 67 years · Walk 1 of 2 · 7 Dec 2026, 10:42" + quality badge: "Quality: Good" (ok) / "Quality: Use with care" (warn) / "Quality: Not reliable" (bad) (`pc.res.q.good|care|bad`) + chip "Screening aid, not a diagnosis" (`common.disclaimer.short`).

### 5.2 Summary (what the clinician sees first)

Card with:
1. **One summary sentence** (`pc.res.sum.*` templates), built by rules, ≤ 30 words. Pattern: speed statement + biggest left/right difference (if any) + most notable out-of-range finding. Examples:
   - "Mary walks more slowly than is typical for her age, with shorter steps on the right. Her right knee bends less than typical while swinging forward."
   - "Walking speed, step length and knee movement are within the typical range for this age. Left and right sides are similar."
2. **Three key findings** (max 3; fewer if fewer are notable), each one line + a mini range bar + a "See details" link to the row in the table:
   - "Walking speed 0.82 m/s (metres per second) – below typical (1.10–1.40 for age 60–69)."
   - "Step length: right 48 cm, left 56 cm – right is 15 % shorter."
   - "Knee bend while swinging (peak knee flexion): right 49°, typical 55–65°."
   Ranking rule: score = |deviation from typical range in range-widths| × confidence (1 / 0.6 / 0 for good / fair / poor); left–right differences above the symmetry threshold count as findings; poor-confidence measurements are never key findings.
3. Footer of the card: "These are screening results, not a diagnosis. Check them against your clinical examination." (`pc.res.sum.disclaimer`).

### 5.3 Measurements table

Groups (h3 rows), in this order: "Speed and rhythm" · "Steps" · "Knees" · "Hips and pelvis" · "Feet" · "Left vs right" (`metric.group.*`).

Columns: Measurement · Left · Right · (Both, for unsided values) · Typical range · Picture (range bar) · Left vs right · How sure.

| Measurement (plain name + bracket explanation) – `metric.<key>.name` / `.help` | Sides | Unit |
|---|---|---|
| Walking speed (how fast the patient walks) | both | m/s |
| Cadence (steps per minute) | both | steps/min |
| Step length (distance from one heel to the other heel) | L/R | cm |
| Stride length (two steps: heel to the same heel again) | L/R | cm |
| Step width (side-to-side distance between the feet) | both | cm |
| Stance time (part of each stride the foot is on the ground) | L/R | % |
| Double support (time both feet are on the ground) | both | % |
| Knee bend while swinging (peak knee flexion in swing) | L/R | ° |
| Knee bend at heel strike (knee angle when the heel touches down) | L/R | ° |
| Knee alignment (knock-knee or bow-leg; side-to-side knee angle) | L/R | ° (+ word "knock-knee"/"bow-leg") |
| Hip movement (range of forward and backward hip swing) | L/R | ° |
| Pelvic drop (how much the hip drops on the side of the swinging leg) | L/R | ° |
| Foot angle (toe-in or toe-out while walking) | L/R | ° (+ "in"/"out") |
| Symmetry (how similar left and right steps are) | – | % difference |

Cell rules
- Value format: speed 2 decimals, lengths whole cm (or 0.1 in), angles whole degrees, percentages whole. Mean of all steps; hovering/focusing the value shows "Average of {n} steps, spread ±{sd}" (`metric.tip`).
- Status word under each value, colour + icon: "Typical" (ok), "Below typical" / "Above typical" (warn), never "abnormal" (`metric.status.*`).
- Typical range cell: "1.10–1.40" + caption "age 60–69" (`metric.range.age`). Ranges and their sources come from `lab/engine/norms.json`; a "Source" link opens the reference. If no range for that age: "No typical range for this age" (`metric.range.none`).
- Left vs right: "{pct}% difference" with warn chip when above threshold (default 10 %, from norms.json) (`metric.lr`).
- How sure: "Good" / "Fair" / "Low" (`metric.conf.*`). Low → whole row text `--mute` + note "Low confidence – see Quality" (`metric.conf.low.note`).
- Not available (single camera): "Needs 2 cameras" (`metric.na.2cam`) in mute, no bar.
- Each name has an info button (i) opening a small popover: what it measures, how it is measured, why it matters (`metric.<key>.more`).
- Table is a real `<table>` with `<th scope>` and `<caption>`; range bars have `aria-label` with the full sentence ("Left 56 cm, right 48 cm, typical 55 to 70 cm"). On < 1024 px the table turns into one card per measurement.

### 5.4 3D view

Card "3D view" (`pc.res.3d.title`) with the viewer (4.4). Above it a one-line help: "Drag to turn. Use the buttons to see the walk from the side, front or top." (`pc.res.3d.help`). Text alternative: "The 3D figure shows the same walk as the measurements table above." (`pc.res.3d.alt`). Option "Show videos" plays the original videos synced with the figure (helps the clinician trust/verify the result).

Under the viewer: **Knee angle graph** (L solid blue / R dashed amber, typical band shaded, x = % of stride), with a data table toggle "Show as table" (`common.show_table`).

### 5.5 Quality

Heading "How reliable is this walk?" (`pc.res.q.title`). Overall badge again + list of warnings, most serious first, each with icon, plain sentence, and an action:

| Code | Severity | Copy (id) | Action |
|---|---|---|---|
| `Q_OUT_OF_FRAME` | re-record if > 1 s | "Camera {cam} lost the {side} foot for {sec} seconds – re-record if possible." (`q.outofframe`) | "Record another walk" |
| `Q_LOW_CONF` | check | "Camera {cam} could not see the {joint} clearly (loose clothing or poor light). {metric} may be less exact." (`q.lowconf`) | – |
| `Q_SYNC_WEAK` | check | "The beep was hard to hear, so the videos were lined up by movement. Timing numbers may be less exact." (`q.sync`) | – |
| `Q_BOARD` | check | "The board photos were not sharp. Distances may be off by up to {cm} cm." (`q.board`) | "Take new board photos next time" |
| `Q_FEW_STEPS` | check | "Only {n} steps were measured. 10 or more steps give steadier numbers." (`q.fewsteps`) | "Record another walk" |
| `Q_LR_FIXED` | info | "Left and right legs were mixed up for a moment in Camera {cam}. This was corrected – check the 3D view." (`q.lrfixed`) | "Show in 3D view" (jumps to that time) |
| `Q_FPS_LOW` | check | "Camera {cam} recorded only {fps} frames per second. Fast movements may be missed." (`q.fps`) | – |
| `Q_PHONE_MOVED` | re-record | "Camera {cam} moved after the board photo. Distances may be wrong." (`q.moved`) | "Take new board photos and record again" |
| `Q_DARK` | check | "Camera {cam}'s video was dark." (`q.dark`) | – |
| none | – | "No problems found." (`q.none`) | – |

Badge rule: any re-record warning → "Not reliable"; ≥ 1 check → "Use with care"; else "Good".

### 5.6 Details (collapsed `<details>` by default)

"Details for experts" (`pc.res.details`): per-step table (each step: time, side, length, width, stance), gait events timeline, calibration error ("Board check: {px} px average error"), sync offset ("Videos lined up with {ms} ms difference, by beep/movement"), frame rates, engine and model versions, processing time, file list with "Open folder". Exports: "Download CSV (spreadsheet)" / "Download JSON (for programmers)" (`pc.res.csv`, `pc.res.json`).

---

## 6. Report – A4 print layout

Built from the same HTML with `@media print` (no separate PDF engine). `@page { size: A4; margin: 12mm 12mm 16mm }` (Letter when chosen). Content width 186 mm. Clinic look tokens forced; `print-color-adjust: exact`. Everything must read in black-and-white: L/R by letter + solid/dashed, status by word, range bars with hatched typical band.

```
PAGE 1                                                         (A4 portrait, 210 x 297 mm)
+--------------------------------------------------------------------------------------+
| [clinic logo 24 mm]  Clinic name, address              WALKING ASSESSMENT REPORT       |  header 28 mm
|                                                        FootScope Lab · screening aid   |
+--------------------------------------------------------------------------------------+
| Patient: Mary K.   ID: 0042   Age: 67   Sex: F   Height: 158 cm                        |  patient box
| Date: 7 Dec 2026   Examiner: J. Banda   Walk aid: none   Feet: barefoot                |  (2 lines, 10 pt)
| Set-up: 2 cameras (side + front)   Quality: Good                                       |
+--------------------------------------------------------------------------------------+
| SUMMARY                                                                                 |
| Summary sentence (12 pt, bold)                                                          |
| 1. Key finding  [mini range bar 40 mm]                                                  |
| 2. Key finding  [mini range bar]                                                        |
| 3. Key finding  [mini range bar]                                                        |
+--------------------------------------------------------------------------------------+
| MEASUREMENTS                                                                            |
| Measurement           | Left | Right | Typical (age 60–69) | Range picture  | L vs R      |
| Speed and rhythm ...  (all groups from 5.3, 9.5 pt, rows 6 mm, zebra #F3F6F5)          |
| status words printed beside values: "below typical"                                    |
+--------------------------------------------------------------------------------------+
| QUALITY: Good – no problems found. / list of warnings (max 4 lines)                    |
+--------------------------------------------------------------------------------------+
| footer: Screening aid, not a diagnosis. Not yet validated. FootScope Lab v0.1 · p 1/2  |
+--------------------------------------------------------------------------------------+

PAGE 2
+--------------------------------------------------------------------------------------+
| Repeated small header: patient name/ID, date                                           |
| 3D PICTURES (2 x 3 grid, each 58 x 44 mm): side view and front view at                  |
|   heel strike / middle of stance / toe off (right leg)                                 |
| KNEE ANGLE DURING A STRIDE (graph 186 x 60 mm, L solid, R dashed, typical band hatched) |
| CLINICIAN NOTES (from Results notes; if empty, 5 ruled lines for handwriting)          |
| WHAT THE TERMS MEAN (glossary, 2 columns, 8.5 pt) – only terms used in this report      |
| HOW THIS WAS MEASURED (3 lines): two phones, printed board, body points found by        |
|   computer, averages of {n} steps; typical ranges from: {short refs}                    |
| SIGNATURE: Examiner ________________  Signature ________________  Date ________        |
| footer (same as page 1)                                                                 |
+--------------------------------------------------------------------------------------+
```

Rules: `break-inside: avoid` on each table group, summary, quality box and picture grid; table header repeats on a new page (`thead { display: table-header-group }`); max 2 pages by default (glossary and pictures can be switched off to fit 1 page); body 10.5 pt, table 9.5 pt, footnotes ≥ 8 pt; disclaimer on every page in the footer (via a fixed-position footer block repeated with `position: running()` fallback = printed at the end of each page section). Report strings: `report.*` ids.

---

## 7. Copy deck

Source file: `lab/web/i18n/en.json` (flat key → string). Ids: `area.screen.element[.state]`. Placeholders in `{braces}`; never build sentences by joining strings. Strings marked (V) are spoken by the PC voice (keep short, no brackets).

### 7.1 Common

| id | English |
|---|---|
| common.app_name | FootScope Lab |
| common.camera_app_name | FootScope Camera |
| common.continue | Continue |
| common.save_continue | Save and continue |
| common.back | Back |
| common.cancel | Cancel |
| common.close | Close |
| common.skip | Skip |
| common.try_again | Try again |
| common.open | Open |
| common.remove | Remove |
| common.saved | Saved |
| common.working | Working… |
| common.loading | Loading… |
| common.more | More |
| common.show_table | Show as table |
| common.disclaimer.short | Screening aid, not a diagnosis |
| common.disclaimer.footer | Screening aid, not a diagnosis. Not yet validated. |
| common.cam.a | Camera A · Side |
| common.cam.b | Camera B · Front |
| common.side.left | left |
| common.side.right | right |
| common.units.m_s | m/s (metres per second) |
| common.units.steps_min | steps/min |
| common.look | Look |
| common.help | Help |
| common.settings | Settings |
| pc.err.server | Cannot reach FootScope Lab. Is the black FootScope window still open? If not, double-click 'Start FootScope Lab' on the desktop. |

### 7.2 Chips (PC cards and phone)

| id | English |
|---|---|
| chip.conn.waiting | Waiting for phone |
| chip.conn.ok | Connected |
| chip.conn.lost | Not connected |
| chip.batt | Battery {pct}% |
| chip.batt.charging | Charging {pct}% |
| chip.batt.na | Battery not shown |
| chip.frame.checking | Checking framing… |
| chip.frame.ok | Framing OK |
| chip.frame.noperson | Patient not seen |
| chip.frame.feet | Feet cut off |
| chip.frame.head | Head cut off |
| chip.frame.dark | Too dark |
| chip.board.none | No board photo yet |
| chip.board.ok | Board photo OK |
| chip.board.bad | Board not found |
| chip.board.moved | Phone moved – new board photo needed |
| chip.beep.ok | Beep heard |
| chip.beep.no | Beep not heard |
| chip.rec | Recording {time} |
| chip.up | Sending {pct}% |
| chip.up.paused | Sending paused |
| chip.up.ok | Video received |
| chip.up.fail | Video not received |
| pc.card.waiting | Scan the code with this phone |
| pc.card.lost | Camera {cam} lost connection {sec} s ago. Wake the phone and open the FootScope page again. It will reconnect by itself. |
| pc.card.portrait | Turn Camera {cam} sideways. |
| pc.card.moved | Camera {cam} moved. Take new board photos. |
| pc.card.inplace | In place |

### 7.3 PC – setup and data drive

| id | English |
|---|---|
| pc.setup.step | Step {n} of {total} |
| pc.setup.welcome.title | Welcome to FootScope Lab |
| pc.setup.welcome.body | FootScope Lab turns two phones and this computer into a simple walking lab. Videos and results stay on this computer. Nothing is sent to the internet. |
| pc.setup.lang | Language |
| pc.setup.welcome.cta | Start set-up |
| pc.setup.data.title | Where should FootScope keep its files? |
| pc.setup.data.internal | Inside this computer |
| pc.setup.data.internal.sub | {path} · {free} free |
| pc.setup.data.external | On an external drive (USB disk) |
| pc.setup.data.external.sub | Choose this if this computer is shared or short of space. The drive must be plugged in every time you use FootScope. |
| pc.setup.data.refresh | Refresh list |
| pc.setup.data.loading | Looking for drives… |
| pc.setup.data.help | Each walk uses about 200 MB (megabytes). 20 GB (gigabytes) holds about 100 walks. |
| pc.setup.data.cta | Use this folder |
| pc.setup.data.err.write | That folder cannot be written to. Choose another folder or check the drive is not write-protected. |
| pc.setup.data.warn.space | Only {free} free. That is about {n} walks. |
| pc.setup.clinic.title | About your clinic |
| pc.setup.clinic.name | Clinic name (printed on reports) |
| pc.setup.clinic.examiner | Your name (examiner) |
| pc.setup.clinic.units | Units |
| pc.setup.clinic.units.metric | Metric (cm, m) |
| pc.setup.clinic.units.imperial | Imperial (inches, feet) |
| pc.setup.later | You can change these later in Settings. |
| pc.setup.board.title | Print the board |
| pc.setup.board.body | The board is a printed chessboard with small codes. Each phone takes one photo of it so the computer knows where the phones are and how big things really are. |
| pc.setup.board.a3 | A3 paper (best) |
| pc.setup.board.a4 | A4 paper (OK for small rooms) |
| pc.setup.board.tip1 | Print at 100 % size (turn off 'Fit to page'). |
| pc.setup.board.tip2 | Glue or tape it to stiff card so it lies flat. |
| pc.setup.board.tip3 | Keep it clean and uncreased. |
| pc.setup.board.print | Print the board |
| pc.setup.board.later | I'll print it later |
| pc.setup.board.check | Measure one black square with a ruler. It should be {mm} mm. If not, print again at 100 % size. |
| pc.setup.done.title | You are ready |
| pc.setup.done.body | Next: connect two phones. Do a practice walk test without a patient first – it takes about 5 minutes. |
| pc.setup.done.practice | Try a practice walk test |
| pc.setup.done.home | Go to patients |
| pc.drive.missing.title | The FootScope data drive is not plugged in |
| pc.drive.missing.body | FootScope keeps its files on the drive called {label} ({path}). Plug it in, then press Try again. |
| pc.drive.missing.choose | Choose another folder |

### 7.4 PC – home, patient

| id | English |
|---|---|
| pc.home.title | Patients |
| pc.home.new | Start a new walk test |
| pc.home.search.label | Find a patient |
| pc.home.search.ph | Name or patient ID |
| pc.home.search.count | {n} patients found |
| pc.home.search.none | No patient matches '{q}'. |
| pc.home.search.add | Add '{q}' as a new patient |
| pc.home.att.title | Needs your attention |
| pc.home.att.processing | {name} – Walk {n} is processing ({pct}%) |
| pc.home.att.problem | {name} – Walk {n} needs attention: {reason} |
| pc.home.col.name | Name |
| pc.home.col.id | Patient ID |
| pc.home.col.age | Age |
| pc.home.col.last | Last walk test |
| pc.home.col.status | Status |
| pc.home.status.ready | Report ready |
| pc.home.status.processing | Processing {pct}% |
| pc.home.status.problem | Needs attention |
| pc.home.status.open | Not finished |
| pc.home.privacy.names | Show names |
| pc.home.privacy.ids | Show IDs only |
| pc.home.empty | No patients yet. Press 'Start a new walk test' to add your first patient. Not sure how it works? Try a practice walk test first. |
| pc.patient.sub | ID {id} · {age} years · {sex} |
| pc.patient.edit | Edit details |
| pc.patient.compare | Compare with an earlier walk test |
| pc.patient.delete | Delete patient |
| pc.patient.delete.confirm | Delete {name} and all {n} walk tests? Videos and reports will be removed from the data folder. This cannot be undone. |
| pc.stepper.1 | Patient |
| pc.stepper.2 | Phones |
| pc.stepper.3 | Board |
| pc.stepper.4 | Record |
| pc.stepper.5 | Results |
| pc.stepper.locked | Finish step {n} first |
| pc.pat.title | Who is being tested? |
| pc.pat.choose | Patient |
| pc.pat.choose.new | New patient |
| pc.pat.choose.existing | Existing patient |
| pc.pat.name | Name |
| pc.pat.name.help | Leave empty to use the ID only. |
| pc.pat.id | Patient ID (optional) |
| pc.pat.id.help | Your clinic's number for this patient. |
| pc.pat.age | Age (years) |
| pc.pat.age.help | Used to pick the typical ranges for this age. |
| pc.pat.sex | Sex (optional) |
| pc.pat.sex.f | Female |
| pc.pat.sex.m | Male |
| pc.pat.sex.x | Prefer not to say |
| pc.pat.sex.help | Some typical ranges differ slightly by sex. |
| pc.pat.height | Height |
| pc.pat.height.help | Used to compare step length with body size. |
| pc.pat.aid | Walking aid during the test |
| pc.pat.aid.none / .stick / .crutches / .frame / .other | None / Stick / Crutches / Frame / Other |
| pc.pat.feet | Feet during the test |
| pc.pat.feet.barefoot / .socks / .shoes | Barefoot (best) / Socks / Shoes |
| pc.pat.feet.help | Barefoot gives the best foot measurements. |
| pc.pat.notes | Notes (optional) |
| pc.pat.need.title | What you need |
| pc.pat.need.1 | Two phones, charged |
| pc.pat.need.2 | Clinic Wi-Fi (the same one as this computer) |
| pc.pat.need.3 | The printed board |
| pc.pat.need.4 | A clear walkway of about 6 m (metres) |
| pc.pat.need.5 | Patient in shorts, barefoot if possible |
| pc.pat.cta | Continue to phones |
| pc.pat.err.nameid | Enter a name or a patient ID. |
| pc.pat.err.age | Enter the age in years (1–110). |
| pc.pat.err.summary | Please fix {n} things before continuing: |
| pc.pat.warn.height | Without height, step length cannot be compared with body size. |

### 7.5 PC – phones, board, record, upload

| id | English |
|---|---|
| pc.pair.title | Connect two phones |
| pc.pair.s1 | Connect both phones to the same Wi-Fi as this computer: {ssid} |
| pc.pair.s2 | Open the camera on each phone and point it at this code. Tap the link that appears. |
| pc.pair.code | Code {code} |
| pc.pair.manual | No QR scanner? In the phone's internet browser type {host} and then the code. |
| pc.pair.s3 | The first time, the phone shows a safety warning such as 'Your connection is not private'. This is expected – the connection only goes to this computer. |
| pc.pair.howto | Show me how |
| pc.pair.howto.android.1 | Tap 'Advanced'. |
| pc.pair.howto.android.2 | Tap 'Proceed to {ip} (unsafe)'. |
| pc.pair.howto.ios.1 | Tap 'Show Details'. |
| pc.pair.howto.ios.2 | Tap 'visit this website'. |
| pc.pair.howto.ios.3 | Tap 'Visit Website' again to confirm. |
| pc.pair.sound.title | Sound check |
| pc.pair.sound.body | The computer plays a beep at the start of each walk so the two videos can be lined up. Turn the computer's sound up. |
| pc.pair.sound.play | Play test beep |
| pc.pair.sound.fail | Camera {cam} did not hear the beep. Turn the computer's volume up, or move the speaker closer to the walkway. |
| pc.pair.sound.clap | Use a clap instead |
| pc.pair.ok | Both phones are connected. |
| pc.pair.one | Only one phone today? |
| pc.pair.one.title | Continue with one camera? |
| pc.pair.one.body | With one camera we cannot build the 3D figure. You will get side-view measurements only: walking speed, cadence (steps per minute), step length and knee bend. Knock-knee / bow-leg, step width and foot angle need two cameras. |
| pc.pair.one.cta | Continue with one camera |
| pc.pair.one.wait | Wait for a second phone |
| pc.pair.one.quick | For a quick check without the computer, use FootScope Quick Check on the phone. |
| pc.pair.trouble | Phones can't connect? |
| pc.pair.trouble.1 | Is the phone on the same Wi-Fi ({ssid})? Guest Wi-Fi often stops phones from reaching computers. |
| pc.pair.trouble.2 | Try another address for this computer: |
| pc.pair.trouble.3 | No Wi-Fi in the clinic? Turn on 'Mobile hotspot' in Windows Settings and connect the phones to it. |
| pc.pair.trouble.4 | Is the black FootScope window still open on this computer? |
| pc.pair.err.none | Connect at least one phone first. |
| pc.pair.err.samerole | Both phones chose Camera {cam}. Ask one phone to tap 'Swap roles'. |
| pc.pair.certnew | The security certificate was renewed. Each phone will show the safety warning once more. |
| pc.pair.cta | Continue to board photos |
| pc.board.title | Board photos |
| pc.board.p1.title | Place the phones |
| pc.board.p1.body | Camera A: to the side of the walkway, level with the middle, about 3.5 m away. Camera B: past the end of the walkway, about 1 m to one side, facing back along it. Both phones sideways, about 1 m high (hip height), not in anyone's hand. |
| pc.board.p1.done | Both phones are in place |
| pc.board.p2.title | Lay the board on the floor |
| pc.board.p2.body | Put the board flat in the middle of the walkway. The arrow printed on the board points to Camera B. Make sure no one stands on it or in front of it. |
| pc.board.p3.title | Take the photos |
| pc.board.cta | Take board photos |
| pc.board.checking | Checking photo… |
| pc.board.ok | Good – {n} of {total} corners found |
| pc.board.err.notseen | The board is not in the picture. Turn the phone so the board is in view. |
| pc.board.err.dark | The picture is too dark. Turn on the room lights. |
| pc.board.err.small | The board is too small in the picture. Move the board or the phone closer, or use the A3 board. |
| pc.board.err.glare | Part of the board is covered or in strong sunlight. |
| pc.board.err.mismatch | The two photos do not match. Keep the board still and take the photos again. |
| pc.board.retry | Take board photos again |
| pc.board.reuse | Phones not moved since the last walk test? Use the earlier board photos |
| pc.board.pickup.title | Now pick up the board |
| pc.board.pickup.body | Take the board off the floor so the patient cannot trip on it. Do not move the phones from now on. |
| pc.board.pickup.cta | The board is picked up |
| pc.rec.title | Walk {n} |
| pc.rec.ready | Ready to record |
| pc.rec.instr | Ask the patient to stand at the start line, walk at their usual speed to the end, turn, and walk back. Do this {times} times ({lengths} lengths). |
| pc.rec.cta | Record |
| pc.rec.key | or press the Space bar |
| pc.rec.voice | Voice prompts |
| pc.rec.starting | Starting… |
| pc.rec.walk | Walk now |
| pc.rec.recording | Recording |
| pc.rec.stop | Stop |
| pc.rec.stophint | Stop when the patient has walked {lengths} lengths. |
| pc.rec.autostop | Recording stopped after {sec} seconds. |
| pc.rec.receiving | Receiving videos |
| pc.rec.err.nostart | Camera {cam} did not start. Check the phone. |
| pc.rec.lost | Camera {cam} lost connection. It keeps recording on the phone and will send the video when it is back. |
| pc.rec.late.title | Camera {cam}'s video has not arrived. |
| pc.rec.late.wait | Wait longer |
| pc.rec.late.again | Record again |
| pc.rec.late.single | Continue with Camera {other} only |
| pc.rec.why.conn | Waiting for Camera {cam} to connect. |
| pc.rec.why.conn.link | Record with Camera {other} only |
| pc.rec.why.board | Camera {cam} needs a board photo first. |
| pc.rec.why.board.link | Go to board photos |
| pc.rec.why.frame | Camera {cam}: {problem}. {fix} |
| pc.rec.why.batt | Camera {cam} battery is low ({pct}%). Plug it in if you can. |
| pc.rec.files | Recording with the phones' own camera app instead? Add videos from files |
| pc.upl.title | Add videos from files |
| pc.upl.a | Camera A – Side video |
| pc.upl.b | Camera B – Front video |
| pc.upl.drop | Drag the video here or |
| pc.upl.choose | Choose file |
| pc.upl.board | Board photos (optional) |
| pc.upl.howto | How to record with the phone's camera app |
| pc.upl.howto.steps | 1 Put both phones in place and take a photo of the board with each. 2 Pick up the board. 3 Start video recording on both phones. 4 Press 'Play beep' below. 5 Let the patient walk. 6 Press 'Play beep' again, then stop both phones. 7 Copy the videos to this computer (USB cable or Bluetooth) and add them here. |
| pc.upl.beep | Play beep |
| pc.upl.cta | Process these videos |
| pc.upl.err.type | This file is not a video. Choose a .mp4, .mov or .webm file. |
| pc.upl.warn.size | This video is very large. It may take a long time to process. |
| pc.upl.noboard | Without board photos we use the earlier board photos from {date}, or show measurements without real distances. |

### 7.6 PC – processing, results, report, settings

| id | English |
|---|---|
| pc.proc.title | Working out the results |
| pc.proc.step.1 | Line up the videos (sync – matching the two videos in time using the beep) |
| pc.proc.step.2 | Measure the room (calibrate – working out where each phone stands, using the board photos) |
| pc.proc.step.3 | Find body points (joints such as hip, knee, ankle, heel and toe, in every frame) |
| pc.proc.step.4 | Build the 3D figure (combine both views into one moving stick figure) |
| pc.proc.step.5 | Work out the measurements (steps, speed, angles, left vs right) |
| pc.proc.state.waiting | Waiting |
| pc.proc.state.working | Working… |
| pc.proc.state.done | Done |
| pc.proc.state.warn | Done, with a warning |
| pc.proc.state.failed | Failed |
| pc.proc.eta | About {min} minutes left |
| pc.proc.eta.short | Less than a minute left |
| pc.proc.eta.unknown | Estimating time… |
| pc.proc.leave | You can leave this page. Processing continues and the patient list shows when it is ready. |
| pc.proc.next | Start the next patient |
| pc.proc.again | Record another walk |
| pc.proc.done | Results are ready. |
| pc.proc.cpu | No graphics card in use – processing will take longer (about {min} minutes). |
| err.input | Camera {cam}'s video could not be opened. It may be damaged. |
| err.sync | Could not line up the two videos in time. The beep was not heard and the movement did not match. |
| err.board | The board was not found in Camera {cam}'s photo. |
| err.boardpoor | The board photos are not good enough to measure distances. |
| err.boardpoor.continue | Continue without real distances |
| err.noperson | No person was found in Camera {cam}'s video. |
| err.noperson.watch | Watch the video |
| err.fewsteps | Only {n} steps were seen. We need at least 4 steps from each foot. |
| err.fewsteps.hint | Ask the patient to walk more lengths. |
| err.disk | The data folder is full ({free} left). |
| err.disk.open | Open Settings |
| err.unknown | Something went wrong while processing. Your videos are safe. |
| err.savefile | Save error file |
| err.saved | Error file saved to {path}. Send it to your FootScope helper. |
| err.addfile | Add video from files |
| err.newboard | Take new board photos |
| pc.res.title | Results |
| pc.res.jump.summary / .table / .3d / .quality / .details | Summary / Measurements / 3D view / Quality / Details |
| pc.res.walk | Walk {n} |
| pc.res.walk.best | (best quality) |
| pc.res.header | {name} · {age} years · Walk {n} of {total} · {datetime} |
| pc.res.q.good | Quality: Good |
| pc.res.q.care | Quality: Use with care |
| pc.res.q.bad | Quality: Not reliable |
| pc.res.single | One camera only – some measurements need two cameras. |
| pc.res.unreliable | These results are not reliable. {reason} Please record again. |
| pc.res.unreliable.heading | Measurements (not reliable) |
| pc.res.sum.title | Summary |
| pc.res.sum.speed.below | {name} walks more slowly than is typical for this age. |
| pc.res.sum.speed.typical | Walking speed is within the typical range for this age. |
| pc.res.sum.speed.above | {name} walks faster than is typical for this age. |
| pc.res.sum.lr.diff | {metric} is {pct}% {shorter_or_smaller} on the {side}. |
| pc.res.sum.lr.same | Left and right sides are similar. |
| pc.res.sum.finding | {metric}: {value} – {status} ({range} for age {agebracket}). |
| pc.res.sum.finding.lr | {metric}: left {left}, right {right} – {side} is {pct}% {shorter_or_smaller}. |
| pc.res.sum.none | No measurement is outside the typical range. |
| pc.res.sum.disclaimer | These are screening results, not a diagnosis. Check them against your clinical examination. |
| pc.res.sum.details | See details |
| pc.res.3d.title | 3D view |
| pc.res.3d.help | Drag to turn. Use the buttons to see the walk from the side, front or top. |
| pc.res.3d.alt | The 3D figure shows the same walk as the measurements table above. |
| pc.res.3d.play / .pause | Play / Pause |
| pc.res.3d.speed | Speed |
| pc.res.3d.view.side / .front / .top / .free | Side / Front / Top / Turn freely |
| pc.res.3d.paths | Show foot paths |
| pc.res.3d.videos | Show videos |
| pc.res.knee.title | Knee angle during a stride |
| pc.res.knee.x | % of stride |
| pc.res.knee.y | Knee bend (degrees) |
| pc.res.q.title | How reliable is this walk? |
| pc.res.details | Details for experts |
| pc.res.details.calib | Board check: {px} px average error |
| pc.res.details.sync | Videos lined up with {ms} ms difference, by {method} |
| pc.res.csv | Download CSV (spreadsheet) |
| pc.res.json | Download JSON (for programmers) |
| pc.res.notes | Your notes for the report |
| pc.res.print | Print report |
| pc.res.again | Record another walk |
| pc.res.finish | Finish walk test |
| pc.res.export | Export data (CSV, JSON) |
| pc.res.folder | Open walk folder |
| pc.res.delete | Delete this walk |
| pc.res.delete.confirm | Delete Walk {n} of {name}? The videos and measurements of this walk will be removed. This cannot be undone. |
| pc.rep.title | Report |
| pc.rep.inc | Include |
| pc.rep.inc.3d | 3D pictures |
| pc.rep.inc.knee | Knee angle graph |
| pc.rep.inc.quality | Quality details |
| pc.rep.inc.glossary | Explanations of terms (glossary) |
| pc.rep.examiner | Examiner |
| pc.rep.paper | Paper size |
| pc.rep.privacy | Show patient name |
| pc.rep.print | Print |
| pc.rep.pdf | Save as PDF |
| pc.rep.pdf.hint | Choose 'Save as PDF' as the printer. |
| pc.rep.preparing | Preparing pictures… |
| pc.rep.back | Back to results |
| pc.set.title | Settings |
| pc.set.data | Data folder |
| pc.set.data.free | {free} free of {total} |
| pc.set.data.count | {n} walks stored |
| pc.set.data.open | Open folder |
| pc.set.data.change | Change folder… |
| pc.set.data.move.title | Move existing files to the new folder? |
| pc.set.data.move.yes / .no | Move them / Keep them where they are |
| pc.set.data.prune | Delete videos older than {period}, keep the measurements and reports |
| pc.set.data.export | Export everything (zip) |
| pc.set.clinic | Clinic and report |
| pc.set.clinic.logo | Clinic logo (PNG or JPG, up to 1 MB) |
| pc.set.rec | Recording |
| pc.set.rec.q.auto / .720 / .1080 | Automatic (recommended) / Standard (720p – older phones) / High (1080p) |
| pc.set.rec.max | Longest walk |
| pc.set.rec.voicevol | Voice volume |
| pc.set.rec.testvoice | Test voice |
| pc.set.rec.beepvol | Beep volume |
| pc.set.rec.sync | How to line up the videos |
| pc.set.rec.sync.beep / .clap / .move | Beep (recommended) / Clap / Movement only (less exact) |
| pc.set.rec.lengths | Walkway lengths per walk |
| pc.set.rec.novoice | No voice is installed for {language} on this computer. Prompts are shown on screen only. |
| pc.set.net | Phones and network |
| pc.set.net.addr | Address phones use: {ip} |
| pc.set.net.ssid | Wi-Fi name: {ssid} |
| pc.set.net.cert | Security certificate valid until {date} |
| pc.set.net.cert.new | Make a new certificate |
| pc.set.net.cert.confirm | Every phone will see the safety warning again. Make a new certificate? |
| pc.set.net.cert.install | Install the certificate on a phone so the warning never appears (advanced) |
| pc.set.board | Board |
| pc.set.look | Look |
| pc.set.look.clinic | Clinic – bright and calm (default) |
| pc.set.look.contrast | High contrast – for bright rooms and sunlight |
| pc.set.look.dark | Dark – for dim rooms |
| pc.set.look.size | Text size |
| pc.set.look.size.n / .l / .xl | Normal / Large / Extra large |
| pc.set.lang | Language |
| pc.set.privacy | Privacy |
| pc.set.about | About |
| pc.set.about.gpu | Graphics card: {name} |
| pc.set.about.nogpu | No graphics card found – using the processor (slower) |
| pc.set.about.validated | Not yet validated. Screening aid, not a diagnosis. |

### 7.7 Phone

| id | English |
|---|---|
| phone.land.title | This phone will be a camera for FootScope |
| phone.land.lead | Next you will see a safety warning. It is expected: the phone is talking only to the clinic computer, not the internet. |
| phone.land.tab.android | Android |
| phone.land.tab.ios | iPhone |
| phone.land.android.1 | Tap 'Advanced'. |
| phone.land.android.2 | Tap 'Proceed to {ip} (unsafe)'. |
| phone.land.samsung.2 | Tap 'Proceed to website'. |
| phone.land.ios.1 | Tap 'Show Details'. |
| phone.land.ios.2 | Tap 'visit this website'. |
| phone.land.ios.3 | Tap 'Visit Website' again to confirm. |
| phone.land.cta | Continue |
| phone.land.back | You chose 'Back to safety'. That is OK. Tap Continue and choose the other option. |
| phone.land.checking | Checking this phone… |
| phone.land.code.title | Enter the code shown on the computer |
| phone.land.code.cta | Join |
| phone.land.code.err | That code is not in use. Check the computer screen. |
| phone.join.title | Allow the camera and microphone |
| phone.join.body | FootScope needs the camera to film the walk and the microphone to hear the start beep. Videos go only to the clinic computer. |
| phone.join.cta | Allow camera and microphone |
| phone.join.loading | Starting camera… |
| phone.join.autolock | Tip: set the phone's screen to stay on (Settings > Display > Screen timeout, or Auto-Lock > Never) during the test. |
| phone.join.denied.title | The camera is blocked |
| phone.join.denied.android | Tap the lock or settings icon next to the address, then Permissions > Camera and Microphone > Allow. Then tap Try again. |
| phone.join.denied.ios | Open Settings > Safari > Camera > Allow, and Microphone > Allow. Then come back and tap Try again. |
| phone.join.busy | Another app is using the camera. Close it and tap Try again. |
| phone.join.unsupported | This phone's browser cannot record here. Use the phone's own camera app and add the video on the computer instead. |
| phone.join.expired | This code has ended. Scan the new code on the computer screen. |
| phone.top.conn | Connected |
| phone.top.noconn | Not connected |
| phone.role.title | Which camera is this phone? |
| phone.role.a | Camera A – Side |
| phone.role.a.sub | Stands to the side of the walkway |
| phone.role.b | Camera B – Front |
| phone.role.b.sub | Stands past the end of the walkway, facing the patient |
| phone.role.suggested | Suggested |
| phone.role.taken | Already used by {device} |
| phone.role.swap | Swap roles |
| phone.role.single | One-camera test |
| phone.portrait | Turn the phone sideways |
| phone.place.title | Place the phone |
| phone.place.plan | Show the room plan |
| phone.place.thisphone | This phone |
| phone.place.a.1 | Put this phone to the side of the walkway, level with the middle, about 3.5 m away. |
| phone.place.a.2 | Turn it sideways. Rest it on something steady about 1 m high (hip height) – a tripod, or books on a chair. Do not hold it. |
| phone.place.a.3 | Point it so the whole walkway is in view, from start line to end line. |
| phone.place.b.1 | Put this phone past the end of the walkway, about 1.5 m past the end line and about 1 m to one side. |
| phone.place.b.2 | Turn it sideways. Rest it on something steady about 1 m high. Do not hold it. |
| phone.place.b.3 | Point it back along the walkway so the start line is in view. |
| phone.place.level.ok | Level |
| phone.place.level.tilt | Tilted – straighten the phone |
| phone.place.steady | Steady |
| phone.place.landscape | Sideways |
| phone.place.cta | Phone is in place |
| phone.place.warn.tilt | The phone is tilted. Straighten it, or tap again to continue anyway. |
| phone.cal.title | Board photo |
| phone.cal.wait | Lay the board in the middle of the walkway. Then press 'Take board photos' on the computer – or tap the button below. |
| phone.cal.cta | Take board photo now |
| phone.cal.checking | Photo taken. Checking… |
| phone.cal.ok | Board found |
| phone.cal.keep | Keep this phone exactly where it is until the end of the test. |
| phone.cal.retry | Take board photo again |
| phone.wait.title | Ready |
| phone.wait.body | Waiting for the Record button on the computer. |
| phone.wait.frame.feet | Feet cut off – tilt the phone down a little. |
| phone.wait.frame.head | Head cut off – tilt the phone up a little. |
| phone.wait.frame.dark | Too dark – turn on more lights. |
| phone.wait.frame.noperson | Patient not seen yet. |
| phone.wait.rec | Record |
| phone.wait.other | Waiting for Camera {cam}. |
| phone.wait.redo | Redo board photo |
| phone.wait.redo.confirm | Take a new board photo? Lay the board down again first. |
| phone.wait.dim | Ready – tap to show the camera |
| phone.moved.title | This phone moved |
| phone.moved.body | The board photo must be taken again. |
| phone.moved.cta | Take new board photo |
| phone.rec.title | Recording |
| phone.rec.donttouch | Do not touch this phone. |
| phone.rec.nobeep | Beep not heard – the videos will be lined up by movement. |
| phone.rec.stop | Stop |
| phone.rec.hold | Hold to stop |
| phone.rec.offline | No connection – still recording |
| phone.up.title | Sending the video to the computer |
| phone.up.progress | {pct}% · {sent} of {total} MB |
| phone.up.eta | About {sec} seconds left |
| phone.up.keep | Keep this page open and the phone near the Wi-Fi. |
| phone.up.paused | Sending paused – waiting for Wi-Fi… |
| phone.up.verify | Checking the video… |
| phone.up.fail | Could not send the video. |
| phone.up.save | Save video to this phone |
| phone.up.saved | Saved to Downloads as {file}. Add it on the computer with 'Add videos from files'. |
| phone.done.title | Video sent |
| phone.done.body | The computer has the video. Leave the phone where it is for the next walk. |
| phone.done.auto | Back to ready in {s} s |
| phone.done.end.title | All done – thank you |
| phone.done.end.body | You can take the phone down now. To use it again, scan the code on the computer. |
| phone.off.title | Lost connection to the computer |
| phone.off.body | Trying again… ({n}). Check this phone is on the Wi-Fi '{ssid}' and the FootScope window on the computer is open. |
| phone.off.retry | Try again now |
| phone.battery.low | Battery low ({pct}%) |
| phone.battery.body | Plug the phone in if you can. Recording uses a lot of battery. |
| phone.err.background.title | The recording was interrupted |
| phone.err.background.body | The phone left this page while recording. The video up to that moment is kept. |
| phone.err.background.cta | Send what was recorded |
| phone.err.storage.title | This phone is out of space |
| phone.err.storage.body | Delete some photos or videos, then try again. |

### 7.8 Voice prompts (V) – spoken by the PC

| id | English |
|---|---|
| voice.ready | Ready. |
| voice.count | Three. Two. One. |
| voice.walk | Please walk now. Walk to the end, turn, and walk back. |
| voice.turn | Turn around, and walk back. |
| voice.clap | Please clap your hands once, now. |
| voice.stop | Thank you. You can stop now. |
| voice.autostop | Recording finished. |
| voice.done | The results are ready. |

### 7.9 Measurements, statuses, quality

| id | English |
|---|---|
| metric.group.speed | Speed and rhythm |
| metric.group.steps | Steps |
| metric.group.knees | Knees |
| metric.group.hips | Hips and pelvis |
| metric.group.feet | Feet |
| metric.group.lr | Left vs right |
| metric.col.name / .left / .right / .both / .range / .pic / .lr / .conf | Measurement / Left / Right / Both / Typical range / Picture / Left vs right / How sure |
| metric.speed.name | Walking speed |
| metric.speed.help | how fast the patient walks |
| metric.cadence.name | Cadence |
| metric.cadence.help | steps per minute |
| metric.step_len.name | Step length |
| metric.step_len.help | distance from one heel to the other heel |
| metric.stride_len.name | Stride length |
| metric.stride_len.help | two steps: heel to the same heel again |
| metric.step_width.name | Step width |
| metric.step_width.help | side-to-side distance between the feet |
| metric.stance.name | Stance time |
| metric.stance.help | part of each stride the foot is on the ground |
| metric.dsupport.name | Double support |
| metric.dsupport.help | time both feet are on the ground |
| metric.knee_swing.name | Knee bend while swinging |
| metric.knee_swing.help | peak knee flexion in swing |
| metric.knee_hs.name | Knee bend at heel strike |
| metric.knee_hs.help | knee angle when the heel touches down |
| metric.knee_align.name | Knee alignment |
| metric.knee_align.help | knock-knee or bow-leg; side-to-side knee angle |
| metric.knee_align.valgus | knock-knee |
| metric.knee_align.varus | bow-leg |
| metric.hip_rom.name | Hip movement |
| metric.hip_rom.help | range of forward and backward hip swing |
| metric.pelvic_drop.name | Pelvic drop |
| metric.pelvic_drop.help | how much the hip drops on the side of the swinging leg |
| metric.fpa.name | Foot angle |
| metric.fpa.help | toe-in or toe-out while walking |
| metric.fpa.in / .out | in / out |
| metric.symmetry.name | Symmetry |
| metric.symmetry.help | how similar left and right steps are |
| metric.status.typical | Typical |
| metric.status.below | Below typical |
| metric.status.above | Above typical |
| metric.range.age | age {from}–{to} |
| metric.range.none | No typical range for this age |
| metric.range.source | Source |
| metric.lr | {pct}% difference |
| metric.conf.good / .fair / .low | Good / Fair / Low |
| metric.conf.low.note | Low confidence – see Quality |
| metric.na.2cam | Needs 2 cameras |
| metric.tip | Average of {n} steps, spread ±{sd} |
| q.outofframe | Camera {cam} lost the {side} foot for {sec} seconds – re-record if possible. |
| q.lowconf | Camera {cam} could not see the {joint} clearly (loose clothing or poor light). {metric} may be less exact. |
| q.sync | The beep was hard to hear, so the videos were lined up by movement. Timing numbers may be less exact. |
| q.board | The board photos were not sharp. Distances may be off by up to {cm} cm. |
| q.fewsteps | Only {n} steps were measured. 10 or more steps give steadier numbers. |
| q.lrfixed | Left and right legs were mixed up for a moment in Camera {cam}. This was corrected – check the 3D view. |
| q.fps | Camera {cam} recorded only {fps} frames per second. Fast movements may be missed. |
| q.moved | Camera {cam} moved after the board photo. Distances may be wrong. |
| q.dark | Camera {cam}'s video was dark. |
| q.none | No problems found. |
| q.action.again | Record another walk |
| q.action.show3d | Show in 3D view |

### 7.10 Report

| id | English |
|---|---|
| report.title | Walking assessment report |
| report.subtitle | FootScope Lab · screening aid |
| report.patient | Patient |
| report.id | ID |
| report.age | Age |
| report.sex | Sex |
| report.height | Height |
| report.date | Date |
| report.examiner | Examiner |
| report.aid | Walking aid |
| report.feet | Feet |
| report.setup.two | Set-up: 2 cameras (side + front) |
| report.setup.one | Set-up: 1 camera (side view only) |
| report.summary | Summary |
| report.measurements | Measurements |
| report.typical | Typical (age {from}–{to}) |
| report.quality | Quality |
| report.pictures | 3D pictures |
| report.pic.hs / .ms / .to | Heel strike / Middle of stance / Toe off |
| report.knee | Knee angle during a stride |
| report.notes | Clinician notes |
| report.glossary | What the terms mean |
| report.method | How this was measured |
| report.method.body | Two phones filmed the walk. A printed board told the computer where the phones were and how big things are. The computer found body points in each video and combined them in 3D. Numbers are averages of {n} steps. Typical ranges from: {refs}. |
| report.sign.examiner / .signature / .date | Examiner / Signature / Date |
| report.footer | Screening aid, not a diagnosis. Not yet validated. FootScope Lab {version} · page {p} of {pages} |

### 7.11 Help article titles

| id | English |
|---|---|
| help.cert.title | The phone shows 'Your connection is not private' |
| help.connect.title | The phone cannot find the computer |
| help.sound.title | No sound, or the beep is not heard |
| help.board.title | The board is not found |
| help.upload.title | A phone's video did not arrive |
| help.slow.title | Processing is very slow |
| help.drive.title | The data drive is not found |
| help.place.title | How to place the phones |
| help.print.title | How to print the board |
| help.wrong.title | The results look wrong |

---

## 8. Accessibility and internationalisation

### 8.1 Accessibility (target WCAG 2.2 AA; AAA where cheap)

- **Structure**: one `<h1>` per screen; landmarks `<header>`, `<nav>`, `<main>`, `<footer>`; screen change moves focus to the new `<h1>` (`tabindex="-1"`) and updates `document.title` ("Connect two phones – FootScope Lab").
- **Keyboard (PC)**: everything reachable by Tab in visual order; no keyboard traps (dialogs trap focus by design and release on close); Space = Record/Stop on the Record screen only; 3D viewer: arrow keys rotate, Space play/pause, `,` `.` step one frame; visible focus 3 px outline on every interactive element.
- **Screen readers**: live regions – `aria-live="polite"` for camera chips and processing progress (throttled to 25 % steps), `role="alert"` for errors; chips include the camera name in their accessible text ("Camera B: Not connected"); range bars and graphs have `role="img"` + full `aria-label`, and a "Show as table" alternative; the 3D viewer has a text alternative pointing to the table.
- **Colour**: never the only cue – status = icon + word; left/right = colour + letter + line style; all pairs listed in 4.1 meet AA; the High contrast Look is one click away from every screen (top bar "Look").
- **Sizing**: text resizable to 200 % without loss (rem units, reflow below 1024 px); Settings text size Large / Extra large; minimum on-screen text 14 px; targets ≥ 48 px with 8 px spacing (exceeds 2.5.8).
- **Time**: no time limits on user actions; auto-advance on the phone Done screen (5 s) has the button too and pauses if the user touches the screen; toasts with important info do not auto-hide.
- **Motion and sound**: see 4.6 and 4.7 – reduced motion honoured; all sounds and voice prompts have on-screen text equivalents; no flashing above 3 Hz.
- **Errors**: field errors say what is wrong and how to fix it, are linked with `aria-describedby`, summary at top on submit, focus to first error; destructive actions confirmed; data never lost.
- **Plain language**: target reading age about 12 years; short sentences (≤ 20 words where possible); active voice; each technical term explained in brackets the first time on each screen; no blame ("The board was not found", not "You did not place the board").
- **Patients**: voice prompts slow (rate 0.9) and short for elderly patients; the PC can be turned so the patient sees "Walk now" in 96 px text.
- **Testing**: axe-core run in CI on each PC/phone screen in all three Looks; manual checks with NVDA + Firefox/Edge (PC), TalkBack + Chrome (Android), VoiceOver + Safari (iPhone); 200 % zoom check; a contrast unit test over the token pairs.

### 8.2 Internationalisation (for future translation)

- **One strings file per language**: `lab/web/i18n/<lang>.json`, flat `{ "id": "text" }`, UTF-8. English `en.json` is the source. A companion `lab/web/i18n/en.meta.json` holds translator notes per id: context ("button on the Record screen"), max length if layout-bound, whether it is spoken (V), placeholder meanings.
- **One helper**: `t(id, vars)` in `lab/web/js/i18n.js`, shared by PC and phone pages and by the report; static HTML uses `data-i18n="id"` (text) and `data-i18n-attr="aria-label:id"`; a startup pass fills them. Missing id in a language → English fallback + console warning; CI fails if `en.json` lacks any id used in HTML/JS (grep check) or has unused ids.
- **No string concatenation**: whole sentences with named placeholders (`{cam}`, `{pct}`), because word order differs between languages. Plurals via suffix keys `id.one` / `id.other` (and more forms as needed, chosen with `Intl.PluralRules`).
- **Numbers, dates, units**: `Intl.NumberFormat` / `Intl.DateTimeFormat` with the chosen locale; dates in the unambiguous form "7 Dec 2026"; unit conversion (metric/imperial) in one module `units.js`, never inside strings. Degrees and percent signs placed by the format string, not hard-coded.
- **Layout**: allow +40 % text expansion (buttons grow, never truncate; no fixed widths on labels); use CSS logical properties (`margin-inline-start`, `padding-inline`, `inset-inline-end`) and `dir` on `<html>` so right-to-left languages (Arabic, Urdu) work later; icons with direction (arrows) flip via `[dir="rtl"] .ic-dir{transform:scaleX(-1)}`.
- **Fonts**: Figtree covers Latin only. Bundle Noto Sans subsets per added language (e.g. Noto Sans Devanagari, Bengali, Ethiopic, Arabic) and append to `--font`; the installer copies only the fonts for languages it installs.
- **Voice**: voice prompts use `speechSynthesis` voices installed on Windows; many low-resource languages have none → prompts fall back to on-screen text (setting note `pc.set.rec.novoice`); future option: recorded audio files `lab/web/audio/<lang>/voice.walk.mp3` with the same ids.
- **Pictures over words**: placement plans, certificate steps and board instructions are drawings with minimal text (text inside SVGs comes from the strings file), so low-literacy users can follow them.
- **Pseudo-locale for testing**: `en-XA` generated at build time (accents + 40 % longer, e.g. "[Ćöññéçţ ţŵö þĥöñéš ·····]") to find hard-coded strings and clipping.
- **Language choice**: set in the setup wizard and Settings on the PC; phones follow the PC's language automatically (sent at join), with a small "Language" link on the phone Landing page for a different phone user.
- **Clinical content**: metric names, typical-range notes and quality messages need review by a clinician fluent in the target language, not only a translator; `en.meta.json` marks these ids `"clinical": true`.
