#ifndef POKEPLATINUM_BATTLE_GEN5_THROW_H
#define POKEPLATINUM_BATTLE_GEN5_THROW_H

// Gen 5 trainer throw schedules (frame timing of the throw animation).
//
// Front (opponent) throws are drawn from trainers/front_throw_<class>.png, a horizontal
// strip of N 80x80 frames. Worker C's extractor writes trainers/throw_schedule.json:
//   { "<class>": { "frames": [durations in 1/60 s ...], "release": idx } }
// The same data is mirrored here so the game needs no JSON parser at run time: add one
// Gen5ThrowSchedule row per class (durations in 1/60 s, the ball leaves the hand when
// frame `release` starts). A class with no row uses the default row; a class whose
// strip is missing from the Gen 5 assets draws its single front frame on the same timing.
//
// The player's back throw (back_player_{f,m}.png, 5 frames) has its own fixed row.

#define GEN5_THROW_MAX_FRAMES 8

typedef struct Gen5ThrowSchedule {
    short trainerClass;  // -1 = default / player
    unsigned char numFrames;
    unsigned char release;
    unsigned char durations[GEN5_THROW_MAX_FRAMES]; // 1/60 s; the last frame holds
} Gen5ThrowSchedule;

// battle.gif f250-f258: ready, wind-up, arm back, arm up (release at ~0.22 s)
static const Gen5ThrowSchedule sGen5FrontThrowDefault = { -1, 4, 3, { 4, 4, 5, 30 } };

static const Gen5ThrowSchedule sGen5FrontThrowSchedules[] = {
    // { trainerClass, numFrames, release, { durations } }, rows from throw_schedule.json
    { -1, 0, 0, { 0 } },
};

// battle.gif f360-f370: hold, ball to hip, arm back, arm forward (release ~0.30 s), follow-through
static const Gen5ThrowSchedule sGen5BackThrowPlayer = { -1, 5, 4, { 4, 4, 5, 5, 30 } };

#endif // POKEPLATINUM_BATTLE_GEN5_THROW_H
