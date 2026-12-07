"""The printable report (A4, works in black and white). Plain words first, numbers second."""

from __future__ import annotations

import html

STATUS_WORD = {"typical": "In the typical range", "below": "Below the typical range", "above": "Above the typical range",
               "unknown": "No typical range"}
BANNER = ("Screening aid only, not a medical diagnosis. Results are estimates from video and can be wrong. "
          "Discuss them with a qualified clinician. Not yet validated against a gait laboratory.")
LIMITS = ("Video-based measurement is less accurate than a gait laboratory, especially for twisting and side-to-side "
          "angles. Small changes between visits (less than about 0.1 m/s in speed or 8 degrees in angles) may be "
          "measurement noise.")


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def fmt(v, unit: str) -> str:
    if v is None:
        return "–"
    if unit == "m":
        return f"{v * 100:.1f} cm"
    if unit in ("°",):
        return f"{v:.1f}°"
    if unit.startswith("%") or unit == "%":
        return f"{v:.1f} %"
    if unit == "steps/min":
        return f"{v:.0f} steps/min"
    if unit == "m/s":
        return f"{v:.2f} m/s"
    if unit == "s":
        return f"{v:.2f} s"
    return f"{v:.1f} {unit}"


def typical_text(m) -> str:
    t = m.get("typical")
    if not t:
        return "–"
    lo, hi = t["low"], t["high"]
    if lo is not None and hi is not None:
        return f"{fmt(lo, m['unit'])} – {fmt(hi, m['unit'])}"
    if lo is not None:
        return f"at least {fmt(lo, m['unit'])}"
    return f"up to {fmt(hi, m['unit'])}"


def curve_svg(curves: dict, key: str, title: str, w: int = 330, h: int = 150) -> str:
    c = curves.get(key) or {}
    series = [(s, c.get(s)) for s in ("l", "r") if c.get(s)]
    if not series:
        return ""
    allv = [v for _, d in series for v in d["mean"]]
    lo, hi = min(allv) - 5, max(allv) + 5
    def xy(i, v, n):
        return 34 + (w - 44) * i / (n - 1), 12 + (h - 34) * (1 - (v - lo) / (hi - lo))
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{e(title)}">',
           f'<text x="34" y="9" font-size="9" fill="#4F5F5B">{e(title)} (degrees, 0–100 % of stride)</text>']
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        _, y = xy(0, v, 2)
        out.append(f'<line x1="34" x2="{w - 10}" y1="{y:.1f}" y2="{y:.1f}" stroke="#DAE4E1"/>'
                   f'<text x="30" y="{y + 3:.1f}" font-size="8" text-anchor="end" fill="#4F5F5B">{v:.0f}</text>')
    for s, d in series:
        n = len(d["mean"])
        pts = " ".join(f"{xy(i, v, n)[0]:.1f},{xy(i, v, n)[1]:.1f}" for i, v in enumerate(d["mean"]))
        dash = "" if s == "l" else ' stroke-dasharray="5 3"'
        col = "#1D4ED8" if s == "l" else "#B45309"
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2"{dash}/>')
    out.append(f'<text x="{w - 10}" y="{h - 4}" font-size="8" text-anchor="end" fill="#4F5F5B">'
               'L = solid blue · R = dashed brown</text></svg>')
    return "".join(out)


def render(r: dict) -> str:
    s = r.get("session") or {}
    core = [m for m in r["metrics"] if m["tier"] == "core"]
    expm = [m for m in r["metrics"] if m["tier"] == "experimental"]
    speed = next((m for m in core if m["id"] == "speed"), None)

    def rows(ms):
        out = []
        for m in ms:
            lr = ""
            if m["L"] is not None or m["R"] is not None:
                lr = f"L {fmt(m['L'], m['unit'])} · R {fmt(m['R'], m['unit'])}"
            out.append(
                f"<tr><td><b>{e(m['name'])}</b><div class='h'>{e(m['help'])}</div></td>"
                f"<td class='n'>{fmt(m['value'], m['unit'])}<div class='h'>{e(lr)}</div></td>"
                f"<td class='n'>{typical_text(m)}</td>"
                f"<td>{e(STATUS_WORD.get(m.get('status'), ''))}</td>"
                f"<td>{e(m.get('confidence', ''))}<div class='h'>{m['n']} strides/steps</div></td></tr>")
        return "".join(out)

    flags = "".join(f"<li class='{e(f['level'])}'><b>{e(f['text'])}</b> {e(f['action'])}</li>" for f in r.get("quality", [])) \
        or "<li>No problems found.</li>"
    sources = sorted({m["typical"]["source"] for m in r["metrics"] if m.get("typical")})
    who = " · ".join(x for x in [f"Patient code: {e(s.get('subject_code'))}",
                                 f"Age {e(s.get('age'))}" if s.get("age") else "",
                                 f"Height {e(s.get('height_cm'))} cm" if s.get("height_cm") else "",
                                 f"Shoes: {e(s.get('shoes'))}" if s.get("shoes") else "",
                                 f"Walking aid: {e(s.get('walking_aid'))}" if s.get("walking_aid") else ""] if x)
    setup = " · ".join(f"{k}: {v['distance_m']} m apart, {v['angle_deg']}° between views" for k, v in (r.get("setup") or {}).items())
    cams = " · ".join(f"Camera {k}: {v['size'][0]}×{v['size'][1]}, {v['fps']} fps" for k, v in r["cameras"].items())
    lead = ""
    if speed and speed["value"] is not None:
        lead = (f"<p class='lead'>Walking speed <b>{fmt(speed['value'], 'm/s')}</b> "
                f"({e(STATUS_WORD.get(speed.get('status'), '').lower())}; typical {typical_text(speed)}). "
                f"Based on {r['strides']['l']} left and {r['strides']['r']} right strides.</p>")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>FootScope Lab report – {e(s.get('subject_code'))}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
@page{{size:A4;margin:14mm}}
body{{font:11pt/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#13211E;max-width:190mm;margin:0 auto;padding:10px}}
h1{{font-size:18pt;margin:0}} h2{{font-size:13pt;margin:16px 0 6px;border-bottom:1px solid #84948F}}
.banner{{border:2px solid #13211E;padding:8px 10px;margin:8px 0;font-weight:600}}
.meta{{color:#4F5F5B;font-size:9.5pt}} .lead{{font-size:12pt}}
table{{width:100%;border-collapse:collapse;font-size:9.5pt}} th,td{{border-bottom:1px solid #DAE4E1;padding:5px 4px;text-align:left;vertical-align:top}}
th{{font-size:8.5pt;color:#4F5F5B}} td.n{{text-align:right;white-space:nowrap}} .h{{color:#4F5F5B;font-size:8.5pt;font-weight:400}}
ul{{padding-left:18px}} li.bad b{{color:#B91C1C}} li.warn b{{color:#92400E}}
.charts{{display:flex;gap:10px;flex-wrap:wrap}} .sign{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;margin-top:28px}}
.sign div{{border-top:1px solid #13211E;padding-top:4px;font-size:9pt}} .notes{{height:60px;border:1px solid #84948F;margin-top:6px}}
@media print{{.noprint{{display:none}} h2{{break-after:avoid}} tr{{break-inside:avoid}}}}
</style></head><body>
<button class="noprint" onclick="print()" style="float:right;font-size:12pt;padding:8px 14px">Print / save as PDF</button>
<h1>FootScope Lab – walking report</h1>
<div class="meta">{who}<br>Recorded {e(r.get('created'))} · {e(s.get('id'))}</div>
<div class="banner">{e(BANNER)}</div>
{lead}
<h2>Main measurements</h2>
<table><tr><th>Measure</th><th>Result</th><th>Typical range</th><th>Reading</th><th>Confidence</th></tr>{rows(core)}</table>
<h2>Knee and hip movement over one stride</h2>
<div class="charts">{curve_svg(r.get('curves', {}), 'knee_flexion', 'Knee bend')}{curve_svg(r.get('curves', {}), 'hip_flexion', 'Hip swing')}</div>
<h2>Experimental measures (less reliable from two phones)</h2>
<table><tr><th>Measure</th><th>Result</th><th>Typical range</th><th>Reading</th><th>Confidence</th></tr>{rows(expm)}</table>
<h2>Quality of this recording</h2><ul>{flags}</ul>
<h2>Not measured by this system</h2><p>{e('; '.join(r.get('not_measured', [])))}.</p>
<h2>How it was measured</h2>
<p class="meta">{e(cams)}<br>{e(setup)}<br>Lined up by: {e(r['sync'].get('method'))} · cameras agree within {e(r.get('reprojection_px'))} px ·
body points: {e(r.get('backend'))} · FootScope Lab {e(r.get('version'))} · processed in {e(r.get('processing_s'))} s on this computer.
Nothing was uploaded to the internet.</p>
<p class="meta">{e(LIMITS)}</p>
<p class="meta">Typical ranges from: {e('; '.join(sources))}.</p>
<h2>Clinician notes</h2><div class="notes"></div>
<div class="sign"><div>Examiner</div><div>Signature</div><div>Date</div></div>
</body></html>"""
