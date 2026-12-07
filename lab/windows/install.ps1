<#
  FootScope Lab installer for Windows 10/11.
  Double-click "Install FootScope Lab.bat" (next to this file). Needs internet once.
  What it does, step by step:
    1. Installs "uv" (a small tool that installs Python privately for FootScope Lab only).
    2. Installs Python 3.12 and FootScope Lab into this folder (.venv). Nothing else on the PC changes.
    3. If an NVIDIA (or other) graphics card is found, adds the faster "RTMPose" option.
    4. Downloads the AI model files so FootScope Lab works without internet afterwards.
    5. Asks where to keep videos and reports (choose an external drive if you like).
    6. Allows phones on the clinic Wi-Fi to reach FootScope Lab (Windows Firewall, asks for permission).
    7. Puts a "FootScope Lab" icon on the Desktop and runs a self-test.
#>
param(
  [string]$DataDir = "",
  [switch]$Quiet,            # no questions (used by the automatic tests)
  [switch]$SkipFirewall,
  [switch]$SkipShortcut,
  [switch]$NoGpu
)
$ErrorActionPreference = "Stop"
$Lab = Split-Path -Parent $PSScriptRoot           # ...\lab
Set-Location $Lab
function Say($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Fail($t) { Write-Host ""; Write-Host "PROBLEM: $t" -ForegroundColor Red; if (-not $Quiet) { Read-Host "Press Enter to close" }; exit 1 }

Write-Host "FootScope Lab - installer" -ForegroundColor Green
Write-Host "Install folder: $Lab"

# 1. uv
Say "1/7 Getting the Python installer tool (uv)"
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
  try { powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Host }
  catch { Fail "Could not download uv. Check the internet connection and try again." }
  $env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
  $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
  if (-not $uv) { Fail "uv was installed but cannot be found. Close this window and run the installer again." }
}

# 2. Python + FootScope Lab
Say "2/7 Installing Python 3.12 and FootScope Lab (this can take a few minutes)"
& $uv venv --allow-existing --python 3.12 .venv
if ($LASTEXITCODE -ne 0) { Fail "Could not set up Python." }
$py = Join-Path $Lab ".venv\Scripts\python.exe"
& $uv pip install --python $py -e "."
if ($LASTEXITCODE -ne 0) { Fail "Could not install FootScope Lab." }

# 3. Graphics card
Say "3/7 Looking for a graphics card"
$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
Write-Host ("Found: " + ($(if ($gpus.Count) { $gpus -join ", " } else { "none" })))
$backend = "mediapipe"
if (-not $NoGpu -and ($gpus -match "NVIDIA|AMD|Radeon|Arc")) {
  & $uv pip install --python $py "rtmlib>=0.0.13" "onnxruntime-directml>=1.17"
  if ($LASTEXITCODE -eq 0) {
    $backend = "rtmpose"      # better in our tests (toe points, more frames in 3D); uses the graphics card
    Write-Host "Graphics card found: using the RTMPose model (with toe points)."
  } else { Write-Host "The graphics-card option could not be added; FootScope Lab still works without it." -ForegroundColor Yellow }
}

# 4. Models
Say "4/7 Downloading the AI model files"
& $py -m footscope_lab.cli models
if ($backend -eq "rtmpose") { & $py -c "from rtmlib import BodyWithFeet; BodyWithFeet(mode='balanced', backend='onnxruntime', device='cpu'); print('RTMPose model files ready')" }
if ($LASTEXITCODE -ne 0) { Fail "Could not download the model files. Check the internet connection." }

# 5. Data folder
Say "5/7 Choosing where to keep videos and reports"
if (-not $DataDir) {
  # suggest the non-system drive with the most free space (often an external drive)
  $drives = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=2 OR DriveType=3" | Where-Object { $_.DeviceID -ne $env:SystemDrive } | Sort-Object FreeSpace -Descending
  $suggest = if ($drives) { Join-Path ($drives[0].DeviceID + "\") "FootScopeData" } else { Join-Path $env:USERPROFILE "FootScopeData" }
  if ($Quiet) { $DataDir = $suggest } else {
    Write-Host "Suggested: $suggest"
    $ans = Read-Host "Press Enter to use it, or type another folder (for example E:\FootScopeData)"
    $DataDir = if ($ans.Trim()) { $ans.Trim() } else { $suggest }
  }
}
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
$cfg = Join-Path $env:APPDATA "FootScopeLab"
New-Item -ItemType Directory -Force -Path $cfg | Out-Null
$settingsFile = Join-Path $cfg "settings.json"
$settings = @{ data_dir = $DataDir; board = "A3"; backend = $backend; voice = $true; look = "clinic"; beep_volume = 0.8; show_experimental = $false; clinic_name = "" }
if (Test-Path $settingsFile) { try { $old = Get-Content $settingsFile -Raw | ConvertFrom-Json; $old.data_dir = $DataDir; $old.backend = $backend; $settings = $old } catch {} }
$settings | ConvertTo-Json | Set-Content -Encoding UTF8 $settingsFile
Write-Host "Data folder: $DataDir"

# 6. Firewall (phones reach the PC on ports 8443 and 8088)
if (-not $SkipFirewall) {
  Say "6/7 Allowing phones on the Wi-Fi to connect (Windows will ask for permission)"
  $cmd = 'netsh advfirewall firewall delete rule name="FootScope Lab" >nul 2>&1 & netsh advfirewall firewall add rule name="FootScope Lab" dir=in action=allow protocol=TCP localport=8443,8088 profile=private,domain,public'
  try { Start-Process cmd.exe -ArgumentList "/c $cmd" -Verb RunAs -Wait -WindowStyle Hidden }
  catch { Write-Host "Firewall not changed. If phones cannot connect, run this installer again and allow the permission." -ForegroundColor Yellow }
}

# 7. Shortcut + self-test
Say "7/7 Desktop shortcut and self-test"
$start = Join-Path $PSScriptRoot "Start FootScope Lab.bat"
if (-not $SkipShortcut) {
  $ws = New-Object -ComObject WScript.Shell
  $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "FootScope Lab.lnk"))
  $lnk.TargetPath = $start; $lnk.WorkingDirectory = $Lab; $lnk.Description = "FootScope Lab - 2-phone walking lab"
  $lnk.Save()
}
& $py -m footscope_lab.cli selftest
if ($LASTEXITCODE -ne 0) { Fail "The self-test found a problem (see above)." }
Write-Host ""
Write-Host "FootScope Lab is installed. Double-click 'FootScope Lab' on the Desktop to start." -ForegroundColor Green
if (-not $Quiet) { Read-Host "Press Enter to close" }
