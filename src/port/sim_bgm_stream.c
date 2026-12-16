#include "port/sim_bgm_stream.h"

#include <SDL3/SDL_audio.h>
#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "res/sound/pl_sound_data.naix"

#if defined(__APPLE__)
#include <AudioToolbox/ExtendedAudioFile.h>
#include <CoreFoundation/CoreFoundation.h>
#endif

#define BGM_SAMPLE_RATE      44100
#define BGM_CHANNELS         2
#define BGM_DS_VOLUME_MAX    127.0f
#define BGM_LOOP_XFADE_FRAMES 256
#define BGM_CALLBACK_FRAMES  1024

typedef struct {
    u16 seqID;
    const char *filename;
    u32 loopStartFrame; // 44.1 kHz stereo frames
    u32 loopEndFrame;   // 44.1 kHz stereo frames (0 = end of file)
    float gain;         // linear mix gain relative to DS battle SFX
} SimBgmTrackDef;

typedef struct {
    int16_t *pcm;       // interleaved stereo 44.1 kHz int16_t
    u32 totalFrames;
    u32 loopStart;
    u32 loopEnd;
    BOOL loadAttempted;
    BOOL loaded;
} SimBgmTrackCache;

// Custom streamed BGM registry: add new custom themes by adding a row here
// and dropping the .m4a/.mp3/.wav file into res/sound/stream/.
static const SimBgmTrackDef sTracks[] = {
    // Marnie's Battle Theme (SwSh) for Garius rival battles:
    // res/sound/stream/battle_garius.m4a (44.1 kHz stereo, -16.5 LUFS,
    // sample-exact 72.002971s loop verified at 0.9841 waveform correlation).
    { BATTLE_RIVAL_sseq, "battle_garius.m4a", 755448u, 3930779u, 0.95f },
};

#define BGM_TRACK_COUNT ((int)(sizeof(sTracks) / sizeof(sTracks[0])))

static SimBgmTrackCache sCache[BGM_TRACK_COUNT];
static pthread_mutex_t sMutex = PTHREAD_MUTEX_INITIALIZER;
static SDL_AudioStream *sAudioStream = NULL;
static BOOL sHeadlessChecked = FALSE;
static BOOL sHeadless = FALSE;

static int sActiveIndex = -1;
static u16 sActiveSeqID = 0;
static u32 sPlayPos = 0;
static BOOL sPlaying = FALSE;
static BOOL sPaused = FALSE;
static float sCurVol = 1.0f;
static float sTargetVol = 1.0f;
static float sVolStep = 0.0f;
static BOOL sStopAtFadeEnd = FALSE;

static BOOL SimBgmStream_IsHeadless(void)
{
    if (!sHeadlessChecked) {
        const char *h = getenv("SIM_HEADLESS");
        const char *c = getenv("SIM_CONTROL");
        sHeadless = ((h && h[0] && h[0] != '0') || (c && c[0] && c[0] != '0')) ? TRUE : FALSE;
        sHeadlessChecked = TRUE;
    }
    return sHeadless;
}

static int SimBgmStream_FindTrack(u16 seqID)
{
    for (int i = 0; i < BGM_TRACK_COUNT; i++) {
        if (sTracks[i].seqID == seqID) {
            return i;
        }
    }
    return -1;
}

static BOOL SimBgmStream_ResolvePath(const char *filename, char *outPath, size_t outCap)
{
    static const char *const kPrefixes[] = {
        "bgm_stream/",
        "res/sound/stream/",
        "../res/sound/stream/",
        "../../res/sound/stream/",
    };
    for (size_t i = 0; i < sizeof(kPrefixes) / sizeof(kPrefixes[0]); i++) {
        snprintf(outPath, outCap, "%s%s", kPrefixes[i], filename);
        if (access(outPath, R_OK) == 0) {
            return TRUE;
        }
    }
    return FALSE;
}

#if defined(__APPLE__)
static BOOL SimBgmStream_DecodeAppleFile(const char *path, int16_t **outPcm, u32 *outFrames)
{
    *outPcm = NULL;
    *outFrames = 0;

    CFURLRef url = CFURLCreateFromFileSystemRepresentation(
        kCFAllocatorDefault,
        (const UInt8 *)path,
        (CFIndex)strlen(path),
        false);
    if (!url) {
        return FALSE;
    }

    ExtAudioFileRef extFile = NULL;
    OSStatus st = ExtAudioFileOpenURL(url, &extFile);
    CFRelease(url);
    if (st != noErr || !extFile) {
        fprintf(stderr, "SimBgmStream: ExtAudioFileOpenURL failed (%d) for %s\n", (int)st, path);
        return FALSE;
    }

    AudioStreamBasicDescription clientFmt;
    memset(&clientFmt, 0, sizeof(clientFmt));
    clientFmt.mSampleRate = (Float64)BGM_SAMPLE_RATE;
    clientFmt.mFormatID = kAudioFormatLinearPCM;
    clientFmt.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
    clientFmt.mBytesPerPacket = BGM_CHANNELS * sizeof(int16_t);
    clientFmt.mFramesPerPacket = 1;
    clientFmt.mBytesPerFrame = BGM_CHANNELS * sizeof(int16_t);
    clientFmt.mChannelsPerFrame = BGM_CHANNELS;
    clientFmt.mBitsPerChannel = 16;

    st = ExtAudioFileSetProperty(extFile, kExtAudioFileProperty_ClientDataFormat,
                                 sizeof(clientFmt), &clientFmt);
    if (st != noErr) {
        fprintf(stderr, "SimBgmStream: SetProperty ClientDataFormat failed (%d)\n", (int)st);
        ExtAudioFileDispose(extFile);
        return FALSE;
    }

    SInt64 estFrames = 0;
    UInt32 propSize = sizeof(estFrames);
    if (ExtAudioFileGetProperty(extFile, kExtAudioFileProperty_FileLengthFrames,
                                &propSize, &estFrames) != noErr || estFrames <= 0) {
        estFrames = BGM_SAMPLE_RATE * 120;
    }

    size_t capFrames = (size_t)estFrames + 16384;
    int16_t *buf = (int16_t *)malloc(capFrames * BGM_CHANNELS * sizeof(int16_t));
    if (!buf) {
        ExtAudioFileDispose(extFile);
        return FALSE;
    }

    size_t totalFrames = 0;
    for (;;) {
        if (totalFrames + 16384 > capFrames) {
            size_t newCap = capFrames * 2;
            int16_t *grown = (int16_t *)realloc(buf, newCap * BGM_CHANNELS * sizeof(int16_t));
            if (!grown) {
                free(buf);
                ExtAudioFileDispose(extFile);
                return FALSE;
            }
            buf = grown;
            capFrames = newCap;
        }

        UInt32 numFrames = (UInt32)(capFrames - totalFrames);
        if (numFrames > 16384) {
            numFrames = 16384;
        }

        AudioBufferList abl;
        abl.mNumberBuffers = 1;
        abl.mBuffers[0].mNumberChannels = BGM_CHANNELS;
        abl.mBuffers[0].mDataByteSize = numFrames * BGM_CHANNELS * sizeof(int16_t);
        abl.mBuffers[0].mData = buf + totalFrames * BGM_CHANNELS;

        st = ExtAudioFileRead(extFile, &numFrames, &abl);
        if (st != noErr) {
            fprintf(stderr, "SimBgmStream: ExtAudioFileRead failed (%d)\n", (int)st);
            free(buf);
            ExtAudioFileDispose(extFile);
            return FALSE;
        }
        if (numFrames == 0) {
            break;
        }
        totalFrames += numFrames;
    }

    ExtAudioFileDispose(extFile);
    if (totalFrames == 0) {
        free(buf);
        return FALSE;
    }

    *outPcm = buf;
    *outFrames = (u32)totalFrames;
    return TRUE;
}
#endif

static BOOL SimBgmStream_EnsureLoaded(int index)
{
    SimBgmTrackCache *cache = &sCache[index];
    if (cache->loadAttempted) {
        return cache->loaded;
    }
    cache->loadAttempted = TRUE;

    char path[512];
    if (!SimBgmStream_ResolvePath(sTracks[index].filename, path, sizeof(path))) {
        fprintf(stderr, "SimBgmStream: track file not found: %s\n", sTracks[index].filename);
        return FALSE;
    }

#if defined(__APPLE__)
    int16_t *pcm = NULL;
    u32 totalFrames = 0;
    if (!SimBgmStream_DecodeAppleFile(path, &pcm, &totalFrames)) {
        return FALSE;
    }
    cache->pcm = pcm;
    cache->totalFrames = totalFrames;

    u32 ls = sTracks[index].loopStartFrame;
    u32 le = sTracks[index].loopEndFrame;
    if (le == 0 || le > totalFrames) {
        le = totalFrames;
    }
    if (ls >= le) {
        ls = 0;
    }
    cache->loopStart = ls;
    cache->loopEnd = le;
    cache->loaded = TRUE;
    fprintf(stderr, "SimBgmStream: loaded %s (%u frames, loop %u..%u)\n",
            path, totalFrames, ls, le);
    return TRUE;
#else
    (void)path;
    return FALSE;
#endif
}

static void SDLCALL SimBgmStream_AudioCallback(void *userdata, SDL_AudioStream *stream,
                                               int additional_amount, int total_amount)
{
    (void)userdata;
    (void)total_amount;

    int framesNeeded = additional_amount / (int)(BGM_CHANNELS * sizeof(int16_t));
    if (framesNeeded <= 0) {
        return;
    }

    int16_t chunk[BGM_CALLBACK_FRAMES * BGM_CHANNELS];

    while (framesNeeded > 0) {
        int n = framesNeeded > BGM_CALLBACK_FRAMES ? BGM_CALLBACK_FRAMES : framesNeeded;

        pthread_mutex_lock(&sMutex);
        if (!sPlaying || sPaused || sActiveIndex < 0 || !sCache[sActiveIndex].loaded) {
            pthread_mutex_unlock(&sMutex);
            memset(chunk, 0, (size_t)n * BGM_CHANNELS * sizeof(int16_t));
            SDL_PutAudioStreamData(stream, chunk, n * BGM_CHANNELS * (int)sizeof(int16_t));
            framesNeeded -= n;
            continue;
        }

        const SimBgmTrackCache *cache = &sCache[sActiveIndex];
        const float trackGain = sTracks[sActiveIndex].gain;
        const int16_t *pcm = cache->pcm;
        const u32 loopStart = cache->loopStart;
        const u32 loopEnd = cache->loopEnd;
        const u32 totalFrames = cache->totalFrames;

        for (int i = 0; i < n; i++) {
            if (sVolStep != 0.0f) {
                sCurVol += sVolStep;
                if ((sVolStep > 0.0f && sCurVol >= sTargetVol) ||
                    (sVolStep < 0.0f && sCurVol <= sTargetVol)) {
                    sCurVol = sTargetVol;
                    sVolStep = 0.0f;
                    if (sStopAtFadeEnd && sCurVol <= 0.0001f) {
                        sPlaying = FALSE;
                        sActiveIndex = -1;
                        sActiveSeqID = 0;
                        memset(&chunk[i * BGM_CHANNELS], 0,
                               (size_t)(n - i) * BGM_CHANNELS * sizeof(int16_t));
                        break;
                    }
                }
            }

            if (sPlayPos >= loopEnd) {
                sPlayPos = loopStart;
            }

            float L = (float)pcm[sPlayPos * 2];
            float R = (float)pcm[sPlayPos * 2 + 1];

            // Short crossfade at loopEnd -> loopStart for guaranteed click-free wrap
            u32 distToEnd = loopEnd - sPlayPos;
            if (distToEnd <= BGM_LOOP_XFADE_FRAMES && loopStart + (BGM_LOOP_XFADE_FRAMES - distToEnd) < totalFrames) {
                float alpha = (float)(BGM_LOOP_XFADE_FRAMES - distToEnd) / (float)BGM_LOOP_XFADE_FRAMES;
                u32 wrapIdx = loopStart + (BGM_LOOP_XFADE_FRAMES - distToEnd);
                L = L * (1.0f - alpha) + (float)pcm[wrapIdx * 2] * alpha;
                R = R * (1.0f - alpha) + (float)pcm[wrapIdx * 2 + 1] * alpha;
            }

            float g = sCurVol * trackGain;
            int outL = (int)lrintf(L * g);
            int outR = (int)lrintf(R * g);
            if (outL > 32767) outL = 32767;
            else if (outL < -32768) outL = -32768;
            if (outR > 32767) outR = 32767;
            else if (outR < -32768) outR = -32768;

            chunk[i * 2] = (int16_t)outL;
            chunk[i * 2 + 1] = (int16_t)outR;

            sPlayPos++;
            if (sPlayPos >= loopEnd) {
                sPlayPos = loopStart;
            }
        }
        pthread_mutex_unlock(&sMutex);

        SDL_PutAudioStreamData(stream, chunk, n * BGM_CHANNELS * (int)sizeof(int16_t));
        framesNeeded -= n;
    }
}

static BOOL SimBgmStream_EnsureAudioDevice(void)
{
    if (SimBgmStream_IsHeadless()) {
        return TRUE;
    }
    if (sAudioStream != NULL) {
        return TRUE;
    }

    SDL_AudioSpec spec;
    memset(&spec, 0, sizeof(spec));
    spec.format = SDL_AUDIO_S16;
    spec.channels = BGM_CHANNELS;
    spec.freq = BGM_SAMPLE_RATE;

    sAudioStream = SDL_OpenAudioDeviceStream(
        SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,
        &spec,
        SimBgmStream_AudioCallback,
        NULL);
    if (!sAudioStream) {
        fprintf(stderr, "SimBgmStream: SDL_OpenAudioDeviceStream failed: %s\n", SDL_GetError());
        return FALSE;
    }
    SDL_ResumeAudioStreamDevice(sAudioStream);
    return TRUE;
}

BOOL SimBgmStream_TryPlay(u16 seqID)
{
    int idx = SimBgmStream_FindTrack(seqID);
    if (idx < 0) {
        SimBgmStream_Stop(0);
        return FALSE;
    }

    if (!SimBgmStream_EnsureLoaded(idx)) {
        SimBgmStream_Stop(0);
        return FALSE;
    }
    if (!SimBgmStream_EnsureAudioDevice()) {
        SimBgmStream_Stop(0);
        return FALSE;
    }

    pthread_mutex_lock(&sMutex);
    // Avoid restarting mid-intro if the battle transition triggers PlayBGM twice for the same track.
    if (sPlaying && !sPaused && sActiveIndex == idx && sActiveSeqID == seqID && sPlayPos < (u32)(BGM_SAMPLE_RATE * 5)) {
        pthread_mutex_unlock(&sMutex);
        return TRUE;
    }
    sActiveIndex = idx;
    sActiveSeqID = seqID;
    sPlayPos = 0;
    sPlaying = TRUE;
    sPaused = FALSE;
    sCurVol = 1.0f;
    sTargetVol = 1.0f;
    sVolStep = 0.0f;
    sStopAtFadeEnd = FALSE;
    pthread_mutex_unlock(&sMutex);

    if (sAudioStream != NULL) {
        SDL_ClearAudioStream(sAudioStream);
        SDL_ResumeAudioStreamDevice(sAudioStream);
    }
    fprintf(stderr, "SimBgmStream: started seq=%u (%s)\n", (unsigned)seqID, sTracks[idx].filename);
    return TRUE;
}

void SimBgmStream_Stop(int fadeOutFrames)
{
    pthread_mutex_lock(&sMutex);
    if (!sPlaying && sActiveIndex < 0) {
        pthread_mutex_unlock(&sMutex);
        return;
    }
    if (fadeOutFrames <= 0) {
        sPlaying = FALSE;
        sPaused = FALSE;
        sActiveIndex = -1;
        sActiveSeqID = 0;
        sCurVol = 0.0f;
        sTargetVol = 0.0f;
        sVolStep = 0.0f;
        sStopAtFadeEnd = FALSE;
        pthread_mutex_unlock(&sMutex);
        if (sAudioStream != NULL) {
            SDL_ClearAudioStream(sAudioStream);
        }
        return;
    }

    float samples = ((float)fadeOutFrames / 60.0f) * (float)BGM_SAMPLE_RATE;
    if (samples < 1.0f) samples = 1.0f;
    sTargetVol = 0.0f;
    sVolStep = (sTargetVol - sCurVol) / samples;
    sStopAtFadeEnd = TRUE;
    pthread_mutex_unlock(&sMutex);
}

void SimBgmStream_FadeTo(int targetVolume, int frames)
{
    pthread_mutex_lock(&sMutex);
    if (!sPlaying) {
        pthread_mutex_unlock(&sMutex);
        return;
    }
    float target = (float)targetVolume / BGM_DS_VOLUME_MAX;
    if (target < 0.0f) target = 0.0f;
    if (target > 1.0f) target = 1.0f;

    if (frames <= 0) {
        sCurVol = target;
        sTargetVol = target;
        sVolStep = 0.0f;
        sStopAtFadeEnd = (target <= 0.0001f);
        if (sStopAtFadeEnd) {
            sPlaying = FALSE;
            sActiveIndex = -1;
            sActiveSeqID = 0;
        }
    } else {
        float samples = ((float)frames / 60.0f) * (float)BGM_SAMPLE_RATE;
        if (samples < 1.0f) samples = 1.0f;
        sTargetVol = target;
        sVolStep = (target - sCurVol) / samples;
        sStopAtFadeEnd = (target <= 0.0001f);
    }
    pthread_mutex_unlock(&sMutex);
}

void SimBgmStream_FadeIn(int targetVolume, int frames, BOOL fromZero)
{
    pthread_mutex_lock(&sMutex);
    if (!sPlaying) {
        pthread_mutex_unlock(&sMutex);
        return;
    }
    if (fromZero) {
        sCurVol = 0.0f;
    }
    float target = (float)targetVolume / BGM_DS_VOLUME_MAX;
    if (target < 0.0f) target = 0.0f;
    if (target > 1.0f) target = 1.0f;

    sStopAtFadeEnd = FALSE;
    if (frames <= 0) {
        sCurVol = target;
        sTargetVol = target;
        sVolStep = 0.0f;
    } else {
        float samples = ((float)frames / 60.0f) * (float)BGM_SAMPLE_RATE;
        if (samples < 1.0f) samples = 1.0f;
        sTargetVol = target;
        sVolStep = (target - sCurVol) / samples;
    }
    pthread_mutex_unlock(&sMutex);
}

void SimBgmStream_SetPaused(BOOL paused)
{
    pthread_mutex_lock(&sMutex);
    if (sPlaying) {
        sPaused = paused ? TRUE : FALSE;
    }
    pthread_mutex_unlock(&sMutex);
}

BOOL SimBgmStream_IsActive(void)
{
    pthread_mutex_lock(&sMutex);
    BOOL active = sPlaying;
    pthread_mutex_unlock(&sMutex);
    return active;
}

u16 SimBgmStream_GetActiveSeqID(void)
{
    pthread_mutex_lock(&sMutex);
    u16 id = sActiveSeqID;
    pthread_mutex_unlock(&sMutex);
    return id;
}
