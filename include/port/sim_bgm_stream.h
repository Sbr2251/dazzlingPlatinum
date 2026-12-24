#ifndef SIM_BGM_STREAM_H
#define SIM_BGM_STREAM_H

#include <nitro/types.h>

#ifdef __cplusplus
extern "C" {
#endif

// Native SDL3 + AudioToolbox streamed BGM override for custom high-fidelity
// music tracks (e.g. Marnie's battle theme for Garius / BATTLE_RIVAL_sseq).
// Adding another custom track is one entry in sTracks inside sim_bgm_stream.c
// plus placing its .m4a/.mp3/.wav file under res/sound/stream/.

// If seqID has a registered native stream track, starts playing it from the
// beginning (with seamless intro -> loop playback) and returns TRUE so the
// caller can mute the underlying DS SSEQ channel. Otherwise stops any active
// native stream and returns FALSE.
BOOL SimBgmStream_TryPlay(u16 seqID);

// Stops any active native stream immediately (fadeOutFrames <= 0) or after a
// linear fade-out over fadeOutFrames (at 60 fps).
void SimBgmStream_Stop(int fadeOutFrames);

// Fades the active native stream to targetVolume (DS scale 0..127) over frames
// (at 60 fps). Stops automatically if targetVolume <= 0 once the fade finishes.
void SimBgmStream_FadeTo(int targetVolume, int frames);

// Fades the active native stream in to targetVolume (DS scale 0..127).
void SimBgmStream_FadeIn(int targetVolume, int frames, BOOL fromZero);

// Pauses or resumes the active native stream (e.g. during victory/capture fanfares).
void SimBgmStream_SetPaused(BOOL paused);

// Returns TRUE if a native BGM stream is currently active (playing or paused).
BOOL SimBgmStream_IsActive(void);

// Returns the active sequence ID (0 if none).
u16 SimBgmStream_GetActiveSeqID(void);

#ifdef __cplusplus
}
#endif

#endif // SIM_BGM_STREAM_H
