// Sound commands for the lockstep protocol (docs/headless_protocol.md).
//
// Tests pair these with SIM_AUDIO_CAPTURE: the command starts a cry through
// the same game calls a battle send-out uses, and the capture holds what the
// real mixer made of it. The protocol runs commands on the game thread at a
// frame boundary, so nothing here touches the sequencer directly.
#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "headless_names.h"
#include "port/headless_game.h"

#include "constants/heap.h"
#include "sound.h"
#include "sound_playback.h"

#ifdef SDK_PORT

extern unsigned long long SIM_Headless_FrameCount(void);

static BOOL FindKey(const char *s, const char *key, const char **pos)
{
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    const char *p = strstr(s, pat);
    if (!p) return FALSE;
    p = strchr(p + strlen(pat), ':');
    if (!p) return FALSE;
    *pos = p + 1;
    return TRUE;
}

static BOOL JsonStr(const char *s, const char *key, char *out, size_t cap)
{
    const char *p;
    if (!FindKey(s, key, &p)) return FALSE;
    while (*p == ' ' || *p == '\t') p++;
    if (*p != '"') return FALSE;
    const char *e = strchr(p + 1, '"');
    if (!e) return FALSE;
    size_t n = (size_t)(e - (p + 1));
    if (n >= cap) n = cap - 1;
    memcpy(out, p + 1, n);
    out[n] = 0;
    return TRUE;
}

static long JsonLongOr(const char *s, const char *key, long fallback)
{
    const char *p;
    return FindKey(s, key, &p) ? strtol(p, NULL, 10) : fallback;
}

static void ErrOut(char *reply, size_t cap, const char *msg)
{
    snprintf(reply, cap, "{\"ok\":false,\"error\":\"%s\"}", msg);
}

// One status shape for every action, so a test can read what its command did
// without a second round trip. "players" counts the sequences NitroSystem
// holds for each player (cries, field, fanfare, the four effects, BGM).
// The tick counters and the player mask come from the sequencer's shared
// work, and those sixteen slots are NitroSystem's sequence players rather
// than the archive's players, so the two lists do not line up.
static void StatusOut(char *reply, size_t cap, const char *extra)
{
    char players[128] = "";
    char ticks[256] = "";
    for (int i = 0; i <= PLAYER_BGM; i++) {
        snprintf(players + strlen(players), sizeof(players) - strlen(players), "%s%d",
                 i ? "," : "", Sound_GetNumberOfPlayingSequencesForPlayer(i));
    }
    for (int i = 0; i < SND_PLAYER_NUM; i++) {
        snprintf(ticks + strlen(ticks), sizeof(ticks) - strlen(ticks), "%s%u",
                 i ? "," : "", SND_GetPlayerTickCounter(i));
    }
    snprintf(reply, cap,
             "{\"ok\":true,\"frame\":%llu%s,\"players\":[%s],\"ticks\":[%s],"
             "\"player_status\":%u,\"channel_status\":%u,\"cry_playing\":%s,"
             "\"bgm\":%d,\"fanfare_pause\":%s}",
             SIM_Headless_FrameCount(), extra, players, ticks,
             SND_GetPlayerStatus(), SND_GetChannelStatus(),
             Sound_IsPokemonCryPlaying() ? "true" : "false",
             Sound_GetCurrentBGM(), Sound_IsBGMPausedByFanfare() ? "true" : "false");
}

static BOOL SpeciesOf(const char *line, int *species)
{
    char name[128];
    if (JsonStr(line, "species", name, sizeof(name))) {
        const HeadlessName *found = Headless_Lookup(kHeadlessSpecies, kHeadlessSpeciesCount, name);
        if (!found) return FALSE;
        *species = found->id;
        return TRUE;
    }
    long id = JsonLongOr(line, "species_id", -1);
    if (id < 0) return FALSE;
    *species = (int)id;
    return TRUE;
}

int HeadlessSound_Command(const char *line, char *reply, size_t cap)
{
    char action[32] = "status";
    JsonStr(line, "action", action, sizeof(action));

    if (strcmp(action, "status") == 0) {
        StatusOut(reply, cap, "");
    } else if (strcmp(action, "stop_all") == 0) {
        // Music and effects go too, which is what makes a capture hold one
        // sound on its own. The field restarts its music on the next map
        // change, so a test that needs the field back should warp.
        Sound_StopAll();
        Sound_StopWaveOutAndSequences();
        StatusOut(reply, cap, "");
    } else if (strcmp(action, "stop_cries") == 0) {
        Sound_StopPokemonCries((int)JsonLongOr(line, "fade", 0));
        StatusOut(reply, cap, "");
    } else if (strcmp(action, "cry") == 0) {
        int species;
        char mod[32] = "normal";
        char extra[96];
        if (!SpeciesOf(line, &species)) {
            ErrOut(reply, cap, "sound cry needs species or species_id");
            return 1;
        }
        JsonStr(line, "mod", mod, sizeof(mod));
        int form = (int)JsonLongOr(line, "form", 0);
        int pan = (int)JsonLongOr(line, "pan", 0);
        int volume = (int)JsonLongOr(line, "volume", SOUND_VOLUME_MAX);
        // "normal" reports whether the player heap took the cry, because
        // Sound_PlayPokemonCry returns the allocation result. The moderated
        // calls swallow it, so their reply says started:null and the player
        // counts carry the answer instead.
        if (strcmp(mod, "normal") == 0) {
            BOOL started = Sound_PlayPokemonCry((u16)species, (u8)form);
            snprintf(extra, sizeof(extra), ",\"species_id\":%d,\"started\":%s",
                     species, started ? "true" : "false");
        } else {
            enum PokemonCryMod cryMod;
            if (strcmp(mod, "echo") == 0) cryMod = POKECRY_FIELD_EVENT;
            else if (strcmp(mod, "faint") == 0) cryMod = POKECRY_FAINT;
            else if (strcmp(mod, "pokedex") == 0) cryMod = POKECRY_POKEDEX;
            else if (strcmp(mod, "chorus") == 0) cryMod = POKECRY_POKEDEX_CHORUS;
            else if (strcmp(mod, "delayed") == 0) {
                Sound_PlayDelayedPokemonCryEx(POKECRY_NORMAL, (u16)species, pan, volume,
                                              HEAP_ID_FIELD2, (u8)JsonLongOr(line, "delay", 4),
                                              (u8)form);
                snprintf(extra, sizeof(extra), ",\"species_id\":%d,\"started\":null", species);
                StatusOut(reply, cap, extra);
                return 1;
            } else {
                ErrOut(reply, cap, "unknown cry mod");
                return 1;
            }
            Sound_PlayPokemonCryEx(cryMod, (u16)species, pan, volume, HEAP_ID_FIELD2, (u8)form);
            snprintf(extra, sizeof(extra), ",\"species_id\":%d,\"started\":null", species);
        }
        StatusOut(reply, cap, extra);
    } else if (strcmp(action, "preload_pokedex") == 0) {
        int species;
        char extra[96];
        if (!SpeciesOf(line, &species)) {
            ErrOut(reply, cap, "sound preload_pokedex needs species or species_id");
            return 1;
        }
        // The Pokedex cry page's own load: the wave archive goes into the
        // main sound heap and stays registered there.
        const SNDWaveData *wave = Sound_LoadPokedexDataForSpecies(species);
        snprintf(extra, sizeof(extra), ",\"species_id\":%d,\"wave\":%s",
                 species, wave ? "true" : "false");
        StatusOut(reply, cap, extra);
    } else {
        ErrOut(reply, cap, "unknown sound action");
    }
    return 1;
}

#endif // SDK_PORT
