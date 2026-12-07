# FootScope Lab: Clinical Evidence Base

> **What this is:** the research base the engineers code against. It covers how accurate 2-phone markerless capture can be, which measures to build and how to compute them, normal ranges, gait-event detection, signal processing, camera setup, and the safety, ethics and regulation wording.
>
> **Status:** v0.1, written 2026-12-07 by the clinical research lead.
>
> **How to read the evidence labels**
> - A number with a citation comes from the paper's abstract or from a well-established text.
> - **(to verify)** means one of two things: the number came to us second-hand (another paper quoting it), or we are confident of the idea but have not checked the exact figure in the original. Check it before the number goes into a released report.
> - **(engineering choice)** means a decision we made for FootScope. It is not from the literature.
>
> **Limits on our research:** we could not open PubMed, Europe PMC or most publisher full texts. We worked from abstracts, search snippets, the Pose2Sim README and config file, and the OpenCap source code on GitHub. We have not made up any numbers or citations.

---

## Contents

1. [How accurate is markerless / smartphone capture?](#1-validation-of-markerless--smartphone--2-camera-capture)
2. [Metrics table (what the code computes)](#2-metrics-table)
3. [Gait event detection from keypoints only](#3-gait-event-detection-from-kinematics-only)
4. [Signal processing norms](#4-signal-processing-norms)
5. [Recommended 2-camera setup](#5-recommended-camera-setup)
6. [Safety, ethics, privacy, regulation](#6-safety-and-ethics)
7. [References](#7-references)
8. [Machine-readable normal ranges (JSON)](#8-machine-readable-normal-ranges)

---

## 0. Words used in this document

| Word | Plain meaning |
|---|---|
| Keypoint | A body point the AI finds in each video frame (for example the knee or the heel). |
| Marker-based lab ("gold standard") | A gait lab that sticks reflective balls on the skin and films them with 8 to 20 special cameras. Its own error is about 1 to 5 degrees. |
| Markerless | Measuring movement from ordinary video, with no stickers on the body. |
| Kinematics | Movement only: positions, angles and speeds. It says nothing about forces. |
| Spatiotemporal | Measures of distance and time: speed, step length, cadence and so on. |
| Gait cycle / stride | From one heel strike to the next heel strike of the **same** foot. |
| Step | From a heel strike of one foot to the next heel strike of the **other** foot. One stride is two steps. |
| Stance / swing | Stance is when the foot is on the ground. Swing is when the foot is in the air. |
| Heel strike (HS) / initial contact | The moment the foot first touches the ground. |
| Toe off (TO) | The moment the foot leaves the ground. |
| Sagittal plane | The side view: forward and backward bending (flexion and extension). |
| Frontal (coronal) plane | The front view: side-to-side tilting (knock-knee, bow-leg, pelvic drop). |
| Transverse plane | The top view: twisting (rotation, toe-in and toe-out). |
| RMSE / RMSD / MAE | Average size of the error. RMSE = root-mean-square error, RMSD = root-mean-square difference, MAE = mean absolute error. Smaller is better. |
| MDC / SDD | Minimal detectable change, also called smallest detectable difference. It is the smallest change between two visits that is bigger than measurement noise. |
| MCID | Minimal clinically important difference. It is the smallest change that matters to the patient. |
| CV | Coefficient of variation = standard deviation ÷ mean × 100 %. |

---

## 1. Validation of markerless / smartphone / 2-camera capture

### 1.1 Summary for engineers (read this first)

| Measure type | Best realistic error with 2 to 4 phones | Trust level for FootScope |
|---|---|---|
| Walking speed, cadence, step and stride time | Speed within about 0.1 m/s. Timing within about 0.01 to 0.02 s per step. | **High**, if events are detected well. |
| Step length and stride length | About 2 cm when averaged per person, about 5 cm for a single step (single side camera, Stenum 2021). | **High to medium.** |
| Step width | Strong correlation with lab values (Theia3D). Absolute values depend on how step width is defined. | **Medium.** |
| Stance %, swing %, double support % | These are the weakest of the spatiotemporal measures (Kanko 2021b). They are very sensitive to errors in event timing. | **Medium.** |
| Knee and hip flexion (sagittal) | About 3 to 6 degrees. | **Medium to high.** |
| Ankle dorsiflexion and plantarflexion | About 5 to 8 degrees, worse than hip and knee. | **Medium to low.** |
| Hip adduction, pelvic obliquity (frontal) | About 4 to 6 degrees with good camera placement. Worse when walking away from the cameras. | **Medium to low**, use as a screening flag only. |
| Knee varus/valgus during walking (frontal) | Often 5 to 10 degrees. Mixes with knee flexion and leg rotation ("crosstalk"). | **Low**, show only with a warning. |
| Hip and knee internal/external rotation (transverse) | Largest errors, often above 8 to 10 degrees. Even marker labs are least reliable here. | **Not reliable. Do not report as a number.** |
| Ankle inversion/eversion, foot arch, subtalar motion | Our keypoints cannot measure these: there are no points on the sides of the foot or the midfoot. | **Not measurable. Do not report.** |
| Anterior/posterior pelvic tilt | Two hip keypoints cannot define pelvic tilt. That needs front and back pelvis landmarks (ASIS/PSIS). | **Not measurable with MediaPipe hips.** |

### 1.2 OpenCap (Stanford): 2+ iPhones

- **Study:** Uhlrich SD, Falisse A, Kidziński Ł, et al. *OpenCap: Human movement dynamics from smartphone videos.* PLOS Comput Biol 2023;19(10):e1011462. doi:10.1371/journal.pcbi.1011462. PMID 37856442.
- **Setup:** two or more iOS devices, calibrated with a checkerboard. Pose estimation (HRNet / OpenPose) finds about 20 keypoints per frame. These are triangulated (turned from 2D into 3D). A neural network (LSTM "marker augmenter") then predicts 43 anatomical markers, and OpenSim inverse kinematics computes the joint angles.
- **Reported accuracy:** across walking, squatting, sit-to-stand and drop jumps, the mean absolute error of joint angles was **4.5 degrees** compared with marker-based capture. Ground reaction forces were within about **6.2 % of body weight**. These figures appear in multiple secondary sources; check the exact pairing in the original (to verify).
- **Later work by the same group:** a newer "marker enhancer" model reports a mean error of 4.1 degrees, compared with 5.3 degrees for the original augmenter and 9.6 degrees when using raw video keypoints without augmentation (arXiv preprint 2603.24733, to verify). Lesson for FootScope: **angles computed straight from raw keypoints are much worse than angles from a fitted body model.**
- **Independent walking studies (2024 to 2025, mixed results):**
  - Spatiotemporal agreement was excellent (ICC ≥ 0.95). Joint range of motion was less reliable at the hip and ankle, especially at faster speeds (MDPI Sensors 2025, to verify).
  - **Walking direction matters.** Kinematics were worse when the person walked *away* from the cameras. Pelvic obliquity, hip abduction and ankle flexion differed significantly between walking directions. Source: *A Step Forward Understanding Directional Limitations in Markerless Smartphone-Based Gait Analysis: A Pilot Study*, Sensors 2024, PMC11125344 (authors to verify).
  - Knee MAE during normal walking was 4.1 degrees (range 2.3 to 6.6), as cited in arXiv 2409.03766 (to verify).
  - One functional-task study found weak agreement for sagittal hip angles in gait (more than 10 degrees) (to verify).

### 1.3 Pose2Sim: open-source multi-camera pipeline (BSD-3 licence)

- **Robustness:** Pagnon D, Domalain M, Reveret L. *Pose2Sim: An end-to-end workflow for 3D markerless sports kinematics, Part 1: Robustness.* Sensors 2021;21(19):6530. doi:10.3390/s21196530. Results stayed robust under 1 cm calibration error (joint angle MAE below 0.5 degrees), image blur and compression (0.9 to 1.7 degrees), and using 4 cameras instead of 8 (1.5 to 1.6 degrees).
- **Accuracy:** Pagnon D, et al. *Part 2: Accuracy.* Sensors 2022;22(7):2712. doi:10.3390/s22072712. PMID 35408326.
  - Mean error averaged over all lower-limb joint angles and degrees of freedom was **3.0 degrees in walking** (4.1 in running, 4.0 in cycling).
  - Range-of-motion error in walking was **2.7 degrees**.
  - Agreement of curve shape (coefficient of multiple correlation) was above 0.9 in the sagittal plane.
  - **Caveat:** only **one participant** and a many-camera setup.
- **Software paper:** Pagnon D, et al. JOSS 2022;7(77):4362. doi:10.21105/joss.04362.
- **Weak spots listed by the Pose2Sim maintainers** (README, accessed 2026-12-07):
  - ankle and foot angles;
  - transverse-plane angles, especially hip rotation;
  - systematic hip offsets ("large errors but high correlations");
  - not enough detected points on the spine and forefoot;
  - accelerations are underestimated.
- **Two-camera evidence quoted in the README (2026 studies, to verify):**
  - Zhao X, Zhang Y, Graham RB. Front Sports Act Living 2026;8:1850018. doi:10.3389/fspor.2026.1850018. With 2 cameras, a front pair 69 degrees apart gave the best result, about **4.8 degrees RMSE** across all joint angles. A back pair 81 degrees apart was comparable. A same-quadrant pair only 28 degrees apart was worst, especially for the ankle and hip rotation. "Foot and ankle visibility across the whole range of movement is key."
  - Samani et al. 2026, BMC Research Notes (doi 10.1186/s13104-026-07886-4). Best results came from one camera in front and the other at 45 degrees to the side, at hip level. A side camera at 90 degrees was acceptable.
  - Muller A, et al. Multidiscip Biomech J 2025. With only 2 cameras, results became sensitive to exactly where the cameras were placed.

### 1.4 Theia3D: commercial markerless system (8 lab video cameras, not phones)

- **Kinematics:** Kanko RM, Laende EK, Davis EM, Selbie WS, Deluzio KJ. *Concurrent assessment of gait kinematics using marker-based and markerless motion capture.* J Biomech 2021;127:110665. doi:10.1016/j.jbiomech.2021.110665.
  - Joint-centre positions differed by about **2.5 cm** on average, and by about **3.6 cm at the hip** (as cited second-hand, to verify).
  - Segment angles differed by less than **5.5 degrees RMSD, except rotations about the long axis of the segment**. In other words, twisting is the weak spot even for a high-end commercial system.
- **Spatiotemporal:** Kanko RM, et al. *Assessment of spatiotemporal gait parameters using a deep learning algorithm-based markerless motion capture system.* J Biomech 2021;122:110414 (volume and article number to verify).
  - Step length and stride width correlated strongly with marker-based capture (r ≥ 0.96, preprint).
  - **Agreement was weakest for stance, swing and double-support time.**
- **Meaning for FootScope:** Theia3D is the upper bound for what markerless capture can do today. Our 2-phone system should expect **equal or larger** errors.

### 1.5 MediaPipe / BlazePose and other open 2D pose models

- **Stenum J, Rossi C, Roemmich RT.** *Two-dimensional video-based analysis of human gait using pose estimation.* PLOS Comput Biol 2021;17(4):e1008935. doi:10.1371/journal.pcbi.1008935. This study used OpenPose with **one side-view camera**.
  - Per step: timing error about **0.02 s**, step length error about **4.9 cm**.
  - Averaged per participant: about **0.01 s** and **1.8 cm**.
  - Walking speed difference was always less than **0.10 m/s**.
  - Sagittal joint-angle MAE: **hip 4.0, knee 5.6, ankle 7.4 degrees**.
- **Washabaugh EP, Shanmugam TA, Ranganathan R, Krishnan C.** *Comparing the accuracy of open-source pose estimation methods for measuring gait kinematics.* Gait Posture 2022;97:188–195 (DOI to verify: 10.1016/j.gaitpost.2022.08.008). Compared OpenPose, MediaPipe (BlazePose), AlphaPose and DeepLabCut on 2D gait video against marker-based data. We could not read the abstract figures, so we do not quote them (to verify).
- **OpenPose and MediaPipe compared with Vicon and Kinovea:** Frontiers in Rehabilitation Sciences 2023, doi:10.3389/fresc.2023.1238134 (authors to verify). Agreement was good in the sagittal plane and poorer in the frontal plane.
- **MediaPipe's own monocular 3D "world landmarks":** the depth (z) estimate from a single camera is **not validated for clinical gait**. One report found position errors of about 12 cm for direct BlazePose 3D output (to verify, source unclear).
  - **Engineering rule:** use only the 2D image landmarks plus their visibility/confidence from each phone, then triangulate. Never trust a single-camera z value.
- **Reviews:**
  - Wade L, Needham L, McGuigan P, Bilzon J. *Applications and limitations of current markerless motion capture methods for clinical gait biomechanics.* PeerJ 2022;10:e12995. doi:10.7717/peerj.12995. Conclusion: markerless spatiotemporal measures "generally appear to be equivalent to marker-based motion capture", but "joint center locations and joint angles are not yet sufficiently accurate for clinical applications."
  - A 2026 JMIR review of monocular 2D pose (to verify) found sagittal hip and knee flexion the most consistent. Ankle, frontal-plane, transverse-plane and occluded-side estimates remained less robust.

### 1.6 2D frontal plane projection angle (FPPA): knee "caving in" seen from the front

- **What it is:** on a front-view video frame, draw a line from the hip (or upper thigh) to the knee centre, and a line from the knee centre to the ankle centre. FPPA is 180 degrees minus the angle between them. **Positive means the knee moves inward (dynamic valgus).**
- **Validity against 3D:** Willson JD, Davis IS. *Utility of the frontal plane projection angle in females with patellofemoral pain.* J Orthop Sports Phys Ther 2008;38(10):606–615. doi:10.2519/jospt.2008.2706. During a single-leg squat, 2D FPPA explained only **23 to 30 %** of the variation in 3D knee measurements. Across many studies and tasks, the explained variation ranges from 0 to 64 %, and FPPA tends to **overestimate** true knee valgus.
- **Reliability:** Munro A, Herrington L, Carolan M. *Reliability of 2-dimensional video assessment of frontal-plane dynamic knee valgus during common athletic screening tasks.* J Sport Rehabil 2012;21(1):7–11. doi:10.1123/jsr.21.1.7.
  - Between-day ICC 0.72 to 0.91 (ICC = intraclass correlation; closer to 1 means more repeatable).
  - Standard error of measurement 2.7 to 3.0 degrees.
  - **Smallest detectable difference 7.5 to 8.9 degrees.**
- **Normal values (landing tasks, not walking):** Herrington L, Munro A. *Drop jump landing knee valgus angle; normative data in a physically active population.* Phys Ther Sport 2010;11(2):56–59 (year listed as 2009 or 2010 in different records; to verify).
  - Drop jump: **females 7 to 13 degrees, males 3 to 8 degrees**.
  - Step landing: females 5 to 12 degrees, males 1 to 9 degrees.
  - 100 active adults aged 18 to 28.
- **There is no validated FPPA cut-off for walking.** Use the landing norms only if FootScope adds a single-leg squat or drop-landing test.

### 1.7 What is NOT reliable: show it with a warning or not at all

1. **Transverse-plane rotations** (hip and knee internal/external rotation, tibial torsion). These have the highest error in markerless systems (Kanko 2021a; Pose2Sim README) and even in marker labs (McGinley 2009). **Do not report.** Foot progression angle is the one exception, because it is measured from heel and toe positions on the floor, not from a joint rotation.
2. **Ankle inversion/eversion, subtalar motion, foot pronation, arch height.** There are not enough foot keypoints (MediaPipe has heel plus foot_index only; Halpe26 adds big toe and small toe). **Do not report.**
3. **Ankle dorsiflexion and plantarflexion.** Worst of the sagittal angles (7.4 degrees MAE in Stenum 2021). Report with a "low confidence" label.
4. **Knee varus/valgus while the knee is bent.** Small errors in leg rotation make knee flexion appear as varus or valgus ("crosstalk"). Report the dynamic knee frontal angle only around initial contact and mid-stance, when the knee is near straight (knee flexion below about 20 degrees, engineering choice), and label it "screening estimate".
5. **Pelvic tilt (front/back)** cannot be measured from two hip keypoints. **Do not report.**
6. **Hip joint centre position.** Keypoint "hips" are not the anatomical hip joint. Expect systematic offsets of several centimetres, and the offset makes hip angles shift as a whole. Prefer **changes over the gait cycle** (range of motion) to absolute hip angles.
7. **Walking away from the cameras, turning, the first and last steps of a pass.** Accuracy drops in all of these. Analyse only straight walking toward the cameras, at steady speed.

---

## 2. Metrics table

### 2.1 Coordinate frames and keypoints (the code must use exactly these)

**World frame** (from ChArUco floor calibration):
- **Y is up**, perpendicular to the floor, and the floor is the plane y = 0.
- Units are metres and seconds. Angles are in degrees.

**Per-pass walking frame** (OpenCap uses the same idea, `compute_gait_frame` in opencap-processing):
- `u = (0, 1, 0)` is up.
- `f` is the **forward walking direction**. Take the horizontal (x, z) part of the pelvis-centre displacement over the analysed straight section, then normalise it. For a curved path, compute it per stride: use the pelvis displacement from heel strike *k* to heel strike *k+1*.
- `r = f × u` is the **walker's right**. This matches OpenSim's convention: x forward, y up, z right.
- To express any point p in walking coordinates: forward `p·f`, up `p·u`, right `p·r`.

**Keypoints (MediaPipe Pose 33-point indices; Halpe26 / COCO-WholeBody names in brackets):**

| Name in this doc | MediaPipe index (L / R) | RTMPose Halpe26 |
|---|---|---|
| Shoulder S | 11 / 12 | left/right_shoulder |
| Hip Hp | 23 / 24 | left/right_hip |
| Knee K | 25 / 26 | left/right_knee |
| Ankle A | 27 / 28 | left/right_ankle |
| Heel H | 29 / 30 | left/right_heel |
| Toe T | 31 / 32 (foot_index) | left/right_big_toe (small toe also available) |

**Derived points:**
- Pelvis centre `P = (Hp_L + Hp_R)/2`
- Shoulder centre `C = (S_L + S_R)/2`
- Foot vector `v_foot = T − H`

Keypoint hips sit away from the true hip joint centre (see 1.7). Anything that depends on the hip position is therefore an *estimate*.

### 2.2 Event-based definitions used below

For one foot (ipsilateral, "ipsi"): `HS_i(k)` is the k-th heel strike and `TO_i(k)` is the toe off between `HS_i(k)` and `HS_i(k+1)`. For the other foot (contralateral, "contra"): `TO_c` and `HS_c` fall within that stride. Normal order: **HS_i → TO_c → HS_c → TO_i → HS_i**.

### 2.3 The metrics

Normal ranges are for **healthy adults walking at their own comfortable speed** unless stated otherwise. The "what high/low may suggest" column uses **screening language only**. It must never be shown as a diagnosis.

| # | Plain name | Technical name | Exact definition / formula | Keypoints | Typical adult normal | What a high / low value *may* suggest (screening only) | Source |
|---|---|---|---|---|---|---|---|
| 1 | Walking speed | Gait velocity (m/s) | Per stride: `‖(P(HS_i(k+1)) − P(HS_i(k))) projected on the floor‖ / (t(HS_i(k+1)) − t(HS_i(k)))`. The trial value is the mean over strides. Use only steady-state strides: skip about the first 2 steps after starting (acceleration). OpenCap uses the same stride-based formula on its centre of mass. | Hips (pelvis centre), heel events | Decade means by sex, ages 20–69: **1.24 to 1.43 m/s**. 70–79: men 1.26, women 1.13. 80–99: men 0.97, women 0.94 m/s (means, not percentile limits) | **Low:** slower than expected for age is a general marker of reduced mobility. Below about 1.0 m/s and below about 0.8 m/s are common "slow gait" cut-points in older adults. Each 0.1 m/s slower is linked to higher mortality risk in people aged 65+. **High:** usually not a concern. | Bohannon & Andrews 2011 (decade table via secondary source, to verify); Studenski 2011 (HR 0.88 per 0.1 m/s faster); cut-points 0.8 / 1.0 m/s from working groups (to verify) |
| 2 | Steps per minute | Cadence (steps/min) | `cadence = 120 / stride_time` (two steps per stride). Or count all heel strikes (both feet) in a steady section: `60 × (n_HS − 1) / (t_last_HS − t_first_HS)`. | Heel / toe events | About **100 to 120 steps/min**. Sources range from 95 to 125. Young adults about 112 at preferred speed (to verify) | **Low:** slow, cautious walking, pain, weakness. **High with short steps:** shuffling pattern (for example in Parkinson's disease), fear of falling. | Textbook values (Perry & Burnfield 2010; to verify); Hollman 2011 for older adults |
| 3 | Step length | Step length (m) | Right step = `(H_R(HS_R) − H_L(HS_L previous)) · f`, the forward distance between the two heels at the right heel strike. Left step is the same with sides swapped. OpenCap does this with its calcaneus marker. Also report it normalised to height: `step_length / height`. | Heels | About **0.6 to 0.8 m** at comfortable speed (derived as speed ÷ step rate; to verify). Shorter in older adults and shorter people | **Short:** reduced push-off, hip or knee pain, weakness, fear of falling, Parkinsonian gait. **Left ≠ right:** see symmetry (#12). | Derived; Hollman 2011 for older adults |
| 4 | Stride length | Stride length (m) | `(H_i(HS_i(k+1)) − H_i(HS_i(k))) · f` (or the horizontal norm). It is about the left step plus the right step. | Heel | About **1.2 to 1.6 m** (twice the step length; derived, to verify) | Same as step length. | Derived |
| 5 | Width between feet | Step width (m) | **Default (OpenCap method):** the distance along `r` between the left and right ankle centres, each averaged over 40–60 % of its own stance phase: `|(Ā_c − Ā_i) · r|`. **Alternative (walkway style):** the perpendicular distance from the heel at heel strike to the line joining the opposite foot's two consecutive heel strikes. **Store which method was used.** Absolute values differ between methods. | Ankles (or heels) | About **0.08 m** (mean 8.1 cm, SD 3.9 cm; GAITRite walkway, healthy adults). Older adults walk about 40 % wider than young adults (to verify) | **Wide:** balance problems, unsteadiness, cautious gait, sensory loss (neuropathy). **Very narrow / crossing over:** possible balance or neurological issue. **Step-width variability** (SD across steps) above about **2.5 cm** is linked with age-related gait changes; below 1.97 cm is the "optimal" band. | Brinkerhoff, Murrah & Roper 2023 (Sci Rep); OpenCap `compute_step_width`; Skiadopoulos et al. 2020 (variability thresholds) |
| 6 | Time per stride | Stride time (s) | `t(HS_i(k+1)) − t(HS_i(k))`. Step time = `t(HS_c) − t(HS_i)`. | Events | About **1.0 to 1.2 s** (from cadence 100–120; derived) | **Long:** slow walking. **Varies a lot from stride to stride:** see #19. | Derived |
| 7 | Foot-on-ground share | Stance phase (% gait cycle) | `100 × (t(TO_i) − t(HS_i(k))) / stride_time` | Events | About **60 %** | **Longer on one side:** that leg may be the stronger or less painful one. **Shorter on one side:** possible pain or weakness on that side (an "antalgic" or pain-avoiding gait). **Longer on both sides:** cautious walking. | Perry & Burnfield 2010 (to verify) |
| 8 | Foot-in-air share | Swing phase (% gait cycle) | `100 − stance %` | Events | About **40 %** | Mirror of stance. | Perry & Burnfield 2010 (to verify) |
| 9 | Both-feet-down share | Double support (% gait cycle) | Total of both double-support periods: `100 × ((t(TO_c) − t(HS_i(k))) + (t(TO_i) − t(HS_c))) / stride_time`. Equivalent OpenCap formula: `100 × (stance_time_i − swing_time_c) / stride_time`. | Events | About **20 %** total (about 10 % at each end of stance) | **High:** cautious walking, poor balance, fear of falling, common in frail older adults. It shrinks as walking speed increases. | Textbook values (to verify); OpenCap `compute_double_support_time` |
| 10 | Knee bend range | Knee flexion range of motion during gait (degrees) | Per frame: `θ_knee = 180° − ∠(Hp − K, A − K)`, where ∠ is the angle between two vectors via `acos` of the normalised dot product. This gives 0 degrees when the leg is straight. Range = max − min within each stride, then averaged. For a cleaner sagittal value, project the three points onto the leg's sagittal plane first (normal = pelvis left-right axis). | Hip, knee, ankle | About **55 to 65 degrees** (to verify) | **Low:** stiff-knee gait. Possible knee osteoarthritis, pain, post-surgery, spasticity, or a reduced push-off. | Kadaba 1990; Perry & Burnfield 2010 (to verify) |
| 11 | Peak knee bend in swing | Peak knee flexion in swing (degrees) | `max θ_knee` between `TO_i` and `HS_i(k+1)`. Also report knee flexion at heel strike and the early-stance peak ("loading response", about 15–20 degrees; to verify). | Hip, knee, ankle | About **60 degrees** (about 55–65; to verify) | **Low (below about 50 degrees):** stiff-knee gait, possible toe-catching / trip risk. **Knee bent at heel strike (more than about 10 degrees, engineering choice):** possible flexion contracture, hamstring tightness, crouch. | Kadaba 1990; Perry & Burnfield 2010 (to verify) |
| 12 | Left–right balance | Symmetry index (SI) and symmetry ratio (SR) | **SI (Robinson 1987):** `SI = 100 × (X_R − X_L) / (0.5 × (X_R + X_L))` %. 0 = perfect. The sign shows which side is larger. **SR (Patterson 2010, recommended):** `SR = max(X_L, X_R) / min(X_L, X_R)`. 1.0 = perfect. Compute for step length, swing time and stance time. | Any paired measure | **SR about 0.98 to 1.08** (secondary citation of Patterson 2010; to verify). SI: no agreed normal limit | **High asymmetry:** one-sided pain, weakness, leg-length difference, post-stroke gait, prosthesis. Point to the side with the shorter stance / longer swing. | Robinson et al. 1987; Patterson et al. 2008, 2010 |
| 13a | Knee alignment standing (knock-knee / bow-leg) | Static frontal-plane knee angle, "keypoint HKA" (degrees) | During a 2-second quiet stance (person facing front, feet hip-width apart), project Hp, K, A onto the frontal plane (normal = facing direction `f`, which is horizontal). Signed angle: `δ = signed angle between (K − Hp) and (A − K)`. **Positive = varus (bow-leg): the knee sits lateral (outside) of the hip–ankle line. Negative = valgus (knock-knee).** For the right leg, lateral means +r; for the left leg, lateral means −r. | Hip, knee, ankle | Radiographic mechanical axis is about 1 to 2 degrees varus on average (to verify). **3 degrees of varus or more is common in healthy young adults: 32 % of men and 17 % of women** ("constitutional varus") | **Large varus:** may go with medial knee osteoarthritis. **Large valgus:** may go with lateral knee osteoarthritis or patellofemoral problems. **Keypoint HKA is NOT an X-ray HKA.** The keypoints are not bone landmarks, and soft tissue and clothing shift them. Flag only large values (for example more than 10 degrees either way, engineering choice) for clinical review. | Moreland et al. 1987; Bellemans et al. 2012 |
| 13b | Knee caving in when moving | Dynamic knee frontal-plane angle / 3D FPPA (degrees) | Same projection and sign as 13a, per frame. Report: at heel strike, peak during the first 50 % of stance, and only where knee flexion is below about 20 degrees (crosstalk rule, engineering choice). In a 2D front-camera view this is the classic FPPA. | Hip, knee, ankle | **Walking: no validated normal range.** Landing tasks: FPPA females 7–13 degrees, males 3–8 degrees (drop jump) | **Large valgus excursion:** possible poor hip control. Associated with patellofemoral pain and knee-injury risk in sports screening. **Varus thrust** (sudden outward knee shift in early stance): associated with knee osteoarthritis. Report as "screening estimate, low confidence". Change must exceed about 8–9 degrees to be real (FPPA SDD). | Herrington & Munro 2010; Munro et al. 2012; Willson & Davis 2008 |
| 14 | Hip moving toward midline | Peak hip adduction in stance (degrees) | Pelvis frame: `m = normalize(Hp_R − Hp_L)`; pelvis "down" `d = −normalize(u − (u·m)m)`. Thigh `t = K − Hp`, projected onto the plane spanned by `m` and `d`. Adduction = signed angle between `d` and projected `t`, **positive when the knee moves toward the midline** (for the right leg, toward −m). This angle is relative to the pelvis, so it includes pelvic drop. Peak over 0–60 % of the gait cycle. | Both hips, knee | Typically about **5 to 10 degrees**; women higher than men (to verify) | **High:** possible weak hip abductors or poor hip control. Associated with patellofemoral pain and iliotibial band pain, mainly in runners and women. Absolute values are offset by hip-keypoint error. Prefer the left/right difference and the change over time. | Kadaba 1990; Mullerpatan et al. 2025 (sex differences) (to verify) |
| 15 | Hip drop (Trendelenburg sign) | Pelvic obliquity / contralateral pelvic drop (degrees) | `obliq(t) = atan2((Hp_R − Hp_L)·u, (Hp_R − Hp_L)·r)` (the right hip higher gives a positive value; flip the sign for the reported side). During single-leg stance on the left foot, **contralateral drop** is how much the right (swing-side) hip falls below the stance-side hip, measured from the standing reference value: `drop = −(obliq(t) − obliq_static)`. Report the **peak drop during single support** for each stance leg, plus the total obliquity range per stride. | Both hips | In healthy walking the swing-side pelvis drops a few degrees. Total obliquity range is about 5 to 8 degrees (to verify). | **Drop above about 4 degrees in swing, or a stance peak above about 8 degrees,** has been used as a positive Trendelenburg-type criterion (Westhoff et al., via secondary source, to verify). This may suggest weak hip abductors (gluteus medius) on the **stance** side, hip pain or hip problems. Pelvic drop is only weakly related to measured abductor strength. Pelvic obliquity is known to be direction-sensitive in OpenCap. | Westhoff et al. (to verify); Bramah et al. 2018 (running); PMC11125344 |
| 16 | Body leaning sideways or forward | Trunk lean (degrees) | Trunk vector `τ = C − P`. **Lateral lean** = `atan2(τ·r, τ·u)` (positive = leaning right). **Forward lean** = `atan2(τ·f, τ·u)`. Report the mean over the stride, plus the peak lateral lean toward each stance leg (relative to the standing value). | Shoulders, hips | Healthy walking: small side-to-side oscillation of a few degrees. **No reliable normative range found** (null) | **Leaning toward the stance leg:** may be a way to unload a painful hip or knee, or to make up for weak hip abductors (a compensated "Trendelenburg" or Duchenne pattern). Seen in knee osteoarthritis (meta-analysis, very-low-quality evidence). **Forward lean:** possible back problem, hip-flexor tightness, fatigue or fear of falling. | Hunt et al. 2008; Mullerpatan et al. 2025 (to verify) |
| 17 | Toes pointing in or out | Foot progression angle, FPA (degrees) | Over mid-stance (20–50 % of stance, when the foot is flat), let `v = T − H` with its vertical part removed. **Right:** `FPA_R = atan2(v·r, v·f)`. **Left:** `FPA_L = atan2(−v·r, v·f)`. **Positive = toe-out; negative = toe-in.** Average over stance and strides. | Heel, toe (big toe or foot_index) | Adults: about **−3 to +20 degrees**, mean about +10 (to verify). A small young-adult study found 2.6 ± 3.7 degrees | **Strong toe-in:** possible femoral anteversion (inward twist of the thigh bone) or internal tibial torsion. **Strong toe-out:** possible external tibial torsion, flat-foot pattern, or hip external rotation. Toe-out is also a learned strategy in knee osteoarthritis. Large left/right difference: flag for review. | Staheli et al. 1985 (to verify); PMC5859947 |
| 18 | Heel first or forefoot first | Initial contact pattern / foot strike angle (degrees) | At each HS, foot pitch `FSA = atan2(v_foot·u, v_foot·f) − FSA_static` (static = standing value). **Positive = toes up (heel-first).** Cross-check: which of heel or toe reaches its minimum height or vertical speed first. | Heel, toe | **Walking:** normally heel-first (positive FSA). No validated walking cut-offs. Running cut-offs (Altman & Davis 2012): **rearfoot above 8.0 degrees, midfoot −1.6 to 8.0 degrees, forefoot below −1.6 degrees** | **Flat-foot or forefoot first when walking:** may suggest calf tightness or equinus (limited ankle upward bending), heel pain, spasticity, or a habit. In running, foot-strike type is not itself abnormal. | Altman & Davis 2012; Mo et al. 2023 (other running cut-offs) |
| 19 | Step-to-step steadiness | Gait variability: CV of stride time (%) | `CV = 100 × SD(stride_time) / mean(stride_time)` over **steady-state strides only**. Also report step-width SD (cm) and stride-length CV. **Do not compute with fewer than about 15 strides.** Below that, show "not enough strides". | Events | Healthy adults: "a few percent" (Hausdorff 2005). Often quoted as about 1–3 % (to verify) | **High:** stride-to-stride variability tracks fall risk better than average speed or stride length. Older adults with higher stride-time variability fell more often in a 1-year prospective study. **Screening wording only:** "higher than typical; consider a falls-risk assessment". | Hausdorff et al. 2001; Hausdorff 2005; Kroneberg et al. 2019 |

**Supporting measures the code should also store (no norms needed):** number of valid strides per side, single-support time (`100 − double support %`), step time left/right, heel-strike knee angle, and per-metric quality flags (see section 4.5).

### 2.4 Rules for normal ranges

1. Gait depends strongly on **speed**: knee flexion, double support and step length all change with speed. Always show the person's walking speed next to every other metric. When possible, compare with speed-matched norms. Fukuchi et al. 2018 (PeerJ, open dataset, young and older adults at several speeds) can be used to build speed-matched reference curves (engineering to-do).
2. Show **age and sex** context for walking speed (Bohannon decade table).
3. Show the source and population of each normal range in the report (hover text or footnote).
4. Never colour a value red. Use "within typical range" or "outside typical range, consider review". Many healthy people fall outside "typical": for example, 32 % of healthy young men have at least 3 degrees of varus.

---

## 3. Gait event detection from kinematics only

### 3.1 The evidence

- **Zeni JA Jr, Richards JG, Higginson JS.** *Two simple methods for determining gait events during treadmill and overground walking using kinematic data.* Gait Posture 2008;27(4):710–714. doi:10.1016/j.gaitpost.2007.07.007. PMC2384115.
  - **Coordinate method:** HS = moment of maximum forward distance between heel and sacrum. TO = moment of maximum backward distance between toe and sacrum.
  - **Velocity method:** HS = moment the heel's forward velocity relative to the sacrum changes from positive to negative. TO = moment the toe's velocity relative to the sacrum changes from negative to positive.
  - **Accuracy against force plates:** treadmill, healthy: 94 % of events within 1 frame (16.7 ms at 60 Hz). Treadmill, impaired: 89 % within 2 frames. Overground: 98 % within 2 frames.
- **O'Connor CM, Thorpe SK, O'Malley MJ, Vaughan CL.** *Automatic detection of gait events using kinematic data.* Gait Posture 2007;25(3):469–474 (DOI to verify: 10.1016/j.gaitpost.2006.05.016). **Foot velocity algorithm:** uses the **vertical velocity of the midpoint between heel and toe**. Initial contact is at a local minimum (trough), toe off at a local maximum (peak) (to verify the details).
- **Ghoussayni S, Stevens C, Durham S, Ewins D.** *Assessment and validation of a simple automated method for the detection of gait events and intervals.* Gait Posture 2004;20(3):266–272 (to verify). **Velocity-threshold method:** HS when the heel marker's sagittal-plane speed falls below **50 mm/s**. TO when the toe marker's speed rises above 50 mm/s. Later work (Bruening & Ridge 2014, to verify) found 50 mm/s too low and used **0.5 m/s**, and validated that value in children with cerebral palsy.
- **OpenCap (open-source code):** `opencap-processing/ActivityAnalyses/gait_analysis.py`, `segment_walking()`. This is the Zeni coordinate method using calcaneus and toe positions relative to the PSIS (back-of-pelvis) marker, projected on the pelvis heading on the floor. It uses `scipy.signal.find_peaks`, with **prominence 0.3 m, retried at 0.25 m and then 0.2 m** if the event order is wrong (slow or pathological gait has smaller peaks). It also checks the order of events.

### 3.2 FootScope algorithm (engineers implement exactly this)

**Inputs:** filtered 3D trajectories (section 4) of `H_L, H_R, T_L, T_R, Hp_L, Hp_R`, frame times `t` (from real per-frame timestamps, resampled to a constant rate), and keypoint confidences.

**Step 1: Pelvis reference.** Compute `P(t) = (Hp_L + Hp_R)/2`. We have no sacrum, so the hip midpoint is our stand-in. It works because the method only needs the foot position relative to the body's forward motion.

**Step 2: Forward direction.**
- Take the horizontal pelvis velocity `v_P = d/dt [P_x, 0, P_z]`, smoothed with a 1-second moving average.
- `f(t) = v_P / ‖v_P‖`. Where `‖v_P‖ < 0.2 m/s`, the person is standing or turning, so mark those frames "not walking".
- Split the recording into **straight passes**: runs of frames where the heading changes by less than 20 degrees and the person is walking (engineering choice).
- Within a pass, you may replace `f(t)` with the pass's mean direction (simplest and most stable).

**Step 3: Relative foot signals.**
```
x_heel_R(t) = (H_R(t) − P(t)) · f(t)        # forward distance of heel ahead of pelvis
x_toe_R(t)  = (T_R(t) − P(t)) · f(t)
(same for left)
```

**Step 4: Detect candidates (Zeni coordinate method).**
- **HS** = local maxima of `x_heel`. **TO** = local minima of `x_toe` (find peaks of `−x_toe`).
- Use `find_peaks` with:
  - `prominence` = 0.3 m, then 0.25 m, then 0.2 m if the order check fails (as OpenCap does);
  - `distance` ≥ 0.5 × expected stride time × fps, where expected stride time is 1.1 s at first and is then re-estimated from the first pass.
- For people who walk very slowly or with very short steps, scale the prominence with leg length (for example 0.3 × leg length ÷ 0.9 m, engineering choice).
- **Sub-frame refinement:** fit a parabola through the peak frame and its two neighbours, and take the vertex time.

**Step 5: Velocity cross-check (Zeni velocity method).**
- `v_heel = d/dt x_heel` (central difference on the filtered signal). The velocity HS is the + to − zero crossing nearest the coordinate HS. Likewise for TO using `v_toe` (− to + crossing).
- If the coordinate and velocity events differ by **more than 2 frames at 60 fps (about 33 ms)**, flag that event "uncertain" (engineering choice).

**Step 6: Optional threshold refinement** (Ghoussayni / O'Connor style):
- For HS, check the time the heel's 3D speed first falls below 0.5 m/s after the swing-phase speed peak (Bruening value; the 50 mm/s original is too sensitive to keypoint noise).
- For TO, check the time the toe's speed first exceeds 0.5 m/s.
- Use these only as a tie-breaker or for quality flags. They are not the primary method.

**Step 7: Order and plausibility check.**
- Merge all events by time. The required cyclic order is `HS_R → TO_L → HS_L → TO_R → HS_R`. Drop strides that break the order. If more than 30 % are broken, lower the prominence (Step 4) and retry. If it still fails, report "events could not be detected reliably".
- Keep a stride only if:
  - stride time is between 0.6 and 2.5 s;
  - stance is 45–80 % of the stride;
  - step length is at least 0.1 m.

  These are wide bounds so that pathological gait is still accepted (engineering choice).

**Step 8: Steady-state selection.**
- Drop the first stride of each pass (acceleration) and any stride that touches a turn or leaves the calibrated volume.
- Drop strides where any foot keypoint's mean confidence is below 0.5 (engineering choice; OpenCap uses a 0.4 confidence threshold for 2D keypoints).

**Step 9: Output.** For each side: list of HS and TO times with an uncertainty flag, the number of valid strides, and the method used.

**Known weak points:**
- At 30 fps, one frame is 33 ms, which is about 3 % of a stride. Stance %, swing % and double support % will be roughly ±3–6 % noisy per stride. **Record at 60 fps or more** (section 4.2).
- When one leg hides the other's heel in a camera view, the heel keypoint jumps. The left/right swap check and the confidence-weighted triangulation must run *before* event detection.

---

## 4. Signal processing norms

### 4.1 Filtering

| Item | Recommendation | Evidence |
|---|---|---|
| Filter type | **Butterworth low-pass, run forward and backward (zero-lag, `scipy.signal.sosfiltfilt`)** | Standard in biomechanics (Winter 2009). Used by both Pose2Sim and OpenCap. |
| Order | **4th order overall** = a 2nd-order design applied twice (forward + backward). OpenCap does exactly this: `butter(order/2, …)` + `sosfiltfilt`. | OpenCap `utils.lowpassFilter`; Pose2Sim `order = 4` |
| Cut-off for 3D keypoints in walking | **6 Hz** (Pose2Sim default; its config notes "3–6 Hz: walking, slow movements; 6–15 Hz: running"). | Pose2Sim `Config.toml` `[filtering.butterworth] cut_off_frequency = 6, order = 4`; Winter's classic 6 Hz |
| Cut-off for 2D keypoints before triangulation | **12 Hz** for gait (OpenCap default `filtFreqs = {'gait': 12}`). Non-gait activities default to framerate/2, which means effectively no filtering. | OpenCap `main.py` |
| Pass correction | When a filter is applied twice, the real cut-off shifts. Correct it with `C = (2^(1/n_passes) − 1)^0.25` = 0.802 for 2 passes: design at `f_c / 0.802`. Many toolboxes skip this step; record which one we use (to verify against Winter's text). | Winter 2009 (to verify) |
| Outlier rejection before filtering | Hampel filter (sliding median, window 7). Fill gaps by interpolation only for gaps of **at most about 10 frames at 60 fps (~0.17 s)** (engineering choice); longer gaps make the stride invalid. | Pose2Sim `reject_outliers = true` (Hampel, window 7) |
| Event detection input | Use the **same 6 Hz filtered** data. Do not filter harder for events, because heavier filtering flattens the heel peaks. | Engineering choice |
| Caution | The 6 Hz value was set on 1980s marker data at 60 fps. Keypoint noise is different, and the cut-off strongly changes discrete peak values. **Validate on our synthetic walker:** sweep 4–12 Hz and pick the value that minimises the error in knee-peak and step-length. | Technical notes on Winter's 6 Hz; Pose2Sim README |

### 4.2 Frame rate

- **Minimum 30 fps, recommended 60 fps or more** (engineering choice based on the points below).
  - OpenCap's default recording rate is **60 fps** (`opencap-core utils.py`, default framerate 60).
  - Pose2Sim maintainers: "Framerates below 60 Hz lead to accuracy drops, especially for fast motions" (Hardy et al. 2026, CVBW workshop, as summarised in the README; to verify).
  - Zeni 2008 measured event error at 60 Hz (1 frame = 16.7 ms).
  - At 30 fps, timing-based measures (stance %, double support %) carry about ±3 % frame-quantisation noise. Speed, cadence and step length are fine at 30 fps.
- Phones often record with **variable frame rate**. Always use per-frame timestamps and resample both views onto one common timeline (see PLAN step 1–2).
- **Resolution / compression:** 720p and H.264 at CRF up to about 30 have little effect on joint angles (Hardy et al. 2026 via Pose2Sim README; to verify). Prefer 1080p when the phone allows it, because foot keypoints are small in the image.

### 4.3 How many strides

| Purpose | Minimum | Evidence |
|---|---|---|
| Mean spatiotemporal values (speed, cadence, step length) | About **4–10 strides** | Older-adult walkway studies summarised in Commandeur et al. 2024 (4–9 strides for stride velocity and cadence; to verify) |
| Mean markerless joint angles (older adults) | **7 strides per side** in the average | Carvalho et al. 2025, *How many strides are needed for reliable markerless gait analysis?* Gait Posture (to verify) |
| Gait variability (CV) | **15 strides at the very least**. More than **50 strides** is the commonly recommended amount. 10–80 depending on the measure. | Kroneberg et al. 2019 (about 15 strides sufficient in their setting); Commandeur et al. 2024 |

**What this means for FootScope:** a 4–6 m capture zone gives only about 2–3 usable strides per pass. So:
- **v0.1 protocol:** at least **4 passes toward the cameras**, giving 8 or more strides per side. That is enough for means.
- **Gait variability (#19)** needs **at least 15 steady strides**. Without them, the report must say "not measured: needs a longer walk". Do not show a CV from 5 strides.

### 4.4 Minimal detectable / important change (for comparing visits)

| Measure | Value | Source |
|---|---|---|
| Walking speed: small meaningful change | **0.05 m/s** | Perera et al. 2006 |
| Walking speed: substantial meaningful change | **0.10 m/s** (range of estimates 0.08–0.14) | Perera et al. 2006 |
| 3D joint angles, marker lab, healthy adults, between sessions | Changes above about **5 degrees** can be detected | Wilken et al. 2012 |
| What counts as acceptable error for gait angles | 2 degrees or less: widely acceptable. 2–5 degrees: reasonable. Above 5 degrees: of concern (review discussion; to verify exact wording) | McGinley et al. 2009 |
| 2D FPPA (knee valgus), between days | SDD **7.5–8.9 degrees** | Munro et al. 2012 |
| Markerless systems (our case) | No published MDC for 2-phone keypoint gait. **Working rule (engineering choice):** treat a change as "possibly real" only if it is larger than both the published MDC above and twice our own test–retest SD, which we must measure in the S2/S6 validation. Until then, do not show a "changed" or "improved" label for angles below 8 degrees or speed below 0.1 m/s. | — |

### 4.5 Quality flags to compute (feed PLAN step 9)

- Mean triangulation reprojection error per keypoint (Pose2Sim reports it in px and mm; aim for less than about 10 px, as in the PLAN pass bar).
- Fraction of frames with confidence below 0.5 for heels and toes.
- Number of left/right swaps corrected.
- Number of valid strides per side (compare with the minimums in 4.3).
- Walking direction relative to the cameras (warn if walking away).
- Calibration floor fit residual. ChArUco scale check: a known-length object should measure within 1 cm.
- Disagreement between the coordinate-method and velocity-method event times (Step 5).

---

## 5. Recommended camera setup

### 5.1 What the sources say

| Source | Angle between cameras | Height | Distance | Frame rate | Notes |
|---|---|---|---|---|---|
| OpenCap best-practices (official page mirrored on Notion; plus forum) | Each camera **30–45 degrees off the line facing forward from the participant**, one on each side. Pure side (sagittal) views work poorly because the legs hide each other. | Lower cameras reduce occlusion (OpenCap team, forum) | Not stated in the material we could read (to verify on docs.opencap.ai) | 60 fps default; 120/240 used by some groups | Checkerboard about 210 × 175 mm. Checkerboard height does not matter (forum). |
| OpenCap gait study (MDPI 2025, to verify) | Cameras 2 m either side of the walkway midline (4 m apart) | Tripods at **80 cm** | — | — | — |
| Pose2Sim README (2026) | 2 cameras, one person: one in front, the other **45 degrees to the side at hip level** (Samani 2026); or a front pair **69–81 degrees apart** (Zhao 2026). **Avoid less than 30 degrees of separation**, and avoid very large separations. | Hip level | — | 60 fps or more | "Foot and ankle visibility across the whole range of movement is key." Uncluttered background, good light. Tripods can be mistaken for people. |
| OpenCap direction study (PMC11125344) | — | — | — | — | Kinematics were worse when walking *away* from the cameras. |

### 5.2 FootScope default setup (engineering choice based on the above)

```
                 walking direction  ↓  (person walks TOWARD the phones)

        start  ●  ← 2 m "run-in" (not analysed; reaching steady speed)
               │
               │   ← 4–6 m capture zone (ChArUco board on floor in middle)
               │
               │
   Phone A ◣   │   ◢ Phone B          each ~30–40° off the walking line,
                \  │  /               ~60–80° apart from each other
                 \ │ /
                  stop (~1.5–2 m before the phones)
```

| Setting | Default | Why |
|---|---|---|
| Number of phones | 2 (a third phone, if available, at the side improves knee and ankle sagittal angles) | Project constraint; 2 cameras is the published minimum |
| Placement | Both **in front** of the walker, one either side of the walking line, each about **30–40 degrees** off that line, so the angle between the two phones is about **60–80 degrees** | Overlap of OpenCap (30–45 degrees each) and Zhao 2026 (69–81 degrees between them). Avoid less than 30 degrees between them. |
| Height | **0.5–0.9 m** (knee to hip height), camera level or tilted slightly down | Foot visibility. Pose2Sim: hip level. OpenCap: lower helps occlusion. 80 cm used in a gait study. |
| Distance | Far enough that the **whole body, head to toes, stays in frame** from the start of the capture zone to the stop point. With typical phone lenses that is roughly **3–6 m** from the far end of the zone (engineering estimate; to test) | Feet must never leave the frame. Larger is better than cropped. |
| Orientation | **Portrait** when the person walks toward the camera (body is tall and narrow) (engineering choice) | Maximises pixels per body height |
| Frame rate / resolution | **60 fps, 1080p** (accept 720p) | See 4.2 |
| Walking protocol | Walk toward the phones at comfortable speed, start 2 m before the zone, at least **4 passes** (walk back outside the zone or turn off-camera). Optional: one pass at fast speed. Shorts or tight clothes, bare feet or the person's usual shoes, recorded on the report. | Steady state (Bohannon's caution about short walks with an immediate start); enough strides (4.3); direction (PMC11125344) |
| Static trial | 2–3 s standing still, facing the phones, feet hip-width apart | Reference posture for the static knee angle (13a), the FSA baseline (#18), and the pelvic and trunk baselines |
| Calibration | ChArUco board on the floor in the middle of the zone, seen by both phones. Recalibrate every time a phone moves. | Pose2Sim / OpenCap practice |
| Sync | Beep plus movement cross-correlation (PLAN step 2). Target: at most 1 frame of error. | Event timing needs it |
| Environment | Even lighting, plain background, no other people in view, tripods out of the frame if possible | Pose2Sim README |

---

## 6. Safety and ethics

### 6.1 Screening, not diagnosis

- FootScope Lab is a **screening and education aid**. It describes **how a person walks**. It does **not** say **why**, and it does not diagnose any disease.
- Every comparison is against "typical values in healthy adults". Being outside the typical range is **common in healthy people** and is not by itself a problem.
- Clinical decisions must come from a qualified clinician who examines the person.
- Never use words like "abnormal", "pathological", "disease", "diagnosis" or "risk of X" as a statement about the person. Allowed wording: "outside the typical range", "may be worth discussing with your clinician", "consider a falls-risk assessment".
- Never show a single overall "score" or a fall-risk percentage. These are not validated for this system.

### 6.2 What must be on every report (checklist for the report template)

1. **Banner on the first page:** "Screening aid only, not a medical diagnosis. Results are estimates from video and can be wrong. Discuss them with a qualified clinician."
2. Person ID (pseudonymous code by default), age band, sex, height. Date and time. Clinic. Operator name.
3. **Conditions:** shoes or barefoot, walking aid, orthoses, clothing, number of passes, number of valid strides per side.
4. **Software version**, pose model name and version, camera setup (phones, angle, fps), calibration error, sync error.
5. **Walking speed shown first**, with the age- and sex-typical value, because other measures depend on speed.
6. For each metric: value, typical range, **source and population of that range**, a confidence label (High / Medium / Low from section 1.1), and a short plain explanation.
7. Measures we do not report (rotation, foot inversion, pelvic tilt) are listed as "not measured by this system". They must not be shown as missing values that look like zeros.
8. **Quality flags in plain words with what to do** (for example: "Feet were hidden in 18 % of frames. Re-record with the phones lower.").
9. **Limitations statement:** "Markerless video is less accurate than a gait laboratory, especially for twisting and side-to-side angles. Small changes between visits (less than about 0.1 m/s in speed or 8 degrees in angles) may be measurement noise."
10. Signature line for the reviewing clinician. Space for clinical notes.
11. Data statement: where the data is stored, and that nothing was uploaded.

### 6.3 Data privacy

- **Gait video and gait data are health data.** Video also shows the face and body, and gait itself can identify a person. In the EU/UK this is **special category data** under **GDPR Article 9** and needs a legal basis plus an Article 9 condition: typically explicit consent, or health care provided by a professional under confidentiality. In the US, a covered entity such as a clinic must treat it as **protected health information under HIPAA**. Follow local law elsewhere.
- **Informed consent before recording**, in plain language, stating:
  - what is filmed, why, and where it is stored;
  - who can see it and how long it is kept;
  - that participation is voluntary;
  - how to withdraw or delete.

  For children and for adults who lack capacity, consent comes from a parent, guardian or legal representative, and the person's own agreement is still sought where possible.
- **Privacy-by-design defaults for engineers:**
  1. Everything is processed on the clinic PC. **No cloud and no telemetry.**
  2. Pseudonymous patient IDs. Names are kept in a separate local table.
  3. **Encrypt the data folder** at rest, especially on an external drive (for example BitLocker or VeraCrypt guidance in the installer).
  4. Optional **face blurring** after pose estimation (Pose2Sim reports little or no accuracy cost).
  5. Settings to keep only keypoints and delete raw video after N days.
  6. Exports (PDF, JSON, CSV) contain no face images by default.
  7. Access via the PC user login. Audit log of who opened which record.
  8. A single "delete this person" action that removes all their files.
  9. Phone pages keep nothing after upload: clear cached video.
  10. A template data-protection impact assessment (DPIA) for clinics in the docs.
- Research use of the data (for example to improve models) needs **separate, opt-in consent** and ethics approval. It must never be the default.

### 6.4 Regulatory note (software as a medical device)

Software meant to diagnose, treat, prevent or monitor a disease can be a **medical device** in its own right. This is called "Software as a Medical Device" (SaMD), following the IMDRF framework. In the **US**, the FDA's *General Wellness: Policy for Low Risk Devices* and *Clinical Decision Support Software* guidances (both revised 6 January 2026) set the line: products limited to general wellness claims, or that let a clinician independently review the basis of the output, may fall outside device oversight. Products making disease-related claims generally need clearance. In the **EU**, under the Medical Device Regulation (EU) 2017/745, Annex VIII **Rule 11** places software that provides information used for diagnostic or therapeutic decisions in **class IIa or higher**. That requires a notified body and CE marking. MDCG 2019-11 explains how to qualify software. **FootScope v0.1 must therefore make no diagnostic or disease claims** (for example "detects knee osteoarthritis" or "predicts falls"). Describe it as a movement-measurement and screening/education aid whose output is reviewed by a clinician. Any future diagnostic or fall-prediction claim needs a regulatory assessment first. *This is not legal advice; get qualified regulatory advice before any claim or distribution change (to verify against current guidance in each target country).*

---

## 7. References

DOIs and PMIDs are given where we are confident of them. "(to verify)" marks bibliographic details, or numbers taken from them, that were not checked against the original full text.

**Markerless validation**
1. Uhlrich SD, Falisse A, Kidziński Ł, Muccini J, Ko M, Chaudhari AS, Hicks JL, Delp SL. OpenCap: Human movement dynamics from smartphone videos. *PLOS Comput Biol.* 2023;19(10):e1011462. doi:10.1371/journal.pcbi.1011462. PMID 37856442. (Author list beyond the first three: to verify.)
2. OpenCap source code: stanfordnmbl/opencap-core (`main.py`, `utils.py`) and stanfordnmbl/opencap-processing (`ActivityAnalyses/gait_analysis.py`), GitHub, accessed 2026-12-07.
3. Pagnon D, Domalain M, Reveret L. Pose2Sim: An end-to-end workflow for 3D markerless sports kinematics, Part 1: Robustness. *Sensors.* 2021;21(19):6530. doi:10.3390/s21196530.
4. Pagnon D, Domalain M, Reveret L. Pose2Sim: An end-to-end workflow for 3D markerless sports kinematics, Part 2: Accuracy. *Sensors.* 2022;22(7):2712. doi:10.3390/s22072712. PMID 35408326.
5. Pagnon D, Domalain M, Reveret L. Pose2Sim: An open-source Python package for multiview markerless kinematics. *J Open Source Softw.* 2022;7(77):4362. doi:10.21105/joss.04362.
6. Pose2Sim README and `Demo_SinglePerson/Config.toml`, github.com/perfanalytics/pose2sim, accessed 2026-12-07. This README is the source of the summaries of Zhao 2026, Samani 2026, Hardy 2026 and Muller 2025.
7. Zhao X, Zhang Y, Graham RB. Influence of camera geometry on 3D joint angle estimation in markerless motion capture. *Front Sports Act Living.* 2026;8:1850018. doi:10.3389/fspor.2026.1850018. (to verify)
8. Kanko RM, Laende EK, Davis EM, Selbie WS, Deluzio KJ. Concurrent assessment of gait kinematics using marker-based and markerless motion capture. *J Biomech.* 2021;127:110665. doi:10.1016/j.jbiomech.2021.110665.
9. Kanko RM, Laende EK, Strutzenberger G, et al. Assessment of spatiotemporal gait parameters using a deep learning algorithm-based markerless motion capture system. *J Biomech.* 2021;122:110414. (volume, page and authors to verify)
10. Stenum J, Rossi C, Roemmich RT. Two-dimensional video-based analysis of human gait using pose estimation. *PLOS Comput Biol.* 2021;17(4):e1008935. doi:10.1371/journal.pcbi.1008935. PMC8099131.
11. Washabaugh EP, Shanmugam TA, Ranganathan R, Krishnan C. Comparing the accuracy of open-source pose estimation methods for measuring gait kinematics. *Gait Posture.* 2022;97:188–195. (DOI to verify)
12. Wade L, Needham L, McGuigan P, Bilzon J. Applications and limitations of current markerless motion capture methods for clinical gait biomechanics. *PeerJ.* 2022;10:e12995. doi:10.7717/peerj.12995. PMC8884063.
13. A Step Forward Understanding Directional Limitations in Markerless Smartphone-Based Gait Analysis: A Pilot Study. *Sensors.* 2024. PMC11125344. (authors to verify)
14. Frontiers in Rehabilitation Sciences 2023 (OpenPose and MediaPipe compared with Vicon and Kinovea). doi:10.3389/fresc.2023.1238134. (title and authors to verify)

**2D FPPA / knee alignment**

15. Willson JD, Davis IS. Utility of the frontal plane projection angle in females with patellofemoral pain. *J Orthop Sports Phys Ther.* 2008;38(10):606–615. doi:10.2519/jospt.2008.2706.
16. Munro A, Herrington L, Carolan M. Reliability of 2-dimensional video assessment of frontal-plane dynamic knee valgus during common athletic screening tasks. *J Sport Rehabil.* 2012;21(1):7–11. doi:10.1123/jsr.21.1.7.
17. Herrington L, Munro A. Drop jump landing knee valgus angle; normative data in a physically active population. *Phys Ther Sport.* 2010;11(2):56–59. (year and DOI to verify)
18. Moreland JR, Bassett LW, Hanker GJ. Radiographic analysis of the axial alignment of the lower extremity. *J Bone Joint Surg Am.* 1987;69(5):745–749.
19. Bellemans J, Colyn W, Vandenneucker H, Victor J. The Chitranjan Ranawat Award: Is neutral mechanical alignment normal for all patients? The concept of constitutional varus. *Clin Orthop Relat Res.* 2012;470(1):45–53. doi:10.1007/s11999-011-1936-5. PMID 21656315.

**Normative gait values**

20. Bohannon RW, Williams Andrews A. Normal walking speed: a descriptive meta-analysis. *Physiotherapy.* 2011;97(3):182–189. doi:10.1016/j.physio.2010.12.004. PMID 21820535.
21. Hollman JH, McDade EM, Petersen RC. Normative spatiotemporal gait parameters in older adults. *Gait Posture.* 2011;34(1):111–118. doi:10.1016/j.gaitpost.2011.03.024. PMID 21531139.
22. Studenski S, Perera S, Patel K, et al. Gait speed and survival in older adults. *JAMA.* 2011;305(1):50–58. doi:10.1001/jama.2010.1923. PMC3080184.
23. Fritz S, Lusardi M. White paper: "Walking speed: the sixth vital sign". *J Geriatr Phys Ther.* 2009;32(2):2–5.
24. Perry J, Burnfield JM. *Gait Analysis: Normal and Pathological Function.* 2nd ed. Thorofare, NJ: SLACK; 2010.
25. Kadaba MP, Ramakrishnan HK, Wootten ME. Measurement of lower extremity kinematics during level walking. *J Orthop Res.* 1990;8(3):383–392. doi:10.1002/jor.1100080310.
26. Fukuchi CA, Fukuchi RK, Duarte M. A public dataset of overground and treadmill walking kinematics and kinetics in healthy individuals. *PeerJ.* 2018;6:e4640. doi:10.7717/peerj.4640. Data: doi:10.6084/m9.figshare.5722711.
27. Brinkerhoff SA, Murrah WM, Roper JA. (Gait speed and mediolateral stability / step width, GAITRite.) *Sci Rep.* 2023. PMC10102176. (title to verify)
28. Skiadopoulos A, Moore EE, Sayers WM, Stergiou N. Step width variability as a discriminator of age-related gait changes. *J NeuroEng Rehabil.* 2020;17:41. doi:10.1186/s12984-020-00671-9. PMC7059259. (volume and article number to verify)
29. Staheli LT, Corbett M, Wyss C, King H. Lower-extremity rotational problems in children. Normal values to guide management. *J Bone Joint Surg Am.* 1985;67(1):39–47. (adult FPA values to verify)
30. Mullerpatan R, et al. Influence of age and gender on gait kinematics of pelvis and hip in healthy adults aged 19–60 years. *Front Bioeng Biotechnol.* 2025. doi:10.3389/fbioe.2024.1515583. (to verify)
31. Hunt MA, Birmingham TB, Bryant D, et al. Lateral trunk lean explains variation in dynamic knee joint load in patients with medial compartment knee osteoarthritis. *Osteoarthritis Cartilage.* 2008;16(5):591–599. (to verify)
32. Bramah C, Preece SJ, Gill N, Herrington L. Is there a pathological gait associated with common soft tissue running injuries? *Am J Sports Med.* 2018;46(12):3023–3031. (to verify)
33. Westhoff B, et al. Trendelenburg criteria (pelvic drop over 4 degrees in swing / over 8 degrees peak in stance), as cited by Bailey et al., *J Manipulative Physiol Ther.* 2016. (original citation to verify)

**Symmetry, foot strike, variability**

34. Robinson RO, Herzog W, Nigg BM. Use of force platform variables to quantify the effects of chiropractic manipulation on gait symmetry. *J Manipulative Physiol Ther.* 1987;10(4):172–176.
35. Patterson KK, Parafianowicz I, Danells CJ, et al. Gait asymmetry in community-ambulating stroke survivors. *Arch Phys Med Rehabil.* 2008;89(2):304–310. doi:10.1016/j.apmr.2007.08.142.
36. Patterson KK, Gage WH, Brooks D, Black SE, McIlroy WE. Evaluation of gait symmetry after stroke: a comparison of current methods and recommendations for standardization. *Gait Posture.* 2010;31(2):241–246. doi:10.1016/j.gaitpost.2009.10.014.
37. Altman AR, Davis IS. A kinematic method for footstrike pattern detection in barefoot and shod runners. *Gait Posture.* 2012;35(2):298–300. PMC3278526.
38. Mo S, et al. Footstrike angle cut-off values to classify footstrike pattern in runners. *Res Sports Med.* 2023. (to verify)
39. Hausdorff JM, Rios DA, Edelberg HK. Gait variability and fall risk in community-living older adults: a 1-year prospective study. *Arch Phys Med Rehabil.* 2001;82(8):1050–1056. PMID 11494184.
40. Hausdorff JM. Gait variability: methods, modeling and meaning. *J NeuroEng Rehabil.* 2005;2:19. doi:10.1186/1743-0003-2-19. PMID 16033650.
41. Kroneberg D, Elshehabi M, Meyer AC, et al. Less is more: estimation of the number of strides required to assess gait variability in spatially confined settings. *Front Aging Neurosci.* 2019;10:435. doi:10.3389/fnagi.2018.00435. PMC6348278.
42. Commandeur D, et al. The minimum number of strides required for reliable gait measurements in older adult fallers and non-fallers. *Sensors.* 2024. PMC11645060. (to verify)
43. Carvalho et al. How many strides are needed for reliable markerless gait analysis? *Gait Posture.* 2025. (LJMU repository eprint 27771; to verify)

**Gait events, signal processing, reliability**

44. Zeni JA Jr, Richards JG, Higginson JS. Two simple methods for determining gait events during treadmill and overground walking using kinematic data. *Gait Posture.* 2008;27(4):710–714. doi:10.1016/j.gaitpost.2007.07.007. PMC2384115.
45. O'Connor CM, Thorpe SK, O'Malley MJ, Vaughan CL. Automatic detection of gait events using kinematic data. *Gait Posture.* 2007;25(3):469–474. (DOI to verify)
46. Ghoussayni S, Stevens C, Durham S, Ewins D. Assessment and validation of a simple automated method for the detection of gait events and intervals. *Gait Posture.* 2004;20(3):266–272. (to verify)
47. Bruening DA, Ridge ST. Automated event detection algorithms in pathological gait. *Gait Posture.* 2014;39(1):472–477. (to verify)
48. Winter DA. *Biomechanics and Motor Control of Human Movement.* 4th ed. Hoboken, NJ: Wiley; 2009.
49. McGinley JL, Baker R, Wolfe R, Morris ME. The reliability of three-dimensional kinematic gait measurements: a systematic review. *Gait Posture.* 2009;29(3):360–369. doi:10.1016/j.gaitpost.2008.09.003.
50. Wilken JM, Rodriguez KM, Brawner M, Darter BJ. Reliability and minimal detectible change values for gait kinematics and kinetics in healthy adults. *Gait Posture.* 2012;35(2):301–307. doi:10.1016/j.gaitpost.2011.09.105. PMID 22041096.
51. Perera S, Mody SH, Woodman RC, Studenski SA. Meaningful change and responsiveness in common physical performance measures in older adults. *J Am Geriatr Soc.* 2006;54(5):743–749. PMID 16696738.

**Regulation and privacy**

52. IMDRF SaMD Working Group. Software as a Medical Device (SaMD): Key Definitions. IMDRF/SaMD WG/N10FINAL:2013.
53. US FDA. General Wellness: Policy for Low Risk Devices (revised 6 Jan 2026), and Clinical Decision Support Software (revised 6 Jan 2026). Guidance documents.
54. Regulation (EU) 2017/745 on medical devices (MDR), Annex VIII Rule 11. MDCG 2019-11, Guidance on qualification and classification of software.
55. Regulation (EU) 2016/679 (GDPR), Article 9. US HIPAA Privacy Rule, 45 CFR Parts 160 and 164.

---

## 8. Machine-readable normal ranges

Adults walking at a **comfortable speed**. `null` means no trustworthy number. Many ranges are approximate or derived; the `source` field says so. Walking-speed values are **decade means**, not percentile limits. Ranges marked "derived" or "heuristic" must be replaced with values from the Fukuchi 2018 dataset or our own healthy-volunteer data before release.

```json
[
  {"id": "walking_speed", "name_plain": "Walking speed", "unit": "m/s", "normal_low": 1.24, "normal_high": 1.43, "population": "Healthy adults 20-69 y, comfortable speed; range of sex-by-decade MEANS (70-79: men 1.26, women 1.13; 80-99: men 0.97, women 0.94)", "source": "Bohannon & Andrews 2011, Physiotherapy 97:182 (decade table via secondary source, to verify)"},
  {"id": "walking_speed_slow_flag", "name_plain": "Slow walking cut-point (older adults)", "unit": "m/s", "normal_low": 1.0, "normal_high": null, "population": "Community-dwelling adults 65+; below 1.0 and below 0.8 m/s are common slow-gait cut-points", "source": "Working-group cut-points (to verify); Studenski 2011 JAMA 305:50"},
  {"id": "cadence", "name_plain": "Steps per minute", "unit": "steps/min", "normal_low": 100, "normal_high": 120, "population": "Healthy adults, comfortable speed (sources range 95-125)", "source": "Textbook values, e.g. Perry & Burnfield 2010 (to verify)"},
  {"id": "step_length", "name_plain": "Step length", "unit": "m", "normal_low": 0.60, "normal_high": 0.80, "population": "Healthy adults, comfortable speed", "source": "Derived from speed and cadence norms (to verify; replace with Fukuchi 2018 data)"},
  {"id": "stride_length", "name_plain": "Stride length", "unit": "m", "normal_low": 1.20, "normal_high": 1.60, "population": "Healthy adults, comfortable speed", "source": "Derived as 2 x step length (to verify)"},
  {"id": "step_width", "name_plain": "Width between feet", "unit": "m", "normal_low": 0.04, "normal_high": 0.12, "population": "Healthy adults, GAITRite walkway; mean 0.081 +/- 1 SD (0.039)", "source": "Brinkerhoff, Murrah & Roper 2023, Sci Rep (mean +/- 1 SD band is our derivation, to verify)"},
  {"id": "step_width_variability", "name_plain": "Step width steadiness (SD)", "unit": "cm", "normal_low": null, "normal_high": 2.5, "population": "Adults; below 1.97 cm 'optimal', above 2.5 cm 'excessive' (age-related change)", "source": "Skiadopoulos et al. 2020, J NeuroEng Rehabil (to verify)"},
  {"id": "stride_time", "name_plain": "Time per stride", "unit": "s", "normal_low": 1.0, "normal_high": 1.2, "population": "Healthy adults, comfortable speed", "source": "Derived from cadence 100-120 steps/min (to verify)"},
  {"id": "stance_pct", "name_plain": "Foot-on-ground share", "unit": "% gait cycle", "normal_low": 58, "normal_high": 62, "population": "Healthy adults, comfortable speed (about 60%)", "source": "Perry & Burnfield 2010; +/-2% band is an engineering heuristic (to verify)"},
  {"id": "swing_pct", "name_plain": "Foot-in-air share", "unit": "% gait cycle", "normal_low": 38, "normal_high": 42, "population": "Healthy adults, comfortable speed (about 40%)", "source": "Perry & Burnfield 2010; +/-2% band is an engineering heuristic (to verify)"},
  {"id": "double_support_pct", "name_plain": "Both-feet-down share", "unit": "% gait cycle", "normal_low": 16, "normal_high": 24, "population": "Healthy adults, comfortable speed (about 20% total); decreases with speed", "source": "Textbook value about 20%; +/-4% band is an engineering heuristic (to verify)"},
  {"id": "symmetry_ratio", "name_plain": "Left-right balance (ratio, larger/smaller)", "unit": "ratio", "normal_low": 0.98, "normal_high": 1.08, "population": "Healthy adults; step length, swing time, stance time", "source": "Patterson et al. 2010 Gait Posture 31:241, as cited secondarily (to verify)"},
  {"id": "symmetry_index", "name_plain": "Left-right balance (index)", "unit": "%", "normal_low": null, "normal_high": null, "population": "No agreed normal limit", "source": "Robinson et al. 1987 (formula only)"},
  {"id": "knee_flexion_rom_gait", "name_plain": "Knee bend range while walking", "unit": "deg", "normal_low": 55, "normal_high": 65, "population": "Healthy adults, comfortable speed", "source": "Kadaba 1990; Perry & Burnfield 2010 (to verify)"},
  {"id": "knee_flexion_peak_swing", "name_plain": "Peak knee bend in swing", "unit": "deg", "normal_low": 55, "normal_high": 65, "population": "Healthy adults, comfortable speed (about 60 deg)", "source": "Kadaba 1990; Perry & Burnfield 2010 (to verify)"},
  {"id": "knee_frontal_static", "name_plain": "Knee alignment standing (bow-leg/knock-knee)", "unit": "deg (+ varus)", "normal_low": null, "normal_high": null, "population": "Adults; X-ray mechanical axis about 1-2 deg varus on average, and >=3 deg varus in 32% of healthy men and 17% of women; keypoint angle is NOT an X-ray angle", "source": "Moreland 1987; Bellemans 2012 (no keypoint-based norm exists)"},
  {"id": "fppa_drop_jump_female", "name_plain": "Knee caving-in on landing (women)", "unit": "deg (+ valgus)", "normal_low": 7, "normal_high": 13, "population": "Physically active women 18-28 y, drop-jump landing (NOT walking)", "source": "Herrington & Munro 2010, Phys Ther Sport 11:56 (to verify)"},
  {"id": "fppa_drop_jump_male", "name_plain": "Knee caving-in on landing (men)", "unit": "deg (+ valgus)", "normal_low": 3, "normal_high": 8, "population": "Physically active men 18-28 y, drop-jump landing (NOT walking)", "source": "Herrington & Munro 2010, Phys Ther Sport 11:56 (to verify)"},
  {"id": "knee_frontal_dynamic_gait", "name_plain": "Knee caving-in while walking", "unit": "deg (+ varus)", "normal_low": null, "normal_high": null, "population": "No validated walking norm for markerless/FPPA", "source": "Willson & Davis 2008; Wade et al. 2022"},
  {"id": "hip_adduction_peak_stance", "name_plain": "Hip moving toward midline (peak)", "unit": "deg", "normal_low": 5, "normal_high": 10, "population": "Healthy adults, comfortable speed; women higher than men", "source": "Kadaba 1990; Mullerpatan et al. 2025 (to verify)"},
  {"id": "pelvic_drop_swing_side", "name_plain": "Hip drop on swing side (Trendelenburg sign)", "unit": "deg", "normal_low": null, "normal_high": 4, "population": "Adults; >4 deg in swing or >8 deg peak in stance used as positive criterion", "source": "Westhoff et al. via Bailey et al. 2016 (to verify)"},
  {"id": "pelvic_obliquity_rom", "name_plain": "Hip tilt range per stride", "unit": "deg", "normal_low": 5, "normal_high": 8, "population": "Healthy adults, comfortable speed", "source": "Textbook values (to verify)"},
  {"id": "trunk_lateral_lean", "name_plain": "Body leaning sideways", "unit": "deg", "normal_low": null, "normal_high": null, "population": "No trustworthy normative range found", "source": "Hunt et al. 2008 (patients, not norms)"},
  {"id": "foot_progression_angle", "name_plain": "Toes pointing in/out (+ out)", "unit": "deg", "normal_low": -3, "normal_high": 20, "population": "Adults (mean about +10 deg)", "source": "Staheli et al. 1985, JBJS Am 67:39 (adult values to verify)"},
  {"id": "foot_strike_angle_walking", "name_plain": "Heel-first landing angle (+ toes up)", "unit": "deg", "normal_low": null, "normal_high": null, "population": "Walking: heel-first expected, no validated cut-offs; running cut-offs rearfoot >8.0, forefoot < -1.6", "source": "Altman & Davis 2012, Gait Posture 35:298 (running only)"},
  {"id": "stride_time_cv", "name_plain": "Step-to-step steadiness (stride time CV)", "unit": "%", "normal_low": null, "normal_high": 3.0, "population": "Healthy adults; needs >=15 steady strides (ideally >50)", "source": "Hausdorff 2005 says 'a few percent'; 3% upper value is a heuristic (to verify)"},
  {"id": "walking_speed_mcid_small", "name_plain": "Smallest meaningful change in walking speed", "unit": "m/s", "normal_low": 0.05, "normal_high": null, "population": "Older adults (change between visits, not a range)", "source": "Perera et al. 2006, J Am Geriatr Soc 54:743"},
  {"id": "walking_speed_mcid_substantial", "name_plain": "Substantial meaningful change in walking speed", "unit": "m/s", "normal_low": 0.10, "normal_high": null, "population": "Older adults (change between visits, not a range)", "source": "Perera et al. 2006, J Am Geriatr Soc 54:743"}
]
```
