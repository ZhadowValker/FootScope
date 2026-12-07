#!/usr/bin/env bash
# FootScope Lab "camera box" installer for Raspberry Pi 4B (or 5).
# Needs: Raspberry Pi OS 64-bit (Bookworm or newer), internet once.
# Run:   bash ~/FootScope/lab/raspberry-pi/install.sh            (add --hotspot to make the Pi its own Wi-Fi)
# What it does:
#   1. installs the system parts it needs (ffmpeg, graphics libraries, camera tools)
#   2. installs Python 3.11 + FootScope Lab privately in lab/.venv
#   3. downloads the AI model files (works offline afterwards)
#   4. chooses where to keep videos (an external USB drive if one is plugged in)
#   5. makes FootScope Lab start by itself whenever the Pi is switched on
#   6. optional: turns the Pi into its own Wi-Fi network "FootScope" (no clinic Wi-Fi needed)
#   7. runs a self-test and shows the address and PIN for your tablet / phone / laptop
set -euo pipefail
HOTSPOT=0
for a in "$@"; do [ "$a" = "--hotspot" ] && HOTSPOT=1; done
LAB="$(cd "$(dirname "$0")/.." && pwd)"
say() { printf '\n\033[1;36m==> %s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31mPROBLEM: %s\033[0m\n' "$1"; exit 1; }

[ "$(uname -m)" = "aarch64" ] || fail "This needs Raspberry Pi OS 64-bit. Re-flash the SD card with 'Raspberry Pi OS (64-bit)' in Raspberry Pi Imager."
MEM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
echo "FootScope Lab camera box installer – $(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo 'Linux ARM computer'), ${MEM_MB} MB memory"

say "1/7 Installing system parts (ffmpeg, graphics libraries, camera tools)"
sudo apt-get update -y
sudo apt-get install -y ffmpeg libegl1 libgles2 v4l-utils curl ca-certificates
sudo usermod -aG video "$USER" || true

say "2/7 Installing Python and FootScope Lab (about 5-10 minutes on a Pi 4)"
if ! command -v uv >/dev/null 2>&1; then curl -LsSf https://astral.sh/uv/install.sh | sh; fi
export PATH="$HOME/.local/bin:$PATH"
cd "$LAB"
uv venv --allow-existing --python 3.11 .venv
uv pip install --python .venv/bin/python -e .
PY="$LAB/.venv/bin/python"

say "3/7 Downloading the AI model files"
"$PY" -m footscope_lab.cli models

say "4/7 Choosing where to keep videos and reports"
DATA="$HOME/FootScopeData"
EXT=$(lsblk -nrpo MOUNTPOINT,RM,TRAN 2>/dev/null | awk '$3=="usb" && $1 ~ /^\/media\// {print $1; exit}')
if [ -n "${EXT:-}" ]; then DATA="$EXT/FootScopeData"; echo "External USB drive found: $EXT"; fi
mkdir -p "$DATA"
VARIANT=full; [ "$MEM_MB" -lt 1800 ] && VARIANT=lite
PIN=$("$PY" - "$DATA" "$VARIANT" <<'PYEOF'
import secrets, sys
from footscope_lab import store
s = store.load_settings()
s["data_dir"], s["model_variant"] = sys.argv[1], sys.argv[2]
s["box_pin"] = s.get("box_pin") or f"{secrets.randbelow(900000) + 100000}"
store.save_settings(s)
print(s["box_pin"])
PYEOF
)
echo "Data folder: $DATA   AI model size: $VARIANT"

say "5/7 Starting FootScope Lab automatically when the Pi switches on"
sudo tee /etc/systemd/system/footscope-lab.service >/dev/null <<UNIT
[Unit]
Description=FootScope Lab camera box
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$LAB
ExecStart=$PY -m footscope_lab.cli serve --box --no-browser
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable footscope-lab.service

if [ "$HOTSPOT" = 1 ]; then
  say "6/7 Making the Pi its own Wi-Fi network"
  WPASS=$(tr -dc 'a-km-z2-9' </dev/urandom | head -c 10)
  sudo nmcli connection delete FootScope >/dev/null 2>&1 || true
  sudo nmcli connection add type wifi ifname wlan0 con-name FootScope autoconnect yes ssid FootScope \
    802-11-wireless.mode ap 802-11-wireless.band bg ipv4.method shared ipv4.addresses 10.42.0.1/24 \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$WPASS"
  sudo nmcli connection up FootScope || true
  echo "Wi-Fi name: FootScope   password: $WPASS   (write this down)"
  ADDR=10.42.0.1
else
  say "6/7 Using the existing Wi-Fi / network cable"
  ADDR=$(hostname -I | awk '{print $1}')
fi

say "7/7 Self-test"
"$PY" -m footscope_lab.cli selftest || fail "The self-test found a problem (see above)."
"$PY" -m footscope_lab.cli cameras || true
sudo systemctl restart footscope-lab.service
printf '\n\033[1;32mFootScope Lab camera box is ready.\033[0m\n'
echo "On a tablet, phone or laptop on the same Wi-Fi, open:  http://$ADDR:8080   (or http://$(hostname).local:8080)"
echo "PIN: $PIN"
echo "It starts by itself every time the Pi is switched on."
