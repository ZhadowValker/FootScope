/* FootScope Lab – PC screen. Plain JavaScript, no build step, works offline. */
"use strict";
{
  const $ = (s, r = document) => r.querySelector(s);
  const main = $("#main"), side = $("#side");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const G = { settings: null, status: null, timers: [], ac: null, live: null };

  // ------------------------------------------------------------------ helpers
  async function api(path, opts = {}) {
    const r = await fetch("/api" + path, { headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}, ...opts,
      body: opts.body && !(opts.body instanceof FormData) && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || "Cannot reach FootScope Lab. Is the black FootScope window still open?");
    return j;
  }
  function toast(msg, kind = "") {
    const d = document.createElement("div"); d.className = "card " + kind; d.textContent = msg;
    $("#toasts").appendChild(d); setTimeout(() => d.remove(), 6000);
  }
  function every(ms, fn) { const id = setInterval(fn, ms); G.timers.push(id); fn(); return id; }
  function clearTimers() { G.timers.forEach(clearInterval); G.timers = []; }
  const fmt = (v, unit) => {
    if (v === null || v === undefined) return "–";
    if (unit === "m") return (v * 100).toFixed(1) + " cm";
    if (unit === "°") return v.toFixed(1) + "°";
    if (unit === "m/s") return v.toFixed(2) + " m/s";
    if (unit === "s") return v.toFixed(2) + " s";
    if (unit === "steps/min") return v.toFixed(0) + " /min";
    if (unit && unit.startsWith("%")) return v.toFixed(1) + " %";
    if (unit === "% of steps") return v.toFixed(0) + " %";
    return v.toFixed(1) + " " + unit;
  };
  const STATUS = { typical: "In the typical range", below: "Below the typical range", above: "Above the typical range", unknown: "No typical range" };
  function speak(text) {
    if (!G.settings || !G.settings.voice || !("speechSynthesis" in window)) return;
    try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.rate = 0.9; speechSynthesis.speak(u); } catch (e) { /* no voice */ }
  }
  // The sync chirp: same as the engine looks for (2 -> 6 kHz, 0.3 s, smooth start and end).
  function chirp() {
    if (!G.ac) G.ac = new (window.AudioContext || window.webkitAudioContext)();
    const ac = G.ac, rate = ac.sampleRate, n = Math.round(0.3 * rate), buf = ac.createBuffer(1, n, rate), d = buf.getChannelData(0);
    const f0 = 2000, f1 = 6000, T = 0.3, vol = G.settings ? G.settings.beep_volume : 0.8;
    for (let i = 0; i < n; i++) { const t = i / rate; const w = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1));
      d[i] = vol * w * Math.sin(2 * Math.PI * (f0 * t + (f1 - f0) * t * t / (2 * T))); }
    const s = ac.createBufferSource(); s.buffer = buf; s.connect(ac.destination); s.start();
    return new Promise((res) => setTimeout(res, 350));
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ------------------------------------------------------------------ layout pieces
  function stepper(sid, cur, s) {
    const steps = [["patient", "Patient"], ["phones", "Phones"], ["board", "Board"], ["record", "Record"], ["results", "Results"]];
    const done = { patient: true, phones: !!(s && s.calibration && s.calibration.state !== "none") || !!(s && s.trials && s.trials.length), board: s && s.calibration && s.calibration.state === "ok",
                   record: s && s.trials && s.trials.length > 0, results: false };
    const el = $("#stepper"); el.hidden = false;
    el.innerHTML = steps.map(([k, n], i) => `<a href="#/t/${esc(sid)}/${k}" ${k === cur ? 'aria-current="step"' : ""} class="${done[k] && k !== cur ? "done" : ""}"><i>${done[k] && k !== cur ? "✓" : i + 1}</i>${n}</a>`).join("");
  }
  function setWho(s) { $("#who").textContent = s ? `Patient ${s.subject_code}${s.age ? " · " + s.age + " years" : ""}` : ""; }

  function camCards(sid, live, opts = {}) {
    side.hidden = false; document.querySelector(".shell").classList.add("with-side");
    const phones = (live && live.phones) || [];
    const card = (role) => {
      const p = phones.filter((x) => x.role === role).sort((a, b) => (b.connected - a.connected))[0];
      const chips = [];
      if (!p) chips.push('<span class="chip">Waiting for phone</span>');
      else {
        chips.push(p.connected ? '<span class="chip ok">Connected</span>' : '<span class="chip bad">Not connected</span>');
        if (p.battery != null) chips.push(`<span class="chip ${p.battery <= 15 ? "bad" : p.battery <= 30 ? "warn" : "ok"}">${p.charging ? "Charging" : "Battery"} ${p.battery}%</span>`);
        if (p.board === "ok") chips.push('<span class="chip ok">Board photo OK</span>');
        else if (p.board === "bad") chips.push('<span class="chip bad">Board not found</span>');
        if (p.beep === true) chips.push('<span class="chip ok">Beep heard</span>'); else if (p.beep === false) chips.push('<span class="chip warn">Beep not heard</span>');
        if (p.state === "recording") chips.push('<span class="chip rec">Recording</span>');
        if (p.state === "uploading") chips.push('<span class="chip info">Sending video</span>');
        if (p.state === "done") chips.push('<span class="chip ok">Video received</span>');
        if (p.fps) chips.push(`<span class="chip ${p.fps < 50 ? "warn" : ""}">${Math.round(p.fps)} fps</span>`);
      }
      const help = p && p.board_text && p.board !== "ok" ? `<p class="help">${esc(p.board_text)}</p>` : "";
      return `<div class="card camcard"><div class="head"><span class="badge">${role}</span>Camera ${role}</div>
        <div class="pv" ${G.status && G.status.box ? 'style="aspect-ratio:16/9"' : ""}>${p && p.connected ? `<img alt="Live picture from camera ${role}" src="/api/sessions/${esc(sid)}/preview/${role}?t=${Date.now()}" onerror="this.replaceWith(document.createTextNode('No picture yet'))">` : "Scan the code with this phone"}</div>
        <div class="chips">${chips.join("")}</div>${help}${p && p.error ? `<p class="err">${esc(p.error)}</p>` : ""}</div>`;
    };
    side.innerHTML = card("A") + card("B") + (opts.extra || "");
  }
  function noSide() { side.hidden = true; side.innerHTML = ""; document.querySelector(".shell").classList.remove("with-side"); }

  // ------------------------------------------------------------------ screens
  async function home() {
    $("#stepper").hidden = true; noSide(); setWho(null);
    const [{ sessions }, st] = await Promise.all([api("/sessions"), api("/status")]);
    G.status = st;
    const dataWarn = st.data.ok ? "" : `<div class="card" style="border-color:var(--bad)"><b class="err">The data folder cannot be used: ${esc(st.data.path)}</b>
      <p>If it is on an external drive, plug the drive in. Or choose another folder in <a href="#/settings">Settings</a>.</p></div>`;
    const rows = sessions.map((s) => {
      const t = s.trials || [], last = t[t.length - 1];
      const stt = !last ? '<span class="chip">Not finished</span>' : last.state === "done" ? '<span class="chip ok">Report ready</span>'
        : last.state === "failed" ? '<span class="chip warn">Needs attention</span>' : `<span class="chip info">${esc(last.state)}</span>`;
      return `<tr class="link" tabindex="0" data-href="#/t/${esc(s.id)}/${last && last.state === "done" ? "results" : "phones"}">
        <td><b>${esc(s.subject_code)}</b></td><td>${esc(s.age ?? "")}</td><td>${esc(s.created)}</td><td>${t.length}</td><td>${stt}</td></tr>`;
    }).join("");
    main.innerHTML = `${dataWarn}<div class="row" style="align-items:flex-end"><h1 style="flex:2">Patients</h1>
      <div style="flex:0"><a class="btn primary" href="#/new" style="min-height:56px">Start a new walk test</a></div></div>
      ${sessions.length ? `<label for="q">Find a patient</label><input id="q" placeholder="Patient code">
      <table aria-label="Walk tests"><thead><tr><th>Patient</th><th>Age</th><th>Started</th><th>Walks</th><th>Status</th></tr></thead><tbody id="rows">${rows}</tbody></table>`
      : `<div class="card empty"><h2>No patients yet</h2><p>Press "Start a new walk test" to add your first patient.</p>
         <p class="mute">First time? Print the board in <a href="#/settings">Settings</a> and read <a href="#/help">Help: how to place the phones</a>.</p></div>`}`;
    main.querySelectorAll("tr.link").forEach((tr) => { tr.onclick = () => (location.hash = tr.dataset.href); tr.onkeydown = (e) => { if (e.key === "Enter") location.hash = tr.dataset.href; }; });
    const q = $("#q"); if (q) q.oninput = () => { const v = q.value.toLowerCase(); main.querySelectorAll("#rows tr").forEach((tr) => (tr.hidden = !tr.textContent.toLowerCase().includes(v))); };
  }

  function patientForm(s = {}) {
    return `<div class="grid2"><form id="pf" class="card" novalidate>
      <div id="errs" role="alert"></div>
      <label for="code">Patient code</label><input id="code" value="${esc(s.subject_code || "")}" autocomplete="off" placeholder="e.g. clinic number or initials">
      <p class="help">A code instead of the full name keeps the patient private. Leave out names if you can.</p>
      <div class="row"><div><label for="age">Age (years)</label><input id="age" type="number" inputmode="numeric" min="1" max="110" value="${esc(s.age ?? "")}"></div>
      <div><label for="sex">Sex (optional)</label><select id="sex"><option value="">Prefer not to say</option><option ${s.sex === "female" ? "selected" : ""} value="female">Female</option><option ${s.sex === "male" ? "selected" : ""} value="male">Male</option></select></div>
      <div><label for="height">Height (cm)</label><input id="height" type="number" inputmode="decimal" min="50" max="230" value="${esc(s.height_cm ?? "")}"></div></div>
      <div class="row"><div><label for="aid">Walking aid during the test</label><select id="aid">${["None", "Stick", "Crutches", "Frame", "Other"].map((x) => `<option ${s.walking_aid === x ? "selected" : ""}>${x}</option>`).join("")}</select></div>
      <div><label for="feet">Feet during the test</label><select id="feet">${["Barefoot (best)", "Socks", "Shoes"].map((x) => `<option ${s.shoes === x ? "selected" : ""}>${x}</option>`).join("")}</select></div></div>
      <label for="belt">Treadmill speed (m/s) – only if walking on a treadmill</label><input id="belt" type="number" step="0.05" min="0" max="3" value="${esc(s.belt_speed ?? "")}">
      <label for="notes">Notes (optional)</label><textarea id="notes" rows="2">${esc(s.notes || "")}</textarea>
      <label style="display:flex;gap:10px;align-items:center;font-weight:600"><input id="consent" type="checkbox" style="width:24px;min-height:24px" ${s.consent ? "checked" : ""}>
        The patient agrees to be filmed. Videos stay on this computer.</label>
      <div class="actions"><a class="btn ghost" href="#/home">Cancel</a><button class="btn primary" type="submit">Continue to phones</button></div></form>
      <div class="card"><h2>What you need</h2><ul class="steps"><li>Two phones, charged</li><li>The same Wi-Fi for the phones and this computer</li>
      <li>The printed board (Settings &gt; Print the board)</li><li>A clear walkway of about 6 m (metres)</li><li>Patient in shorts, barefoot if possible</li></ul></div></div>`;
  }
  function readPatient() {
    const v = (id) => $("#" + id).value.trim();
    const errs = [];
    if (!v("code")) errs.push(["code", "Enter a patient code."]);
    const age = v("age") ? Number(v("age")) : null;
    if (age !== null && (age < 1 || age > 110)) errs.push(["age", "Enter the age in years (1–110)."]);
    if (!$("#consent").checked) errs.push(["consent", "Please confirm the patient agrees to be filmed."]);
    return { errs, body: { subject_code: v("code"), age, sex: v("sex") || null, height_cm: v("height") ? Number(v("height")) : null,
      walking_aid: v("aid"), shoes: v("feet"), notes: v("notes"), belt_speed: v("belt") ? Number(v("belt")) : null, consent: $("#consent").checked } };
  }
  function bindPatient(onSave) {
    $("#pf").onsubmit = async (e) => {
      e.preventDefault();
      const { errs, body } = readPatient();
      if (errs.length) { $("#errs").innerHTML = `<div class="card" style="border-color:var(--bad)"><b class="err">Please check:</b><ul>${errs.map(([id, m]) => `<li><a href="#" data-f="${id}">${esc(m)}</a></li>`).join("")}</ul></div>`;
        $("#errs").querySelectorAll("a").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); $("#" + a.dataset.f).focus(); }));
        $("#" + errs[0][0]).focus(); return; }
      try { await onSave(body); } catch (err) { toast(err.message, "err"); }
    };
  }
  async function newTest() {
    $("#stepper").hidden = true; noSide(); setWho(null);
    main.innerHTML = `<h1>New walk test – patient</h1>` + patientForm();
    bindPatient(async (body) => { const s = await api("/sessions", { method: "POST", body }); location.hash = `#/t/${s.id}/phones`; });
  }
  async function editPatient(sid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "patient", s); setWho(s); noSide();
    main.innerHTML = `<h1>Patient</h1>` + patientForm(s);
    bindPatient(async (body) => { await api(`/sessions/${sid}`, { method: "PATCH", body }); location.hash = `#/t/${sid}/phones`; });
    $("#pf .actions").insertAdjacentHTML("afterbegin", `<button type="button" class="btn danger" id="del">Delete this walk test</button><span class="grow"></span>`);
    $("#del").onclick = async () => {
      if (!$("#del").dataset.sure) { $("#del").dataset.sure = 1; $("#del").textContent = "Press again to delete all videos and results of this walk test"; return; }
      await api(`/sessions/${sid}`, { method: "DELETE" }); toast("Deleted."); location.hash = "#/home";
    };
  }

  async function boxCameras(sid, s) {
    const b = await api("/box");
    const opt = (sel) => b.cameras.map((c) => `<option value="${esc(c.device)}" ${c.device === sel ? "selected" : ""}>${esc(c.name)} (${esc(c.device)})</option>`).join("");
    main.innerHTML = `<h1>Cameras</h1>
      <p>FootScope is running on the camera box. ${b.cameras.length} USB camera(s) found.</p>
      ${b.cameras.length < 2 ? '<div class="card" style="border-color:var(--bad)"><b class="err">Plug in two USB cameras</b> (blue USB 3 ports on a Raspberry Pi 4B), then press Look again.</div>' : ""}
      <div class="card"><div class="row"><div><label for="ca">Camera A – left (seen from behind the cameras)</label><select id="ca">${opt(b.devices.A)}</select></div>
        <div><label for="cb">Camera B – right</label><select id="cb">${opt(b.devices.B)}</select></div></div>
        <div class="row"><div><label for="rs">Picture size</label><select id="rs">${["640x480", "1280x720", "1920x1080"].map((x) => `<option ${x === b.size ? "selected" : ""}>${x}</option>`).join("")}</select></div>
        <div><label for="fp">Frames per second</label><select id="fp">${[30, 60].map((x) => `<option ${x === b.fps ? "selected" : ""}>${x}</option>`).join("")}</select></div></div>
        <p class="help">1280×720 at 30 fps works on every Raspberry Pi 4B. Use 60 fps only if both cameras support it.</p>
        <div class="actions" style="justify-content:flex-start"><button class="btn" id="save">Save cameras</button><button class="btn ghost" id="look">Look again</button></div></div>
      ${s.calibration && s.calibration.state === "ok" ? `<div class="card"><span class="chip ok">Saved camera set-up</span> <p>${esc(s.calibration.note || "")}</p></div>` : ""}
      <div class="actions"><a class="btn ghost" href="#/t/${esc(sid)}/patient">Back</a>
        <a class="btn ${s.calibration && s.calibration.state === "ok" ? "" : "primary"}" href="#/t/${esc(sid)}/board">Take board photos</a>
        ${s.calibration && s.calibration.state === "ok" ? `<a class="btn primary" href="#/t/${esc(sid)}/record">Cameras not moved – go to Record</a>` : ""}</div>`;
    $("#look").onclick = () => boxCameras(sid, s);
    $("#save").onclick = async () => {
      try { await api("/box", { method: "PUT", body: { devices: { A: $("#ca").value, B: $("#cb").value }, box_size: $("#rs").value, box_fps: Number($("#fp").value) } }); toast("Saved"); }
      catch (e) { toast(e.message); }
    };
    every(2500, async () => { try { G.live = await api(`/sessions/${sid}/live`); camCards(sid, G.live); } catch (e) { /* retry */ } });
  }

  async function phones(sid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "phones", s); setWho(s);
    if (G.status && G.status.box) return boxCameras(sid, s);
    const p = await api(`/sessions/${sid}/pair`, { method: "POST" });
    const host = p.addresses[0] ? `${p.addresses[0]}:${G.status ? G.status.ports.landing : 8088}` : "this computer";
    main.innerHTML = `<h1>Connect two phones</h1>
      <ol class="steps"><li>Connect both phones to the same Wi-Fi as this computer.</li>
      <li>Open the camera on each phone and point it at this code. Tap the link that appears.</li></ol>
      <div class="qr"><div class="code" id="qr">${p.qr_svg}</div><div><div class="bigcode" aria-label="Code ${esc(p.code)}">${esc(p.code)}</div>
        <p>No QR scanner? In the phone's internet browser type <b>${esc(host)}</b> and then the code.</p>
        ${p.addresses.length > 1 ? `<label for="ip">Phones can't connect? Try another address of this computer:</label><select id="ip">${p.addresses.map((a) => `<option>${esc(a)}</option>`).join("")}</select>` : ""}</div></div>
      <ol class="steps" style="counter-reset:s 2"><li>The first time, the phone shows a safety warning such as "Your connection is not private". This is expected – the connection only goes to this computer. The phone page shows the exact taps.</li>
      <li>On each phone, allow the camera and choose <b>Camera A</b> on one phone and <b>Camera B</b> on the other.</li></ol>
      <div class="card" ${G.status && G.status.box ? "hidden" : ""}><h2>Sound check</h2><p>The computer plays a short beep at the start of each walk so the two videos can be lined up. Turn the computer's sound up.</p>
        <button class="btn" id="beep">Play test beep</button></div>
      <div class="actions"><a class="btn ghost" href="#/t/${esc(sid)}/patient">Back</a><a class="btn ghost" href="#/t/${esc(sid)}/files">Use videos from files instead</a>
        <button class="btn primary" id="next">Continue to board photos</button></div>`;
    if ($("#ip")) $("#ip").onchange = () => { $("#qr").innerHTML = p.qr_by_address[$("#ip").value]; };
    $("#beep").onclick = async () => { await api(`/sessions/${sid}/command`, { method: "POST", body: { cmd: "beep_test" } }); await sleep(700); await chirp(); };
    $("#next").onclick = () => {
      const n = (G.live && G.live.phones || []).filter((x) => x.connected && x.role).length;
      if (n === 0) { toast("Connect at least one phone first. If you have no second phone today, use videos from files."); return; }
      if (n === 1) toast("Only one phone is connected. Two phones are needed for 3D measurements.");
      location.hash = `#/t/${sid}/board`;
    };
    every(1500, async () => { try { G.live = await api(`/sessions/${sid}/live`); camCards(sid, G.live); } catch (e) { /* retry */ } });
  }

  async function board(sid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "board", s); setWho(s);
    const paper = (G.settings && G.settings.board) || "A3";
    main.innerHTML = `<h1>Place the phones and take board photos</h1>
      <div class="grid2"><div>
      <ol class="steps">
        <li><b>Place the phones</b> in front of the walkway, one on each side, each about 30–40° off the walking line (60–80° apart). Upright, about knee to hip height (0.5–0.9 m), on a tripod or books – not in anyone's hand. The patient walks <b>toward</b> the phones and must stay head to toes in the picture.</li>
        <li><b>Stand the printed board upright</b> on the floor about 2 m in front of the phones, facing between them (lean it on a box or chair). Both phones must see the whole board.</li>
        <li><b>Take the photos.</b> Do not move the phones after this.</li></ol>
      <div class="actions" style="justify-content:flex-start"><button class="btn primary" id="snap">Take board photos</button>
        <a class="btn ghost" href="/api/board.pdf?preset=${esc(paper)}" target="_blank" rel="noopener">Print the board (${esc(paper)})</a></div>
      <div id="calib" class="card" style="margin-top:16px"></div></div>
      ${planSvg()}</div>
      <div class="actions"><a class="btn ghost" href="#/t/${esc(sid)}/phones">Back</a><button class="btn primary" id="next">The board is picked up – continue</button></div>`;
    $("#snap").onclick = async () => { await api(`/sessions/${sid}/command`, { method: "POST", body: { cmd: "board_photo" } }); toast("Taking photos…"); };
    $("#next").onclick = () => {
      if (!G.live || !G.live.calibration || G.live.calibration.state !== "ok") { toast("Both phones need a board photo first (Camera A and Camera B)."); return; }
      location.hash = `#/t/${sid}/record`;
    };
    every(1500, async () => {
      try {
        G.live = await api(`/sessions/${sid}/live`); camCards(sid, G.live);
        const c = G.live.calibration || {};
        const setup = c.setup ? Object.entries(c.setup).map(([k, v]) => `${k}: ${v.distance_m} m apart, ${v.angle_deg}° between views`).join("; ") : "";
        $("#calib").innerHTML = c.state === "ok" ? `<span class="chip ok">Both cameras placed</span><p>${esc(setup)}</p>
            ${c.setup && Object.values(c.setup).some((v) => v.angle_deg < 30) ? '<p class="err">The phones look almost the same way. Turn them further apart (60–80° between them) and take the photos again.</p>' : ""}
            <p><b>Now pick up the board</b> so the patient cannot trip on it.</p>`
          : c.state === "partial" ? `<span class="chip warn">One camera placed</span><p>Waiting for the other camera's board photo.</p>` : `<span class="chip">No board photos yet</span>`;
      } catch (e) { /* retry */ }
    });
  }
  function planSvg() {
    return `<figure class="card" style="margin:0"><svg viewBox="0 0 320 300" role="img" aria-label="Room plan seen from above: walkway, board, and two phones in front">
      <rect x="140" y="20" width="40" height="190" fill="var(--surface2)" stroke="var(--field-border)"/>
      <text x="160" y="14" text-anchor="middle" font-size="12" fill="var(--mute)">start</text>
      <path d="M160 40 v120" stroke="var(--accent)" stroke-width="3" marker-end="url(#ar)"/>
      <defs><marker id="ar" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L10 5 L0 10z" fill="var(--accent)"/></marker></defs>
      <text x="196" y="110" font-size="12" fill="var(--ink)">patient walks</text><text x="196" y="124" font-size="12" fill="var(--ink)">toward phones</text>
      <rect x="150" y="214" width="20" height="6" fill="var(--ink)"/><text x="182" y="221" font-size="11" fill="var(--mute)">board (upright)</text>
      <g fill="var(--accent)"><rect x="72" y="262" width="14" height="24" rx="3"/><rect x="234" y="262" width="14" height="24" rx="3"/></g>
      <text x="58" y="298" font-size="12" font-weight="700" fill="var(--ink)">A</text><text x="254" y="298" font-size="12" font-weight="700" fill="var(--ink)">B</text>
      <path d="M79 262 L160 30 M241 262 L160 30" stroke="var(--field-border)" stroke-dasharray="4 4"/>
      <text x="160" y="280" text-anchor="middle" font-size="11" fill="var(--mute)">60–80° apart, 0.5–0.9 m high</text></svg>
      <figcaption class="help">Seen from above. Both phones in front of the patient, one each side.</figcaption></figure>`;
  }

  async function record(sid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "record", s); setWho(s);
    const n = (s.trials || []).length + 1;
    main.innerHTML = `<div class="row"><h1>Walk ${n}</h1><label style="flex:0 0 auto;display:flex;gap:8px;align-items:center;margin:0">
      <input type="checkbox" id="voice" style="width:22px;min-height:22px" ${G.settings.voice ? "checked" : ""}> Voice prompts</label></div>
      <div class="card recbox"><div class="recstatus" id="rs">Ready to record</div>
      <p class="instr" id="ri">Ask the patient to stand at the start line, walk at their usual speed toward the phones, stop at the line, turn and go back. Do this 2–3 times.</p>
      <div class="timer" id="tm" hidden>0:00</div>
      <button class="btn rec recbtn" id="rb">● Record</button><p class="help">or press the Space bar</p><p id="why" class="err"></p></div>
      <div class="actions"><a class="btn ghost" href="#/t/${esc(sid)}/board">Back</a><a class="btn ghost" href="#/t/${esc(sid)}/files">Add videos from files instead</a></div>`;
    $("#voice").onchange = async () => { G.settings.voice = $("#voice").checked; await api("/settings", { method: "PUT", body: { voice: G.settings.voice } }); };
    let state = "idle", trial = null, t0 = 0;
    const rb = $("#rb");
    const go = async () => {
      if (state === "idle") {
        const ready = (G.live && G.live.phones || []).filter((p) => p.connected && p.role);
        if (ready.length < 2) { $("#why").textContent = ready.length ? "Only one phone is connected. Connect Camera B, or add videos from files." : "Waiting for the phones to connect."; if (!ready.length) return; }
        if (!G.live || !G.live.calibration || G.live.calibration.state !== "ok") { $("#why").textContent = "Take the board photos first (step 3)."; return; }
        state = "starting"; rb.textContent = "Starting…"; $("#why").textContent = "";
        if (!G.ac) G.ac = new (window.AudioContext || window.webkitAudioContext)();
        const c = await api(`/sessions/${sid}/command`, { method: "POST", body: { cmd: "record" } });
        trial = c.trial;
        for (let i = 0; i < 25; i++) {          // wait until the phones say they are recording
          G.live = await api(`/sessions/${sid}/live`);
          const rec = G.live.phones.filter((p) => p.connected && p.role && p.state === "recording" && p.rec_trial === trial);
          if (rec.length >= ready.length) break;
          await sleep(200);
        }
        for (const k of ["3", "2", "1"]) { $("#rs").textContent = k; await sleep(800); }
        await chirp();
        $("#rs").textContent = "Walk now"; speak("Please walk now. Walk toward the phones, turn, and walk back.");
        state = "recording"; t0 = Date.now(); rb.textContent = "■ Stop"; rb.classList.remove("rec"); $("#tm").hidden = false;
        const it = setInterval(() => { if (state !== "recording") { clearInterval(it); return; }
          const sec = Math.floor((Date.now() - t0) / 1000); $("#tm").textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
          if (sec >= 120) go(); }, 250);
      } else if (state === "recording") {
        if (Date.now() - t0 < 1000) return;   // ignore a double press
        state = "stopping"; rb.textContent = "Stopping…";
        await chirp(); speak("Thank you. You can stop now.");
        await sleep(400);
        await api(`/sessions/${sid}/command`, { method: "POST", body: { cmd: "stop" } });
        $("#rs").textContent = "Receiving videos"; $("#ri").textContent = "The phones are sending their videos to this computer."; $("#tm").hidden = true; rb.hidden = true;
        every(1000, async () => {
          const l = await api(`/sessions/${sid}/live`); const j = l.jobs[trial];
          if (j && (j.state === "processing" || j.state === "queued" || j.state === "done")) location.hash = `#/t/${sid}/walk/${trial}`;
        });
      }
    };
    rb.onclick = go;
    const onKey = (e) => { if (e.code === "Space" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); go(); } };
    document.addEventListener("keydown", onKey); G.cleanup = () => document.removeEventListener("keydown", onKey);
    every(1200, async () => { try { G.live = await api(`/sessions/${sid}/live`); camCards(sid, G.live); } catch (e) { /* retry */ } });
  }

  async function files(sid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "record", s); setWho(s); noSide();
    main.innerHTML = `<h1>Add videos from files</h1>
      <p>Use this when the phones recorded with their own camera app, or when a video did not arrive. Both videos must show the same walk, filmed at the same time.</p>
      <div class="grid2"><div class="card dz"><h2>Camera A video</h2><input type="file" id="fa" accept="video/*"><div class="bar" style="margin-top:10px"><i id="pa"></i></div></div>
      <div class="card dz"><h2>Camera B video</h2><input type="file" id="fb" accept="video/*"><div class="bar" style="margin-top:10px"><i id="pb"></i></div></div></div>
      <div class="card" style="margin-top:16px"><h2>Where were the cameras?</h2>
      <p>${s.calibration && s.calibration.state === "ok" ? '<span class="chip ok">Board photos already taken</span> They will be used.' : "No board photos yet. If the board stood upright in view at the start of both videos, FootScope can find it there."}</p>
      <label style="display:flex;gap:10px;align-items:center"><input type="checkbox" id="fromvid" style="width:22px;min-height:22px" ${s.calibration && s.calibration.state === "ok" ? "" : "checked"}> Find the board at the start of the videos</label>
      <p class="help">Tip: clap once at the start of filming if the phones did not hear the computer's beep.</p></div>
      <div class="actions"><a class="btn ghost" href="#/t/${esc(sid)}/record">Back</a><button class="btn primary" id="go">Upload and measure</button></div>`;
    $("#go").onclick = async () => {
      const fa = $("#fa").files[0], fb = $("#fb").files[0];
      if (!fa || !fb) { toast("Choose one video for camera A and one for camera B."); return; }
      $("#go").disabled = true;
      try {
        const t = await api(`/sessions/${sid}/trials`, { method: "POST" });
        for (const [cam, f, bar] of [["A", fa, "#pa"], ["B", fb, "#pb"]]) {
          await new Promise((res, rej) => {
            const x = new XMLHttpRequest(); const fd = new FormData(); fd.append("file", f);
            x.upload.onprogress = (e) => { $(bar).style.width = (e.loaded / e.total * 100) + "%"; };
            x.onload = () => (x.status < 300 ? res() : rej(new Error(JSON.parse(x.responseText || "{}").detail || "Upload failed")));
            x.onerror = () => rej(new Error("Upload failed")); x.open("POST", `/api/sessions/${sid}/trials/${t.id}/files/${cam}`); x.send(fd);
          });
        }
        if ($("#fromvid").checked) {
          for (const cam of ["A", "B"]) {
            const r = await api(`/sessions/${sid}/calibration-from-video/${t.id}/${cam}`, { method: "POST" });
            if (!r.ok) { toast(`Camera ${cam}: ${r.text}`); $("#go").disabled = false; return; }
          }
        }
        await api(`/sessions/${sid}/trials/${t.id}/process`, { method: "POST" });
        location.hash = `#/t/${sid}/walk/${t.id}`;
      } catch (e) { toast(e.message); $("#go").disabled = false; }
    };
  }

  const PROC = [["sync", "Line up the videos (sync – matching the two videos in time using the beep)"],
    ["calib", "Measure the room (calibrate – where each phone stands)"],
    ["points", "Find body points (hip, knee, ankle, heel and toe in every frame)"],
    ["3d", "Build the 3D figure (combine both views into one moving stick figure)"],
    ["measure", "Work out the measurements (steps, speed, angles, left vs right)"],
    ["report", "Write the report"]];

  async function walk(sid, tid) {
    const s = await api(`/sessions/${sid}`); stepper(sid, "results", s); setWho(s); noSide();
    const t = (s.trials || []).find((x) => x.id === tid);
    if (t && t.state === "done") return results(sid, tid, s);
    main.innerHTML = `<h1>Working out the results</h1><div class="bar" style="height:16px"><i id="pbar"></i></div><p id="ptext" class="mute">Starting…</p>
      <ul class="proclist" id="plist"></ul>
      <div class="card"><p>You can leave this page. Processing continues and the patient list shows when it is ready.</p></div>
      <div class="actions"><a class="btn ghost" href="#/home">Patient list</a><a class="btn" href="#/t/${esc(sid)}/record">Record another walk</a></div>`;
    every(1000, async () => {
      const l = await api(`/sessions/${sid}/live`); const j = l.jobs[tid] || {};
      const tr = l.trials.find((x) => x.id === tid) || {};
      if (tr.state === "done" || j.state === "done") { clearTimers(); speak("The results are ready."); return results(sid, tid); }
      if (tr.state === "failed" || j.state === "failed") {
        clearTimers();
        $("#ptext").innerHTML = `<b class="err">${esc(j.text || tr.error || "Processing failed.")}</b> Your videos are safe.`;
        $(".actions").insertAdjacentHTML("beforeend", `<button class="btn primary" id="retry">Try again</button>`);
        $("#retry").onclick = async () => { await api(`/sessions/${sid}/trials/${tid}/process`, { method: "POST" }); walk(sid, tid); };
        return;
      }
      $("#pbar").style.width = ((j.frac || 0) * 100) + "%"; $("#ptext").textContent = j.text || (tr.state === "receiving" ? "Waiting for the videos…" : "Waiting to start");
      const k = PROC.findIndex(([id]) => id === j.step);
      $("#plist").innerHTML = PROC.map(([id, label], i) => `<li class="${i < k ? "done" : i === k ? "now" : ""}"><span>${i + 1}. ${esc(label)}</span><span class="st">${i < k ? "Done" : i === k ? "Working…" : "Waiting"}</span></li>`).join("");
    });
  }

  function meter(m) {
    const t = m.typical; if (!t || m.value === null) return "";
    const lo = t.low ?? t.high * 0.5, hi = t.high ?? t.low * 1.5;
    const a = Math.min(lo, m.value), b = Math.max(hi, m.value), pad = (b - a) * 0.25 || 1, A = a - pad, B = b + pad;
    const pct = (x) => ((x - A) / (B - A) * 100).toFixed(1) + "%";
    return `<div class="meter" aria-hidden="true"><div class="rng" style="left:${pct(t.low ?? A)};right:calc(100% - ${pct(t.high ?? B)})"></div><div class="val" style="left:${pct(m.value)}"></div></div>`;
  }
  function curveSvg(curves, key, title) {
    const c = curves && curves[key]; if (!c || (!c.l && !c.r)) return "";
    const all = [...(c.l ? c.l.mean : []), ...(c.r ? c.r.mean : [])]; const lo = Math.min(...all) - 5, hi = Math.max(...all) + 5, W = 520, H = 200;
    const xy = (i, v, n) => [40 + (W - 50) * i / (n - 1), 14 + (H - 40) * (1 - (v - lo) / (hi - lo))];
    const line = (d, col, dash) => `<polyline fill="none" stroke="${col}" stroke-width="2.5" ${dash ? 'stroke-dasharray="6 4"' : ""} points="${d.mean.map((v, i) => xy(i, v, d.mean.length).map((q) => q.toFixed(1)).join(",")).join(" ")}"/>`;
    const grid = [0, 1, 2, 3, 4].map((k) => { const v = lo + (hi - lo) * k / 4, y = xy(0, v, 2)[1]; return `<line x1="40" x2="${W - 10}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="34" y="${y + 4}" font-size="11" text-anchor="end" fill="var(--mute)">${v.toFixed(0)}</text>`; }).join("");
    return `<figure class="card chart" style="margin:0"><figcaption><b>${esc(title)}</b> <span class="mute">degrees over one stride (0–100 %) · <span style="color:var(--left)">L solid</span> · <span style="color:var(--right)">R dashed</span></span></figcaption>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)} curve">${grid}${c.l ? line(c.l, "var(--left)") : ""}${c.r ? line(c.r, "var(--right)", true) : ""}
      <text x="40" y="${H - 6}" font-size="11" fill="var(--mute)">heel strike</text><text x="${W - 10}" y="${H - 6}" font-size="11" text-anchor="end" fill="var(--mute)">next heel strike</text></svg></figure>`;
  }

  async function results(sid, tid, s) {
    s = s || await api(`/sessions/${sid}`); stepper(sid, "results", s); setWho(s); noSide();
    let r;
    try { r = await api(`/sessions/${sid}/trials/${tid}/results.json`); } catch (e) { main.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
    const core = r.metrics.filter((m) => m.tier === "core"), expm = r.metrics.filter((m) => m.tier === "experimental");
    const sp = core.find((m) => m.id === "speed");
    const bad = (r.quality || []).filter((q) => q.level === "bad");
    const finds = r.metrics.filter((m) => (m.status === "below" || m.status === "above") && m.tier === "core")
      .sort((a, b) => ({ High: 0, Medium: 1, Low: 2 }[a.confidence] - { High: 0, Medium: 1, Low: 2 }[b.confidence])).slice(0, 3);
    const walks = (s.trials || []).filter((x) => x.state === "done");
    const rowsHtml = (ms) => ms.map((m) => `<tr><td><b>${esc(m.name)}</b><div class="help">${esc(m.help)}</div></td>
      <td class="n"><b>${fmt(m.value, m.unit)}</b>${m.L !== null || m.R !== null ? `<div class="help">L ${fmt(m.L, m.unit)} · R ${fmt(m.R, m.unit)}</div>` : ""}</td>
      <td>${meter(m)}<div class="help">${m.typical ? "typical " + fmt(m.typical.low, m.unit) + " – " + fmt(m.typical.high, m.unit) : ""}</div></td>
      <td class="status-${esc(m.status)}">${esc(STATUS[m.status] || "")}</td><td>${esc(m.confidence || "")}<div class="help">${m.n} steps/strides</div></td></tr>`).join("");
    main.innerHTML = `${walks.length > 1 ? `<nav class="tabs" aria-label="Walks">${walks.map((w) => `<a href="#/t/${esc(sid)}/walk/${esc(w.id)}" ${w.id === tid ? 'aria-current="page"' : ""}>Walk ${w.n}</a>`).join("")}</nav>` : ""}
      <h1>Results – walk ${esc(tid.replace("walk-", ""))}</h1>
      ${bad.length ? `<div class="card" style="border-color:var(--bad)"><b class="err">These results may not be reliable.</b> ${esc(bad[0].text)} ${esc(bad[0].action)}</div>` : ""}
      <div class="card"><p class="summary">${sp && sp.value !== null ? `Walking speed <b>${fmt(sp.value, "m/s")}</b> – ${esc((STATUS[sp.status] || "").toLowerCase())}.` : "Walking speed could not be measured."}
        Based on ${r.strides.l} left and ${r.strides.r} right strides.</p>
        ${finds.length ? `<h2>Worth a look</h2>${finds.map((m) => `<div class="find"><span class="chip warn">${esc(STATUS[m.status])}</span><span><b>${esc(m.name)}</b>: ${fmt(m.value, m.unit)} (typical ${fmt(m.typical.low, m.unit)} – ${fmt(m.typical.high, m.unit)})</span></div>`).join("")}` : "<p>No core measure is outside its typical range.</p>"}
        <div class="actions" style="justify-content:flex-start"><a class="btn primary" href="/api/sessions/${esc(sid)}/trials/${esc(tid)}/report.html" target="_blank" rel="noopener">Print report</a>
          <a class="btn" href="#/t/${esc(sid)}/record">Record another walk</a><a class="btn ghost" href="/api/sessions/${esc(sid)}/trials/${esc(tid)}/measurements.csv">Download CSV</a>
          <a class="btn ghost" href="/api/sessions/${esc(sid)}/trials/${esc(tid)}/results.json" target="_blank" rel="noopener">Data (JSON)</a></div></div>
      <h2 style="margin-top:24px">Measurements</h2>
      <div class="card"><table><thead><tr><th>Measure</th><th>Result</th><th>Typical range</th><th>Reading</th><th>Confidence</th></tr></thead><tbody>${rowsHtml(core)}</tbody></table></div>
      <div class="grid2" style="margin-top:20px">${curveSvg(r.curves, "knee_flexion", "Knee bend")}${curveSvg(r.curves, "hip_flexion", "Hip swing")}</div>
      <h2 style="margin-top:24px">3D view</h2>
      <div class="viewer" id="viewer" aria-label="3D stick figure of the walk"></div>
      <div class="vctl"><button class="btn" id="play">Pause</button><input type="range" id="scrub" min="0" max="1" value="0" aria-label="Time"><span id="vt" class="mute"></span></div>
      <h2 style="margin-top:24px">Quality of this recording</h2>
      <div class="card"><ul class="q">${(r.quality || []).map((q) => `<li class="${esc(q.level)}"><b>${esc(q.text)}</b> ${esc(q.action)}</li>`).join("") || "<li>No problems found.</li>"}</ul></div>
      <details class="card" style="margin-top:16px" ${G.settings.show_experimental ? "open" : ""}><summary>Experimental measures (less reliable from two phones)</summary>
        <table><thead><tr><th>Measure</th><th>Result</th><th>Typical range</th><th>Reading</th><th>Confidence</th></tr></thead><tbody>${rowsHtml(expm)}</tbody></table></details>
      <details class="card" style="margin-top:16px"><summary>Technical details</summary>
        <p>Cameras agree within ${esc(r.reprojection_px)} px · lined up by ${esc(r.sync.method)} · ${esc(r.fps)} frames per second · ${esc(Math.round(r.valid_3d_fraction * 100))}% of frames in 3D · body points: ${esc(r.backend)} · processed in ${esc(r.processing_s)} s.</p>
        <p>Not measured by this system: ${esc((r.not_measured || []).join("; "))}.</p></details>`;
    import("/web/pc/viewer.js").then((v) => v.mount($("#viewer"), `/api/sessions/${sid}/trials/${tid}/points3d.json`, { play: $("#play"), scrub: $("#scrub"), label: $("#vt") }))
      .catch(() => { $("#viewer").innerHTML = '<p class="mute" style="padding:20px">The 3D view could not start on this computer.</p>'; });
  }

  async function settings() {
    $("#stepper").hidden = true; noSide(); setWho(null);
    const st = await api("/status"); G.status = st; const s = st.settings;
    main.innerHTML = `<h1>Settings</h1><form id="sf" class="card">
      <h2>Data folder</h2><p>Videos and reports are kept here. It can be on an external drive (for example <code>E:\\FootScopeData</code>).</p>
      <label for="dd">Folder</label><input id="dd" value="${esc(s.data_dir)}">
      <p class="${st.data.ok ? "help" : "err"}">${st.data.ok ? `OK – ${esc(st.data.free_gb)} GB free` : "Cannot use this folder: " + esc(st.data.error || "")}</p>
      <h2>Board</h2><div class="row"><div><label for="bd">Paper size of the printed board</label><select id="bd">${st.boards.map((b) => `<option ${b === s.board ? "selected" : ""}>${esc(b)}</option>`).join("")}</select></div>
      <div style="align-self:end"><a class="btn" id="pb" href="/api/board.pdf?preset=${esc(s.board)}" target="_blank" rel="noopener">Print the board</a></div></div>
      <p class="help">Print at 100 % size (no "fit to page"); check the 10 cm line with a ruler. A3 works from about 2 m.</p>
      <h2>Recording</h2>
      <label><input type="checkbox" id="vo" style="width:22px;min-height:22px" ${s.voice ? "checked" : ""}> Voice prompts ("Please walk now")</label>
      <label for="bv">Beep volume</label><input id="bv" type="range" min="0.2" max="1" step="0.1" value="${esc(s.beep_volume)}" style="min-height:auto">
      <h2>Results</h2><label><input type="checkbox" id="ex" style="width:22px;min-height:22px" ${s.show_experimental ? "checked" : ""}> Open the experimental measures by default</label>
      <label for="be">Body point model (AI)</label><select id="be"><option value="mediapipe" ${s.backend === "mediapipe" ? "selected" : ""}>MediaPipe (default, works on every computer)</option>
        <option value="rtmpose" ${s.backend === "rtmpose" ? "selected" : ""}>RTMPose with toes (needs the optional install, uses the graphics card)</option></select>
      <h2>Look</h2><select id="lk">${[["clinic", "Clinic (light)"], ["contrast", "High contrast (bright rooms)"], ["dark", "Dark (dim rooms)"]].map(([k, n]) => `<option value="${k}" ${s.look === k ? "selected" : ""}>${n}</option>`).join("")}</select>
      <label for="cn">Clinic name (on the report)</label><input id="cn" value="${esc(s.clinic_name)}">
      <div class="actions"><button class="btn primary" type="submit">Save</button></div></form>
      <div class="card" style="margin-top:16px"><h2>About</h2><p>FootScope Lab ${esc(st.version)} · phones connect to ${esc((st.addresses || [])[0] || "this computer")} port ${esc(st.ports.phone)}.</p>
      <p>Free software for people who cannot pay for a gait lab. Screening aid, not a diagnosis. Not yet validated against a gait laboratory.</p></div>`;
    $("#bd").onchange = () => { $("#pb").href = `/api/board.pdf?preset=${$("#bd").value}`; };
    $("#sf").onsubmit = async (e) => {
      e.preventDefault();
      const body = { data_dir: $("#dd").value.trim(), board: $("#bd").value, voice: $("#vo").checked, beep_volume: Number($("#bv").value),
        show_experimental: $("#ex").checked, backend: $("#be").value, look: $("#lk").value, clinic_name: $("#cn").value };
      try { const r = await api("/settings", { method: "PUT", body }); G.settings = r.settings; document.documentElement.dataset.theme = r.settings.look;
        toast(r.data.ok ? "Saved" : "Saved, but the data folder cannot be used: " + (r.data.error || "")); settings(); } catch (err) { toast(err.message); }
    };
  }

  function help() {
    $("#stepper").hidden = true; noSide(); setWho(null);
    const A = [
      ["The phone shows 'Your connection is not private'", "This is expected the first time. Android: tap Advanced, then Proceed. iPhone: tap Show Details, then visit this website, then Visit Website. The connection only goes to this computer."],
      ["The phone cannot find the computer", "Check both are on the same Wi-Fi. Guest Wi-Fi often blocks phones from reaching computers. Try another address on the Phones screen. No Wi-Fi? Turn on 'Mobile hotspot' in Windows Settings and connect the phones to it. Keep the black FootScope window open."],
      ["How to place the phones", "Both phones in front of the walkway, one each side, each about 30–40° off the walking line (60–80° apart), upright, 0.5–0.9 m high, on a tripod or books. The patient walks toward the phones and stays head to toes in the picture. Good light, plain background, nobody else in view."],
      ["How to print the board", "Settings > Print the board. Print at 100 % size (turn off 'fit to page'). Measure the 10 cm line. Glue it to stiff card so it stays flat. Stand it upright facing the phones about 2 m away for the photos, then remove it."],
      ["The board is not found", "Both phones must see the whole board, flat and not shiny. Turn on more light, move the board closer (about 2 m), or print a bigger size (A3 or A2)."],
      ["No sound / beep not heard", "Turn the computer's volume up and point the speaker toward the walkway. If it still is not heard, FootScope lines the videos up from the movement instead (a little less exact). A clap at the start also helps."],
      ["A phone's video did not arrive", "Keep the phone page open near the Wi-Fi; it retries. If it fails, tap 'Save video to this phone', copy it to the computer, and use 'Add videos from files'."],
      ["Results look wrong", "Check the Quality section of the results. The most common causes: a phone moved after the board photos, feet out of the picture, very few steps, or other people in view. Record again with 2–3 walks there and back."],
      ["Processing is very slow", "Finding body points takes the longest. A computer with a graphics card is faster. You can record the next patient while it works."],
      ["The data drive is not found", "Plug the external drive back in, or choose another folder in Settings > Data folder."],
    ];
    main.innerHTML = `<h1>Help</h1><input id="hq" placeholder="Search help" aria-label="Search help">` +
      A.map(([q, a]) => `<details class="card" style="margin-top:10px"><summary>${esc(q)}</summary><p>${esc(a)}</p></details>`).join("");
    $("#hq").oninput = () => { const v = $("#hq").value.toLowerCase(); main.querySelectorAll("details").forEach((d) => (d.hidden = !d.textContent.toLowerCase().includes(v))); };
  }

  // ------------------------------------------------------------------ router
  async function route() {
    clearTimers(); if (G.cleanup) { G.cleanup(); G.cleanup = null; }
    const h = location.hash || "#/home";
    const m = h.match(/^#\/t\/([A-Za-z0-9_-]+)\/?([a-z]*)\/?([A-Za-z0-9_-]*)/);
    try {
      if (!G.settings) { const st = await api("/status"); G.status = st; G.settings = st.settings; document.documentElement.dataset.theme = st.settings.look || "clinic"; }
      if (h.startsWith("#/new")) await newTest();
      else if (h.startsWith("#/settings")) await settings();
      else if (h.startsWith("#/help")) help();
      else if (m) {
        const [, sid, page, extra] = m;
        if (page === "patient") await editPatient(sid);
        else if (page === "phones" || page === "") await phones(sid);
        else if (page === "board") await board(sid);
        else if (page === "record") await record(sid);
        else if (page === "files") await files(sid);
        else if (page === "walk") await walk(sid, extra);
        else if (page === "results") {
          const s = await api(`/sessions/${sid}`); const done = (s.trials || []).filter((t) => t.state === "done");
          if (done.length) await results(sid, done[done.length - 1].id, s);
          else if ((s.trials || []).length) await walk(sid, s.trials[s.trials.length - 1].id);
          else { location.hash = `#/t/${sid}/record`; return; }
        } else await home();
      } else await home();
      main.focus({ preventScroll: true });
    } catch (e) {
      main.innerHTML = `<div class="card"><h1>Something is not right</h1><p class="err">${esc(e.message)}</p><button class="btn" onclick="location.reload()">Try again</button></div>`;
    }
  }
  window.addEventListener("hashchange", route);
  route();
}
