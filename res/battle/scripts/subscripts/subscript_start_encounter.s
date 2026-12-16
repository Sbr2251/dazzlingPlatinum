#include "macros/btlcmd.inc"


_000:
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_TOTEM, TotemEncounter
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_ALPHA, AlphaEncounter
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_TRAINER, _118
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_SAFARI, _215
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_PAL_PARK, _237
    SetPokemonEncounter BTLSCR_ENEMY
    SetTrainerEncounter BTLSCR_PLAYER
    PlayEncounterAnimation 
    WaitTime 122
    HealthBoxSlideInDelay BTLSCR_ENEMY
    Wait 
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_DISTORTION, _073
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_LEGENDARY, _067
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_FIRST_BATTLE, _055
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_HONEY_TREE, _061
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_DOUBLES, _079
    // A wild {0} appeared!
    PrintGlobalMessage BattleStrings_Text_AWildPokemonAppeared, TAG_NICKNAME, BTLSCR_ENEMY
    GoTo _084

_055:
    // Whoa! A wild {0} came charging!
    PrintGlobalMessage BattleStrings_Text_WhoaAWildPokemonCameCharging, TAG_NICKNAME, BTLSCR_ENEMY
    GoTo _084

_061:
    // A wild {0} appeared from the tree you slathered with Honey!
    PrintGlobalMessage BattleStrings_Text_AWildPokemonAppearedFromTheTreeYouSlatheredWithHoney, TAG_NICKNAME, BTLSCR_ENEMY
    GoTo _084

_067:
    // A wild {0} appeared!
    PrintGlobalMessage BattleStrings_Text_AWildPokemonAppeared3, TAG_NICKNAME, BTLSCR_ENEMY
    GoTo _084

_073:
    // The Distortion World’s {0} appeared!
    PrintGlobalMessage BattleStrings_Text_TheDistortionWorldsPokemonAppeared, TAG_NICKNAME, BTLSCR_ENEMY
    GoTo _084

_079:
    // A wild {0} and {1} appeared!
    PrintGlobalMessage BattleStrings_Text_AWildPokemonAndPokemonAppeared, TAG_NICKNAME_NICKNAME, BTLSCR_ENEMY_SLOT_1, BTLSCR_ENEMY_SLOT_2

_084:
    Wait 
    WaitButtonABTime 30
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_2vs2, _098
    // Go! {0}!
    PrintMessage BattleStrings_Text_GoPokemon, TAG_NICKNAME, BTLSCR_PLAYER
    GoTo _100

_098:
    PrintFirstSendOutMessage BTLSCR_PLAYER

_100:
    SpriteToOAM BTLSCR_ENEMY
    Wait 
    ThrowPokeball BTLSCR_PLAYER, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_PLAYER
    WaitTime 96
    HealthBoxSlideInDelay BTLSCR_PLAYER
    Wait 
    OAMToSprite BTLSCR_ENEMY
    Wait 
    GoTo _258

TotemEncounter:
    SetPokemonEncounter BTLSCR_ENEMY_SLOT_1
    SetTrainerEncounter BTLSCR_PLAYER_SLOT_1
    PlayEncounterAnimation
    WaitTime 122
    HealthBoxSlideInDelay BTLSCR_ENEMY_SLOT_1
    Wait
    // Totem {0} appeared! (not "A wild {0} appeared!": a Totem is never just a wild Pokemon)
    PrintGlobalMessage BattleStrings_Text_TotemAppeared, TAG_NICKNAME, BTLSCR_ENEMY_SLOT_1
    Wait
    WaitButtonABTime 30
    // Go! {0}!
    PrintMessage BattleStrings_Text_GoPokemon, TAG_NICKNAME, BTLSCR_PLAYER_SLOT_1
    SpriteToOAM BTLSCR_ENEMY_SLOT_1
    Wait
    ThrowPokeball BTLSCR_PLAYER_SLOT_1, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_PLAYER_SLOT_1
    WaitTime 96
    HealthBoxSlideInDelay BTLSCR_PLAYER_SLOT_1
    Wait
    OAMToSprite BTLSCR_ENEMY_SLOT_1
    Wait
    Call BATTLE_SUBSCRIPT_TOTEM_AURA
    GoTo _258

AlphaEncounter:
    SetPokemonEncounter BTLSCR_ENEMY_SLOT_1
    SetTrainerEncounter BTLSCR_PLAYER_SLOT_1
    PlayEncounterAnimation
    WaitTime 122
    HealthBoxSlideInDelay BTLSCR_ENEMY_SLOT_1
    Wait
    // Alpha {0} appeared! (not "A wild {0} appeared!": an Alpha is never just a wild Pokemon)
    PrintGlobalMessage BattleStrings_Text_AlphaAppeared, TAG_NICKNAME, BTLSCR_ENEMY_SLOT_1
    Wait
    WaitButtonABTime 30
    // Go! {0}!
    PrintMessage BattleStrings_Text_GoPokemon, TAG_NICKNAME, BTLSCR_PLAYER_SLOT_1
    SpriteToOAM BTLSCR_ENEMY_SLOT_1
    Wait
    ThrowPokeball BTLSCR_PLAYER_SLOT_1, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_PLAYER_SLOT_1
    WaitTime 96
    HealthBoxSlideInDelay BTLSCR_PLAYER_SLOT_1
    Wait
    OAMToSprite BTLSCR_ENEMY_SLOT_1
    Wait
    // No BATTLE_SUBSCRIPT_TOTEM_AURA here: Alphas share the 1v2 SOS layout and the ally
    // summons, but the aura and its turn-1 stat boosts belong to Totems alone.
    GoTo _258

_118:
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_BATTLE_SYS_STATUS, BATTLE_STATUS_RECORDED, _169
    PlayEncounterAnimation 
    SetTrainerEncounter BTLSCR_ALL_BATTLERS
    WaitTime 96
    LoadPartyGaugeGraphics 
    ShowBattleStartPartyGauge BTLSCR_ENEMY
    ShowBattleStartPartyGauge BTLSCR_PLAYER
    PrintEncounterMessage BTLSCR_ENEMY
    Wait 
    WaitButtonABTime 30
    PrintFirstSendOutMessage BTLSCR_ENEMY
    HideBattleStartPartyGauge BTLSCR_ENEMY
    ThrowPokeball BTLSCR_ENEMY, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_ENEMY
    WaitTime 112
    HealthBoxSlideInDelay BTLSCR_ENEMY
    Wait 
    PrintFirstSendOutMessage BTLSCR_PLAYER
    HideBattleStartPartyGauge BTLSCR_PLAYER
    ThrowPokeball BTLSCR_PLAYER, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_PLAYER
    WaitTime 96
    HealthBoxSlideInDelay BTLSCR_PLAYER
    Wait 
    FreePartyGaugeGraphics 
    GoTo _258

_169:
    PlayEncounterAnimation 
    SetTrainerEncounter BTLSCR_ALL_BATTLERS
    WaitTime 96
    LoadPartyGaugeGraphics 
    ShowBattleStartPartyGauge BTLSCR_ENEMY
    ShowBattleStartPartyGauge BTLSCR_PLAYER
    PrintEncounterMessage BTLSCR_ENEMY
    Wait 
    WaitButtonABTime 30
    PrintFirstSendOutMessage BTLSCR_PLAYER
    HideBattleStartPartyGauge BTLSCR_PLAYER
    ThrowPokeball BTLSCR_PLAYER, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_PLAYER
    WaitTime 96
    HealthBoxSlideInDelay BTLSCR_PLAYER
    Wait 
    PrintFirstSendOutMessage BTLSCR_ENEMY
    HideBattleStartPartyGauge BTLSCR_ENEMY
    ThrowPokeball BTLSCR_ENEMY, BTLSCR_THROW_POKE_BALL
    PokemonSlideIn BTLSCR_ENEMY
    WaitTime 112
    HealthBoxSlideInDelay BTLSCR_ENEMY
    Wait 
    FreePartyGaugeGraphics 
    GoTo _258

_215:
    SetPokemonEncounter BTLSCR_ENEMY
    SetTrainerEncounter BTLSCR_PLAYER
    PlayEncounterAnimation 
    WaitTime 122
    HealthBoxSlideInDelay BTLSCR_ENEMY
    Wait 
    // A wild {0} appeared!
    PrintGlobalMessage BattleStrings_Text_AWildPokemonAppeared, TAG_NICKNAME, BTLSCR_ENEMY
    Wait 
    HealthBoxSlideIn BTLSCR_PLAYER
    WaitButtonABTime 7
    Wait 
    GoTo _258

_237:
    SetPokemonEncounter BTLSCR_ENEMY
    SetTrainerEncounter BTLSCR_PLAYER
    PlayEncounterAnimation 
    WaitTime 122
    HealthBoxSlideInDelay BTLSCR_ENEMY
    Wait 
    // Wow! {0}’s {1} is drawing close!
    PrintGlobalMessage BattleStrings_Text_01219, TAG_TRNAME_NICKNAME, BTLSCR_ENEMY, BTLSCR_ENEMY
    Wait 
    HealthBoxSlideIn BTLSCR_PLAYER
    WaitButtonABTime 7
    Wait 

_258:
    SetBattleBackground 
    End 
