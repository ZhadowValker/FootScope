# FootScope Lab camera box – Raspberry Pi 4B + 2 USB cameras

A small box that stays in the clinic room: two USB cameras fixed on the wall or on stands, a Raspberry Pi 4B, and any tablet, phone or laptop to press Record and read the results. No phones to pair, no beep needed: both cameras are recorded by the same computer, on **one shared clock**, so the videos line up exactly.

> Screening aid, not a diagnosis. Not yet validated against a gait laboratory.

## 1. What you need

| Item | Notes |
|---|---|
| Raspberry Pi 4B | 4 GB or 8 GB is best. 2 GB works with the smaller AI model. |
| Official Raspberry Pi USB-C power supply (5.1 V, 3 A) | A weak phone charger causes random crashes. |
| Heatsink case or fan | Working out results keeps the processor busy for minutes. |
| microSD card, 32 GB or more | Yours: 64 GB – good. |
| 2 × the **same** USB camera | MJPEG, 1280×720 at 30 fps or better, wide lens (70–90°). Examples: Logitech C920/C922, ELP or Arducam USB cameras (60 fps or global shutter are a bonus). |
| 2 × active USB extension cable (5–10 m) if needed | Normal USB cables stop working past 5 m. |
| 2 × stand or wall mount | The cameras must not move after the board photos. |
| Optional: USB drive or SSD | For videos. Plug it in before installing and it is used automatically. |
| A tablet, phone or laptop | To use the FootScope screen in its web browser. |

## 2. Prepare the SD card (on your Windows PC)

1. Download **Raspberry Pi Imager** from raspberrypi.com/software and open it.
2. **Device:** Raspberry Pi 4. **Operating system:** *Raspberry Pi OS (64-bit)* (the "Lite" version is enough if you do not need a desktop). **Storage:** your SD card.
   - ⚠️ Check it is the SD card (about 59 GB, "Removable") and **not your external data drive**. Everything on the chosen card is erased.
   - Existing partitions or "unallocated" space on the card do not matter: Imager rewrites the whole card and the Pi uses the full size on first start.
3. When asked "Use OS customisation?", choose **Edit settings**:
   - Hostname: `footscope`
   - Username and password: choose your own (write them down)
   - Wi-Fi: your clinic Wi-Fi (or leave empty if you will use a network cable or the Pi's own Wi-Fi)
   - Services tab: **Enable SSH** (password)
4. Write the card, put it in the Pi, plug in both cameras (blue USB 3 ports), the network cable if any, then power.

## 3. Install FootScope Lab on the Pi (once, needs internet)

From your Windows PC, open **PowerShell** and connect to the Pi (wait 2 minutes after power-on):

```
ssh yourname@footscope.local
```

Then on the Pi:

```
sudo apt-get install -y git
git clone -b claude/footscope-lab https://github.com/ZhadowValker/FootScope.git ~/FootScope
bash ~/FootScope/lab/raspberry-pi/install.sh
```

Add `--hotspot` at the end of the last line if the Pi should make its **own Wi-Fi** called "FootScope" (no clinic Wi-Fi needed; the password is shown at the end).

The installer:
1. installs the system parts and Python privately,
2. downloads the AI model (works offline afterwards),
3. keeps videos on a plugged-in USB drive if there is one, otherwise on the SD card,
4. makes FootScope start **by itself every time the Pi is switched on**,
5. runs a self-test and shows **the address and the PIN**, for example `http://192.168.1.50:8080`, PIN `482913`.

## 4. Place the cameras (once)

Same rules as with phones (from the research, OpenCap and Pose2Sim):

```
                 start line
                     |
                     |   patient walks TOWARD the cameras
                     v
                 stop line
      Camera A  ◣              ◢  Camera B
      (left)                      (right)
   each 30–40° off the walking line, 60–80° apart, 0.5–0.9 m high
```

- With a 4–6 m walkway the two cameras end up about 4–5 m apart, so they need **two mounts** (not one bar).
- The whole person (head to toes) must stay in both pictures for the whole walk.
- Then in FootScope: **Cameras** step → choose which camera is A (left) and B (right) → **Take board photos** with the printed board standing upright about 2 m in front of the cameras → remove the board.
- The camera set-up is **remembered**. For every next patient, FootScope skips straight to Record. Take new board photos only if a camera was moved.

## 5. Daily use

1. Switch on the Pi. Wait about 1 minute.
2. On a tablet/phone/laptop: open the address, type the PIN.
3. New walk test → patient code → **Cameras not moved – go to Record** → Record → Stop.
4. Results appear after a few minutes (see speed below). You can start the next patient while it works.

## 6. Speed

Finding body points is the slow part. Choose the AI model size in Settings:

| Model size | Use | Notes |
|---|---|---|
| full | Raspberry Pi 4B with 4–8 GB (installer default) | Good balance |
| lite | Raspberry Pi with 2 GB, or when results are needed fastest | Less exact |
| heavy | Laptop/PC | Most exact |

Measured by the automatic tests on an ARM64 Linux computer (same processor type as the Pi, but a faster server chip), for a typical walk of 2 cameras × 10 s × 30 fps = 600 frames:

| Model size | Measured (ARM64 server) | Raspberry Pi 4B (estimate, not yet measured) |
|---|---|---|
| lite | 0.03 s per frame → 0.3 min | roughly 1–3 min |
| full | 0.04 s per frame → 0.4 min | roughly 2–4 min |
| heavy | 0.11 s per frame → 1.1 min | roughly 5–10 min |

The Pi 4B numbers are estimates (a Pi 4B core is several times slower than the test server). Run `~/FootScope/lab/.venv/bin/python ~/FootScope/lab/scripts/speed.py` on your Pi to measure it.

**Faster option:** let the Pi only record, and process on a PC: on the PC, open FootScope Lab → **Add videos from files** with the two `.mkv` files from the Pi's data folder (`sessions/<test>/trials/walk-01/raw/`).

## 7. Problems?

| Problem | What to do |
|---|---|
| "0 cameras found" | Plug both cameras into the blue USB 3 ports, then Cameras → Look again. On the Pi: `~/FootScope/lab/.venv/bin/python -m footscope_lab.cli cameras` |
| A camera stops recording | Use the official power supply; try 1280×720 at 30 fps; avoid USB hubs without their own power. |
| Cannot open the address | Same Wi-Fi as the Pi? Try `http://footscope.local:8080`. Restart the Pi. |
| Forgot the PIN | On the Pi: `journalctl -u footscope-lab -n 30` shows it in the start-up message. |
| Videos are cut / jerky | Lower to 1280×720 or 640×480 in the Cameras step; make sure both cameras send MJPEG. |
