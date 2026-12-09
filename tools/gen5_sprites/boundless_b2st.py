#!/usr/bin/env python3
"""Reads Boundless Black 2's B2ST animated battle sprites and personal data from a patched NDS ROM.

Boundless Black 2 appends 683 sprite bundles (20 members each, starting at member 15065 of a/0/0/4):
  - Bundles 0..375:   added species 710..1085 (includes all 72 Gen 6 Pokemon)
  - Bundles 376..682: added forms (includes XY/ORAS Megas and Legends Z-A Megas)

Each bundle stores animated 4bpp linear frames inside member +8 (front info.bin) and +17 (back info.bin)
under a 'B2ST' header:
  - version 5: LZ11-compressed frames (0x11)
  - version 6: raw-DEFLATE frames using the top-left (w x h) crop of the bundle's MCSS RGCN texture
               (+2 front / +11 back) as preset dictionary
  - step table: {u16 frame_idx, u16 duration_vblanks} at 60 Hz
  - palettes: member +18 (normal RLCN) and +19 (shiny RLCN), 16 RGB555 colours, index 0 transparent
"""

import os
import struct
import zlib

import numpy as np

try:
    from . import gen5_mcss
except ImportError:
    import gen5_mcss

DEFAULT_ROM = os.environ.get("BOUNDLESS_B2_ROM", "/tmp/boundless_black2.nds")
ADDED_BASE_MEMBER = 15065
ADDED_SPECIES_BASE = 710

TYPE_NAMES = [
    "TYPE_NORMAL", "TYPE_FIGHTING", "TYPE_FLYING", "TYPE_POISON",
    "TYPE_GROUND", "TYPE_ROCK", "TYPE_BUG", "TYPE_GHOST",
    "TYPE_STEEL", "TYPE_FIRE", "TYPE_WATER", "TYPE_GRASS",
    "TYPE_ELECTRIC", "TYPE_PSYCHIC", "TYPE_ICE", "TYPE_DRAGON",
    "TYPE_DARK", "TYPE_FAIRY",
]

# All 72 Gen 6 species in National Dex order: (dir_name, national_dex, rom_species_name, sinnoh_analogue)
GEN6_SPECIES = [
    ("chespin",    650, "Chespin",    "turtwig"),
    ("quilladin",  651, "Quilladin",  "grotle"),
    ("chesnaught", 652, "Chesnaught", "torterra"),
    ("fennekin",   653, "Fennekin",   "vulpix"),
    ("braixen",    654, "Braixen",    "monferno"),
    ("delphox",    655, "Delphox",    "gardevoir"),
    ("froakie",    656, "Froakie",    "piplup"),
    ("frogadier",  657, "Frogadier",  "prinplup"),
    ("greninja",   658, "Greninja",   "lucario"),
    ("bunnelby",   659, "Bunnelby",   "buneary"),
    ("diggersby",  660, "Diggersby",  "lopunny"),
    ("fletchling", 661, "Fletchling", "starly"),
    ("fletchinder",662, "Fletchindr", "staravia"),
    ("talonflame", 663, "Talonflame", "staraptor"),
    ("scatterbug", 664, "Scatterbug", "wurmple"),
    ("spewpa",     665, "Spewpa",     "silcoon"),
    ("vivillon",   666, "Vivillon",   "beautifly"),
    ("litleo",     667, "Litleo",     "shinx"),
    ("pyroar",     668, "Pyroar",     "luxray"),
    ("flabebe",    669, "Flabebe",    "budew"),
    ("floette",    670, "Floette",    "roselia"),
    ("florges",    671, "Florges",    "roserade"),
    ("skiddo",     672, "Skiddo",     "ponyta"),
    ("gogoat",     673, "Gogoat",     "rapidash"),
    ("pancham",    674, "Pancham",    "teddiursa"),
    ("pangoro",    675, "Pangoro",    "ursaring"),
    ("furfrou",    676, "Furfrou",    "houndoom"),
    ("espurr",     677, "Espurr",     "glameow"),
    ("meowstic",   678, "Meowstic",   "purugly"),
    ("honedge",    679, "Honedge",    "bronzor"),
    ("doublade",   680, "Doublade",   "bronzong"),
    ("aegislash",  681, "Aegislash",  "bronzong"),
    ("spritzee",   682, "Spritzee",   "clefairy"),
    ("aromatisse", 683, "Aromatisse", "clefable"),
    ("swirlix",    684, "Swirlix",    "jigglypuff"),
    ("slurpuff",   685, "Slurpuff",   "wigglytuff"),
    ("inkay",      686, "Inkay",      "tentacool"),
    ("malamar",    687, "Malamar",    "tentacruel"),
    ("binacle",    688, "Binacle",    "geodude"),
    ("barbaracle", 689, "Barbaracle", "golem"),
    ("skrelp",     690, "Skrelp",     "horsea"),
    ("dragalge",   691, "Dragalge",   "kingdra"),
    ("clauncher",  692, "Clauncher",  "corphish"),
    ("clawitzer",  693, "Clawitzer",  "crawdaunt"),
    ("helioptile", 694, "Helioptile", "electrike"),
    ("heliolisk",  695, "Heliolisk",  "manectric"),
    ("tyrunt",     696, "Tyrunt",     "cranidos"),
    ("tyrantrum",  697, "Tyrantrum",  "rampardos"),
    ("amaura",     698, "Amaura",     "shieldon"),
    ("aurorus",    699, "Aurorus",    "bastiodon"),
    ("sylveon",    700, "Sylveon",    "espeon"),
    ("hawlucha",   701, "Hawlucha",   "medicham"),
    ("dedenne",    702, "Dedenne",    "pachirisu"),
    ("carbink",    703, "Carbink",    "nosepass"),
    ("goomy",      704, "Goomy",      "shellos"),
    ("sliggoo",    705, "Sliggoo",    "gastrodon"),
    ("goodra",     706, "Goodra",     "dragonite"),
    ("klefki",     707, "Klefki",     "chimecho"),
    ("phantump",   708, "Phantump",   "duskull"),
    ("trevenant",  709, "Trevenant",  "dusknoir"),
    ("pumpkaboo",  710, "Pumpkaboo",  "drifloon"),
    ("gourgeist",  711, "Gourgeist",  "drifblim"),
    ("bergmite",   712, "Bergmite",   "snorunt"),
    ("avalugg",    713, "Avalugg",    "glalie"),
    ("noibat",     714, "Noibat",     "zubat"),
    ("noivern",    715, "Noivern",    "crobat"),
    ("xerneas",    716, "Xerneas",    "dialga"),
    ("yveltal",    717, "Yveltal",    "palkia"),
    ("zygarde",    718, "Zygarde",    "giratina"),
    ("diancie",    719, "Diancie",    "cresselia"),
    ("hoopa",      720, "Hoopa",      "darkrai"),
    ("volcanion",  721, "Volcanion",  "heatran"),
    ("mudbray",      749, "Mudbray",    "ponyta"),
    ("mudsdale",     750, "Mudsdale",   "rapidash"),
    ("bramblin",     946, "Bramblin",   "duskull"),
    ("brambleghast", 947, "Bramblghst", "dusknoir"),
]

# Visually verified Mega Evolution bundles in Boundless Black 2 (a/0/0/4 added bundle index + a/0/1/6 personal id)
# Key: (species_dir, form_dir) -> (bundle_idx, personal_id, form_id, stone_const, stone_name, ability_const)
# Note: First 8 entries upgrade existing Dazzling Platinum Megas (keeping their existing stats/abilities/items/chars).
MEGA_BUNDLES = [
    # --- 8 existing official / Legends Z-A Megas (upgraded in place) ---
    ("garchomp",   "mega",   502, 1348, 1, "ITEM_GARCHOMPITE",    "Garchompite",    "ABILITY_SAND_FORCE",    True),
    ("lucario",    "mega",   504, 1350, 1, "ITEM_LUCARIONITE",    "Lucarionite",    "ABILITY_ADAPTABILITY",  True),
    ("gengar",     "mega",   433, 1279, 1, "ITEM_GENGARITE",      "Gengarite",      "ABILITY_SHADOW_TAG",    True),
    ("gardevoir",  "mega",   479, 1325, 1, "ITEM_GARDEVOIRITE",   "Gardevoirite",   "ABILITY_PIXILATE",      True),
    ("alakazam",   "mega",   419, 1265, 1, "ITEM_ALAKAZITE",      "Alakazite",      "ABILITY_TRACE",         True),
    ("gyarados",   "mega",   448, 1294, 1, "ITEM_GYARADOSITE",    "Gyaradosite",    "ABILITY_MOLD_BREAKER",  True),
    ("scizor",     "mega",   467, 1313, 1, "ITEM_SCIZORITE",      "Scizorite",      "ABILITY_TECHNICIAN",    True),
    ("staraptor",  "mega",   500, 1346, 1, "ITEM_STARAPTITE",     "Staraptite",     "ABILITY_CONTRARY",      True),

    # --- 39 official XY/ORAS Megas (for Gen 1-4 + Gen 6 species in Dazzling Platinum) ---
    ("venusaur",   "mega",   376, 1222, 1, "ITEM_VENUSAURITE",    "Venusaurite",    "ABILITY_THICK_FAT",     False),
    ("charizard",  "mega_x", 378, 1224, 1, "ITEM_CHARIZARDITE_X", "Charizardite X", "ABILITY_ADAPTABILITY",  False),
    ("charizard",  "mega_y", 379, 1225, 2, "ITEM_CHARIZARDITE_Y", "Charizardite Y", "ABILITY_DROUGHT",       False),
    ("blastoise",  "mega",   381, 1227, 1, "ITEM_BLASTOISINITE",  "Blastoisinite",  "ABILITY_TORRENT",       False),
    ("beedrill",   "mega",   384, 1230, 1, "ITEM_BEEDRILLITE",    "Beedrillite",    "ABILITY_ADAPTABILITY",  False),
    ("pidgeot",    "mega",   385, 1231, 1, "ITEM_PIDGEOTITE",     "Pidgeotite",     "ABILITY_NO_GUARD",      False),
    ("slowbro",    "mega",   429, 1275, 1, "ITEM_SLOWBRONITE",    "Slowbronite",    "ABILITY_SHELL_ARMOR",   False),
    ("kangaskhan", "mega",   441, 1287, 1, "ITEM_KANGASKHANITE",  "Kangaskhanite",  "ABILITY_SCRAPPY",       False),
    ("pinsir",     "mega",   444, 1290, 1, "ITEM_PINSIRITE",      "Pinsirite",      "ABILITY_MOLD_BREAKER",  False),
    ("aerodactyl", "mega",   451, 1297, 1, "ITEM_AERODACTYLITE",  "Aerodactylite",  "ABILITY_PRESSURE",      False),
    ("mewtwo",     "mega_x", 457, 1303, 1, "ITEM_MEWTWONITE_X",   "Mewtwonite X",   "ABILITY_STEADFAST",     False),
    ("mewtwo",     "mega_y", 458, 1304, 2, "ITEM_MEWTWONITE_Y",   "Mewtwonite Y",   "ABILITY_INSOMNIA",      False),
    ("ampharos",   "mega",   462, 1308, 1, "ITEM_AMPHAROSITE",    "Ampharosite",    "ABILITY_MOLD_BREAKER",  False),
    ("steelix",    "mega",   465, 1311, 1, "ITEM_STEELIXITE",     "Steelixite",     "ABILITY_SAND_FORCE",    False),
    ("heracross",  "mega",   468, 1314, 1, "ITEM_HERACRONITE",    "Heracronite",    "ABILITY_SKILL_LINK",    False),
    ("houndoom",   "mega",   472, 1318, 1, "ITEM_HOUNDOOMINITE",  "Houndoominite",  "ABILITY_SOLAR_POWER",   False),
    ("tyranitar",  "mega",   473, 1319, 1, "ITEM_TYRANITARITE",   "Tyranitarite",   "ABILITY_SAND_STREAM",   False),
    ("sceptile",   "mega",   474, 1320, 1, "ITEM_SCEPTILITE",     "Sceptilite",     "ABILITY_LIGHTNING_ROD", False),
    ("blaziken",   "mega",   475, 1321, 1, "ITEM_BLAZIKENITE",    "Blazikenite",    "ABILITY_SPEED_BOOST",   False),
    ("swampert",   "mega",   476, 1322, 1, "ITEM_SWAMPERTITE",    "Swampertite",    "ABILITY_SWIFT_SWIM",    False),
    ("sableye",    "mega",   480, 1326, 1, "ITEM_SABLENITE",      "Sablenite",      "ABILITY_SYNCHRONIZE",   False),
    ("mawile",     "mega",   481, 1327, 1, "ITEM_MAWILITE",       "Mawilite",       "ABILITY_HUGE_POWER",    False),
    ("aggron",     "mega",   482, 1328, 1, "ITEM_AGGRONITE",      "Aggronite",      "ABILITY_FILTER",        False),
    ("medicham",   "mega",   483, 1329, 1, "ITEM_MEDICHAMITE",    "Medichamite",    "ABILITY_PURE_POWER",    False),
    ("manectric",  "mega",   484, 1330, 1, "ITEM_MANECTITE",      "Manectite",      "ABILITY_INTIMIDATE",    False),
    ("sharpedo",   "mega",   485, 1331, 1, "ITEM_SHARPEDONITE",   "Sharpedonite",   "ABILITY_ROUGH_SKIN",    False),
    ("camerupt",   "mega",   486, 1332, 1, "ITEM_CAMERUPTITE",    "Cameruptite",    "ABILITY_SOLID_ROCK",    False),
    ("altaria",    "mega",   487, 1333, 1, "ITEM_ALTARIANITE",    "Altarianite",    "ABILITY_PIXILATE",      False),
    ("banette",    "mega",   488, 1334, 1, "ITEM_BANETTITE",      "Banettite",      "ABILITY_INSOMNIA",      False),
    ("absol",      "mega",   490, 1336, 1, "ITEM_ABSOLITE",       "Absolite",       "ABILITY_SUPER_LUCK",    False),
    ("glalie",     "mega",   492, 1338, 1, "ITEM_GLALITITE",      "Glalitite",      "ABILITY_ICE_BODY",      False),
    ("salamence",  "mega",   493, 1339, 1, "ITEM_SALAMENCITE",    "Salamencite",    "ABILITY_INTIMIDATE",    False),
    ("metagross",  "mega",   494, 1340, 1, "ITEM_METAGROSSITE",   "Metagrossite",   "ABILITY_CLEAR_BODY",    False),
    ("latias",     "mega",   495, 1341, 1, "ITEM_LATIASITE",      "Latiasite",      "ABILITY_LEVITATE",      False),
    ("latios",     "mega",   496, 1342, 1, "ITEM_LATIOSITE",      "Latiosite",      "ABILITY_LEVITATE",      False),
    ("rayquaza",   "mega",   499, 1345, 1, "ITEM_RAYQUAZITE",     "Rayquazite",     "ABILITY_AIR_LOCK",      False),
    ("lopunny",    "mega",   501, 1347, 1, "ITEM_LOPUNNITE",      "Lopunnite",      "ABILITY_SCRAPPY",       False),
    ("abomasnow",  "mega",   506, 1352, 1, "ITEM_ABOMASITE",      "Abomasite",      "ABILITY_SNOW_WARNING",  False),
    ("gallade",    "mega",   507, 1353, 1, "ITEM_GALLADITE",      "Galladite",      "ABILITY_INNER_FOCUS",   False),
    ("diancie",    "mega",   638, 1502, 1, "ITEM_DIANCITE",       "Diancite",       "ABILITY_CLEAR_BODY",    False),

    # --- 28 Legends Z-A Megas (for Gen 1-6 species in Dazzling Platinum) ---
    ("dragonite",  "mega",   456, 1302, 1, "ITEM_DRAGONINITE",    "Dragoninite",    "ABILITY_INNER_FOCUS",   False),
    ("raichu",     "mega_x", 404, 1250, 1, "ITEM_RAICHUNITE_X",   "Raichunite X",   "ABILITY_MOTOR_DRIVE",   False),
    ("raichu",     "mega_y", 405, 1251, 2, "ITEM_RAICHUNITE_Y",   "Raichunite Y",   "ABILITY_LIGHTNING_ROD", False),
    ("clefable",   "mega",   408, 1254, 1, "ITEM_CLEFABLITE",     "Clefablite",     "ABILITY_MAGIC_GUARD",   False),
    ("victreebel", "mega",   421, 1267, 1, "ITEM_VICTREEBELITE",  "Victreebelite",  "ABILITY_CHLOROPHYLL",   False),
    ("starmie",    "mega",   442, 1288, 1, "ITEM_STARMINITE",     "Starminite",     "ABILITY_NATURAL_CURE",  False),
    ("meganium",   "mega",   459, 1305, 1, "ITEM_MEGANIUMITE",    "Meganiumite",    "ABILITY_LEAF_GUARD",    False),
    ("feraligatr", "mega",   461, 1307, 1, "ITEM_FERALIGITE",     "Feraligite",     "ABILITY_TORRENT",       False),
    ("skarmory",   "mega",   471, 1317, 1, "ITEM_SKARMORITE",     "Skarmorite",     "ABILITY_STURDY",        False),
    ("chimecho",   "mega",   489, 1335, 1, "ITEM_CHIMECHITE",     "Chimechite",     "ABILITY_LEVITATE",      False),
    ("absol",      "mega_z", 491, 1337, 2, "ITEM_ABSOLITE_Z",     "Absolite Z",     "ABILITY_SUPER_LUCK",    False),
    ("garchomp",   "mega_z", 503, 1349, 2, "ITEM_GARCHOMPITE_Z",  "Garchompite Z",  "ABILITY_ROUGH_SKIN",    False),
    ("lucario",    "mega_z", 505, 1351, 2, "ITEM_LUCARIONITE_Z",  "Lucarionite Z",  "ABILITY_ADAPTABILITY",  False),
    ("froslass",   "mega",   508, 1354, 1, "ITEM_FROSLASSITE",    "Froslassite",    "ABILITY_SNOW_CLOAK",    False),
    ("heatran",    "mega",   511, 1357, 1, "ITEM_HEATRANITE",     "Heatranite",     "ABILITY_FLASH_FIRE",    False),
    ("darkrai",    "mega",   512, 1358, 1, "ITEM_DARKRANITE",     "Darkranite",     "ABILITY_BAD_DREAMS",    False),
    ("excadrill",  "mega",   516, 1378, 1, "ITEM_EXCADRITE",      "Excadrite",      "ABILITY_SAND_FORCE",    False),
    ("chandelure", "mega",   530, 1394, 1, "ITEM_CHANDELURITE",   "Chandelurite",   "ABILITY_FLASH_FIRE",    False),
    ("greninja",   "mega",   534, 1398, 1, "ITEM_GRENINJITE",     "Greninjite",     "ABILITY_ADAPTABILITY",  False),
    ("floette",    "mega",   546, 1410, 1, "ITEM_FLOETTITE",      "Floettite",      "ABILITY_MAGIC_GUARD",   False),
    ("dragalge",   "mega",   554, 1418, 1, "ITEM_DRAGALGITE",     "Dragalgite",     "ABILITY_ADAPTABILITY",  False),
    ("pyroar",     "mega",   561, 1425, 1, "ITEM_PYROARITE",      "Pyroarite",      "ABILITY_RIVALRY",       False),
    ("chesnaught", "mega",   562, 1426, 1, "ITEM_CHESNAUGHTITE",  "Chesnaughtite",  "ABILITY_BATTLE_ARMOR",  False),
    ("delphox",    "mega",   563, 1427, 1, "ITEM_DELPHOXITE",     "Delphoxite",     "ABILITY_BLAZE",         False),
    ("malamar",    "mega",   564, 1428, 1, "ITEM_MALAMARITE",     "Malamarite",     "ABILITY_CONTRARY",      False),
    ("meowstic",   "mega",   576, 1440, 1, "ITEM_MEOWSTICITE",    "Meowsticite",    "ABILITY_KEEN_EYE",      False),
    ("hawlucha",   "mega",   608, 1472, 1, "ITEM_HAWLUCHANITE",   "Hawluchanite",   "ABILITY_UNBURDEN",      False),
    ("barbaracle", "mega",   632, 1496, 1, "ITEM_BARBARACITE",    "Barbaracite",    "ABILITY_SNIPER",        False),
    ("zygarde",    "mega",   666, 1530, 1, "ITEM_ZYGARDITE",      "Zygardite",      "ABILITY_PRESSURE",      False),
]


class BoundlessROM:
    def __init__(self, rom_path=DEFAULT_ROM):
        with open(rom_path, "rb") as f:
            self.rom = f.read()
        self.fnt_off = struct.unpack_from("<I", self.rom, 0x40)[0]
        self.fat_off = struct.unpack_from("<I", self.rom, 0x48)[0]
        self._files = {}
        self._walk(0xF000, "")
        self.s_narc, self.s_ent = self._read_narc(self.get_file("a/0/0/4"))
        self.p_narc, self.p_ent = self._read_narc(self.get_file("a/0/1/6"))
        t_narc, t_ent = self._read_narc(self.get_file("a/0/0/2"))
        self.species_names = self._decode_bw_text(t_narc[t_ent[90][0]:t_ent[90][1]])
        self.name_to_id = {n: i for i, n in enumerate(self.species_names)}

    def _walk(self, dir_id, prefix):
        idx = dir_id & 0xFFF
        sub_off, first_id, _ = struct.unpack_from("<IHH", self.rom, self.fnt_off + idx * 8)
        p = self.fnt_off + sub_off
        fid = first_id
        while True:
            b = self.rom[p]
            p += 1
            if b == 0:
                break
            nl = b & 0x7F
            name = self.rom[p:p + nl].decode("ascii", errors="replace")
            p += nl
            if b & 0x80:
                sid = struct.unpack_from("<H", self.rom, p)[0]
                p += 2
                self._walk(sid, prefix + name + "/")
            else:
                s, e = struct.unpack_from("<II", self.rom, self.fat_off + fid * 8)
                self._files[prefix + name] = (s, e)
                fid += 1

    def get_file(self, path):
        s, e = self._files[path]
        return self.rom[s:e]

    @staticmethod
    def _read_narc(narc):
        btaf_off = 16
        btaf_sz = struct.unpack_from("<I", narc, btaf_off + 4)[0]
        count = struct.unpack_from("<H", narc, btaf_off + 8)[0]
        btnf_off = btaf_off + btaf_sz
        btnf_sz = struct.unpack_from("<I", narc, btnf_off + 4)[0]
        data_base = btnf_off + btnf_sz + 8
        ent = [
            (data_base + struct.unpack_from("<I", narc, btaf_off + 12 + i * 8)[0],
             data_base + struct.unpack_from("<I", narc, btaf_off + 16 + i * 8)[0])
            for i in range(count)
        ]
        return narc, ent

    @staticmethod
    def _decode_bw_text(blob):
        _, num_str = struct.unpack_from("<HH", blob, 0)
        sec_off = struct.unpack_from("<I", blob, 12)[0]
        out = []
        for i in range(num_str):
            str_off, str_len, _ = struct.unpack_from("<IHH", blob, sec_off + 4 + i * 8)
            chars = [struct.unpack_from("<H", blob, sec_off + str_off + j * 2)[0] for j in range(str_len)]
            if not chars:
                out.append("")
                continue
            k = chars[-1] ^ 0xFFFF
            dec = [0] * len(chars)
            for j in range(len(chars) - 1, -1, -1):
                dec[j] = chars[j] ^ k
                k = ((k >> 3) | ((k & 7) << 13)) & 0xFFFF
            out.append("".join(
                chr(c) if 32 <= c < 127 else ("e" if c == 0xE9 else ("" if c == 0xFFFF else f"[{c:04x}]"))
                for c in dec
            ))
        return out

    @staticmethod
    def _parse_rlcn(data):
        blks = gen5_mcss.blocks(data)
        ttlp = blks[b"TTLP"]
        pal_off = struct.unpack_from("<I", ttlp, 12)[0]
        cols = []
        for i in range(16):
            c = struct.unpack_from("<H", ttlp, pal_off + i * 2)[0]
            # Convert 5-bit channel to 8-bit matching DS 5-bit rounding (<< 3)
            cols.append(((c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3))
        return cols

    def personal(self, personal_id):
        """Return {baseStats: [hp, atk, def, spa, spd, spe], type1, type2} from a/0/1/6."""
        s, e = self.p_ent[personal_id]
        d = self.p_narc[s:e]
        hp, atk, df, spe, spa, spd, t1, t2 = struct.unpack_from("<8B", d, 0)
        return {
            "baseStats": [hp, atk, df, spa, spd, spe],
            "type1": TYPE_NAMES[t1],
            "type2": TYPE_NAMES[t2],
        }

    def species_bundle_index(self, rom_species_name):
        sp = self.name_to_id[rom_species_name]
        assert sp >= ADDED_SPECIES_BASE
        return sp - ADDED_SPECIES_BASE

    def decode_bundle(self, bundle_idx):
        """Decode one added sprite bundle (0..682) into palettes + front/back frames & 60 Hz steps.

        Returns:
            {
              "normal_pal": [(r, g, b)] * 16,
              "shiny_pal":  [(r, g, b)] * 16,
              "front": {"frames": [np.ndarray(h, w, uint8)], "steps": [(frame_idx, duration_vblanks)]},
              "back":  {"frames": [np.ndarray(h, w, uint8)], "steps": [(frame_idx, duration_vblanks)]},
            }
        """
        base = ADDED_BASE_MEMBER + bundle_idx * 20
        normal_pal = self._parse_rlcn(self.s_narc[self.s_ent[base + 18][0]:self.s_ent[base + 18][1]])
        shiny_pal = self._parse_rlcn(self.s_narc[self.s_ent[base + 19][0]:self.s_ent[base + 19][1]])

        out = {"normal_pal": normal_pal, "shiny_pal": shiny_pal}
        for face, info_off, tex_off in (("front", 8, 2), ("back", 17, 11)):
            info = self.s_narc[self.s_ent[base + info_off][0]:self.s_ent[base + info_off][1]]
            _, w, h, _, _ = struct.unpack_from("<IHHhh", info, 0)
            pos = info.find(b"B2ST")
            if pos < 0:
                raise ValueError(f"bundle {bundle_idx} {face}: missing B2ST header")
            ver, nf, fsz, _, _, _, num_steps, _, steps_off = struct.unpack_from("<HHIIIIIII", info, pos + 4)
            if w * h // 2 != fsz:
                raise ValueError(f"bundle {bundle_idx} {face}: {w}x{h} != {fsz} bytes")
            offs = struct.unpack_from(f"<{nf + 1}I", info, pos + 0x24)
            zdict = None
            if ver == 6:
                rgcn = gen5_mcss.lz11_decompress(self.s_narc[self.s_ent[base + tex_off][0]:self.s_ent[base + tex_off][1]])
                rahc = gen5_mcss.blocks(rgcn)[b"RAHC"]
                px_off = struct.unpack_from("<I", rahc, 20)[0]
                arr2 = np.frombuffer(rahc[px_off:], dtype=np.uint8).reshape(128, 128)
                zdict = arr2[:h, :w // 2].tobytes()

            frames = []
            for k in range(nf):
                blob = info[pos + offs[k]:pos + offs[k + 1]]
                if ver == 5:
                    raw = gen5_mcss.lz11_decompress(blob)
                elif ver == 6:
                    d = zlib.decompressobj(-15, zdict=zdict)
                    raw = d.decompress(blob) + d.flush()
                else:
                    raise ValueError(f"bundle {bundle_idx} {face}: unsupported B2ST version {ver}")
                if len(raw) != fsz:
                    raise ValueError(f"bundle {bundle_idx} {face} frame {k}: got {len(raw)} bytes, expected {fsz}")
                arr = np.frombuffer(raw, dtype=np.uint8)
                px = np.empty(w * h, dtype=np.uint8)
                px[0::2] = arr & 0x0F
                px[1::2] = arr >> 4
                frames.append(px.reshape(h, w))

            steps = [struct.unpack_from("<HH", info, pos + steps_off + 4 * k) for k in range(num_steps)]
            out[face] = {"frames": frames, "steps": steps}
        return out


if __name__ == "__main__":
    rom = BoundlessROM()
    print(f"Loaded {DEFAULT_ROM}: {len(GEN6_SPECIES)} Gen 6 species, {len(MEGA_BUNDLES)} Megas")
    for sp, form, bidx, pid, fid, stone_c, stone_n, abil, existing in MEGA_BUNDLES:
        p = rom.personal(pid)
        b = rom.decode_bundle(bidx)
        print(f"  {sp:11s} {form:6s} b={bidx:3d} pid={pid:4d} stats={p['baseStats']} "
              f"{p['type1'].replace('TYPE_','')}/{p['type2'].replace('TYPE_','')} "
              f"fr={len(b['front']['frames'])}/{len(b['back']['frames'])}")
