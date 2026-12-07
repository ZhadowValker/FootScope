// 3D stick-figure player for one walk. World: metres, Z up, floor at Z = 0.
import * as THREE from "three";
import { OrbitControls } from "/web/vendor/OrbitControls.js";

export async function mount(el, url, ctl) {
  const data = await (await fetch(url)).json();
  const css = getComputedStyle(document.documentElement);
  const col = (v, f) => new THREE.Color((css.getPropertyValue(v) || f).trim() || f);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  el.innerHTML = ""; el.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.05, 100);
  camera.up.set(0, 0, 1);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;

  // floor grid in the XY plane
  const grid = new THREE.GridHelper(10, 20, col("--field-border", "#84948F"), col("--line", "#DAE4E1"));
  grid.rotation.x = Math.PI / 2; scene.add(grid);
  scene.add(new THREE.AmbientLight(0xffffff, 1));

  const frames = data.frames, nJ = data.names.length;
  const left = col("--left", "#1D4ED8"), right = col("--right", "#B45309"), mid = col("--ink", "#13211E");
  const sideOf = (i) => (data.names[i].startsWith("l_") ? left : data.names[i].startsWith("r_") ? right : mid);
  const pos = new Float32Array(data.bones.length * 6), colors = new Float32Array(data.bones.length * 6);
  data.bones.forEach(([a, b], k) => { const c = sideOf(a); for (let q = 0; q < 2; q++) { colors.set([c.r, c.g, c.b], k * 6 + q * 3); } });
  const lg = new THREE.BufferGeometry();
  lg.setAttribute("position", new THREE.BufferAttribute(pos, 3)); lg.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true })); scene.add(lines);
  const jg = new THREE.SphereGeometry(0.022, 10, 8);
  const joints = data.names.map((n, i) => { const m = new THREE.Mesh(jg, new THREE.MeshBasicMaterial({ color: sideOf(i) })); scene.add(m); return m; });
  // phone positions
  for (const c of data.cameras || []) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 0.15), new THREE.MeshBasicMaterial({ color: col("--accent", "#0B6E6E") }));
    m.position.set(...c.center); scene.add(m);
  }
  // footprints of heel strikes
  const hs = data.events && data.events.hs ? data.events.hs : { l: [], r: [] };
  for (const [s, c] of [["l", left], ["r", right]]) {
    for (const f of hs[s] || []) {
      const p = frames[f] && frames[f][data.names.indexOf(s + "_heel")];
      if (!p) continue;
      const d = new THREE.Mesh(new THREE.CircleGeometry(0.04, 16), new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.6 }));
      d.position.set(p[0], p[1], 0.002); scene.add(d);
    }
  }
  // centre the view on the walk
  // centre the view on where the person walked (hips), looking from the side and a little in front
  const li = data.names.indexOf("l_hip"), ri = data.names.indexOf("r_hip");
  const hips = frames.map((f) => (f[li] && f[ri] ? [(f[li][0] + f[ri][0]) / 2, (f[li][1] + f[ri][1]) / 2] : null)).filter(Boolean);
  const cx = hips.reduce((a, p) => a + p[0], 0) / Math.max(1, hips.length), cy = hips.reduce((a, p) => a + p[1], 0) / Math.max(1, hips.length);
  const span = hips.length ? Math.max(...hips.map((p) => Math.hypot(p[0] - cx, p[1] - cy))) : 1;
  controls.target.set(cx, cy, 0.85);
  const dist = Math.max(2.6, span * 2.2);
  camera.position.set(cx + dist * 0.75, cy - dist * 0.75, 1.6);

  function show(i) {
    const fr = frames[i]; if (!fr) return;
    data.bones.forEach(([a, b], k) => {
      const pa = fr[a], pb = fr[b];
      if (pa && pb) { pos.set(pa, k * 6); pos.set(pb, k * 6 + 3); } else pos.fill(0, k * 6, k * 6 + 6);
    });
    lg.attributes.position.needsUpdate = true;
    for (let j = 0; j < nJ; j++) { const p = fr[j]; joints[j].visible = !!p; if (p) joints[j].position.set(p[0], p[1], p[2]); }
    if (ctl.scrub) ctl.scrub.value = i;
    if (ctl.label) ctl.label.textContent = (i / data.fps).toFixed(2) + " s";
  }
  let i = 0, playing = true, last = 0;
  if (ctl.scrub) { ctl.scrub.max = frames.length - 1; ctl.scrub.oninput = () => { i = Number(ctl.scrub.value); playing = false; ctl.play.textContent = "Play"; show(i); }; }
  if (ctl.play) ctl.play.onclick = () => { playing = !playing; ctl.play.textContent = playing ? "Pause" : "Play"; };
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) { playing = false; if (ctl.play) ctl.play.textContent = "Play"; }
  function size() { const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  new ResizeObserver(size).observe(el); size();
  function tick(t) {
    if (!el.isConnected) return;               // page changed: stop
    requestAnimationFrame(tick);
    if (playing && t - last > 1000 / data.fps) { last = t; i = (i + 1) % frames.length; show(i); }
    controls.update(); renderer.render(scene, camera);
  }
  show(0); requestAnimationFrame(tick);
}
