"""Rules of the Gen 5 battle suite, evaluated on `inspect gen5` samples.

Every rect is [x, y, w, h] in the 342 x 192 wide battle canvas (see
src/port/headless_inspect_gen5.c). A Violation names the rule, the frame, the element pair and
the overlap, and keeps the sample so the report can draw it.
"""
CANVAS_W, CANVAS_H = 342.0, 192.0

# Layout thresholds
ENEMY_HUD_MAX = 0.03  # fraction of the enemy sprite a HUD element may cover
PLAYER_TOP_HUD_MAX = 0.03  # fraction of the player's top half a HUD element may cover
# ... except the text strip: the BW composition crops the back sprite at the bottom, under the strip
PLAYER_TOP_STRIP_MAX = 0.5
# The BW composition puts the player's back sprite in the bottom-left corner: it may leave the view
# through the bottom, and through the left edge up to this share of its opaque width
PLAYER_LEFT_CROP_MAX = 0.5
STRIP_ENEMY_MAX = 0.0  # the text strip never covers the enemy
HEALTHBOX_OVERLAP_MAX = 0.0
ENEMY_OCCLUDED_MAX = 0.10  # fraction of the foe's opaque sprite the player's back sprite may cover
VIEWPORT_TOL = 1.0  # px
# Move-effect placement: a battler's rect grows by max(EFFECT_TOL_PX, EFFECT_TOL_FRAC * size)
EFFECT_TOL_PX = 14.0
EFFECT_TOL_FRAC = 0.35

FLOATER_MIN_ADDL_Y = 8  # Platinum sprite_data addl_y_offset at or above: the mon floats
GROUND_ELEV = 0.40  # battle_gen5_cam.c kSinglePlayerPos / kSingleEnemyPos y: a battler standing on its pad


def area(r):
    return max(0.0, r[2]) * max(0.0, r[3]) if r else 0.0


def inter(a, b):
    if not a or not b:
        return 0.0
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def top_half_rect(r):
    return [r[0], r[1], r[2], r[3] / 2.0] if r else None


def top_half(r):
    return [r[0], r[1], r[2], r[3] / 2.0] if r else None


def grow(r, tol_px, tol_frac):
    gx = max(tol_px, tol_frac * r[2])
    gy = max(tol_px, tol_frac * r[3])
    return [r[0] - gx, r[1] - gy, r[2] + 2 * gx, r[3] + 2 * gy]


def contains(r, x, y):
    return r is not None and r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]


def centre(r):
    return (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0)


def dist_to_rect(r, x, y):
    dx = max(r[0] - x, 0.0, x - (r[0] + r[2]))
    dy = max(r[1] - y, 0.0, y - (r[1] + r[3]))
    return (dx * dx + dy * dy) ** 0.5


class Violation:
    def __init__(self, rule, frame, pair, pct, detail="", gen5=None, severity="fail"):
        self.rule = rule
        self.frame = frame
        self.pair = pair
        self.pct = pct
        self.detail = detail
        self.gen5 = gen5
        self.severity = severity
        self.shot = None  # bmp path of the offending frame, when taken

    def key(self):
        return (self.rule, self.pair)

    def to_json(self):
        return {"rule": self.rule, "frame": self.frame, "pair": self.pair, "pct": round(self.pct, 4),
                "detail": self.detail, "severity": self.severity, "shot": self.shot}


def opaque_cells(b, top_half=False):
    """The battler's opaque cells as canvas rects (16 x 12 grid over its quad, from the renderer's
    occupancy bits), or None when the sample has no grid."""
    occ, q = b.get("occ"), b.get("quad")
    if not occ or not q or not any(occ):
        return None
    rows = [r for r in range(12) if occ[r]]
    if top_half:
        rows = rows[:max(1, (len(rows) + 1) // 2)]
    cw, ch = q[2] / 16.0, q[3] / 12.0
    return [[q[0] + c * cw, q[1] + r * ch, cw, ch] for r in rows for c in range(16) if occ[r] >> c & 1]


def sprite_overlap(b, rects, top_half=False):
    """Fraction of the battler's opaque area under the HUD rects (cell-accurate when the occupancy
    grid is there, else the opaque bounding box)."""
    cells = opaque_cells(b, top_half)
    if cells is None:
        r = top_half_rect(b["rect"]) if top_half else b["rect"]
        a = area(r)
        return sum(inter(r, x) for x in rects) / a if a > 1 else 0.0
    total = sum(area(c) for c in cells)
    if total <= 1:
        return 0.0
    return sum(inter(c, x) for c in cells for x in rects) / total


def enemy_occlusion(g):
    """Fraction of the foe's opaque sprite covered by the player's opaque back sprite (drawn in
    front of it), cell-accurate on both 16x12 grids (else the opaque bounding boxes); None when
    either battler isn't drawn."""
    enemy, player = battler(g, False), battler(g, True)
    if not enemy or not player or not enemy.get("visible") or not player.get("visible"):
        return None
    er, pr = enemy.get("rect"), player.get("rect")
    if not er or not pr or area(er) <= 1 or area(pr) <= 1:
        return None
    if inter(er, pr) <= 0:
        return 0.0
    ec, pc = opaque_cells(enemy), opaque_cells(player)
    if ec is None or pc is None:
        return inter(er, pr) / area(er)
    total = sum(area(c) for c in ec)
    if total <= 1:
        return 0.0
    pc = [c for c in pc if inter(c, er) > 0]
    return sum(inter(a, b) for a in ec for b in pc) / total


def battler(g, side_player):
    for b in g.get("battlers") or []:
        if b.get("player") == side_player and b.get("b") in (0, 1):
            return b
    return None


def hud_elements(g):
    """(name, rect) of every HUD element visible in this sample."""
    out = []
    hud = g.get("hud") or {}
    for hb in hud.get("healthboxes") or []:
        if hb.get("visible") and hb.get("rect"):
            out.append((f"healthbox{hb['b']}", hb["rect"], hb.get("parts") or [hb["rect"]]))
    strip = hud.get("strip") or {}
    if strip.get("visible") and strip.get("alpha", 0) > 0.0:
        out.append(("text_strip", strip["rect"], [strip["rect"]]))
    menu = hud.get("menu") or {}
    if menu.get("visible") and menu.get("rect") and menu["rect"][2] > 0:
        out.append(("command_menu", menu["rect"], [menu["rect"]]))
    for t in hud.get("trays") or []:
        if t.get("visible") and t.get("rect"):
            out.append((f"party_tray{t['side']}", t["rect"], [t["rect"]]))
    hd = hud.get("hd") or {}
    if hd.get("active"):
        for i, e in enumerate(hd.get("buttons") or []):
            out.append((f"hd_button{i}", e["rect"], [e["rect"]]))
        for i, e in enumerate(hd.get("moves") or []):
            out.append((f"hd_move{i}", e["rect"], [e["rect"]]))
        for e in hd.get("party") or []:
            out.append((f"hd_party{e['side']}", e["rect"], [e["rect"]]))
        for i, e in enumerate(hd.get("cards") or []):
            out.append((f"hd_card{i}", e["rect"], [e["rect"]]))
        dlg = hd.get("dialogue") or {}
        if dlg.get("visible") and dlg.get("rect") and dlg["rect"][2] > 0:
            out.append(("hd_dialogue", dlg["rect"], [dlg["rect"]]))
    return out


REST_ZOOM_MIN = 1.25  # older builds: battle_gen5_cam.c GEN5_REST_ZOOM 1.3, the resting view has finished zooming out
REST_BLEND_MIN = 0.95  # the adaptive resting framing (rest_blend) has eased in (its fit can shift the view ~50 px)


def rest_settled(cam):
    """The resting framing has eased in: rest_blend (the adaptive resting framing, its zoom varies
    per matchup) or, from builds without it, the fixed resting zoom."""
    if "rest_blend" in cam:
        # rest_easing: the view is still easing to a new fit (a switch-in, a new idle frame)
        return cam.get("rest_blend", 0) >= REST_BLEND_MIN and not cam.get("rest_easing")
    return cam.get("rest_zoom", 0) >= REST_ZOOM_MIN


def at_rest(g):
    """The frames the player reads: camera home and still, resting zoom reached, no animation."""
    cam = g.get("cam") or {}
    anim = g.get("anim") or {}
    # "moving" stays set during the menu's idle drift, which is part of the resting view
    return (bool(cam.get("at_home")) and cam.get("phase") == "idle"
            and rest_settled(cam) and not anim.get("active"))


def layout_violations(g, frame, doubles_ok=False):
    """The occlusion / layout rules on one sample (singles; doubles are legacy and skipped).
    A violation at rest (camera home, no animation: the frames the player reads) is a fail; one
    during the intro, a send-out or a camera move is a warning."""
    out = _layout_violations(g, frame, doubles_ok)
    if not at_rest(g):
        for v in out:
            v.severity = "warn"
            v.rule = v.rule + "_transition"
    return out


def _layout_violations(g, frame, doubles_ok=False):
    out = []
    if g.get("doubles") and not doubles_ok:
        return out
    enemy = battler(g, False)
    player = battler(g, True)
    huds = hud_elements(g)
    phase = (g.get("cam") or {}).get("phase")
    ctx = f"cam={phase}{' rest' if at_rest(g) else ''}"
    if enemy and enemy.get("visible") and enemy.get("rect"):
        er = enemy["rect"]
        ea = area(er)
        if ea > 1:
            for name, r, parts in huds:
                if inter(er, r) <= 0:
                    continue
                pct = sprite_overlap(enemy, parts)
                if name == "text_strip":
                    if pct > STRIP_ENEMY_MAX + 1e-6:
                        out.append(Violation("strip_covers_enemy", frame, f"enemy/{name}", pct, ctx, g))
                elif pct > ENEMY_HUD_MAX:
                    out.append(Violation("enemy_hud_overlap", frame, f"enemy/{name}", pct, ctx, g))
    if player and player.get("visible") and player.get("rect"):
        th = top_half(player["rect"])
        ta = area(th)
        if ta > 1:
            for name, r, parts in huds:
                if inter(th, r) <= 0:
                    continue
                pct = sprite_overlap(player, parts, top_half=True)
                if pct > (PLAYER_TOP_STRIP_MAX if name == "text_strip" else PLAYER_TOP_HUD_MAX):
                    out.append(Violation("player_top_hud_overlap", frame, f"player_top/{name}", pct, ctx, g))
    occl = enemy_occlusion(g)
    if occl is not None and occl > ENEMY_OCCLUDED_MAX:
        out.append(Violation("enemy_occluded_by_player", frame, "enemy/player", occl, ctx, g))
    hbs = [(n, p) for n, r, p in huds if n.startswith("healthbox")]
    for i in range(len(hbs)):
        for j in range(i + 1, len(hbs)):
            a = sum(inter(x, y) for x in hbs[i][1] for y in hbs[j][1])
            small = min(sum(area(x) for x in hbs[i][1]), sum(area(y) for y in hbs[j][1])) or 1.0
            if a / small > HEALTHBOX_OVERLAP_MAX + 1e-6:
                out.append(Violation("healthbox_overlap", frame, f"{hbs[i][0]}/{hbs[j][0]}", a / small, ctx, g))
    if at_rest(g):
        for b, name in ((enemy, "enemy"), (player, "player")):
            if not b or not b.get("visible") or not b.get("rect"):
                continue
            r = b["rect"]
            # the player may be cropped by the bottom edge and partly by the left one
            left_tol = VIEWPORT_TOL + (PLAYER_LEFT_CROP_MAX * r[2] if name == "player" else 0.0)
            bad = r[0] < -left_tol or r[1] < -VIEWPORT_TOL or r[0] + r[2] > CANVAS_W + VIEWPORT_TOL
            if name == "enemy":
                bad = bad or r[1] + r[3] > CANVAS_H + VIEWPORT_TOL
            if bad:
                out_px = max(-r[0] - (left_tol - VIEWPORT_TOL), -r[1], r[0] + r[2] - CANVAS_W,
                             (r[1] + r[3] - CANVAS_H) if name == "enemy" else 0)
                out.append(Violation("sprite_out_of_view", frame, f"{name}/viewport", out_px / max(r[2], r[3], 1),
                                     f"{ctx} rect={[round(v, 1) for v in r]}", g))
    return out


def effect_points(g):
    """Screen points of the active move effect: particle centroids (or emitter positions) and the
    centres of the OAM copies drawn on the billboards."""
    pts = []
    anim = g.get("anim") or {}
    for e in anim.get("emitters") or []:
        if e.get("hidden"):
            continue
        if e.get("c") and e.get("n", 0) > 0:
            pts.append(("particles", e["c"][0], e["c"][1]))
    for c in anim.get("copies") or []:
        if c.get("mapped") and c.get("rect"):
            x, y = centre(c["rect"])
            pts.append(("copy", x, y))
    return pts


def leftovers(g):
    """What is still drawn by the animation layer in a sample at the command menu."""
    anim = g.get("anim") or {}
    out = []
    n = sum(1 for e in anim.get("emitters") or [] if e.get("n", 0) > 0 and not e.get("hidden"))
    if n:
        out.append(f"{n} particle emitter(s)")
    if anim.get("copies"):
        out.append(f"{len(anim['copies'])} battler copy sprite(s)")
    if anim.get("sprites"):
        out.append(f"{len(anim['sprites'])} effect sprite(s)")
    if anim.get("active"):
        out.append("animation still active")
    return out
