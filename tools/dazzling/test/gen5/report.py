"""Evidence images and the HTML report of the Gen 5 battle suite."""
import html
import json
import os
import time

from . import img as I

COLORS = {
    "enemy": (255, 40, 40), "player": (255, 0, 255), "shadow": (20, 20, 20), "pad": (255, 230, 0),
    "healthbox": (0, 240, 255), "strip": (255, 255, 255), "menu": (0, 255, 0), "tray": (255, 140, 0),
    "hd": (0, 140, 255), "particles": (255, 255, 255), "copy": (60, 255, 60), "highlight": (255, 0, 0),
}


def overlay(im, g, points=None, highlight=None):
    """Draws the inspect gen5 rects of sample g onto image im (in place)."""
    if not g:
        return im
    w, h, _ = im
    sx, sy = w / 342.0, h / 192.0

    def R(r):
        return (r[0] * sx, r[1] * sy, r[2] * sx, r[3] * sy)

    t = max(1, int(round(sx * 0.7)))
    for b in g.get("battlers") or []:
        if b.get("pad"):
            I.draw_rect(im, R(b["pad"]), COLORS["pad"], 1)
        if b.get("shadow"):
            I.draw_rect(im, R(b["shadow"]), COLORS["shadow"], t)
        if b.get("visible") and b.get("rect"):
            I.draw_rect(im, R(b["rect"]), COLORS["player" if b.get("player") else "enemy"], t)
    hud = g.get("hud") or {}
    for hb in hud.get("healthboxes") or []:
        if hb.get("visible") and hb.get("rect"):
            I.draw_rect(im, R(hb["rect"]), COLORS["healthbox"], t)
    strip = hud.get("strip") or {}
    if strip.get("visible"):
        I.draw_rect(im, R(strip["rect"]), COLORS["strip"], 1)
    menu = hud.get("menu") or {}
    if menu.get("visible"):
        I.draw_rect(im, R(menu["rect"]), COLORS["menu"], t)
    for tr in hud.get("trays") or []:
        if tr.get("visible") and tr.get("rect"):
            I.draw_rect(im, R(tr["rect"]), COLORS["tray"], t)
    hd = hud.get("hd") or {}
    if hd.get("active"):
        for k in ("buttons", "moves", "party", "cards"):
            for e in hd.get(k) or []:
                I.draw_rect(im, R(e["rect"]), COLORS["hd"], t)
    anim = g.get("anim") or {}
    for e in anim.get("emitters") or []:
        if e.get("c"):
            I.draw_cross(im, e["c"][0] * sx, e["c"][1] * sy, COLORS["particles"], size=int(4 * sx))
    for c in anim.get("copies") or []:
        if c.get("rect"):
            I.draw_rect(im, R(c["rect"]), COLORS["copy"], t)
    for (x, y) in points or []:
        I.draw_cross(im, x * sx, y * sy, COLORS["highlight"], size=int(7 * sx))
    if highlight:
        I.draw_rect(im, R(highlight), COLORS["highlight"], t + 1)
    return im


def evidence_png(bmp, g, out_png, points=None, highlight=None, width=1024):
    im = I.load_bmp(bmp)
    if im[0] > width:
        im = I.scale_to(im, width, im[1] * width // im[0])
    overlay(im, g, points, highlight)
    I.save_png(out_png, im)
    return out_png


def thumb_png(bmp, out_png, width=256, g=None):
    im = I.load_bmp(bmp)
    im = I.scale_to(im, width, im[1] * width // im[0])
    if g is not None:
        overlay(im, g)
    I.save_png(out_png, im)
    return out_png


def sheet_png(bmps_and_samples, out_png, cols=4, tile=320):
    tiles = []
    for bmp, g in bmps_and_samples:
        im = I.load_bmp(bmp)
        im = I.scale_to(im, tile, im[1] * tile // im[0])
        overlay(im, g)
        tiles.append(im)
    I.save_png(out_png, I.contact_sheet(tiles, cols, tile))
    return out_png


CSS = """
body{font-family:-apple-system,Helvetica,sans-serif;background:#16181d;color:#e6e6e6;margin:20px}
a{color:#7cc4ff} table{border-collapse:collapse;margin:8px 0} td,th{border:1px solid #333;padding:3px 7px;font-size:13px}
th{background:#23262e} .fail{color:#ff6b6b;font-weight:600} .warn{color:#ffc35c} .pass{color:#6bdc8b} .info{color:#9aa}
.skip{color:#9aa} img{image-rendering:pixelated;border:1px solid #333} .case{border:1px solid #333;margin:12px 0;padding:8px;background:#1c1f25}
.thumbs{display:flex;flex-wrap:wrap;gap:6px} .thumbs figure{margin:0;width:260px;font-size:11px} code{color:#ffd28a}
.legend span{display:inline-block;padding:1px 6px;margin-right:6px;border-radius:3px;color:#000;font-size:12px}
"""


def _rel(path, root):
    return os.path.relpath(path, root) if path else None


def write_html(out_dir, meta, results, timings, elevation_rows, galleries, layout_rows=None):
    p = os.path.join(out_dir, "index.html")
    e = html.escape
    layers = ["moves", "stats", "species", "flows"]
    H = []
    H.append(f"<!doctype html><meta charset=utf-8><title>Gen 5 battle suite</title><style>{CSS}</style>")
    H.append(f"<h1>Gen 5 battle suite: {e(meta['tier'])} tier</h1>")
    H.append(f"<p>{e(meta['when'])} &middot; build <code>{e(meta['game'])}</code> &middot; git <code>{e(meta['git'])}</code> "
             f"&middot; settings {e(', '.join(meta['settings']))} &middot; wall {meta['wall']:.0f}s with -j {meta['jobs']}</p>")
    H.append("<div class=legend>Overlay: <span style='background:#ff2828'>foe sprite</span><span style='background:#ff00ff'>player sprite</span>"
             "<span style='background:#00f0ff'>healthbox</span><span style='background:#00ff00'>command menu</span>"
             "<span style='background:#fff'>text strip / particle centroid</span><span style='background:#ffe600'>pad</span>"
             "<span style='background:#ff8c00'>party tray</span><span style='background:#008cff'>HD HUD</span>"
             "<span style='background:#3cff3c'>battler copy</span><span style='background:#ff0000'>offending point</span></div>")
    # summary
    H.append("<h2>Summary</h2><table><tr><th>layer</th><th>cases</th><th>pass</th><th>fail</th><th>warn only</th>"
             "<th>crash</th><th>softlock/timeout</th><th>wall (s)</th></tr>")
    for layer in layers + ["skipped"]:
        rs = [r for r in results if r["layer"] == layer]
        if not rs:
            continue
        n = len(rs)
        fails = sum(r["status"] == "fail" for r in rs)
        warns = sum(r["status"] == "warn" for r in rs)
        passes = sum(r["status"] == "pass" for r in rs)
        crashes = sum(r.get("outcome") == "crash" for r in rs)
        stuck = sum(r.get("outcome") in ("softlock", "timeout") for r in rs)
        wall = sum(r.get("wall", 0) for r in rs)
        H.append(f"<tr><td>{layer}</td><td>{n}</td><td class=pass>{passes}</td><td class=fail>{fails}</td>"
                 f"<td class=warn>{warns}</td><td>{crashes}</td><td>{stuck}</td><td>{wall:.0f}</td></tr>")
    H.append("</table>")
    # rule table
    rules = {}
    for r in results:
        for f in r["findings"]:
            k = (f["rule"], f["severity"])
            rules.setdefault(k, []).append(r["id"])
    H.append("<h2>Findings by rule</h2><table><tr><th>rule</th><th>severity</th><th>cases</th><th>examples</th></tr>")
    sev_order = {"fail": 0, "warn": 1, "info": 2}
    for (rule, sev), ids in sorted(rules.items(), key=lambda kv: (sev_order.get(kv[0][1], 3), -len(set(kv[1])))):
        uniq = sorted(set(ids))
        ex = ", ".join(f"<a href='#{e(i)}'>{e(i)}</a>" for i in uniq[:6])
        H.append(f"<tr><td><code>{e(rule)}</code></td><td class={sev}>{sev}</td><td>{len(uniq)}</td><td>{ex}</td></tr>")
    H.append("</table>")
    # layout
    if layout_rows:
        H.append("<h2>Layout and occlusion</h2><p>Rules: the foe sprite may be covered by a HUD element by at most 3%; "
                 "the top half of the player's back sprite by at most 3%; healthboxes never overlap; the text strip never "
                 "covers the foe; sprites stay in the view at rest (the player's bottom crop and a left crop up to half of it excepted). <b>fail</b> = at rest "
                 "(camera home, resting zoom, no animation); <b>warn</b> (<code>_transition</code>) = intro, send-out or camera "
                 "move. Every sample of every case is checked.</p>")
        H.append("<table><tr><th>rule</th><th>pair</th><th>HUD</th><th>severity</th><th>cases</th><th>max overlap</th>"
                 "<th>species involved</th><th>evidence (worst)</th></tr>")
        for g in layout_rows:
            sp = ", ".join(s_[8:].lower() for s_ in g["species"][:25]) + (" ..." if len(g["species"]) > 25 else "")
            ev = f"<a href='{e(_rel(g['png'], out_dir))}'><img src='{e(_rel(g['png'], out_dir))}' width=200></a>" if g.get("png") else ""
            H.append(f"<tr><td><code>{e(g['rule'])}</code></td><td>{e(g['pair'])}</td><td>{e(g['settings'])}</td>"
                     f"<td class={g['severity']}>{g['severity']}</td><td>{len(g['cases'])}</td><td>{g['max_pct']:.0%}</td>"
                     f"<td>{e(sp)}</td><td>{ev}<br><a href='#{e(g.get('worst', ''))}'>{e(g.get('worst', ''))}</a></td></tr>")
        H.append("</table>")
    # timings
    H.append("<h2>Timings</h2><table><tr><th>phase</th><th>seconds</th></tr>")
    for k, v in timings.items():
        H.append(f"<tr><td>{e(k)}</td><td>{v:.1f}</td></tr>")
    H.append("</table>")
    # elevation
    if elevation_rows:
        H.append("<h2>Foe elevation (species sweep)</h2><p>lift = shadow centre y minus the sprite's opaque bottom y, in canvas px "
                 "(342x192). Floaters are species with Platinum <code>addl_y_offset</code> &ge; 8; expected lift = "
                 "0.5 &times; addl_y_offset &times; px per sprite row. For verifying H2's flying-elevation fix.</p>")
        H.append("<table><tr><th>species</th><th>addl_y_offset</th><th>elev (world)</th><th>lift px</th><th>expected px</th><th>verdict</th></tr>")
        for row in elevation_rows:
            v = row.get("verdict", "")
            H.append(f"<tr><td>{e(row['species'])}</td><td>{row['addl']}</td><td>{row['elev']}</td><td>{row['lift']}</td>"
                     f"<td>{row.get('expected', '')}</td><td class={'fail' if v == 'grounded' else 'pass'}>{v}</td></tr>")
        H.append("</table>")
    # failing cases
    H.append("<h2>Failing and warning cases</h2>")
    for r in results:
        if r["status"] not in ("fail", "warn"):
            continue
        H.append(f"<div class=case id='{e(r['id'])}'><b>{e(r['id'])}</b> <span class={r['status']}>{r['status']}</span> "
                 f"&middot; {e(r['title'])} &middot; {e(r['settings'])} &middot; outcome {e(str(r.get('outcome')))} "
                 f"&middot; {r.get('frames', 0)} frames, {r.get('wall', 0):.1f}s")
        H.append("<ul>")
        for f in r["findings"]:
            if f["severity"] == "info":
                continue
            fr = f" frame {f['frame']}" if f.get("frame") is not None else ""
            H.append(f"<li class={f['severity']}><code>{e(f['rule'])}</code>{fr}: {e(f['detail'])}</li>")
        H.append("</ul>")
        if r.get("stderr"):
            H.append(f"<pre>{e(r['stderr'][-1500:])}</pre>")
        imgs = [f.get("png") for f in r["findings"] if f.get("png")]
        seen = set()
        for pth in imgs:
            if pth in seen:
                continue
            seen.add(pth)
            H.append(f"<a href='{e(_rel(pth, out_dir))}'><img src='{e(_rel(pth, out_dir))}' width=512></a> ")
        if r.get("sheet"):
            H.append(f"<br><a href='{e(_rel(r['sheet'], out_dir))}'><img src='{e(_rel(r['sheet'], out_dir))}' width=900></a>")
        H.append("</div>")
    # galleries
    for title, items in galleries:
        if not items:
            continue
        H.append(f"<h2>{e(title)}</h2><div class=thumbs>")
        for thumb, caption, status in items:
            H.append(f"<figure><a href='{e(_rel(thumb, out_dir))}'><img src='{e(_rel(thumb, out_dir))}' width=256></a>"
                     f"<figcaption class={status}>{e(caption)}</figcaption></figure>")
        H.append("</div>")
    # skipped
    sk = [r for r in results if r["status"] == "skip"]
    if sk:
        H.append("<h2>Skipped</h2><ul>")
        for r in sk:
            H.append(f"<li>{e(r['id'])}: {e(r['title'])} &mdash; {e(r.get('reason', ''))}</li>")
        H.append("</ul>")
    # not exercised
    ne = [(r["id"], f["detail"]) for r in results for f in r["findings"] if f["rule"] == "move_not_exercised"]
    if ne:
        H.append(f"<h2>Moves not exercised ({len(ne)})</h2><p>The move did not play its animation in the test battle "
                 "(it failed, or its condition was not met); no verdict.</p><ul>")
        for cid, d in ne:
            H.append(f"<li>{e(cid)}: {e(d)}</li>")
        H.append("</ul>")
    with open(p, "w") as f:
        f.write("\n".join(H))
    return p


def write_json(out_dir, meta, results, timings):
    p = os.path.join(out_dir, "results.json")
    with open(p, "w") as f:
        json.dump({"meta": meta, "timings": timings, "results": results}, f, indent=1, default=str)
    return p


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")
