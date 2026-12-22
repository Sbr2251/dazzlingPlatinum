#ifndef POKEPLATINUM_FOLLOW_MON_TRANSITION_H
#define POKEPLATINUM_FOLLOW_MON_TRANSITION_H

#include "constants/map_object.h"

// Pure follower placement / re-emergence state, kept free of engine types so
// tools/dazzling/test/test_follow_mon_transition.py can compile and exercise
// the real logic on any host.
//
// A follower that is hidden only so it can take up position behind the
// player again -- an ordinary door, stair, escalator or warp-entrance
// transition between two places that both allow it, or a spawn with no free
// tile beside the player -- reappears plainly. A follower the game actually
// suppressed (a map that disallows it, an oversized follower indoors, the
// bike, surfing, a partner, ...) keeps the existing release effect when it
// does come back. Nothing here counts frames: the only thing that ends
// either state is the player's first successful voluntary step.
typedef enum FollowMonEmergeState {
    FOLLOW_MON_EMERGE_NONE = 0, // visible; ordinary trailing owns positioning
    FOLLOW_MON_EMERGE_PLAIN, // hidden co-located, plain reveal on the vacated tile
    FOLLOW_MON_EMERGE_RELEASE // hidden co-located, release effect on the vacated tile
} FollowMonEmergeState;

static inline int FollowMonTransition_OppositeDir(int dir)
{
    switch (dir) {
    case DIR_NORTH:
        return DIR_SOUTH;
    case DIR_SOUTH:
        return DIR_NORTH;
    case DIR_WEST:
        return DIR_EAST;
    case DIR_EAST:
    default:
        return DIR_WEST;
    }
}

// Tiles a *visible* spawn may take, best first: behind the player, then the
// two sides. The tile in front is never a candidate.
//
// This needs an explicit table because DIR_NORTH/SOUTH/WEST/EAST (0/1/2/3)
// are not in rotational order: probing (behind + 1) % 4 and so on reaches
// the front tile second when the player faces south or east, which is
// exactly how a follower ended up standing in front of a player who had
// just walked out of a building or down a stair.
static inline int FollowMonTransition_SpawnDirs(int facingDir, int dirs[3])
{
    if (facingDir < DIR_NORTH || facingDir > DIR_EAST) {
        facingDir = DIR_SOUTH;
    }

    dirs[0] = FollowMonTransition_OppositeDir(facingDir);
    if (facingDir == DIR_NORTH || facingDir == DIR_SOUTH) {
        dirs[1] = DIR_WEST;
        dirs[2] = DIR_EAST;
    } else {
        dirs[1] = DIR_NORTH;
        dirs[2] = DIR_SOUTH;
    }
    return 3;
}

// An ordinary transition is starting. A suppressed follower stays
// suppressed across it, so leaving a building that disallowed an oversized
// follower still releases it outdoors instead of revealing it plainly. A
// state already pending from an earlier leg also survives, which is what
// carries a hidden follower through an elevator ride or an arrival script
// that warps again before the player ever gets control.
static inline int FollowMonTransition_AfterTransition(int emerge, int sourceSuppressed)
{
    if (sourceSuppressed) {
        return FOLLOW_MON_EMERGE_RELEASE;
    }
    return emerge == FOLLOW_MON_EMERGE_NONE ? FOLLOW_MON_EMERGE_PLAIN : emerge;
}

static inline int FollowMonTransition_ForLead(int emerge, int speciesChanged)
{
    // A new lead inherits the wait, not the previous species' restrictions.
    // The destination can still suppress it in AfterSpawn or the live update.
    return speciesChanged && emerge == FOLLOW_MON_EMERGE_RELEASE ? FOLLOW_MON_EMERGE_PLAIN : emerge;
}

// The follower is spawning (a field init, or a live respawn). A destination
// that disallows it suppresses it whatever the transition intended, a state
// carried across the transition is honored as-is, and a follower with
// nowhere beside the player to stand waits co-located rather than taking
// the tile in front or overlapping the player visibly.
static inline int FollowMonTransition_AfterSpawn(int emerge, int suppressed, int hasVisibleTile)
{
    if (suppressed) {
        return FOLLOW_MON_EMERGE_RELEASE;
    }
    if (emerge != FOLLOW_MON_EMERGE_NONE) {
        return emerge;
    }
    return hasVisibleTile ? FOLLOW_MON_EMERGE_NONE : FOLLOW_MON_EMERGE_PLAIN;
}

// The player is starting a step that will actually change tiles. Turns and
// blocked attempts never reach this (the step hook filters them out), and a
// step the game forced -- an ice slide or a slope, say -- must not reveal
// the follower either. Forced arrival walks set an animation code directly
// and never reach the hook at all.
static inline int FollowMonTransition_ShouldReveal(int emerge, int suppressed, int voluntary)
{
    return emerge != FOLLOW_MON_EMERGE_NONE && !suppressed && voluntary;
}

#endif // POKEPLATINUM_FOLLOW_MON_TRANSITION_H
