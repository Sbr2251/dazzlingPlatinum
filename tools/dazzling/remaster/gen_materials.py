#!/usr/bin/env python3
"""Generate fx_remaster_materials.inc and materials.md from the texture-name rules.

The rules below are the single source of truth for the HD-2D remaster material
classification. Every pattern was checked against the real TEX0 dictionary
names dumped by dump_tex_names.py (and, where the name was ambiguous, against a
decoded PNG of the texture). Matching is done case-sensitively on the name as
sanitized by TexPack::SanitizeName (fx_texpack.cpp).

Usage:
  gen_materials.py            # write the .inc and materials.md, print a summary
  gen_materials.py --check    # only print the classification of every name
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dump_tex_names as D  # noqa: E402

ROOT = D.ROOT
INC = os.path.join(ROOT, 'subprojects/libntr/libraries/sim/src/render_gpu/fx_remaster_materials.inc')
MD = os.path.join(ROOT, 'tools/dazzling/remaster/materials.md')

OTHER, WATER, WINDOW, LAMP, PC, FOLIAGE, GRASS, ROOF = range(8)
MAT_NAMES = ['OTHER', 'WATER', 'WINDOW', 'LAMP', 'PC_ENTRANCE', 'FOLIAGE', 'GRASS', 'ROOF']
EXACT, PREFIX, SUBSTR = 0, 1, 2

# (pattern, match, material, evidence). Order matters: first match wins, so
# explicit OTHER exceptions come first, then exact names, then the few
# prefix/substring rules (each checked against every dumped name, including the
# 3400+ overworld sprite frames, for collisions).
RULES = []


def R(mat, match, ev, *names):
    for n in names:
        RULES.append((n, match, mat, ev))


# ---- explicit OTHER exceptions (would otherwise hit a broader rule) ---------
R(OTHER, EXACT, 'unlit lamp variant (blue diamonds, no glow) - Canalave', 'cn_darklamp')
R(OTHER, EXACT, 'dark lamp-post pole, no lit texels - Battle Frontier', 'bf__lamp')
R(OTHER, EXACT, 'bed texture (interior), not a house atlas', 'bed_h01')
R(OTHER, EXACT, 'lighthouse body (red/white stripes), not a lamp', 'cn_lighthouse')

# ---- WATER (exact only: zero false positives) ------------------------------
R(WATER, EXACT, 'deep sea surface (fldtanime-animated); 45 maps incl. Canalave canals, Route 218, Pastoria, Sunyshore, Routes 205-230',
  'sea')
R(WATER, EXACT, 'shallow sea (asa = shallow; fldtanime-animated); Routes 203/213/220/223/224', 'asasea')
R(WATER, EXACT, 'cave water (fldtanime-animated); Mt Coronet, Victory Road, Oreburgh Gate, Ravaged Path', 'dun_sea')
R(WATER, EXACT, 'pond/lake surface (flat light blue); Twinleaf, Eterna, Celestic, Amity Square, Resort Area, Routes 203-229',
  'lake')
R(WATER, EXACT, 'Battle Frontier / Distortion World lake surface', 'bf_lake')
R(WATER, EXACT, 'Lake Verity/Valor/Acuity surface prop (l_lake models 074/311, SRT-animated l_lake)', 'l_lake')
R(WATER, EXACT, 'waterfall body + crest (wfall prop models 305-310, SRT-animated wfall)', 'taki', 'taki_top')
R(WATER, EXACT, 'Canalave: water contact ring around the moored Mistral yacht hull (tools/canalave/mistral.py)', 'my_sea')
R(WATER, EXACT, 'Canalave: Black 2 sea-wall wave water (tools/canalave/port_black2_canalave_bridge.py)', 'b2_sea_zanami')
R(WATER, EXACT, 'Mistral yacht interiors: open sea plane around the cutaway decks', 'my_swell')
R(WATER, EXACT, 'Route 218 (Everspring) water set (fldtanime-animated; tools/everspring)',
  'ev_water', 'ev_eddy', 'ev_falls', 'ev_foam', 'ev_ripple')
R(WATER, EXACT, 'Eterna Forest stream set (fldtanime-animated; tools/eterna_forest)',
  'ef_stream', 'ef_eddy', 'ef_falls', 'ef_foam', 'ef_ripple')
R(WATER, EXACT, 'Verity Bluffs river/waterfall set (fldtanime-animated; tools/verity_bluffs)',
  'vb_stream', 'vb_brook', 'vb_eddy', 'vb_falls', 'vb_foam', 'vb_ripple', 'vb_surf', 'vb_waterfall')
R(WATER, EXACT, 'Route 202 brook (tools/route_202)', 'r202_brook')
R(WATER, EXACT, 'Route 223 surf foam overlay on sea', 'r223_foam')
R(WATER, EXACT, 'puddle surfaces (flat pale blue / grey-blue at night forest + drained Lake Valor)',
  'puddle', 'puddle_b', 'puddle_x', 'puddleb_x')
R(WATER, EXACT, 'Great Marsh / Route 212 murky marsh water (fldtanime-animated numa_*); solid surface, no land texels',
  'numa_a', 'numa_a2', 'numa_c', 'numa_c2', 'numa_d', 'numa_d2', 'numa_e', 'numa_e2',
  'numa_f1b', 'numa_f1c', 'numa_f1de', 'numa_f2b', 'numa_f2c.1', 'numa_f2de')
R(WATER, EXACT, 'pool water (Route 213 hotel pool, Resort Area villa pool; t7_s03 SRT-animated)', 'pool_w', 'pool_w2')
R(WATER, EXACT, 'Pastoria Gym water floor (r04_w SRT anim)', 'gym01_w')
R(WATER, EXACT, 'fountain water (funsui SRT anim; Jubilife/Veilstone/Route 212 fountains)', 'c1_fun2')
R(WATER, EXACT, 'ship wake / splash (regular_ship, screw_steamship, c06_s02 SRT anim)', 'water')
R(WATER, EXACT, 'wave foam ring around Sunyshore Pokemon rock (prop c8_o02)', 'poke_nami')
R(WATER, EXACT, 'Distortion World waterfall model (d33_waterfall SRT anim)', 'water01', 'water03', 'water04', 's_lake1')
R(WATER, PREFIX, 'Eterna Gym fountain spray frames (gym04_hunsui NSBTP)', 'gym04_hunsui.')
R(WATER, PREFIX, 'shallow-water ripple field effect frames (ripple NSBTP)', 'ripple.')
R(WATER, PREFIX, 'marsh ripple field effect frames (numa_ripple NSBTP)', 'n_ripple.')

# ---- PC_ENTRANCE ------------------------------------------------------------
R(PC, EXACT, 'Pokemon Center wall atlas: glass sliding door (right 3/8) + lit panel; NOTE shared by the Mart (fs) model',
  'pcwall')
R(PC, EXACT, 'Pokemon Center interior entrance door glass', 'pc_door01')

# ---- WINDOW -----------------------------------------------------------------
R(WINDOW, EXACT, 'window glass (decoded: glass panes / curtains / lit panes)',
  'h_mado', 'h_mado2', 'ct_h_mado', 'tetsu_mado', 'b_tower1_mado', 'b_tower2_mado',
  'm_bf04_mado01', 'm_bf04_mado02', 'window01', 'window02', 'win03', 'win_jpn01',
  'azt_win01', 'azt_win02', 'b2_tw_win', 'rest_wind', 'ev_window', 'sa_window',
  'my_glass', 'jb_glass', 'atr_glass', 'atr_skylight')
R(WINDOW, SUBSTR, 'mado = window (all current names are windows)', '_mado')
R(WINDOW, SUBSTR, 'any future *window* texture', 'window')

# ---- LAMP -------------------------------------------------------------------
R(LAMP, EXACT, 'lamp / light / flame / glow textures (decoded: warm lamp boxes, glow sprites, flames, neon)',
  'c1_lamp01', 'c1_lamp02', 'cn_lamp', 'cn_beacon', 'jb_lamp', 'r222_lamp', 'rd_lamp', 'vb_lamp', 'vs_lamp',
  'bf_light', 'bf_light2', 'ec_light', 'ko_light', 'light', 'light.1', 'light.2', 'light.3',
  'm_bf05_light01', 'm_bf05_light02', 'm_bf05_light03', 'm_club_light01', 'sitenLight',
  'mechLight', 'mechLight2', 'gym_light', 'jb_neon', 'neon3', 'vs_neon')
R(LAMP, EXACT, 'lava (emissive): Route 207 lavafall, Stark Mountain magma', 'lavafall', 'magma', 'dun_mag')
R(LAMP, SUBSTR, 'lantern', 'lantern')
R(LAMP, SUBSTR, 'lamp (after the unlit exceptions above)', 'lamp')
R(LAMP, SUBSTR, 'flame sprites (ev_flame, lv_flame, sa_flame)', 'flame')
R(LAMP, SUBSTR, 'candles (sol_candle)', 'candle')
R(LAMP, SUBSTR, 'glow sprites (ec/lv/r215/r216/rd/ss/vs_mega _glow)', '_glow')
R(LAMP, SUBSTR, 'neon signs', 'neon')

# ---- FOLIAGE ----------------------------------------------------------------
R(FOLIAGE, PREFIX, 'tree canopies (conttree*_t/_b, conttree3*)', 'conttree')
R(FOLIAGE, EXACT, 'trees / bushes / leaves (decoded)',
  'tree01', 'tree2_01', 'tree04_2', 'tree3_01', 'tree3_02', 'tree_sbt01', 'treeeff01', 'bush01',
  'g1_treea', 'g1_treeb', 'bf_tree01', 'bf_tree02', 'bf_tree03', 'bf_ueki01', 'bf_ueki02',
  'gym04_treeg', 'ki02ax', 'ki02bx', 'hh_cypress', 'r202_suntree', 'r202_blossom', 'ev_blossom',
  'lv_foliage', 'cn_ivy', 'plant01', 'plant02',
  'ef_crown', 'ef_leaf', 'ef_oak', 'ef_tips', 'ef_brush',
  'vb_crown', 'vb_leaf', 'vb_leaf_sc', 'vb_leaves', 'vb_maple_hi', 'vb_maple_mid', 'vb_maple_lo',
  'vb_oak', 'vb_tips', 'vb_tips_aut', 'vb_brush', 'vb_brush_aut')

# ---- GRASS ------------------------------------------------------------------
R(GRASS, EXACT, 'ground grass / lawn / tall grass / flower turf (decoded)',
  'ngrass', 'ngrass02', 'nectgr', 'lgreen', 'lgreenp', 'nhana', 'nhana02', 'shana', 'rhana',
  'bf_ngrass', 'bf_shiba', 'bf_shiba_k', 'bf_shiba_k2', 'bf_shiba_s', 'bf_shiba_u',
  'gym04_lgreen', 'gym04_lgreenp', 'gym04_daigrass02', 'l_grass_d', 'l_grass_m', 'l_grass_u',
  'b2_kusa01', 'm_4ten_kusa', 'cb_prairie',
  'ev_grass', 'ev_tgrass', 'ev_tgrass_tips', 'ev_tuft_decal', 'ef_turf', 'ef_sod',
  'vb_turf', 'vb_turf_aut', 'vb_turf_mix', 'vb_sod', 'vb_sod_aut', 'vb_sod_mix')
R(GRASS, PREFIX, 'Floaroma flower fields (fldtanime t3_fl_*)', 't3_fl_')
R(GRASS, PREFIX, 'grass-step field effect frames', 'kusaeff.', 'e_kusaeff', 'ngrass_ani1.', 'lgrass_ani1.')

# ---- ROOF / BUILDING --------------------------------------------------------
R(ROOF, EXACT, 'roofs: PC red roof (NOT emissive), Mart blue roof (NOT water), custom roofs',
  'pcloof', 'fsloof', 'bf_yane', 'd23_yane', 'fact_yane', 'tetsu_yane',
  'cb_roof_gold', 'cb_roof_red', 'cb_roof_wood', 'vb_roof', 'vb_cabin_roof', 'lv_roof', 'sol_hroof', 'sol_kroof')
R(ROOF, EXACT, 'house exterior atlases (walls+roof+windows in one 64x64 texture)',
  't1_h01', 't2_h01', 't3_h01', 't4_h01_a', 't4_h01_b', 't6_h01_a',
  'c1_h01_1', 'c2_h01', 'c3_h01', 'c4_h01', 'c5_h01_a', 'c5_h01_b', 'c6_h01_a', 'c6_h01_b',
  'c7_h01_a', 'c8_h01_a', 'c8_h01_b.1', 'c8_h01_b.2', 'c8_h01_b.3', 'c8_h01_b.4', 'c9_h01', 'c9_h01_b',
  'fact_win')
R(ROOF, SUBSTR, 'roof / yane / loof', 'roof', '_yane', 'loof')

# Mixed water+land shoreline textures. Deliberately NOT emitted as WATER (they
# would shimmer sand/grass/rock texels); listed as commented candidates in the
# .inc for a future masked WATER_EDGE material.
WATER_EDGE = [
    ('hamabe', 'beach surf: sand + animated wave line (fldtanime)'),
    ('asahamabe', 'shallow beach surf: sand + wave line (fldtanime)'),
    ('lakep.1', 'lake shore: water + grey stone lip (fldtanime)'),
    ('bf_lakep.1', 'Battle Frontier lake shore (fldtanime)'),
    ('puddlep', 'puddle rim with grass'),
    ('puddlep_dun', 'cave puddle rim with rock'),
    ('puddlep_x', 'drained-lake puddle rim'),
    ('puddlep_x2', 'drained-lake puddle rim'),
    ('r215_shore', 'Route 215 flood shoreline: silt + mud lip + grass overhang'),
    ('r202_bank', 'Route 202 mossy brook bank'),
    ('ef_bank', 'Eterna Forest stream bank shading strip (cutout, animated)'),
    ('vb_bank', 'Verity Bluffs river bank shading strip (animated)'),
    ('numa_b', 'marsh pool with bright grass rim'),
    ('numa_b2', 'marsh pool with bright grass rim'),
    ('numa_ka', 'marsh reeds over marsh water'), ('numa_ka2', 'marsh reeds'), ('numa_kb', 'marsh reeds'),
    ('numa_kb2', 'marsh reeds'), ('numa_kc', 'marsh reeds'), ('numa_kc2', 'marsh reeds'),
    ('numa_kd', 'marsh reeds'), ('numa_kd2', 'marsh reeds'), ('numa_ke', 'marsh reeds'),
    ('numa_ke2', 'marsh reeds'), ('numa_ki', 'marsh reed stump'),
    ('r222_tide', 'Route 222 shoreline atlas: tide foam band + crystals/fence props'),
]

# Names that look watery/emissive by name or colour but are deliberately OTHER.
LEFT_OTHER = [
    ('blueglay', 'pale blue-grey gravel ground (16 maps incl. Valor Lakefront, Routes 208/209/214/215) - NOT water'),
    ('blueglayp', 'blue-grey gravel path edge - NOT water'),
    ('beach', 'sand'), ('beachp', 'sand/grass edge'),
    ('searock', 'rock sitting in the sea (rock texels dominate; fldtanime ring)'),
    ('searock.1', 'rock in sea (animated variant)'),
    ('seaside2', 'rocky sea cliff'), ('seaside3', 'brown sea cliff with blue toe'), ('seaside3_2', 'sea cliff (Sunyshore)'),
    ('bf_seaside', 'stone sea wall'),
    ('kemuri', 'waterfall mist / smoke (kemuri = smoke); ambiguous'),
    ('my_ext_sea', 'flat 8x8 teal paint swatch in the yacht set; not provably water'),
    ('my_ext_aqua', 'flat 8x8 aqua paint swatch in the yacht set'),
    ('my_coast', 'painted coastline backdrop (yacht windows)'), ('my_view', 'painted sea-view backdrop'),
    ('my_sky', 'painted sky backdrop'),
    ('b2_c3_minato1', 'Canalave harbour prop atlas'), ('b2_h02_mizo', 'dark drainage ditch'),
    ('gym07mizo', 'gym floor groove shadow'),
    ('sp_ice', 'ice'), ('c09_ice', 'ice'), ('c09_ice2', 'ice'), ('sp_glacier', 'ice'),
    ('fice_a', 'Snowpoint Temple ice floor'), ('fice_b', 'ice'), ('fice_c', 'ice'), ('fice_d', 'ice'), ('fice_e', 'ice'),
    ('wtk_kabe_garasu', 'gym glass wall'), ('wtk_kabe1', 'icy glass wall panels'),
    ('blue', 'flat cyan 8x8 swatch'), ('blue.1', 'flat cyan 8x8 swatch'),
    ('d32_s05b', 'sky with clouds (SRT-scrolled)'), ('d32_s06b', 'sky with clouds'),
    ('a8_sora_a', 'Sunyshore sky (sora = sky)'),
    ('mizuki_wall01', '"Mizuki" is a person name (Hearthome house), not mizu = water'),
    ('ev_crystal', 'Route 218 crystal (not a light source by name)'),
    ('c2_light_a', 'flat white 8x8 (Canalave bridge light?) - unsure'),
    ('c2_light_b', 'flat red (Canalave bridge) - unsure'),
    ('sp_light_a', 'flat white swatch - unsure'), ('dun_light', 'cave light shaft? - unsure'),
    ('c5_light', 'blue panel atlas - unsure'), ('br_light3', 'flat white 8x8 - unsure'),
    ('bf_light3', 'grey squares, no glow'),
    ('b2_h02_light', 'building facade with lit windows (mixed atlas)'),
    ('gm05_o4a.1', 'Hearthome Gym blue ghost flame (frames) - could be LAMP'),
    ('win_sch1', 'flat brown 8x8 despite the name'), ('win_sch2', 'flat white 8x8 despite the name'),
    ('door_wi01', 'orange door panel'),
    ('as_toudai1', 'lighthouse prop atlas'), ('as_toudai2', 'lighthouse prop atlas'),
    ('imped', 'fence/rock/sign prop atlas'), ('tshadow', 'tree shadow decal'), ('h_kage', 'building shadow'),
    ('plant', 'brown soil'), ('plant2', 'flower-bed soil'), ('s_grass', 'red dirt with dark tuft'),
    ('green', 'flat green 8x8 swatch'), ('ume', 'flat black 8x8'),
    ('ef_trunk', 'tree trunk'), ('vb_trunk', 'tree trunk'), ('ef_bark', 'bark'), ('vb_bark', 'bark'),
    ('m_4ten_ki', 'wood (ki = tree/wood) floor, not foliage'),
    ('yuka_pcmark', 'Poke Ball floor mark'), ('cn_ferry', 'ferry with windows (mixed)'),
]

REGISTERED_KINDS = {'map', 'prop', 'prop-embedded', 'fx', 'obj', 'narc'}


def classify(name):
    for pat, match, mat, ev in RULES:
        if (match == EXACT and name == pat) or (match == PREFIX and name.startswith(pat)) or \
           (match == SUBSTR and pat in name):
            return mat, pat, match, ev
    return OTHER, None, None, None


def c_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def write_inc(counts):
    L = []
    L.append('// fx_remaster_materials.inc - GENERATED by tools/dazzling/remaster/gen_materials.py; do not edit.')
    L.append('//')
    L.append('// Texture-NAME -> remaster material rules. The name is the NSBTX/NSBMD TEX0 dictionary')
    L.append('// name registered via SIM_TexPack_RegisterVramName (src/easy3d.c) and sanitized by')
    L.append('// TexPack::SanitizeName: up to 16 chars of [A-Za-z0-9_.-]. Compare case-sensitively.')
    L.append('// First matching rule wins; explicit OTHER exceptions come first, then exact names, then')
    L.append('// the few prefix/substring rules (each audited against every dumped name, incl. ~3400')
    L.append('// overworld sprite frames such as seaman.*, waterbox.*, beachboy.*, icebox.*).')
    L.append('//')
    L.append('// material:')
    L.append('//   0 OTHER')
    L.append('//   1 WATER        exact names only; every one decoded and verified as a water surface')
    L.append('//   2 WINDOW       lit-able window glass')
    L.append('//   3 LAMP         street lamps, lanterns, flames, glow sprites, neon, lava')
    L.append('//   4 PC_ENTRANCE  warm emissive; "pcwall" is shared by the Pokemon Center AND Mart walls')
    L.append('//                  (glass door = right 3/8 of the 64x64 atlas, u >= 0.625, v < 0.81)')
    L.append('//   5 FOLIAGE      tree canopies, bushes, leaves')
    L.append('//   6 GRASS        ground grass, lawns, tall grass, flower turf')
    L.append('//   7 ROOF         roofs and house exterior atlases (pcloof red roof is NOT emissive;')
    L.append('//                  fsloof blue Mart roof is NOT water)')
    L.append('//')
    L.append('// match: 0 exact, 1 prefix, 2 substring.')
    L.append('// Counts of distinct registered names per material: ' +
             ', '.join('%s %d' % (MAT_NAMES[i], counts.get(i, 0)) for i in range(1, 8)) + '.')
    L.append('// Full evidence table: tools/dazzling/remaster/materials.md')
    L.append('')
    L.append('static const struct {')
    L.append('  const char *pattern;')
    L.append('  int match; /* 0 exact, 1 prefix, 2 substring */')
    L.append('  int material;')
    L.append('} kRemasterMaterialRules[] = {')
    last = None
    for pat, match, mat, ev in RULES:
        if (mat, ev) != last:
            L.append('    // %s: %s' % (MAT_NAMES[mat], ev))
            last = (mat, ev)
        L.append('    {%s, %d, %d},' % (c_str(pat), match, mat))
    L.append('')
    L.append('    // WATER_EDGE candidates (mixed water + land texels), intentionally left OTHER so sand,')
    L.append('    // grass and rock never shimmer. Enable only with a masked edge material:')
    for n, ev in WATER_EDGE:
        L.append('    // {%s, 0, 1},  // %s' % (c_str(n), ev))
    L.append('};')
    L.append('')
    with open(INC, 'w') as f:
        f.write('\n'.join(L))


def short_files(files):
    out = []
    for f in files:
        b = os.path.basename(f)
        b = b.replace('map_texture_set_', 'mts').replace('prop_texture_set_', 'pts').replace('.nsbtx', '')
        if b.startswith('map_data_'):
            continue
        out.append(b)
    return out


def write_md(r, rows, counts, unmatched_rules):
    L = []
    L.append('# Remaster texture-name materials')
    L.append('')
    L.append('Generated by `tools/dazzling/remaster/gen_materials.py` (rules) from the names dumped by')
    L.append('`tools/dazzling/remaster/dump_tex_names.py`. Output: '
             '`subprojects/libntr/libraries/sim/src/render_gpu/fx_remaster_materials.inc`.')
    L.append('')
    L.append('Names are TEX0 *texture* dictionary names (not palette names such as `*_pl`) as sanitized by')
    L.append('`TexPack::SanitizeName`. Evidence: maps come from MDL0 texture->material bindings in')
    L.append('`res/field/mapmodels/data/map_data_*.bin`, mapped to map headers through `groups.json`;')
    L.append('`mtsNNN`/`ptsNNN` are map/prop texture sets. Ambiguous names were decoded to PNG')
    L.append('(`dump_tex_names.py --png DIR`) and inspected.')
    L.append('')
    L.append('Counts (distinct registered names): ' +
             ', '.join('%s %d' % (MAT_NAMES[i], counts.get(i, 0)) for i in range(1, 8)) + '.')
    L.append('')
    L.append('## Animation evidence')
    L.append('')
    L.append('Field water is animated by **texel swapping** (`fldtanime.narc`, `TextureResourceManager`): frames')
    L.append('are copied into the VRAM slot of the named base texture, so the registered name is stable.')
    L.append('fldtanime entries: `' + ' '.join(r['fldtanime']) + '`.')
    L.append('')
    L.append('Prop / effect water uses NSBTA SRT scrolling or NSBTP patterns: `l_lake` (l_lake), `taki`/`taki_top`/')
    L.append('`kemuri` (wfall), `pool_w2` (t7_s03), `gym01_w` (r04_w), `c1_fun2` (funsui), `water` (c06_s02, c09_s02),')
    L.append('Distortion World waterfall (`water01/03/04`, `s_lake1`), NSBTP `ripple.*`, `n_ripple.*`, `gym04_hunsui.*`.')
    L.append('NSBTP frames are separate textures (e.g. `ripple.1`..`ripple.4`), hence the prefix rules.')
    L.append('')
    for mat in range(1, 8):
        L.append('## %s' % MAT_NAMES[mat])
        L.append('')
        L.append('| name | rule | source sets | maps (from map models) | evidence |')
        L.append('|---|---|---|---|---|')
        for n, (m, pat, match, ev) in sorted(rows.items(), key=lambda kv: kv[0].lower()):
            if m != mat:
                continue
            e = r['names'][n]
            files = short_files(e['files'])
            maps = r['maps_using'].get(n, set())
            rule = '%s `%s`' % (['exact', 'prefix', 'substr'][match], pat)
            L.append('| `%s` | %s | %s | %s | %s |' % (
                n, rule, ' '.join(files[:5]) + (' ...' if len(files) > 5 else ''),
                ' '.join(sorted(maps)[:8]) + (' ...' if len(maps) > 8 else ''), ev))
        L.append('')
    L.append('## WATER_EDGE candidates (left OTHER)')
    L.append('')
    L.append('Mixed water + land texels. Not emitted as WATER (would shimmer sand/grass/rock); listed as')
    L.append('commented rules at the bottom of the .inc.')
    L.append('')
    L.append('| name | maps | evidence |')
    L.append('|---|---|---|')
    for n, ev in WATER_EDGE:
        maps = r['maps_using'].get(n, set())
        L.append('| `%s` | %s | %s |' % (n, ' '.join(sorted(maps)[:8]) + (' ...' if len(maps) > 8 else ''), ev))
    L.append('')
    L.append('## Deliberately OTHER')
    L.append('')
    L.append('| name | why |')
    L.append('|---|---|')
    for n, ev in LEFT_OTHER:
        L.append('| `%s` | %s |' % (n, ev))
    L.append('')
    L.append('Everything not listed above is OTHER (indoor furniture, roads, cliffs, cave walls, signs,')
    L.append('overworld sprites, etc.). Overworld sprite frames that merely contain watery words')
    L.append('(`seaman.*`, `swimmerm.*`, `waterbox.*`, `beachboy.*`, `icebox.*`, `koiking.*`) never match a WATER')
    L.append('rule because WATER is exact-match only.')
    if unmatched_rules:
        L.append('')
        L.append('Rules with no current matching name (kept for future assets): ' +
                 ', '.join('`%s`' % p for p in unmatched_rules) + '.')
    L.append('')
    with open(MD, 'w') as f:
        f.write('\n'.join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()

    class A:
        pass
    r = D.scan(A())
    names = {n: e for n, e in r['names'].items() if REGISTERED_KINDS & e['kind']}
    rows = {}
    counts = {}
    used = set()
    for n in names:
        m, pat, match, ev = classify(n)
        if pat is not None:
            used.add(pat)
        if m != OTHER:
            rows[n] = (m, pat, match, ev)
            counts[m] = counts.get(m, 0) + 1
    unmatched = [p for p, _, mat, _ in RULES if p not in used and mat != OTHER]
    if args.check:
        for n, (m, pat, match, ev) in sorted(rows.items(), key=lambda kv: (kv[1][0], kv[0])):
            print('%-12s %-18s via %s' % (MAT_NAMES[m], n, pat))
        print('unmatched rules:', unmatched)
        return
    write_inc(counts)
    write_md(r, rows, counts, unmatched)
    print('wrote', os.path.relpath(INC, ROOT), 'and', os.path.relpath(MD, ROOT))
    for i in range(1, 8):
        print('  %-12s %d' % (MAT_NAMES[i], counts.get(i, 0)))
    print('  rules without a current match:', ' '.join(unmatched) or '-')


if __name__ == '__main__':
    main()
