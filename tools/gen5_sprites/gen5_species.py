#!/usr/bin/env python3
"""Writes the data of the Gen 5 species added after Arceus (docs/story/route_pokemon.md, "Gen 5").

For each species in SPECIES it writes res/pokemon/<species>/:

    data.json           stats, types, abilities, learnsets, evolutions, Pokedex data and text
    sprite_data.json    the animation/shadow template of an analogous Sinnoh species (ANALOG);
                        gen5_stream.py then sets its y_offset to 0
    meson.build         the usual per-species build file
    *.png.key           the sprite encryption keys (copied from the analogue)
    icon.png            the party/box icon (32x64, two frames) in one of the three shared icon palettes
    footprint.png       the 16x16 footprint in the vanilla 32x16 layout

The battle sprites, normal.pal and shiny.pal come from gen5_stream.py (run it after this, with no
arguments for the whole NARC). Cries come from gen5_cries.py. See README.md in this directory.

Sources (cached in ~/.cache/gen5_sprites/pokeapi and ~/.cache/gen5_sprites/expansion):
  - PokeAPI (pokeapi.co): Gen 5 base stats and abilities (past_stats/past_abilities), types, catch rate,
    growth, egg groups, held items, height/weight, Black/White learnsets, Pokedex text in six languages.
  - pokeemerald-expansion (rh-hideout): the B/W icons and footprints, as indexed PNGs.

Gen 4 has two ability slots and no Gen 5 moves, so a Gen 5 ability or move the engine lacks goes
through ABILITY_SUBS / MOVE_SUBS (closest Gen 4 equivalent, or None to drop it). Every substitution
the tool makes is printed and written to tools/gen5_sprites/gen5_species_report.json.

Usage:  gen5_species.py [--species patrat,watchog ...]    (needs PIL and numpy: ~/.venvs/desmume/bin/python)
"""

import argparse
import json
import os
import statistics
import sys
import urllib.request

import numpy as np
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MON = os.path.join(ROOT, "res", "pokemon")
CACHE = os.path.expanduser("~/.cache/gen5_sprites")
API = "https://pokeapi.co/api/v2"
EXPANSION = "https://raw.githubusercontent.com/rh-hideout/pokeemerald-expansion/master"
REPORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen5_species_report.json")
UA = {"User-Agent": "Mozilla/5.0 (dazzling-platinum gen5_species.py)"}

# (directory, national dex number, analogous Sinnoh species: sprite_data.json template, keys,
#  footprint size/type, catching show, safari flee rate)
SPECIES = [
    ("patrat", 504, "bidoof"),
    ("watchog", 505, "bibarel"),
    ("lillipup", 506, "growlithe"),
    ("herdier", 507, "staravia"),
    ("stoutland", 508, "arcanine"),
    ("purrloin", 509, "glameow"),
    ("liepard", 510, "purugly"),
    ("pidove", 519, "starly"),
    ("tranquill", 520, "staravia"),
    ("unfezant", 521, "staraptor"),
    ("roggenrola", 524, "geodude"),
    ("boldore", 525, "graveler"),
    ("gigalith", 526, "golem"),
    ("drilbur", 529, "sandshrew"),
    ("excadrill", 530, "sandslash"),
    ("timburr", 532, "machop"),
    ("gurdurr", 533, "machoke"),
    ("conkeldurr", 534, "machamp"),
    ("sewaddle", 540, "wurmple"),
    ("swadloon", 541, "silcoon"),
    ("leavanny", 542, "beautifly"),
    # Arc 2 story lines (docs/arc2/PLAN.md S12, D9), species 518-536
    ("woobat", 527, "zubat"),
    ("swoobat", 528, "golbat"),
    ("cottonee", 546, "hoppip"),
    ("whimsicott", 547, "jumpluff"),
    ("sandile", 551, "totodile"),
    ("krokorok", 552, "croconaw"),
    ("krookodile", 553, "feraligatr"),
    ("yamask", 562, "duskull"),
    ("cofagrigus", 563, "dusclops"),
    ("frillish", 592, "tentacool"),
    ("jellicent", 593, "tentacruel"),
    ("klink", 599, "magnemite"),
    ("klang", 600, "magneton"),
    ("klinklang", 601, "magnezone"),
    ("elgyem", 605, "abra"),
    ("beheeyem", 606, "alakazam"),
    ("litwick", 607, "shuppet"),
    ("lampent", 608, "misdreavus"),
    ("chandelure", 609, "mismagius"),
    # Gen 6 species (#537-608), in National Dex order
    ("chespin", 650, "turtwig"),
    ("quilladin", 651, "grotle"),
    ("chesnaught", 652, "torterra"),
    ("fennekin", 653, "vulpix"),
    ("braixen", 654, "monferno"),
    ("delphox", 655, "gardevoir"),
    ("froakie", 656, "piplup"),
    ("frogadier", 657, "prinplup"),
    ("greninja", 658, "lucario"),
    ("bunnelby", 659, "buneary"),
    ("diggersby", 660, "lopunny"),
    ("fletchling", 661, "starly"),
    ("fletchinder", 662, "staravia"),
    ("talonflame", 663, "staraptor"),
    ("scatterbug", 664, "wurmple"),
    ("spewpa", 665, "silcoon"),
    ("vivillon", 666, "beautifly"),
    ("litleo", 667, "shinx"),
    ("pyroar", 668, "luxray"),
    ("flabebe", 669, "budew"),
    ("floette", 670, "roselia"),
    ("florges", 671, "roserade"),
    ("skiddo", 672, "ponyta"),
    ("gogoat", 673, "rapidash"),
    ("pancham", 674, "teddiursa"),
    ("pangoro", 675, "ursaring"),
    ("furfrou", 676, "houndoom"),
    ("espurr", 677, "glameow"),
    ("meowstic", 678, "purugly"),
    ("honedge", 679, "bronzor"),
    ("doublade", 680, "bronzong"),
    ("aegislash", 681, "bronzong"),
    ("spritzee", 682, "clefairy"),
    ("aromatisse", 683, "clefable"),
    ("swirlix", 684, "jigglypuff"),
    ("slurpuff", 685, "wigglytuff"),
    ("inkay", 686, "tentacool"),
    ("malamar", 687, "tentacruel"),
    ("binacle", 688, "geodude"),
    ("barbaracle", 689, "golem"),
    ("skrelp", 690, "horsea"),
    ("dragalge", 691, "kingdra"),
    ("clauncher", 692, "corphish"),
    ("clawitzer", 693, "crawdaunt"),
    ("helioptile", 694, "electrike"),
    ("heliolisk", 695, "manectric"),
    ("tyrunt", 696, "cranidos"),
    ("tyrantrum", 697, "rampardos"),
    ("amaura", 698, "shieldon"),
    ("aurorus", 699, "bastiodon"),
    ("sylveon", 700, "espeon"),
    ("hawlucha", 701, "medicham"),
    ("dedenne", 702, "pachirisu"),
    ("carbink", 703, "nosepass"),
    ("goomy", 704, "shellos"),
    ("sliggoo", 705, "gastrodon"),
    ("goodra", 706, "dragonite"),
    ("klefki", 707, "chimecho"),
    ("phantump", 708, "duskull"),
    ("trevenant", 709, "dusknoir"),
    ("pumpkaboo", 710, "drifloon"),
    ("gourgeist", 711, "drifblim"),
    ("bergmite", 712, "snorunt"),
    ("avalugg", 713, "glalie"),
    ("noibat", 714, "zubat"),
    ("noivern", 715, "crobat"),
    ("xerneas", 716, "dialga"),
    ("yveltal", 717, "palkia"),
    ("zygarde", 718, "giratina"),
    ("diancie", 719, "mesprit"),
    ("hoopa", 720, "darkrai"),
    ("volcanion", 721, "heatran"),
    ("blitzle", 522, "ponyta"), ("zebstrika", 523, "rapidash"), ("bouffalant", 626, "tauros"),
    ("rufflet", 627, "starly"), ("braviary", 628, "staraptor"),
    ("vullaby", 629, "murkrow"), ("mandibuzz", 630, "honchkrow"),
    ("mudbray", 749, "ponyta"), ("mudsdale", 750, "rapidash"),
    ("bramblin", 946, "duskull"), ("brambleghast", 947, "dusknoir"),
]

# Gen 5 moves the engine lacks. Value: the Gen 4 move that replaces it, or None (dropped).
MOVE_SUBS = {
    "MOVE_WORK_UP": ("MOVE_HOWL", "self boost of Attack (Work Up: Atk and Sp. Atk +1)"),
    "MOVE_HONE_CLAWS": ("MOVE_SHARPEN", "self boost of Attack (Hone Claws: Atk and accuracy +1)"),
    "MOVE_RETALIATE": ("MOVE_FACADE", "Normal 70 power that doubles on a condition"),
    "MOVE_AFTER_YOU": ("MOVE_HELPING_HAND", "Double Battle ally support"),
    "MOVE_CHIP_AWAY": ("MOVE_HEADBUTT", "Normal physical, 70 power"),
    "MOVE_SMACK_DOWN": ("MOVE_ROCK_THROW", "Rock physical, 50 power"),
    "MOVE_STRUGGLE_BUG": ("MOVE_SILVER_WIND", "special Bug move with a stat effect"),
    "MOVE_ENTRAINMENT": ("MOVE_WORRY_SEED", "replaces the target's ability (and is Grass)"),
    "MOVE_DRILL_RUN": ("MOVE_DRILL_PECK", "80 power physical drill attack (Flying instead of Ground)"),
    "MOVE_AUTOTOMIZE": ("MOVE_ROCK_POLISH", "Speed +2 (Autotomize also lowers weight)"),
    "MOVE_HEAVY_SLAM": ("MOVE_GYRO_BALL", "Steel physical with variable power"),
    "MOVE_BESTOW": (None, "no item-giving move in Gen 4"),
    "MOVE_FOUL_PLAY": (None, "no equivalent; Faint Attack is already an egg move"),
    "MOVE_WIDE_GUARD": (None, "Detect is already an egg move"),
    # Arc 2 lines
    "MOVE_HEART_STAMP": ("MOVE_ZEN_HEADBUTT", "Psychic physical with a flinch chance (60/30% -> 80/20%)"),
    "MOVE_COTTON_GUARD": ("MOVE_BARRIER", "Defense boost (+3 -> +2)"),
    "MOVE_HURRICANE": ("MOVE_AIR_SLASH", "special Flying attack (120/70% acc -> 75/95%)"),
    "MOVE_GEAR_GRIND": ("MOVE_IRON_HEAD", "Steel physical, about the same damage (2x50 at 85% -> 80 at 100%)"),
    "MOVE_SHIFT_GEAR": ("MOVE_DRAGON_DANCE", "raises Attack and Speed (+1 Atk/+2 Spe -> +1/+1)"),
    "MOVE_GUARD_SPLIT": ("MOVE_GUARD_SWAP", "Defense/Sp. Def exchange with the target (average -> swap the boosts)"),
    "MOVE_POWER_SPLIT": ("MOVE_POWER_SWAP", "Attack/Sp. Atk exchange with the target (average -> swap the boosts)"),
    "MOVE_HEX": ("MOVE_OMINOUS_WIND", "Ghost special (50, 100 on a statused target -> 60, 10% all stats up)"),
    "MOVE_FLAME_BURST": ("MOVE_LAVA_PLUME", "Fire special that also hits the others in Doubles (70 -> 80)"),
    "MOVE_INFERNO": ("MOVE_FIRE_BLAST", "big inaccurate Fire special that burns (100/50%, always burns -> 120/85%, 10%)"),
    "MOVE_CLEAR_SMOG": ("MOVE_SMOG", "Poison special gas attack (the stat reset is lost)"),
    "MOVE_SIMPLE_BEAM": ("MOVE_WORRY_SEED", "replaces the target's ability (as Entrainment)"),
    "MOVE_SYNCHRONOISE": ("MOVE_EXTRASENSORY", "Psychic special (70, only hits foes sharing a type -> 80, flinch)"),
    "MOVE_WONDER_ROOM": ("MOVE_TRICK_ROOM", "the five-turn Psychic room, priority -7"),
    "MOVE_STORED_POWER": ("MOVE_PSYBEAM", "Psychic special (20 + 20 a boost -> 65)"),
    # Gen 6 moves
    "MOVE_ACROBATICS": ("MOVE_AERIAL_ACE", "Flying physical attack (55/110 -> 60)"),
    "MOVE_ALLY_SWITCH": ("MOVE_PROTECT", "defensive Psychic/positioning utility"),
    "MOVE_AROMATIC_MIST": ("MOVE_LIGHT_SCREEN", "special defense support"),
    "MOVE_BABY_DOLL_EYES": ("MOVE_CHARM", "Attack-lowering Fairy status move"),
    "MOVE_BOOMBURST": ("MOVE_HYPER_VOICE", "high-power Normal sound attack (140 -> 90)"),
    "MOVE_BULLDOZE": ("MOVE_MAGNITUDE", "Ground physical spread attack"),
    "MOVE_CIRCLE_THROW": ("MOVE_VITAL_THROW", "Fighting physical throw (60 -> 70)"),
    "MOVE_COIL": ("MOVE_BULK_UP", "raises Attack and Defense"),
    "MOVE_CRAFTY_SHIELD": ("MOVE_SAFEGUARD", "team status protection"),
    "MOVE_DIAMOND_STORM": ("MOVE_POWER_GEM", "signature crystalline Rock attack (100 -> 70)"),
    "MOVE_DRAGON_TAIL": ("MOVE_DRAGON_CLAW", "Dragon physical attack (60 phaze -> 80)"),
    "MOVE_ECHOED_VOICE": ("MOVE_UPROAR", "Normal sound attack"),
    "MOVE_EERIE_IMPULSE": ("MOVE_METAL_SOUND", "harshly lowers target's Sp. Atk/Sp. Def"),
    "MOVE_ELECTRIC_TERRAIN": ("MOVE_CHARGE", "Electric power boost"),
    "MOVE_ELECTRIFY": ("MOVE_THUNDER_WAVE", "Electric status disruption"),
    "MOVE_FAIRY_LOCK": ("MOVE_MEAN_LOOK", "traps battlers from escaping"),
    "MOVE_FLAME_CHARGE": ("MOVE_FLAME_WHEEL", "Fire physical attack (50 +1 Spe -> 60)"),
    "MOVE_FLOWER_SHIELD": ("MOVE_DEFENSE_CURL", "raises Defense"),
    "MOVE_FLYING_PRESS": ("MOVE_HI_JUMP_KICK", "acrobatic Fighting attack (100 -> 100)"),
    "MOVE_FORESTS_CURSE": ("MOVE_WORRY_SEED", "Grass status move altering target traits"),
    "MOVE_FREEZE_DRY": ("MOVE_ICE_BEAM", "Ice special attack (70 -> 95)"),
    "MOVE_GEOMANCY": ("MOVE_CALM_MIND", "raises Sp. Atk and Sp. Def"),
    "MOVE_GRASSY_TERRAIN": ("MOVE_INGRAIN", "gradual Grass HP recovery"),
    "MOVE_HEAL_PULSE": ("MOVE_WISH", "restores HP"),
    "MOVE_HORN_LEECH": ("MOVE_GIGA_DRAIN", "HP-draining Grass attack (75 phys -> 60 spec)"),
    "MOVE_HYPERSPACE_HOLE": ("MOVE_PSYCHIC", "signature Psychic special (80 -> 90)"),
    "MOVE_INCINERATE": ("MOVE_EMBER", "low-power Fire special (60 -> 40)"),
    "MOVE_KINGS_SHIELD": ("MOVE_PROTECT", "signature protective stance"),
    "MOVE_LANDS_WRATH": ("MOVE_EARTHQUAKE", "signature Ground physical (90 -> 100)"),
    "MOVE_LOW_SWEEP": ("MOVE_LOW_KICK", "Fighting physical attack"),
    "MOVE_MAGIC_ROOM": ("MOVE_TRICK_ROOM", "five-turn Psychic room"),
    "MOVE_MAT_BLOCK": ("MOVE_PROTECT", "defensive shield move"),
    "MOVE_MISTY_TERRAIN": ("MOVE_MIST", "misty field protection"),
    "MOVE_MYSTICAL_FIRE": ("MOVE_FLAMETHROWER", "Fire special attack (75 -> 95)"),
    "MOVE_NOBLE_ROAR": ("MOVE_GROWL", "lowers target's Attack"),
    "MOVE_NUZZLE": ("MOVE_THUNDER_WAVE", "Electric paralysis move"),
    "MOVE_OBLIVION_WING": ("MOVE_AIR_SLASH", "signature Flying special (80 -> 75)"),
    "MOVE_PARABOLIC_CHARGE": ("MOVE_SHOCK_WAVE", "Electric special attack (65 -> 60)"),
    "MOVE_PARTING_SHOT": ("MOVE_MEMENTO", "stat-dropping Dark switch/exit move"),
    "MOVE_PETAL_BLIZZARD": ("MOVE_PETAL_DANCE", "high-power Grass attack (90 -> 90)"),
    "MOVE_PHANTOM_FORCE": ("MOVE_SHADOW_FORCE", "two-turn vanishing Ghost physical (90 -> 120)"),
    "MOVE_PLAY_NICE": ("MOVE_GROWL", "lowers target's Attack"),
    "MOVE_POWDER": ("MOVE_STUN_SPORE", "Bug/powder disruption"),
    "MOVE_PSYSHOCK": ("MOVE_PSYCHIC", "Psychic special attack (80 -> 90)"),
    "MOVE_QUASH": (None, "no turn-order delay move in Gen 4"),
    "MOVE_QUICK_GUARD": ("MOVE_DETECT", "priority protective move"),
    "MOVE_QUIVER_DANCE": ("MOVE_CALM_MIND", "raises Sp. Atk and Sp. Def"),
    "MOVE_RAGE_POWDER": ("MOVE_FOLLOW_ME", "redirects opponent moves"),
    "MOVE_RAZOR_SHELL": ("MOVE_CRABHAMMER", "Water physical attack (75 -> 90)"),
    "MOVE_ROTOTILLER": ("MOVE_GROWTH", "raises offensive stat"),
    "MOVE_ROUND": ("MOVE_UPROAR", "Normal sound attack (60 -> 50)"),
    "MOVE_SACRED_SWORD": ("MOVE_BRICK_BREAK", "Fighting physical slashing attack (90 -> 75)"),
    "MOVE_SCALD": ("MOVE_SURF", "Water special attack (80 -> 95)"),
    "MOVE_SHELL_SMASH": ("MOVE_DRAGON_DANCE", "raises Attack and Speed"),
    "MOVE_SKY_DROP": ("MOVE_FLY", "two-turn Flying physical attack"),
    "MOVE_SNARL": ("MOVE_DARK_PULSE", "Dark special attack (55 -> 80)"),
    "MOVE_SPIKY_SHIELD": ("MOVE_PROTECT", "signature protective shield"),
    "MOVE_STEAM_ERUPTION": ("MOVE_HYDRO_PUMP", "signature high-power Water special (110 -> 120)"),
    "MOVE_STORM_THROW": ("MOVE_KARATE_CHOP", "high-crit Fighting physical attack"),
    "MOVE_TOPSY_TURVY": ("MOVE_HAZE", "disrupts target stat changes"),
    "MOVE_TRICK_OR_TREAT": ("MOVE_CONFUSE_RAY", "Ghost status move"),
    "MOVE_VENOM_DRENCH": (None, "no poisoned-foe stat drop move in Gen 4"),
    "MOVE_VOLT_SWITCH": ("MOVE_THUNDERBOLT", "Electric special attack (70 -> 95)"),
    "MOVE_WATER_SHURIKEN": ("MOVE_AQUA_JET", "priority Water attack"),
    "MOVE_WILD_CHARGE": ("MOVE_VOLT_TACKLE", "Electric physical recoil charge"),
    "MOVE_ION_DELUGE": ("MOVE_CHARGE", "Electric utility boost"),
    "MOVE_HEAD_CHARGE": ("MOVE_DOUBLE_EDGE", "Normal physical recoil charge"),
    "MOVE_HIGH_HORSEPOWER": ("MOVE_EARTHQUAKE", "high-power Ground stomp"),
    "MOVE_INFESTATION": ("MOVE_WRAP", "trapping attack"),
    "MOVE_STOMPING_TANTRUM": ("MOVE_EARTH_POWER", "Ground attack"),
    "MOVE_BODY_PRESS": ("MOVE_SUPERPOWER", "Fighting physical strike"),
    "MOVE_STRENGTH_SAP": ("MOVE_SYNTHESIS", "Grass healing move"),
    "MOVE_DUAL_WINGBEAT": ("MOVE_WING_ATTACK", "Flying wing strike"),
    "MOVE_POLTERGEIST": ("MOVE_SHADOW_CLAW", "Ghost physical attack"),
    "MOVE_TRAILBLAZE": ("MOVE_RAZOR_LEAF", "Grass physical strike"),
    "MOVE_POUNCE": ("MOVE_BUG_BITE", "Bug physical strike"),
    "MOVE_LEAFAGE": ("MOVE_ABSORB", "early Grass attack"),
    "MOVE_BRUTAL_SWING": ("MOVE_NIGHT_SLASH", "Dark physical strike"),
}
# Level-up only: these replace MOVE_SUBS for moves learnt by level (the egg-move rule stays).
LEVEL_MOVE_SUBS = {
    "MOVE_FOUL_PLAY": ("MOVE_NIGHT_SLASH", "Dark physical (95 off the target's Attack -> 70, high critical ratio)"),
}
# Species that Gen 6 retyped to Fairy, like the hack's Gen 4 Fairies (commit ba8051fd9e): they keep the
# Fairy type and also learn, at the X/Y level, the Fairy moves the hack added (commit e4bf67198a).
FAIRY_MOVES = {"MOVE_FAIRY_WIND", "MOVE_MOONBLAST", "MOVE_DISARMING_VOICE", "MOVE_DRAINING_KISS",
               "MOVE_PLAY_ROUGH", "MOVE_DAZZLING_GLEAM"}
# PokeAPI move names whose Gen 4 constant is spelled differently (not substitutions)
MOVE_RENAMES = {
    "feint-attack": "MOVE_FAINT_ATTACK",
    "smelling-salts": "MOVE_SMELLING_SALT",
    "self-destruct": "MOVE_SELFDESTRUCT",
    "soft-boiled": "MOVE_SOFTBOILED",
    "high-jump-kick": "MOVE_HI_JUMP_KICK",
    "vise-grip": "MOVE_VICE_GRIP",
    "smokescreen": "MOVE_SMOKE_SCREEN",
}

# Gen 5/6 abilities the engine lacks -> closest Gen 4 ability.
ABILITY_SUBS = {
    "ABILITY_BIG_PECKS": ("ABILITY_KEEN_EYE", "blocks one stat drop (Defense -> accuracy)"),
    "ABILITY_SAND_RUSH": ("ABILITY_SAND_VEIL", "sandstorm ability with sandstorm immunity (Speed -> evasion)"),
    "ABILITY_SHEER_FORCE": ("ABILITY_IRON_FIST", "boosts a class of moves (the species' own hidden ability)"),
    # Arc 2 lines
    "ABILITY_PRANKSTER": ("ABILITY_CHLOROPHYLL", "lets it act first (status priority -> Speed in sun; its own hidden ability)"),
    "ABILITY_INFILTRATOR": ("ABILITY_MOLD_BREAKER", "attacks get past the target's defences (screens/Substitute -> abilities)"),
    "ABILITY_MOXIE": ("ABILITY_ANGER_POINT", "Attack boost on a battle event (KO -> critical hit; its own hidden ability)"),
    "ABILITY_MUMMY": ("ABILITY_ROUGH_SKIN", "punishes every contact hit (ability becomes Mummy -> 1/8 HP)"),
    "ABILITY_CURSED_BODY": ("ABILITY_CUTE_CHARM", "30% chance the attacker can't use its move (disable -> infatuation)"),
    "ABILITY_TELEPATHY": ("ABILITY_FOREWARN", "psychic sense of the foe (dodges ally moves -> reveals the foe's strongest move)"),
    # Gen 6 abilities
    "ABILITY_AURA_BREAK": ("ABILITY_PRESSURE", "legendary aura-suppressing presence"),
    "ABILITY_CHEEK_POUCH": ("ABILITY_GLUTTONY", "berry-eating ability"),
    "ABILITY_DARK_AURA": ("ABILITY_PRESSURE", "legendary dark aura"),
    "ABILITY_FAIRY_AURA": ("ABILITY_PIXILATE", "powers up Fairy offense"),
    "ABILITY_FLOWER_VEIL": ("ABILITY_LEAF_GUARD", "protects Grass/flower Pokemon from status"),
    "ABILITY_FUR_COAT": ("ABILITY_THICK_FAT", "damage-reducing thick coat"),
    "ABILITY_HEALER": ("ABILITY_NATURAL_CURE", "cures status conditions"),
    "ABILITY_MAGICIAN": ("ABILITY_PICKUP", "item-gathering utility"),
    "ABILITY_MEGA_LAUNCHER": ("ABILITY_SNIPER", "boosts ranged/critical attacks"),
    "ABILITY_POISON_TOUCH": ("ABILITY_POISON_POINT", "30% chance to poison on contact"),
    "ABILITY_REFRIGERATE": ("ABILITY_ICE_BODY", "Ice-type signature ability"),
    "ABILITY_SAP_SIPPER": ("ABILITY_CHLOROPHYLL", "Grass-themed ability"),
    "ABILITY_STANCE_CHANGE": ("ABILITY_BATTLE_ARMOR", "armored sword-and-shield trait"),
    "ABILITY_STRONG_JAW": ("ABILITY_HYPER_CUTTER", "strong physical biting/cutting offense"),
    "ABILITY_SWEET_VEIL": ("ABILITY_INSOMNIA", "prevents sleep"),
    "ABILITY_TOUGH_CLAWS": ("ABILITY_TECHNICIAN", "boosts direct physical strikes"),
    "ABILITY_UNNERVE": ("ABILITY_INTIMIDATE", "unsettling presence against foes"),
    "ABILITY_DEFIANT": ("ABILITY_GUTS", "boosts Attack when hindered"),
    "ABILITY_OVERCOAT": ("ABILITY_SAND_VEIL", "weather protection"),
    "ABILITY_WEAK_ARMOR": ("ABILITY_TANGLED_FEET", "trades defense for evasion/speed"),
    "ABILITY_STAMINA": ("ABILITY_BATTLE_ARMOR", "toughened defensive hide"),
    "ABILITY_WIND_RIDER": ("ABILITY_LEVITATE", "rides the prairie wind"),
}

# Item evolutions keep the item when the engine has it; otherwise they get this level.
ITEM_EVO_FALLBACK_LEVEL = {"lampent": 41}

# Trade evolutions get a level, like Graveler and Machoke (decision 4A, 2026-10-10).
TRADE_EVO_LEVEL = {
    "boldore": 37, "gurdurr": 37,
    "spritzee": 32, "swirlix": 32, "phantump": 36, "pumpkaboo": 36,
}

# TMs/HMs from Gen 4 that no later game teaches as a TM, or that Gen 4 gave nearly everyone:
# granted here so the Gen 5 species match their Sinnoh neighbours.
UNIVERSAL_TMS = ["TM43", "TM58", "TM78", "TM82", "TM83"]  # Secret Power, Endure, Captivate, Sleep Talk, Natural Gift
EXTRA_TMS = {
    "pidove": ["TM47", "TM88", "HM05"], "tranquill": ["TM47", "TM88", "HM05"], "unfezant": ["TM47", "TM88", "HM05"],
    "purrloin": ["TM49"], "liepard": ["TM49"],
    "herdier": ["HM08"], "stoutland": ["HM08"],
    "roggenrola": ["HM08"], "boldore": ["HM08"], "gigalith": ["HM08"],
    "drilbur": ["HM08"], "excadrill": ["HM08"],
    "timburr": ["HM08"], "gurdurr": ["HM08"], "conkeldurr": ["HM08"],
}

COLORS = {"black": "MON_COLOR_BLACK", "blue": "MON_COLOR_BLUE", "brown": "MON_COLOR_BROWN", "gray": "MON_COLOR_GRAY",
          "green": "MON_COLOR_GREEN", "pink": "MON_COLOR_PINK", "purple": "MON_COLOR_PURPLE", "red": "MON_COLOR_RED",
          "white": "MON_COLOR_WHITE", "yellow": "MON_COLOR_YELLOW"}
SHAPES = {"ball": "SHAPE_HEAD", "squiggle": "SHAPE_SERPENTINE", "fish": "SHAPE_FINS", "arms": "SHAPE_HEAD_ARMS",
          "blob": "SHAPE_HEAD_BASE", "upright": "SHAPE_BIPEDAL_TAILED", "legs": "SHAPE_HEAD_LEGS",
          "quadruped": "SHAPE_QUADRUPED", "wings": "SHAPE_WINGED", "tentacles": "SHAPE_TENTACLES",
          "heads": "SHAPE_MULTI_BODY", "humanoid": "SHAPE_BIPEDAL_TAILLESS", "bug-wings": "SHAPE_MULTI_WINGED",
          "armor": "SHAPE_INSECTOID"}
EGG_GROUPS = {"monster": "EGG_GROUP_MONSTER", "water1": "EGG_GROUP_WATER_1", "bug": "EGG_GROUP_BUG",
              "flying": "EGG_GROUP_FLYING", "ground": "EGG_GROUP_FIELD", "fairy": "EGG_GROUP_FAIRY",
              "plant": "EGG_GROUP_GRASS", "humanshape": "EGG_GROUP_HUMAN_LIKE", "water3": "EGG_GROUP_WATER_3",
              "mineral": "EGG_GROUP_MINERAL", "indeterminate": "EGG_GROUP_AMORPHOUS", "water2": "EGG_GROUP_WATER_2",
              "ditto": "EGG_GROUP_DITTO", "dragon": "EGG_GROUP_DRAGON", "no-eggs": "EGG_GROUP_UNDISCOVERED"}
GROWTH = {"medium": "EXP_RATE_MEDIUM_FAST", "medium-slow": "EXP_RATE_MEDIUM_SLOW", "slow": "EXP_RATE_SLOW",
          "fast": "EXP_RATE_FAST", "slow-then-very-fast": "EXP_RATE_ERRATIC",
          "fast-then-very-slow": "EXP_RATE_FLUCTUATING"}
GENDER = {-1: "GENDER_RATIO_NO_GENDER", 0: "GENDER_RATIO_MALE_ONLY", 1: "GENDER_RATIO_FEMALE_12_5",
          2: "GENDER_RATIO_FEMALE_25", 4: "GENDER_RATIO_FEMALE_50", 6: "GENDER_RATIO_FEMALE_75",
          7: "GENDER_RATIO_FEMALE_87_5", 8: "GENDER_RATIO_FEMALE_ONLY"}
STATS = {"hp": "hp", "attack": "attack", "defense": "defense", "speed": "speed",
         "special-attack": "special_attack", "special-defense": "special_defense"}
LANGS = {"en": "en", "fr": "fr", "de": "de", "it": "it", "es": "es", "jp": "ja-hrkt"}
DEX_VERSIONS = ["black", "white", "black-2", "white-2", "x", "y", "omega-ruby", "alpha-sapphire", "sun", "moon", "ultra-sun", "ultra-moon", "sword", "shield", "scarlet", "violet"]
JP_LINE_PX = 168  # vanilla Japanese entries run up to about 14 full-width characters
DEX_LINE_PX = 192  # pixel width of the widest vanilla Pokedex entry line (message font)
# Entries no source version fits into 3 lines of the Pokedex box (lightly shortened B/W text).
DEX_TEXT_OVERRIDES = {
    ("patrat", "en"): "Using food stored in cheek pouches, they can keep watch for days. They signal others with "
                      "their tails.",
    ("purrloin", "en"): "They steal from people for fun, but their victims can't help but forgive them. Their cute "
                        "act is perfect.",
    ("excadrill", "en"): "It helps in tunnel construction. Its drill has evolved into steel that can bore through "
                         "iron plates.",
    ("conkeldurr", "en"): "It is thought that CONKELDURR taught humans to make concrete more than 2,000 years ago.",
    ("sewaddle", "en"): "LEAVANNY dress it in clothes they made when it hatched. It hides its head in its hood to "
                        "sleep.",
    ("leavanny", "en"): "When it finds a small Pokémon, it weaves clothes for it from leaves with sticky silk "
                        "and its cutters.",
    ("woobat", "en"): "It lives in dark forests and caves. It emits ultrasonic waves from its nose to sense its "
                      "surroundings.",
    ("swoobat", "en"): "It emits sound waves of many frequencies from its nose, some powerful enough to destroy rocks.",
    ("cottonee", "en"): "If attacked, it escapes by shooting cotton from its body as a decoy to distract the attacker.",
    ("yamask", "en"): "Each carries a mask that used to be its face when it was human. Sometimes they look at it and "
                      "cry.",
    # Gen 6 entries lightly tightened to fit 3 lines (<= 192 px/line)
    ("chespin", "en"): "The quills on its head are usually soft. When flexed, they turn hard enough to pierce rock.",
    ("quilladin", "en"): "It relies on its sturdy shell to deflect attacks and strikes back with sharp quills.",
    ("fennekin", "en"): "Eating a twig fills it with energy, and its ears vent hot air over 390 degrees Fahrenheit.",
    ("braixen", "en"): "It keeps a twig in its tail. Friction from its tail fur sets the twig aflame in battle.",
    ("delphox", "en"): "It gazes into the flame at the tip of its branch to focus its mind and see the future.",
    ("froakie", "en"): "It secretes flexible bubbles from its chest and back to reduce the damage of attacks.",
    ("greninja", "en"): "It creates throwing stars out of compressed water. Spun at high speed, they can split metal.",
    ("diggersby", "en"): "With its powerful ears, it can heft boulders of over a ton. It helps at construction sites.",
    ("fletchinder", "en"): "It expels embers from its beak to set tall grass ablaze, then pounces on startled prey.",
    ("talonflame", "en"): "In the fever of battle, it showers embers from its feathers and takes to the air.",
    ("vivillon", "en"): "VIVILLON with many different patterns live worldwide, shaped by their habitat's climate.",
    ("litleo", "en"): "The stronger the foe it faces, the more heat surges from its mane and powers up its body.",
    ("flabebe", "en"): "It draws out the hidden power of flowers. The flower it holds is likely part of its body.",
    ("florges", "en"): "It claims flower gardens as its territory and gains power by basking in their energy.",
    ("pangoro", "en"): "Though fierce, it won't tolerate bullying. It uses the leaf in its mouth to sense foes.",
    ("espurr", "en"): "The organ emitting its intense psychic power is sheltered by its ears so it won't leak out.",
    ("honedge", "en"): "Born when a spirit inhabits a sword, it attaches to people and drains their life force.",
    ("doublade", "en"): "When HONEDGE evolves, it splits into two swords that cooperate by telepathy to slash foes.",
    ("aegislash", "en"): "Generations of kings kept these Pokémon, using their spectral power to rule people.",
    ("spritzee", "en"): "It emits a scent that enraptures all who smell it. The fragrance varies with what it eats.",
    ("aromatisse", "en"): "It devises pleasant and foul scents alike, using odors foes dislike to gain an edge.",
    ("slurpuff", "en"): "It can detect the faintest scents and uses its keen nose to assist pastry chefs at work.",
    ("inkay", "en"): "Foes who stare at the flashing spots on its body grow dazed and lose their will to fight.",
    ("malamar", "en"): "It wields the most compelling hypnotic powers of any Pokémon and bends others to its will.",
    ("clauncher", "en"): "They knock down flying prey by firing compressed water from their massive claws like shots.",
    ("helioptile", "en"): "Living in deserts, it generates energy by basking in sunlight and needs little food.",
    ("heliolisk", "en"): "It flares its frills to generate power. One HELIOLISK can supply a whole skyscraper.",
    ("tyrunt", "en"): "Restored from a fossil, this Pokémon throws a wild tantrum whenever it dislikes something.",
    ("hawlucha", "en"): "Though small, its skilled fighting style lets it match big bruisers like MACHAMP.",
    ("dedenne", "en"): "Its whiskers act as antennas, sending and receiving electric waves across vast distances.",
    ("carbink", "en"): "Born under high heat and pressure deep underground, it fires beams from the stone on its head.",
    ("sliggoo", "en"): "It drives foes away with slime that dissolves anything. Its devolved eyes cannot see.",
    ("goodra", "en"): "This friendly Dragon-type Pokémon loves to hug its Trainer, leaving them covered in slime.",
    ("phantump", "en"): "Born when spirits possess rotten tree stumps, these Pokémon prefer abandoned forests.",
    ("bergmite", "en"): "It blocks attacks with the ice shielding its body and uses cold air to repair any cracks.",
    ("noivern", "en"): "It flies on moonless nights to hunt careless prey. Nothing can beat it in the dark.",
    ("yveltal", "en"): "When its wings and tail feathers spread wide and glow red, it absorbs nearby life force.",
    ("blitzle", "en"): "Its mane shines when it discharges electricity. They flash their manes to signal one another.",
    ("rufflet", "en"): "It crushes berries with its talons and bravely stands up to any foe, no matter how strong.",
    ("vullaby", "en"): "Its wings are too tiny to let it fly. It guards its rear with bones found in the canyon.",
    ("mandibuzz", "en"): "It circles in the sky watching for weak prey, then carries it back to its nest of bones.",
    ("mudbray", "en"): "The mud stuck to MUDBRAY's hooves enhances its grip and its powerful running gait.",
    ("mudsdale", "en"): "It spits mud that hardens like stone around its hooves, letting it haul heavy wagons.",
    ("bramblin", "en"): "A drifting soul tangled in dry grass. It rolls wherever the prairie wind blows it.",
    ("brambleghast", "en"): "It opens the branches of its head to engulf prey, then drains their energy in the wind.",
}
GEN = {"generation-%s" % r: i for i, r in enumerate(["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"], 1)}

REPORT_DATA = {"moves": {}, "abilities": {}, "dropped_hidden_abilities": {}, "evolutions": {}, "cries": {}}


def fetch(url, path, binary=False):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            data = r.read()
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    if binary:
        return path
    with open(path) as f:
        return json.load(f)


def api(kind, n):
    return fetch(f"{API}/{kind}/{n}", os.path.join(CACHE, "pokeapi", f"{kind}_{n}.json"))


def expansion(name, rel):
    return fetch(f"{EXPANSION}/{rel}", os.path.join(CACHE, "expansion", name, os.path.basename(rel)), binary=True)


def consts(name):
    with open(os.path.join(ROOT, "generated", name)) as f:
        return [ln.split("=")[0].strip() for ln in f if ln.strip()]


MOVES = set(consts("moves.txt"))
SPECIES_NAMES = {c[len("SPECIES_"):] for c in consts("species.txt")} | {n.upper() for n, _, _ in SPECIES}
ABILITIES = set(consts("abilities.txt"))
ITEMS = set(consts("items.txt"))


def move_const(name):
    return MOVE_RENAMES.get(name, "MOVE_" + name.upper().replace("-", "_"))


def map_move(species, const, where):
    """Gen 4 constant for a level-up or egg move, or None. Records substitutions; stops on a move
    with no rule (machine/tutor lists only consider Gen 4 moves at all, so they never get here)."""
    if const in MOVES:
        return const
    rules = dict(MOVE_SUBS)
    if where.startswith("Lv"):
        rules.update(LEVEL_MOVE_SUBS)
    if const not in rules:
        raise SystemExit(f"{species} {where}: {const} is not in the engine; add a MOVE_SUBS rule")
    sub, why = rules[const]
    key = const if rules[const] == MOVE_SUBS.get(const) else f"{const} (level-up)"
    REPORT_DATA["moves"].setdefault(key, {"to": sub, "why": why, "where": []})["where"].append(f"{species} {where}")
    return sub


def gen5_stats(poke, min_gen=5):
    stats = {STATS[s["stat"]["name"]]: s["base_stat"] for s in poke["stats"]}
    for past in sorted(poke.get("past_stats", []), key=lambda p: -GEN[p["generation"]["name"]]):
        if GEN[past["generation"]["name"]] >= min_gen:
            for s in past["stats"]:
                stats[STATS[s["stat"]["name"]]] = s["base_stat"]
    return stats


def gen5_abilities(poke, min_gen=5):
    slots = {a["slot"]: a["ability"]["name"] for a in poke["abilities"]}
    for past in sorted(poke.get("past_abilities", []), key=lambda p: -GEN[p["generation"]["name"]]):
        if GEN[past["generation"]["name"]] >= min_gen:
            for a in past["abilities"]:
                if a["ability"] is None:
                    slots.pop(a["slot"], None)
                else:
                    slots[a["slot"]] = a["ability"]["name"]
    return slots


def ability_const(name):
    return "ABILITY_" + name.upper().replace("-", "_")


def map_ability(species, name):
    const = ability_const(name)
    if const in ABILITIES:
        return const
    if const not in ABILITY_SUBS:
        raise SystemExit(f"{species}: {const} is not in the engine; add an ABILITY_SUBS rule")
    sub, why = ABILITY_SUBS[const]
    REPORT_DATA["abilities"].setdefault(const, {"to": sub, "why": why, "species": []})["species"].append(species)
    return sub


def _charmap():
    cm = {}
    with open(os.path.join(ROOT, "tools", "msgenc", "charmap.txt"), encoding="utf-8") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if "=" in ln:
                code, ch = ln.split("=", 1)
                if len(ch) == 1 and ch not in cm:
                    try:
                        cm[ch] = int(code, 16)
                    except ValueError:
                        pass
    return cm


CHARMAP = _charmap()
with open(os.path.join(ROOT, "res", "fonts", "font_message.json")) as _f:
    GLYPH_W = json.load(_f)["glyphWidths"]


def text_width(s):
    """Pixel width in the message font (glyph index = character code - 1)."""
    return sum(GLYPH_W[CHARMAP[c] - 1] for c in s)


def check_chars(s, where):
    bad = sorted({c for c in s if c not in CHARMAP and c != "\n"})
    if bad:
        raise SystemExit(f"{where}: characters not in the game charmap: {bad}")


def kana(text):
    """The game writes the katakana long vowel as a full-width hyphen."""
    return text.replace("\u30fc", "\uff0d")


def wrap(text, width=DEX_LINE_PX, sep=" "):
    lines, cur = [], ""
    for word in text.split():
        cand = f"{cur}{sep}{word}" if cur else word
        if cur and text_width(cand) > width:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def clean(text):
    return (text.replace("\u2019", "'").replace("\u2018", "'").replace("\u00ad", "").replace("\f", " ")
            .replace("\u00ab", "'").replace("\u00bb", "'").replace("\u201c", "'").replace("\u201d", "'").replace("\"", "'")
            .replace("\u2014", "-").replace("\u2013", "-").replace("\u2026", "...").replace("\u0153", "oe").replace("\u0152", "OE")
            .replace("\n", " ").replace("\u00a0", " ").replace("POKéMON", "Pokémon").replace("  ", " ").strip())


def upper_names(text):
    """Platinum writes species names in capitals inside Pokedex entries."""
    out = []
    for word in text.split(" "):
        core = word.strip(".,;:!?'s")
        if core and core.upper() in SPECIES_NAMES and core[0].isupper():
            word = word.replace(core, core.upper(), 1)
        out.append(word)
    return " ".join(out)


def as_lines(lines):
    return [ln + "\n" for ln in lines[:-1]] + [lines[-1]]


def dex_text(species_json, lang, name_upper):
    """Black/White entry (later games as a fallback) wrapped into at most 3 lines that fit the
    Pokedex text box. Japanese keeps the source's own line breaks. Only the English entry is ever
    shown for species after Arceus (their language flags are not saved), so the other languages are
    best effort: the version that wraps into the fewest lines."""
    key = (species_json["name"], lang)
    if key in DEX_TEXT_OVERRIDES:
        lines = wrap(DEX_TEXT_OVERRIDES[key])
        if len(lines) > 3:
            raise SystemExit(f"{key}: override still needs {len(lines)} lines")
        return as_lines(lines)
    best = None
    for version in DEX_VERSIONS:
        for e in species_json["flavor_text_entries"]:
            if e["language"]["name"] != lang or e["version"]["name"] != version:
                continue
            if lang == "ja-hrkt":
                words = [w for w in kana(e["flavor_text"]).replace("\f", "\n").replace("\u3000", "\n").split("\n") if w]
                return as_lines(wrap("\u3000".join(words).replace("\u3000", " "), JP_LINE_PX, sep="\u3000"))
            text = clean(e["flavor_text"])
            if lang == "en":
                text = upper_names(text)
            lines = wrap(text)
            if len(lines) <= 3:
                return as_lines(lines)
            if best is None or len(lines) < len(best):
                best = lines
    if best is None:
        return as_lines(wrap(DEX_TEXT_OVERRIDES[(species_json["name"], "en")])) if (species_json["name"], "en") in DEX_TEXT_OVERRIDES else [""]
    if lang == "en":
        raise SystemExit(f"{species_json['name']} ({lang}): no Pokedex entry fits 3 lines; add a DEX_TEXT_OVERRIDES entry")
    return as_lines(best)


def localized(species_json, field, lang, key):
    for e in species_json[field]:
        if e["language"]["name"] == lang:
            return clean(e[key]) if lang != "ja-hrkt" else kana(e[key])
    return None


def held_items(poke, versions=("black-2", "white-2", "black", "white")):
    common = rare = "ITEM_NONE"
    for h in poke["held_items"]:
        for v in h["version_details"]:
            if v["version"]["name"] in versions:
                const = "ITEM_" + h["item"]["name"].upper().replace("-", "_")
                if const not in ITEMS:
                    continue
                if v["rarity"] >= 50:
                    common = const
                else:
                    rare = const
    return {"common": common, "rare": rare}


def retyped_fairy(poke):
    """Gen 6 made it part Fairy (PokeAPI past_types holds its Gen 5 typing)."""
    now = {t["type"]["name"] for t in poke["types"]}
    for past in poke.get("past_types", []):
        if GEN[past["generation"]["name"]] >= 5 and "fairy" in now and "fairy" not in {t["type"]["name"] for t in past["types"]}:
            return True
    return False


def learnsets(name, poke, target_vg="black-2-white-2"):
    by_level, egg = [], []
    teachable = set()  # Gen 4 moves the species can learn from a TM/tutor in any game
    level_moves = set()
    substituted = set()
    fairy = retyped_fairy(poke)
    for m in poke["moves"]:
        const = move_const(m["move"]["name"])
        for v in m["version_group_details"]:
            method, vg = v["move_learn_method"]["name"], v["version_group"]["name"]
            if method in ("machine", "tutor"):
                teachable.add(const)
            if fairy and vg == "x-y" and method == "level-up" and const in FAIRY_MOVES and const in MOVES:
                by_level.append([v["level_learned_at"], const])
                level_moves.add(const)
                REPORT_DATA.setdefault("fairy_moves", {}).setdefault(name, []).append(f"{const} Lv{v['level_learned_at']} (X/Y)")
            if vg != target_vg:
                continue
            if method == "level-up":
                sub = map_move(name, const, f"Lv{v['level_learned_at']}")
                if sub:
                    by_level.append([v["level_learned_at"], sub])
                    level_moves.add(sub)
                    if sub != const:
                        substituted.add((v["level_learned_at"], sub))
            elif method == "egg":
                sub = map_move(name, const, "egg")
                if sub and sub not in egg:
                    egg.append(sub)
    by_level.sort(key=lambda x: x[0])
    # drop exact duplicates (same level, same move) that a substitution can create
    # and a substitute the species already learns at another level (the earliest one stays)
    seen, lv = set(), []
    for e in by_level:
        if tuple(e) not in seen:
            seen.add(tuple(e))
            lv.append(e)
    first, dup = {}, {mv for lvl, mv in substituted}
    for lvl, mv in lv:
        first.setdefault(mv, lvl)
    lv = [e for e in lv if not (e[1] in dup and first[e[1]] != e[0])]
    tm_moves = tm_table()
    tms = [tm for tm, mv in tm_moves if mv in teachable or mv in level_moves]
    tms = sorted(set(tms) | set(UNIVERSAL_TMS) | set(EXTRA_TMS.get(name, [])), key=lambda t: (t[:2] == "HM", int(t[2:])))
    with open(os.path.join(MON, "move_tutors.json")) as f:
        mt = json.load(f)
        tutor_moves = [e["move"] for e in mt] if isinstance(mt, list) else list(mt["moves"])
    tutors = [mv for mv in tutor_moves if mv in teachable or mv in level_moves or mv in egg]
    if "MOVE_SNORE" not in tutors:
        tutors.append("MOVE_SNORE")
    return lv, tms, tutors, egg


_TM = None


def tm_table():
    global _TM
    if _TM is None:
        import glob
        _TM = []
        for p in sorted(glob.glob(os.path.join(ROOT, "res", "items", "data", "[th]m*.json"))):
            with open(p) as f:
                d = json.load(f)
            if d.get("teachesMove"):
                _TM.append((d["name"], d["teachesMove"]))
    return _TM


def dex_scale_table():
    """Median vanilla Pokedex size-comparison values per height (dm)."""
    fields = ["trainer_scale_f", "pokemon_scale_f", "trainer_scale_m", "pokemon_scale_m",
              "trainer_pos_f", "pokemon_pos_f", "trainer_pos_m", "pokemon_pos_m"]
    by_h = {}
    for s in os.listdir(MON):
        p = os.path.join(MON, s, "data.json")
        if s in {x[0] for x in SPECIES} or s in ("deino", "zweilous", "hydreigon") or not os.path.exists(p):
            continue
        with open(p) as f:
            px = json.load(f).get("pokedex_data")
        if not px or px.get("trainer_scale_m") != 256:
            continue
        if "height" in px:
            h_dm = px["height"]
        elif "height_meters" in px:
            h_dm = round(px["height_meters"] * 10)
        elif "height_inches" in px:
            h_dm = round(px["height_inches"] * 0.254)
        else:
            continue
        by_h.setdefault(h_dm, []).append([px[k] - (65536 if px[k] > 32767 else 0) for k in fields])
    return fields, by_h


def dex_scales(height, table):
    fields, by_h = table
    near = sorted(by_h, key=lambda h: (abs(h - height), h))
    rows = []
    for h in near:
        rows += by_h[h]
        if len(rows) >= 5:
            break
    out = {}
    for i, k in enumerate(fields):
        v = int(statistics.median(r[i] for r in rows))
        out[k] = v & 0xFFFF if v < 0 else v
    return out


def icon(name, outdir):
    """B/W icon remapped to the shared Platinum icon palette that fits best. Returns its index."""
    src = Image.open(expansion(name, f"graphics/pokemon/{name}/icon.png"))
    with open(os.path.join(MON, ".shared", "pl_poke_icon.pal")) as f:
        rows = f.read().split("\n")[3:3 + 48]
    shared = [tuple(map(int, r.split())) for r in rows]
    pals = [shared[i * 16:(i + 1) * 16] for i in range(3)]
    sp = src.getpalette()[:48]
    spal = [tuple(sp[i:i + 3]) for i in range(0, 48, 3)]
    a = np.array(src)
    used, counts = np.unique(a, return_counts=True)
    best = None
    for pi, pal in enumerate(pals):
        mapping, err = {0: 0}, 0
        for idx, cnt in zip(used, counts):
            if idx == 0:
                continue
            c = spal[idx]
            d = [sum((c[k] - p[k]) ** 2 for k in range(3)) for p in pal[1:]]
            j = int(np.argmin(d)) + 1
            mapping[int(idx)] = j
            err += d[j - 1] * cnt
        if best is None or err < best[0]:
            best = (err, pi, mapping)
    _, pi, mapping = best
    out = np.vectorize(lambda v: mapping.get(int(v), 0))(a).astype(np.uint8)
    img = Image.fromarray(out, "P")
    flat = [c for col in pals[pi] for c in col]
    img.putpalette(flat + [0] * (768 - len(flat)))
    img.save(os.path.join(outdir, "icon.png"), bits=4)
    return pi


def footprint(name, outdir, template):
    """16x16 footprint into the vanilla 32x16 layout (print in the left half, colour 4)."""
    try:
        a = np.array(Image.open(expansion(name, f"graphics/pokemon/{name}/footprint.png")))
    except urllib.error.HTTPError:
        # Gen 6+ Pokemon have no official footprints in pokeemerald-expansion; write a blank print
        tpl = Image.open(template)
        out = np.zeros((16, 32), np.uint8)
        out[:, 16:] = 12
        img = Image.fromarray(out, "P")
        img.putpalette(tpl.getpalette())
        img.save(os.path.join(outdir, "footprint.png"), bits=4)
        return False
    tpl = Image.open(template)
    out = np.zeros((16, 32), np.uint8)
    out[:, 16:] = 12
    out[:, :16][a != 0] = 4
    img = Image.fromarray(out, "P")
    img.putpalette(tpl.getpalette())
    img.save(os.path.join(outdir, "footprint.png"), bits=4)
    return bool((a != 0).any())


def build(name, natdex, analog, table, species_names):
    poke, spec = api("pokemon", natdex), api("pokemon-species", natdex)
    with open(os.path.join(MON, analog, "data.json")) as f:
        ana = json.load(f)
    outdir = os.path.join(MON, name)
    os.makedirs(outdir, exist_ok=True)

    is_gen6 = natdex >= 650
    min_gen = 6 if is_gen6 else 5
    slots = gen5_abilities(poke, min_gen=min_gen)
    regular = [slots[s] for s in (1, 2) if s in slots]
    hidden = slots.get(3)
    abilities = []
    for a in regular:
        ma = map_ability(name, a)
        if ma not in abilities:
            abilities.append(ma)
    if len(abilities) == 1:
        if hidden and ability_const(hidden) in ABILITIES and ability_const(hidden) not in abilities:
            abilities.append(ability_const(hidden))
            hidden = None
        else:
            abilities.append("ABILITY_NONE")
    if hidden and ability_const(hidden) not in abilities:
        REPORT_DATA["dropped_hidden_abilities"][name] = ability_const(hidden)

    by_level, tms, tutors, egg = learnsets(name, poke, target_vg=("scarlet-violet" if natdex >= 906 else ("sun-moon" if natdex >= 722 else ("x-y" if is_gen6 else "black-2-white-2"))))

    evolutions = []
    chain = fetch(spec["evolution_chain"]["url"], os.path.join(CACHE, "pokeapi", f"chain_{spec['evolution_chain']['url'].rstrip('/').split('/')[-1]}.json"))

    def walk(node):
        if node["species"]["name"] == name:
            return node
        for n in node["evolves_to"]:
            r = walk(n)
            if r:
                return r
        return None

    node = walk(chain["chain"])
    for nxt in node["evolves_to"]:
        target = "SPECIES_" + nxt["species"]["name"].upper()
        if target[len("SPECIES_"):] not in SPECIES_NAMES:
            continue  # a later generation's branch (Yamask -> Runerigus)
        d = nxt["evolution_details"][0]
        trig = d["trigger"]["name"]
        if trig == "level-up" and d["min_happiness"]:
            evolutions.append(["EVO_LEVEL_HAPPINESS", target])
        elif trig == "level-up":
            evolutions.append(["EVO_LEVEL", d["min_level"] or 32, target])
        elif trig == "trade":
            evolutions.append(["EVO_LEVEL", TRADE_EVO_LEVEL[name], target])
            REPORT_DATA["evolutions"][name] = f"trade -> level {TRADE_EVO_LEVEL[name]} ({nxt['species']['name']})"
        elif trig == "use-item":
            item = "ITEM_" + d["item"]["name"].upper().replace("-", "_")
            if item in ITEMS:
                evolutions.append(["EVO_USE_ITEM", item, target])
            else:
                evolutions.append(["EVO_LEVEL", ITEM_EVO_FALLBACK_LEVEL[name], target])
                REPORT_DATA["evolutions"][name] = f"{item} -> level {ITEM_EVO_FALLBACK_LEVEL[name]} ({nxt['species']['name']})"
        else:
            raise SystemExit(f"{name}: unhandled evolution trigger {trig}")
    base = chain["chain"]["species"]["name"]

    egg_groups = [EGG_GROUPS[e["name"]] for e in spec["egg_groups"]]
    if len(egg_groups) == 1:
        egg_groups.append(egg_groups[0])
    types = ["TYPE_" + t["type"]["name"].upper() for t in sorted(poke["types"], key=lambda t: t["slot"])]
    if len(types) == 1:
        types.append(types[0])

    has_print = footprint(name, outdir, os.path.join(MON, analog, "footprint.png"))
    icon_pal = icon(name, outdir)

    pokedex = {
        "height_meters": round(poke["height"] / 10.0, 1),
        "weight_kilograms": round(poke["weight"] / 10.0, 1),
        "body_shape": SHAPES[spec["shape"]["name"]],
    }
    pokedex.update(dex_scales(poke["height"], table))
    for key, lang in LANGS.items():
        nm = localized(spec, "names", lang, "name")
        genus = localized(spec, "genera", lang, "genus")
        if key == "en":
            nm = nm.upper()
            genus = genus.replace("Pokemon", "Pokémon")
        elif key != "jp":
            nm = nm.upper()
        pokedex[key] = {"name": nm, "category": genus, "entry_text": dex_text(spec, lang, nm)}
        check_chars(nm + genus + "".join(pokedex[key]["entry_text"]), f"{name} {key}")

    data = {
        "base_stats": gen5_stats(poke, min_gen=min_gen),
        "types": types,
        "catch_rate": spec["capture_rate"],
        "base_exp_reward": min(255, poke["base_experience"]),
        "ev_yields": {STATS[s["stat"]["name"]]: s["effort"] for s in poke["stats"]},
        "held_items": held_items(poke, versions=("x", "y", "omega-ruby", "alpha-sapphire") if is_gen6 else ("black-2", "white-2", "black", "white")),
        "gender_ratio": GENDER[spec["gender_rate"]],
        "hatch_cycles": spec["hatch_counter"],
        "base_friendship": spec["base_happiness"],
        "exp_rate": GROWTH[spec["growth_rate"]["name"]],
        "egg_groups": egg_groups,
        "abilities": abilities,
        "safari_flee_rate": ana["safari_flee_rate"],
        "body_color": COLORS[spec["color"]["name"]],
        "flip_sprite": False,
        "icon_palette": icon_pal,
        "learnset": {"by_level": by_level, "by_tm": tms, "by_tutor": tutors, "egg_moves": egg},
        "evolutions": evolutions,
        "offspring": "SPECIES_" + base.upper(),
        "footprint": {"has": has_print, "size": ana["footprint"]["size"], "type": ana["footprint"]["type"]},
        "pokedex_data": pokedex,
        "catching_show": dict(ana["catching_show"]),
    }
    order = ["hp", "attack", "defense", "speed", "special_attack", "special_defense"]
    data["base_stats"] = {k: data["base_stats"][k] for k in order}
    data["ev_yields"] = {k: data["ev_yields"][k] for k in order}
    with open(os.path.join(outdir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.write("\n")

    # sprite_data.json and keys from the analogue (gen5_stream.py rewrites the PNGs and y_offset)
    sd = os.path.join(outdir, "sprite_data.json")
    if not os.path.exists(sd):
        with open(os.path.join(MON, analog, "sprite_data.json")) as f:
            tpl = json.load(f)
        with open(sd, "w") as f:
            json.dump(tpl, f, indent=4)
            f.write("\n")
    # placeholders until gen5_stream.py writes the B/W art (it only fills files that exist)
    for fname in ("female_front.png", "female_back.png", "male_front.png", "male_back.png", "normal.pal", "shiny.pal"):
        dst = os.path.join(outdir, fname)
        if not os.path.exists(dst):
            src = os.path.join(MON, analog, fname)
            if not os.path.exists(src):  # genderless analogue: no female files
                src = os.path.join(MON, analog, fname.replace("female_", "male_"))
            with open(src, "rb") as f:
                blob = f.read()
            with open(dst, "wb") as f:
                f.write(blob)
    for g in ("female", "male"):
        for face in ("front", "back"):
            k = os.path.join(outdir, f"{g}_{face}.png.key")
            if not os.path.exists(k):
                src = os.path.join(MON, analog, f"{g}_{face}.png.key")
                if not os.path.exists(src):
                    src = os.path.join(MON, analog, f"male_{face}.png.key")
                with open(src, "rb") as f:
                    key = f.read()
                with open(k, "wb") as f:
                    f.write(key)
    mb_path = os.path.join(outdir, "meson.build")
    extra_otherpoke = ""
    if os.path.exists(mb_path):
        old_mb = open(mb_path).read()
        pos = old_mb.find("\notherpoke_index")
        if pos >= 0:
            extra_otherpoke = old_mb[pos:]
    with open(mb_path, "w") as f:
        f.write("species_data_files += files('data.json', 'sprite_data.json')\n\n"
                "poke_icon_files += files('icon.png')\n\n"
                "pokegra_files += files('female_back.png')\n"
                "pokegra_files += files('male_back.png')\n"
                "pokegra_files += files('female_front.png')\n"
                "pokegra_files += files('male_front.png')\n\n"
                "pokefoot_files += files('footprint.png')\n" + extra_otherpoke)
    cry_txt = os.path.join(outdir, "cry.txt")
    if not os.path.exists(cry_txt):
        with open(cry_txt, "wb") as f:
            f.write(b"0, Single, 0, 0, 60, 127, 127, 127, 127, 64\r\n")
    cry_wav = os.path.join(outdir, "cry.wav")
    if not os.path.exists(cry_wav):
        import wave
        cry_aliases = {"zygarde": "zygarde_50", "hoopa": "hoopa_confined"}
        src_wav = expansion(name, f"sound/direct_sound_samples/cries/{cry_aliases.get(name, name)}.wav")
        with wave.open(src_wav, "rb") as w_in:
            rate = w_in.getframerate()
            raw8 = w_in.readframes(w_in.getnframes())
        # Convert 8-bit unsigned PCM to 16-bit signed PCM matching chandelure/cry.wav
        pcm16 = ((np.frombuffer(raw8, dtype=np.uint8).astype(np.int16) - 128) << 8).astype("<i2").tobytes()
        with wave.open(cry_wav, "wb") as w_out:
            w_out.setnchannels(1)
            w_out.setsampwidth(2)
            w_out.setframerate(rate)
            w_out.writeframes(pcm16)
    print(f"{name}: {data['types']} {abilities} evo={evolutions} icon_pal={icon_pal} footprint={has_print}")


def merge_old_report(rebuilt):
    """A subset run keeps the report's entries for the other species."""
    with open(REPORT) as f:
        old = json.load(f)
    for key, val in old.items():
        REPORT_DATA.setdefault(key, {})
        for k, v in val.items():
            if key == "moves":
                where = [w for w in v["where"] if w.split()[0] not in rebuilt]
                if where:
                    REPORT_DATA[key][k] = dict(v, where=where)
            elif key == "abilities":
                species = [x for x in v["species"] if x not in rebuilt]
                if species:
                    REPORT_DATA[key][k] = dict(v, species=species)
            elif k not in rebuilt:
                REPORT_DATA[key][k] = v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", default="", help="comma-separated subset")
    args = ap.parse_args()
    want = set(filter(None, args.species.split(",")))
    unknown = want - {s[0] for s in SPECIES}
    if unknown:
        raise SystemExit(f"not in SPECIES: {sorted(unknown)}")
    if want and os.path.exists(REPORT):
        merge_old_report(want)
    table = dex_scale_table()
    for name, natdex, analog in SPECIES:
        if not want or name in want:
            build(name, natdex, analog, table, [s[0] for s in SPECIES])
    with open(REPORT, "w") as f:
        json.dump(REPORT_DATA, f, indent=1)
        f.write("\n")
    for const, r in sorted(REPORT_DATA["moves"].items()):
        print(f"move {const} -> {r['to']}: {', '.join(r['where'])}")
    for const, r in sorted(REPORT_DATA["abilities"].items()):
        print(f"ability {const} -> {r['to']}: {', '.join(r['species'])}")


if __name__ == "__main__":
    sys.exit(main())
