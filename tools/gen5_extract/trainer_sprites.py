#!/usr/bin/env python3
"""Gen 5 trainer animation strips and their timing schedule (throw_schedule.json).

For every Platinum trainer class NNN (the TRAINER_CLASS_* enum position, the same numbering as front_NNN.png):

* front_intro_NNN.png: the trainer's encounter animation, a horizontal strip of fw x fh frames (80x80 unless a
  sprite needs more room; the schedule gives the size and the origin), each frame a full composed pose.
  - Classes with a Black 2 multi-cell sprite (MCSS) play it, as Platinum Reforged's BW2 battle (the source of
    battle.gif) does: Black 2's sprite of the same character for the Sinnoh Gym Leaders and Cynthia (Black 2's World
    Tournament sprites), and for the classes Reforged retextures, Black 2's sprite recoloured to Platinum's look by
    Reforged's own retexture settings, read from the Reforged checkout at extraction time. The animation is the
    MCSS's first multi-cell animation, rendered tick by tick (60 ticks a second) and merged into one frame per
    distinct pose. battle.gif plays it as the trainer's colour returns (the Youngster's arm comes up to his face,
    GIF frames ~171-199), not at the send-out.
  - Other classes with a Platinum cell-animated intro (Elite Four, frontier brains...): Platinum's own intro
    (the longest front_anim.json sequence), composed through front_cell.json as the DS draws it (per-cell OAM
    offsets), with the NANR delays.
* front_throw_NNN.png: the send-out pose. Neither Platinum nor battle.gif has an opponent throw animation: in the
  GIF the Youngster holds his idle pose, the ball pops in over his cap (ball_spawn) and he fades out in place. So it
  is one 80x80 frame, the idle pose, with release 0. For the Black 2 classes front_NNN.png is replaced by the same
  idle pose, so the intro, the idle and the send-out all match.
* back_throw_<name>.png: the player's/partner's back throw (back_anim.json sequence 1) composed the same way.
  The legacy back_<name>.png 5-frame strips skip the per-cell OAM offsets and frames 5-7; these are complete.

Durations are DS frames (1/60 s). See README.md "Gen 5 throw assets: loader contract".
"""
import json
import os
import sys
import types

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import dsgfx as g  # noqa: E402

FRAME = 80
B2_ORIGIN = (40, 80)  # MCSS origin (feet) in Platinum's 80x80 frame: Reforged's FRONT_SCALE 1.0 layout
PT_ORIGIN = (40, 40)  # Platinum cell origin: the frame's centre

# Platinum class directory -> Black 2 sprite directory (pokebw2 res/trainers/sprites/front/<name>) of the same
# character: Black 2's World Tournament Sinnoh leaders (sprites 129-136) and Cynthia (91), which Reforged uses
B2_SAME_CHARACTER = {
    "leader_roark": "roark",
    "leader_gardenia": "gardenia",
    "leader_fantina": "fantina",
    "leader_maylene": "maylene",
    "leader_wake": "wake",
    "leader_byron": "byron",
    "leader_cheren": "leader_cheren",
    "leader_candice": "candice",
    "leader_volkner": "volkner",
    "champion_cynthia": "pkmn_trainer_cynthia",
}

# Where the ball appears at send-out, in the 80x80 send-out frame's pixels. battle.gif (GIF frame 253): the ball
# pops in over the Youngster's cap above his ball hand, 16 px left of his centre and 53 px above his feet, while he
# fades out in place; elsewhere the same rule from the idle pose's bounding box (its left 8 %, 3 px below its top)
BALL_SPAWN_OVERRIDES = {"youngster": [24, 27]}


def ball_spawn(img, pdir):
    if pdir in BALL_SPAWN_OVERRIDES:
        return BALL_SPAWN_OVERRIDES[pdir]
    b = img.bbox() or (0, 0, img.w, img.h)
    return [b[0] + round(0.08 * (b[2] - b[0])), b[1] + 3]

# The legacy back throw (battle_display.c Task_ThrowTrainerBall): the ball leaves the hand when the back
# animation reaches animFrame 3; the per-frame hand offsets (from the sprite's centre, DS pixels) for
# backSpriteIdx 0/1 (player male/female) are its v5 table
BACK_RELEASE_ANIM_FRAME = 3
BACK_HAND_OFFSETS = {
    "player_male": [None, [-34, 4], [-28, -11], [50, -12]],
    "player_female": [None, [-34, 4], [-28, -11], [50, -12], [50, -12]],
}
BACK_STRIPS = {
    "player_male": "back_player_m",
    "player_female": "back_player_f",
    "rival": "back_rival",
    "trainer_cheryl": "back_cheryl",
    "trainer_riley": "back_riley",
    "trainer_marley": "back_marley",
    "trainer_buck": "back_buck",
    "trainer_mira": "back_mira",
}


# ---------------------------------------------------------------------------------------------------------------
# Reforged retexture settings, run against our stdlib images through a tiny PIL-like shim


class _Pix:
    def __init__(self, img):
        self.img = img

    def __getitem__(self, xy):
        x, y = xy
        return self.img.pix[y * self.img.w + x]

    def __setitem__(self, xy, v):
        x, y = xy
        self.img.pix[y * self.img.w + x] = v


class _TexShim:
    """The parts of PIL.Image (mode P) the retexture settings use."""

    def __init__(self, img):
        self.img = img

    @property
    def size(self):
        return (self.img.w, self.img.h)

    @property
    def width(self):
        return self.img.w

    @property
    def height(self):
        return self.img.h

    def load(self):
        return _Pix(self.img)

    def getpixel(self, xy):
        return self.img.get(*xy)

    def putpixel(self, xy, v):
        self.img.put(xy[0], xy[1], v)

    def getpalette(self):
        flat = []
        for c in self.img.palette:
            flat += list(c)
        return flat + [0] * (768 - len(flat))

    def putpalette(self, flat):
        self.img.palette = [tuple(flat[i:i + 3]) for i in range(0, min(len(flat), 768), 3)]

    def copy(self):
        return _TexShim(self.img.copy())

    def crop(self, box):
        x0, y0, x1, y1 = box
        return _TexShim(self.img.crop(x0, y0, x1 - x0, y1 - y0))

    def paste(self, src, box=None, mask=None):
        if isinstance(src, int):
            x0, y0, x1, y1 = box
            for y in range(max(0, y0), min(self.img.h, y1)):
                for x in range(max(0, x0), min(self.img.w, x1)):
                    self.img.put(x, y, src)
            return
        s = src.img
        bx, by = box[:2] if box else (0, 0)
        m = mask.img if isinstance(mask, _TexShim) else None
        for y in range(s.h):
            for x in range(s.w):
                tx, ty = bx + x, by + y
                if not (0 <= tx < self.img.w and 0 <= ty < self.img.h):
                    continue
                if mask is not None and not (m.get(x, y) if m else s.get(x, y)):
                    continue
                self.img.put(tx, ty, s.get(x, y))


class Reforged:
    """Imports Reforged's retexture settings (tools/port/retexture*.py, make_trainer_sprites.RETEXTURES)."""

    def __init__(self, port_dir):
        self.ok = False
        self.retextures = {}
        if not port_dir or not os.path.isdir(port_dir):
            return
        if "PIL" not in sys.modules:
            pil = types.ModuleType("PIL")
            img = types.ModuleType("PIL.Image")
            img.Image = object
            img.NEAREST = 0
            pil.Image = img
            sys.modules["PIL"] = pil
            sys.modules["PIL.Image"] = img
        sys.path.insert(0, port_dir)
        try:
            import make_trainer_sprites as mts
            import retexture
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: Reforged retexture settings not importable ({e}); no retextured trainers")
            return
        self.retexture = retexture
        self.mts = mts
        for cls, modname in mts.RETEXTURES.items():
            try:
                self.retextures[cls] = __import__(modname)
            except Exception as e:  # noqa: BLE001
                print(f"WARNING: {modname}: {e}")
        self.ok = True


def _sprite_dict(sp):
    def seqs(lst):
        return [(s.mode, [(f.index, f.px, f.py, f.dur, f.rot, f.sx, f.sy) for f in s.frames]) for s in lst]
    return {
        "tex": _TexShim(sp.tex),
        "rects": [tuple(q[0]) for q in sp.quads],
        "nanr": seqs(sp.nanr),
        "nmcr": [[(seq, x, y, (inst << 8) | 0x21) for seq, x, y, inst in mc] for mc in sp.nmcr],
        "nmar": seqs(sp.nmar),
    }


def _still_pose(sp):
    """retexture.still_pose: the earliest tick of the first animation whose pose matches the still frame best."""
    size, origin = (120, 120), (60, 110)
    still = sp.frame(0, 1, size, origin).pix
    best, best_t = None, 0
    for t in range(sp.nmar[0].length):
        d = sum(1 for a, b in zip(sp.frame(t, 0, size, origin).pix, still) if a != b)
        if best is None or d < best:
            best, best_t = d, t
    return best_t


def apply_retexture(ref, cfg, sp, pt_front):
    """Reforged's retexture.build, minus the file packing: palette, per-cell remaps, hair grafts, customize()."""
    rt = ref.retexture
    d = _sprite_dict(sp)
    tex = d["tex"]
    pal = list(sp.tex.palette) + [(0, 0, 0)] * (16 - len(sp.tex.palette))
    for i, c in cfg.PALETTE.items():
        pal[i] = tuple(c)
    sp.tex.palette = pal
    for c, remaps in cfg.REMAPS.items():
        rt.recolour_cell(tex, rt.cell_box(d, c), remaps)
    src = _TexShim(pt_front)
    for c, dy in cfg.HEADS.items():
        rt.mirrored_head(cfg, tex, rt.cell_box(d, c), dy, src)
    if hasattr(cfg, "customize"):
        cfg.customize(d, src, _still_pose(sp))
    for c, r in enumerate(d["rects"]):
        sp.quads[c] = (tuple(r), sp.quads[c][1])
    sp.nmcr = [[(seq, x, y, (attr & 0xFF00) >> 8) for seq, x, y, attr in mc] for mc in d["nmcr"]]


# ---------------------------------------------------------------------------------------------------------------
# Rendering


def _merge_ticks(images):
    """[(IndexedImage per tick)] -> [(image, duration)] merging consecutive identical poses."""
    out = []
    for img in images:
        if out and out[-1][0].pix == img.pix:
            out[-1][1] += 1
        else:
            out.append([img, 1])
    return out


def _fit_canvas(bboxes, origin, base=(FRAME, FRAME)):
    """The smallest canvas >= base (grown in 8 px steps, origin kept proportionally) holding every bbox drawn
    relative to `origin` in a base-size frame. Returns (w, h, ox, oy)."""
    x0 = min(b[0] for b in bboxes)
    y0 = min(b[1] for b in bboxes)
    x1 = max(b[2] for b in bboxes)
    y1 = max(b[3] for b in bboxes)
    pad_l = max(0, -x0)
    pad_t = max(0, -y0)
    pad_r = max(0, x1 - base[0])
    pad_b = max(0, y1 - base[1])
    side = max(pad_l, pad_r)
    side = (side + 3) // 4 * 4
    top = (pad_t + 7) // 8 * 8
    bot = (pad_b + 7) // 8 * 8
    return base[0] + 2 * side, base[1] + top + bot, origin[0] + side, origin[1] + top


def render_mcss(sp, seq=0):
    """The multi-cell animation `seq` merged into distinct poses: (frames rgba, durations, (w, h, ox, oy))."""
    length = max(1, sp.nmar[seq].length)
    big = (FRAME + 96, FRAME + 96)
    borigin = (B2_ORIGIN[0] + 48, B2_ORIGIN[1] + 48)
    ticks = [sp.frame(t, seq, big, borigin) for t in range(length)]
    merged = _merge_ticks(ticks)
    boxes = []
    for img, _ in merged:
        b = img.bbox()
        if b:
            boxes.append((b[0] - 48, b[1] - 48, b[2] - 48, b[3] - 48))
    w, h, ox, oy = _fit_canvas(boxes or [(0, 0, 1, 1)], B2_ORIGIN)
    frames = []
    for img, _ in merged:
        c = img.crop(borigin[0] - ox, borigin[1] - oy, w, h)
        frames.append(c)
    return frames, [d for _, d in merged], (w, h, ox, oy)


def render_platinum_seq(pc, seq_idx, base=(FRAME, FRAME)):
    """A Platinum NANR sequence composed through its NCER cells: (frames, durations, cells, (w, h, ox, oy))."""
    seq = pc.seqs[seq_idx]
    big = (base[0] + 64, base[1] + 64)
    borigin = (PT_ORIGIN[0] + 32, PT_ORIGIN[1] + 32)
    imgs = [pc.draw_cell(f.index, big, borigin) for f in seq.frames]
    boxes = []
    for img in imgs:
        b = img.bbox()
        if b:
            boxes.append((b[0] - 32, b[1] - 32, b[2] - 32, b[3] - 32))
    w, h, ox, oy = _fit_canvas(boxes or [(0, 0, 1, 1)], PT_ORIGIN, base)
    frames = [img.crop(borigin[0] - ox, borigin[1] - oy, w, h) for img in imgs]
    return frames, [f.dur for f in seq.frames], [f.index for f in seq.frames], (w, h, ox, oy)


def _write_strip(path, frames, w, h, palette=None):
    g.write_png_rgba(path, w * len(frames), h, g.hstrip_rgba([f.to_rgba(palette) for f in frames], w, h))


# ---------------------------------------------------------------------------------------------------------------


def build_trainers(repo_root, trainers_dir, class_dirs_by_id, bw2_sprites_dir=None, reforged_port_dir=None,
                   log=print):
    """Writes the strips into trainers_dir and returns the schedule dict (also written as throw_schedule.json).
    class_dirs_by_id: {cid: (class_name, platinum_dir_name)}."""
    classes_root = os.path.join(repo_root, "res", "trainers", "classes")
    ref = Reforged(reforged_port_dir)
    schedule = {"_doc": "durations in DS frames (1/60 s); see tools/gen5_extract/README.md", "_version": 1}
    stats = {"bw2": 0, "retextured": 0, "still": 0, "intro": 0}
    for cid, (cname, pdir) in sorted(class_dirs_by_id.items()):
        key = f"{cid:03d}"
        cdir = os.path.join(classes_root, pdir)
        pc = g.PlatinumCellAnim(cdir, "front")
        entry = {"class": cname, "class_id": cid, "dir": pdir}

        # Platinum intro animation (the longest sequence with more than one frame)
        multi = [i for i, s in enumerate(pc.seqs) if len(s.frames) > 1]
        if multi:
            si = max(multi, key=lambda i: len(pc.seqs[i].frames))
            frames, durs, cells, (w, h, ox, oy) = render_platinum_seq(pc, si)
            fname = f"front_intro_{key}.png"
            _write_strip(os.path.join(trainers_dir, fname), frames, w, h)
            entry["intro"] = {"file": fname, "frames": durs, "cells": cells, "frame_w": w, "frame_h": h,
                              "origin": [ox, oy], "loop": pc.seqs[si].mode in (2, 4)}
            stats["intro"] += 1

        # The throw
        b2name, source, cfg = None, None, None
        if bw2_sprites_dir:
            if pdir in B2_SAME_CHARACTER:
                b2name, source = B2_SAME_CHARACTER[pdir], "bw2"
            elif ref.ok and pdir in ref.retextures:
                cfg = ref.retextures[pdir]
                b2name, source = _b2_sprite_name(repo_root, bw2_sprites_dir, cfg.B2_SPRITE), "bw2_retextured"
        sp = None
        if b2name:
            d = os.path.join(bw2_sprites_dir, "front", b2name)
            try:
                sp = g.McssSprite(d)
                if cfg is not None:
                    apply_retexture(ref, cfg, sp, pc.sheet.crop(0, 0, FRAME, FRAME))
            except Exception as e:  # noqa: BLE001
                log(f"WARNING: {pdir}: Black 2 sprite {b2name} not usable ({type(e).__name__}: {e}); "
                    f"Platinum still frame instead")
                sp = None
        fname = f"front_throw_{key}.png"
        if sp is not None:
            # Black 2's first multi-cell animation is the encounter (intro) animation: battle.gif plays the
            # Youngster's from GIF frame ~171 (as his colour returns) to ~199, at 60 ticks a second
            frames, durs, (w, h, ox, oy) = render_mcss(sp, 0)
            iname = f"front_intro_{key}.png"
            _write_strip(os.path.join(trainers_dir, iname), frames, w, h)
            entry["intro"] = {"file": iname, "frames": durs, "frame_w": w, "frame_h": h, "origin": [ox, oy],
                              "origin_kind": "feet", "loop": False, "source": source, "bw2_sprite": b2name}
            # front_NNN.png and the send-out frame are the idle pose (the intro's frame 0) at 80x80
            idle = frames[0].crop(ox - B2_ORIGIN[0], oy - B2_ORIGIN[1], FRAME, FRAME)
            _write_strip(os.path.join(trainers_dir, f"front_{key}.png"), [idle], FRAME, FRAME)
            _write_strip(os.path.join(trainers_dir, fname), [idle], FRAME, FRAME)
            entry.update({"file": fname, "frames": [durs[0]], "release": 0, "frame_w": FRAME, "frame_h": FRAME,
                          "origin": list(B2_ORIGIN), "origin_kind": "feet", "source": source,
                          "bw2_sprite": b2name, "ball_spawn": ball_spawn(idle, pdir)})
            stats["retextured" if cfg is not None else "bw2"] += 1
        else:
            still = pc.draw_cell(pc.seqs[0].frames[0].index, (FRAME, FRAME), PT_ORIGIN)
            _write_strip(os.path.join(trainers_dir, fname), [still], FRAME, FRAME)
            entry.update({"file": fname, "frames": [pc.seqs[0].frames[0].dur or 4], "release": 0,
                          "frame_w": FRAME, "frame_h": FRAME, "origin": list(PT_ORIGIN), "origin_kind": "centre",
                          "source": "platinum_still", "ball_spawn": ball_spawn(still, pdir)})
            stats["still"] += 1
        schedule[key] = entry

    # Back throws
    for pdir, stem in BACK_STRIPS.items():
        cdir = os.path.join(classes_root, pdir)
        if not os.path.exists(os.path.join(cdir, "back_anim.json")):
            continue
        pc = g.PlatinumCellAnim(cdir, "back")
        si = 1 if len(pc.seqs) > 1 else 0
        frames, durs, cells, (w, h, ox, oy) = render_platinum_seq(pc, si)
        fname = f"{stem.replace('back_', 'back_throw_')}.png"
        _write_strip(os.path.join(trainers_dir, fname), frames, w, h)
        entry = {"file": fname, "frames": durs, "cells": cells, "release": BACK_RELEASE_ANIM_FRAME,
                 "frame_w": w, "frame_h": h, "origin": [ox, oy], "origin_kind": "centre",
                 "source": "platinum_back_anim", "legacy_file": f"{stem}.png",
                 "legacy_frames": [d for d in durs[:5]]}
        if pdir in BACK_HAND_OFFSETS:
            entry["hand"] = BACK_HAND_OFFSETS[pdir]
        schedule[stem] = entry

    with open(os.path.join(trainers_dir, "throw_schedule.json"), "w") as f:
        json.dump(schedule, f, indent=1, sort_keys=True)
        f.write("\n")
    log(f"Trainer strips: {stats['bw2']} Black 2, {stats['retextured']} retextured Black 2, "
        f"{stats['still']} Platinum still, {stats['intro']} Platinum intros")
    return schedule


_B2_NAMES = None


def _b2_sprite_name(repo_root, bw2_sprites_dir, index):
    """Black 2 front sprite index (a/0/7/1 group) -> decomp directory name (generated/trainer_sprites.txt)."""
    global _B2_NAMES
    if _B2_NAMES is None:
        root = os.path.abspath(os.path.join(bw2_sprites_dir, "..", "..", ".."))
        names = []
        for line in open(os.path.join(root, "generated", "trainer_sprites.txt")):
            line = line.strip()
            if line.startswith("TRAINER_SPRITE_"):
                names.append(line.split("=")[0].strip()[len("TRAINER_SPRITE_"):].lower())
        _B2_NAMES = names
    return _B2_NAMES[index]


def write_header(schedule, ball_index, path):
    """include/battle/battle_gen5_throw_data.h: the schedule's timings as C tables for battle_gen5_cam.c (which
    can't read the JSON). Generated; do not edit."""
    classes = sorted(int(k) for k in schedule if k.isdigit())
    n = max(classes) + 1 if classes else 0
    src_ids = {"platinum_still": 0, "bw2": 1, "bw2_retextured": 2}
    L = ["// Generated by tools/gen5_extract (trainer_sprites.write_header): do not edit.",
         "// Timings in DS frames (1/60 s). The art and the per-frame layout are in the Gen 5 asset directory",
         "// (trainers/throw_schedule.json, ui/balls/index.json); see tools/gen5_extract/README.md.",
         "#ifndef POKEPLATINUM_BATTLE_GEN5_THROW_DATA_H",
         "#define POKEPLATINUM_BATTLE_GEN5_THROW_DATA_H", ""]
    b = schedule.get("back_player_f") or schedule.get("back_player_m")
    if b:
        L.append("// Player back throw (back_anim.json sequence 1, as the legacy Task_ThrowTrainerBall plays it)")
        L.append(f"#define GEN5_BACK_THROW_FRAME_COUNT {len(b['frames'])}")
        L.append(f"#define GEN5_BACK_THROW_RELEASE_FRAME {b['release']}")
        L.append(f"#define GEN5_BACK_THROW_RELEASE_TICKS {sum(b['frames'][:b['release']])}")
        L.append(f"#define GEN5_BACK_THROW_TOTAL_TICKS {sum(b['frames'])}")
        L.append("static const unsigned char sGen5BackThrowFrameTicks[GEN5_BACK_THROW_FRAME_COUNT] = { "
                 + ", ".join(str(d) for d in b["frames"]) + " };")
        L.append("")
    if ball_index:
        L.append("// Ball spin (ui/balls/ball_%02d.png, 8 frames, looping): per-frame ticks by ballType (item id, 0 = Poke Ball)")
        ids = sorted(int(k) for k in ball_index["balls"])
        L.append(f"#define GEN5_BALL_TYPE_COUNT {max(ids) + 1}")
        L.append("static const unsigned char sGen5BallSpinFrameTicks[GEN5_BALL_TYPE_COUNT][8] = {")
        for i in range(max(ids) + 1):
            e = ball_index["balls"].get(f"{i:02d}") or ball_index["balls"][ball_index["default"]]
            L.append(f"    {{ {', '.join(str(d) for d in e['frames'])} }}, // {i:02d} {e['name']}")
        L.append("};")
        L.append("")
    L.append("// Opponent trainers by TRAINER_CLASS_*: intro animation (front_intro_NNN.png) length, the send-out ball's")
    L.append("// spawn point (pixels in the 80x80 send-out frame front_throw_NNN.png), and the art source")
    L.append("// (0 Platinum still, 1 Black 2 sprite, 2 Black 2 sprite retextured to Platinum's look)")
    L.append("typedef struct Gen5TrainerThrowData {")
    L.append("    unsigned char introFrames;")
    L.append("    unsigned short introTicks;")
    L.append("    signed char ballSpawnX;")
    L.append("    signed char ballSpawnY;")
    L.append("    unsigned char source;")
    L.append("} Gen5TrainerThrowData;")
    L.append("")
    L.append(f"#define GEN5_TRAINER_THROW_DATA_COUNT {n}")
    L.append("static const Gen5TrainerThrowData sGen5TrainerThrowData[GEN5_TRAINER_THROW_DATA_COUNT] = {")
    for cid in range(n):
        e = schedule.get(f"{cid:03d}")
        if not e:
            L.append(f"    {{ 0, 0, 0, 0, 0 }}, // {cid:03d} (no sprite)")
            continue
        intro = e.get("intro")
        nf, nt = (len(intro["frames"]), sum(intro["frames"])) if intro else (0, 0)
        sx, sy = e.get("ball_spawn", [40, 20])
        L.append(f"    {{ {nf}, {nt}, {sx}, {sy}, {src_ids.get(e['source'], 0)} }}, // {cid:03d} {e['dir']}")
    L.append("};")
    L.append("")
    L.append("#endif // POKEPLATINUM_BATTLE_GEN5_THROW_DATA_H")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")
