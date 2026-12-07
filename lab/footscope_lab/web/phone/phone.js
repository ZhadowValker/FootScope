/* FootScope Lab – phone camera page.
   States (server is the source of truth for commands): join -> role -> place -> board -> ready -> recording -> uploading -> done */
"use strict";
{
  const $ = (s) => document.querySelector(s);
  const main = $("#main");
  const params = new URLSearchParams(location.search);
  const code = params.get("s") || "";
  const store = {
    get: (k) => { try { return JSON.parse(localStorage.getItem("fs-" + k)); } catch (e) { return null; } },
    set: (k, v) => { try { localStorage.setItem("fs-" + k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
  };
  const S = { device: store.get("device"), token: null, role: null, state: "join", seq: null, stream: null, rec: null,
              chunks: [], trial: null, blob: null, ext: ".mp4", recStart: 0, battery: null, charging: null, level: null,
              boardOk: false, beep: null, lastOk: Date.now(), busy: false };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path, body, opts = {}) {
    const r = await fetch("/api/phone/" + path, { method: opts.method || "POST", headers: opts.headers || { "Content-Type": "application/json" },
      body: body instanceof Blob || body instanceof ArrayBuffer ? body : JSON.stringify(body || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.detail || "Error " + r.status); e.status = r.status; e.body = j; throw e; }
    return j;
  }
  const q = () => `device_id=${encodeURIComponent(S.device)}&token=${encodeURIComponent(S.token)}`;

  // ------------------------------------------------------------ screens
  function screen(html) { main.innerHTML = html; }
  function stage(extra = "") {
    return `<div class="stage"><video id="v" playsinline muted autoplay></video>
      <div class="guide" style="top:8%"></div><div class="guide" style="bottom:7%"></div>
      <div class="chips" id="chips"></div>${extra}</div>`;
  }
  function attachVideo() { const v = $("#v"); if (v && S.stream) { v.srcObject = S.stream; v.play().catch(() => {}); } }

  function showJoin(msg) {
    S.state = "join";
    screen(`<h1>Allow the camera and microphone</h1>
      <p>FootScope needs the camera to film the walk and the microphone to hear the start beep. Videos go only to the clinic computer.</p>
      ${msg ? `<p class="err" role="alert">${esc(msg)}</p>` : ""}
      <button class="btn primary big" id="allow">Allow camera and microphone</button>
      <p class="help">Tip: set the screen to stay on during the test (Settings &gt; Display &gt; Screen timeout / Auto-Lock).</p>`);
    $("#allow").onclick = startCamera;
  }

  function showRole(taken = {}) {
    S.state = "role";
    const tile = (r, title, sub) => `<button class="tile" data-r="${r}" ${taken[r] ? "disabled" : ""}><span class="badge">${r}</span>
      <span><b>${title}</b><br><span class="mute">${sub}</span>${taken[r] ? `<br><span class="chip">Already used</span>` : ""}</span></button>`;
    screen(`<h1>Which camera is this phone?</h1>
      <div class="tiles">${tile("A", "Camera A – left phone", "The phone on the left, when you stand behind the phones and look down the walkway")}
      ${tile("B", "Camera B – right phone", "The phone on the right, when you stand behind the phones and look down the walkway")}</div>`);
    main.querySelectorAll(".tile").forEach((b) => (b.onclick = () => chooseRole(b.dataset.r)));
  }

  function showPlace() {
    S.state = "place";
    screen(`<h1>Place the phone</h1>${stage()}
      <ol><li>Stand the phone <b>upright</b> on a tripod or books, about <b>knee to hip height</b> (0.5–0.9 m). Do not hold it.</li>
      <li>Put it <b>in front of the walkway</b>, about 30–40° to the ${S.role === "A" ? "left" : "right"} of the walking line (as seen from behind the phones), 4–6 m from the start.</li>
      <li>The patient must stay <b>head to toes</b> in the picture from the start line to the stop line.</li></ol>
      <button class="btn primary big" id="placed">Phone is in place</button>`);
    attachVideo();
    $("#placed").onclick = () => {
      if (S.level !== null && Math.abs(S.level) > 8 && !$("#placed").dataset.warned) {
        $("#placed").dataset.warned = 1; toast("The phone is tilted. Straighten it, or tap again to continue anyway."); return;
      }
      showBoard();
    };
  }

  function showBoard(result) {
    S.state = "board";
    const r = result || {};
    screen(`<h1>Board photo</h1>${stage()}
      ${r.ok ? `<p><span class="chip ok">Board found</span> ${esc(r.text || "")}</p><p>Keep this phone exactly where it is until the end of the test.</p>`
             : r.text ? `<p><span class="chip bad">Board not found</span> ${esc(r.text)}</p>` : ""}
      <p>${r.ok ? "" : "Stand the printed board upright on the floor about 2 m in front of the phones, facing between them. Then press <b>Take board photos</b> on the computer – or tap the button below."}</p>
      <button class="btn ${r.ok ? "" : "primary"} big" id="snap">${r.ok ? "Take board photo again" : "Take board photo now"}</button>
      ${r.ok ? `<button class="btn primary big" id="ready">Continue</button>` : ""}`);
    attachVideo();
    $("#snap").onclick = boardPhoto;
    if (r.ok) { $("#ready").onclick = showReady; setTimeout(() => { if (S.state === "board") showReady(); }, 2500); }
  }

  function showReady() {
    S.state = "ready";
    screen(`<h1>Ready</h1>${stage()}
      <p>Waiting for the Record button on the computer.</p>
      <button class="btn rec big" id="recme">Record (starts all phones)</button>
      <button class="btn ghost" id="redo">Redo board photo</button>`);
    attachVideo();
    $("#recme").onclick = () => api("request", { device: S.device, token: S.token, cmd: "record" }).catch((e) => toast(e.message));
    $("#redo").onclick = () => showBoard();
  }

  function showRecording() {
    document.body.classList.add("recording");
    screen(`<p><span class="chip rec">Recording</span> <span class="timer" id="timer">0:00</span></p>
      ${stage('<div class="dont">Do not touch this phone.</div>')}
      <p id="beepmsg" class="mute">Listening for the start beep…</p>
      <button class="btn big hold" id="stop"><i></i>Hold to stop</button>`);
    attachVideo();
    const b = $("#stop");
    let t = null, start = 0;
    const fill = () => { const f = Math.min(1, (Date.now() - start) / 1000); b.firstChild.style.width = f * 100 + "%";
      if (f >= 1) { clearInterval(t); api("request", { device: S.device, token: S.token, cmd: "stop" }).catch(() => stopRecording()); } };
    b.onpointerdown = () => { start = Date.now(); t = setInterval(fill, 50); };
    const cancel = () => { clearInterval(t); b.firstChild.style.width = "0"; };
    b.onpointerup = cancel; b.onpointerleave = cancel;
  }

  function showUploading(pct, text) {
    S.state = "uploading";
    screen(`<h1>Sending the video to the computer</h1>
      <div class="bar"><i style="width:${pct || 0}%"></i></div><p>${esc(text || "")}</p>
      <p class="mute">Keep this page open and the phone near the Wi-Fi.</p><div id="upbtns"></div>`);
  }

  function showDone() {
    S.state = "done";
    document.body.classList.remove("recording");
    screen(`<div class="tick" aria-hidden="true">✓</div><h1>Video sent</h1>
      <p>The computer has the video. Leave the phone where it is for the next walk.</p><p class="mute" id="auto"></p>`);
    let n = 5;
    const it = setInterval(() => { n -= 1; const a = $("#auto"); if (a) a.textContent = `Back to ready in ${n} s`;
      if (n <= 0 || S.state !== "done") { clearInterval(it); if (S.state === "done") showReady(); } }, 1000);
  }

  function toast(msg) {
    const d = document.createElement("div");
    d.className = "card"; d.setAttribute("role", "status");
    d.style.cssText = "position:fixed;left:12px;right:12px;bottom:16px;z-index:10";
    d.textContent = msg; document.body.appendChild(d); setTimeout(() => d.remove(), 4500);
  }

  // ------------------------------------------------------------ camera, join, role
  async function startCamera() {
    screen(`<p>Starting camera…</p>`);
    try {
      if (!window.isSecureContext) throw Object.assign(new Error("not secure"), { name: "SecurityError" });
      if (!window.MediaRecorder) { showJoin("This phone's browser cannot record here. Use the phone's own camera app and add the video on the computer instead."); return; }
      S.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 60 } },
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      try { if (window.DeviceOrientationEvent && DeviceOrientationEvent.requestPermission) await DeviceOrientationEvent.requestPermission(); } catch (e) { /* optional */ }
      try { await navigator.wakeLock.request("screen"); } catch (e) { /* optional */ }
      window.addEventListener("deviceorientation", (e) => { if (e.beta !== null && e.gamma !== null) S.level = Math.round(e.gamma); });
      if (navigator.getBattery) navigator.getBattery().then((b) => { const u = () => { S.battery = Math.round(b.level * 100); S.charging = b.charging; }; u(); b.onlevelchange = u; b.onchargingchange = u; });
      await join();
    } catch (e) {
      const denied = e.name === "NotAllowedError" || e.name === "SecurityError";
      showJoin(denied ? "The camera is blocked. Allow the camera and microphone for this page in the browser settings, then tap the button again."
                      : e.name === "NotReadableError" ? "Another app is using the camera. Close it and try again." : e.message);
    }
  }

  async function join() {
    const r = await api("join", { code, device: S.device, ua: navigator.userAgent }).catch((e) => { showJoin(e.message); throw e; });
    S.device = r.device; S.token = r.token; store.set("device", r.device);
    $("#roleName").textContent = "Patient " + r.subject;
    if (r.role) { setRole(r.role); showPlace(); } else showRole();
    loop();
  }

  function setRole(r) { S.role = r; $("#roleBadge").textContent = r; $("#roleName").textContent = "Camera " + r; }

  async function chooseRole(r) {
    try { await api("role", { device: S.device, token: S.token, role: r }); setRole(r); showPlace(); }
    catch (e) { toast(e.message); if (e.status === 409) showRole({ [r]: true }); }
  }

  // ------------------------------------------------------------ status loop + commands
  function settings() { const t = S.stream && S.stream.getVideoTracks()[0]; return t ? t.getSettings() : {}; }
  async function loop() {
    for (;;) {
      try {
        const st = settings();
        const r = await api("status", { device: S.device, token: S.token, state: S.state, battery: S.battery, charging: S.charging,
          level_deg: S.level, beep: S.beep, w: st.width, h: st.height, fps: st.frameRate, rec_trial: S.trial,
          rec_started: S.recStart || null, board: S.boardOk ? "ok" : null, model: navigator.userAgent.slice(0, 80) });
        S.lastOk = Date.now(); $("#offline").hidden = true;
        const c = $("#conn"); c.className = "chip ok"; c.textContent = "Connected";
        if (r.command && r.command.seq !== S.seq) {
          const first = S.seq === null; S.seq = r.command.seq;
          if (!first || Date.now() / 1000 - r.command.at < 5) await onCommand(r.command);
        }
      } catch (e) {
        const c = $("#conn"); c.className = "chip bad"; c.textContent = "Not connected";
        if (e.status === 401) { showJoin("This code has ended. Scan the new code on the computer screen."); return; }
        if (Date.now() - S.lastOk > 6000 && S.state !== "recording") $("#offline").hidden = false;
      }
      await new Promise((res) => setTimeout(res, 700));
    }
  }
  $("#retry").onclick = () => { S.lastOk = Date.now(); $("#offline").hidden = true; };

  async function onCommand(c) {
    if (!S.role) return;
    if (c.cmd === "beep_test") listenForBeep(4000);
    else if (c.cmd === "board_photo" && ["place", "board", "ready"].includes(S.state)) { if (S.state === "place") showBoard(); await boardPhoto(); }
    else if (c.cmd === "record" && S.state !== "recording") startRecording(c.trial);
    else if (c.cmd === "stop" && S.state === "recording") setTimeout(stopRecording, 1000);   // after the end beep
  }

  // ------------------------------------------------------------ preview + board photo
  function grab(maxW, quality) {
    const v = $("#v") || Object.assign(document.createElement("video"), { srcObject: S.stream, muted: true });
    const st = settings();
    const w = v.videoWidth || st.width, h = v.videoHeight || st.height;
    if (!w || !h) return Promise.resolve(null);
    const k = maxW ? Math.min(1, maxW / Math.max(w, h)) : 1;
    const c = document.createElement("canvas"); c.width = Math.round(w * k); c.height = Math.round(h * k);
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    return new Promise((res) => c.toBlob(res, "image/jpeg", quality));
  }
  setInterval(async () => {
    if (!S.token || !["place", "board", "ready"].includes(S.state) || document.hidden) return;
    const b = await grab(360, 0.6);
    if (b) fetch(`/api/phone/preview?${q()}`, { method: "POST", body: b }).catch(() => {});
  }, 1500);

  async function boardPhoto() {
    if (S.busy) return; S.busy = true;
    try {
      const b = await grab(0, 0.92);           // full video resolution: the same picture the video will have
      if (!b) throw new Error("The camera is not ready yet.");
      screen(`<p>Photo taken. Checking…</p>`);
      const r = await api(`board?${q()}`, b, { headers: { "Content-Type": "image/jpeg" } });
      S.boardOk = !!r.ok; if (navigator.vibrate) navigator.vibrate(50);
      showBoard(r);
    } catch (e) { showBoard({ ok: false, text: e.message }); }
    finally { S.busy = false; }
  }

  // ------------------------------------------------------------ beep check (2-6 kHz energy)
  function listenForBeep(ms) {
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      const src = ac.createMediaStreamSource(S.stream);
      const an = ac.createAnalyser(); an.fftSize = 2048; src.connect(an);
      const data = new Float32Array(an.frequencyBinCount);
      const lo = Math.floor(2000 / (ac.sampleRate / 2) * data.length), hi = Math.ceil(6000 / (ac.sampleRate / 2) * data.length);
      let base = null, heard = false; const t0 = Date.now();
      const tick = () => {
        an.getFloatFrequencyData(data);
        let band = 0; for (let i = lo; i < hi; i++) band += data[i]; band /= (hi - lo);
        if (base === null) base = band; else base = Math.min(base, band);
        if (band - base > 18) heard = true;
        if (Date.now() - t0 < ms && !heard) requestAnimationFrame(tick);
        else { S.beep = heard; ac.close(); const m = $("#beepmsg"); if (m) m.textContent = heard ? "Beep heard" : "Beep not heard – the videos will be lined up by movement."; }
      };
      tick();
    } catch (e) { S.beep = null; }
  }

  // ------------------------------------------------------------ recording + upload
  function pickType() {
    const types = ["video/mp4;codecs=avc1.42E01E,mp4a.40.2", "video/mp4", "video/webm;codecs=vp8,opus", "video/webm;codecs=vp9,opus", "video/webm"];
    for (const t of types) if (MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) return t;
    return "";
  }
  function startRecording(trial) {
    S.trial = trial; S.chunks = []; S.blob = null;
    const type = pickType();
    S.ext = type.includes("webm") ? ".webm" : ".mp4";
    const rec = new MediaRecorder(S.stream, { mimeType: type || undefined, videoBitsPerSecond: 8000000, audioBitsPerSecond: 128000 });
    rec.ondataavailable = (e) => { if (e.data && e.data.size) S.chunks.push(e.data); };
    rec.onstop = () => { S.blob = new Blob(S.chunks, { type: rec.mimeType || type || "video/mp4" }); upload(); };
    rec.start(1000);
    S.rec = rec; S.recStart = Date.now() / 1000; S.state = "recording";
    if (navigator.vibrate) navigator.vibrate(200);
    showRecording();
    listenForBeep(6000);
    const t0 = Date.now();
    const it = setInterval(() => {
      if (S.state !== "recording") { clearInterval(it); return; }
      const s = Math.floor((Date.now() - t0) / 1000); const el = $("#timer"); if (el) el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
      if (s >= 120) stopRecording();
    }, 250);
  }
  function stopRecording() {
    if (!S.rec || S.rec.state === "inactive") return;
    S.state = "uploading"; document.body.classList.remove("recording");
    if (navigator.vibrate) navigator.vibrate(200);
    showUploading(0, "Preparing the video…");
    S.rec.stop();
  }
  async function sha256(blob) {
    try { const h = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
      return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join(""); } catch (e) { return ""; }
  }
  async function upload() {
    const blob = S.blob, trial = S.trial, CH = 1 << 20;
    const base = `${q()}&trial=${encodeURIComponent(trial)}&ext=${S.ext}`;
    let tries = 0;
    for (;;) {
      try {
        let off = (await (await fetch(`/api/phone/upload?${base}`)).json()).size || 0;
        const t0 = Date.now();
        while (off < blob.size) {
          const r = await fetch(`/api/phone/upload?${base}&offset=${off}`, { method: "PUT", body: blob.slice(off, off + CH) });
          const j = await r.json().catch(() => ({}));
          if (r.status === 409) { off = j.size; continue; }
          if (!r.ok) throw new Error(j.detail || "upload failed");
          off = j.size;
          const pct = Math.round(off / blob.size * 100), rate = off / Math.max(1, Date.now() - t0) * 1000;
          showUploading(pct, `${pct}% · ${(off / 1e6).toFixed(1)} of ${(blob.size / 1e6).toFixed(1)} MB · about ${Math.ceil((blob.size - off) / Math.max(rate, 1))} s left`);
        }
        showUploading(100, "Checking the video…");
        await api(`upload/done?${base}`, { sha256: await sha256(blob) });
        S.trial = null; showDone(); return;
      } catch (e) {
        tries += 1;
        showUploading(0, tries < 6 ? "Sending paused – waiting for Wi-Fi…" : "Could not send the video.");
        if (tries >= 6) {
          $("#upbtns").innerHTML = `<button class="btn primary big" id="again">Try again</button>
            <a class="btn ghost" id="save" download="footscope-${esc(trial)}-camera-${esc(S.role)}${S.ext}">Save video to this phone</a>`;
          $("#save").href = URL.createObjectURL(blob);
          await new Promise((res) => ($("#again").onclick = res)); tries = 0;
        } else await new Promise((res) => setTimeout(res, 2000 * tries));
      }
    }
  }

  window.addEventListener("pagehide", () => { if (S.rec && S.rec.state === "recording") S.rec.stop(); });
  if (!code) showJoin("Scan the code shown on the computer to connect this phone."); else showJoin();
}
