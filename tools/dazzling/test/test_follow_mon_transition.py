#!/usr/bin/env python3
"""Host unit tests for the follower transition state (no game build needed).

Compiles the real include/overlay005/follow_mon_transition.h with the host C
compiler and walks the state through the cases that used to put the follower
in front of the player after a door or a stair:

  * a visible spawn never takes the tile in front, for any facing (the
    DIR_* constants are not in rotational order, so the old arithmetic
    probe reached the front tile second when facing south or east);
  * an ordinary transition between two permitted places reveals plainly,
    while leaving a place that disallowed the follower keeps the release
    effect, and a destination that disallows it suppresses it either way;
  * a pending state survives further transitions and spawns, which is how
    it crosses the field teardown and any arrival script that warps again;
  * only a voluntary step in a permitted place reveals the follower.

The in-game half -- hidden and co-located after the forced arrival, then
behind on the vacated tile -- is in test_follower.py, which needs a build.

Usage: python3 tools/dazzling/test/test_follow_mon_transition.py
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

HARNESS = r"""
#include <stdio.h>

#include "overlay005/follow_mon_transition.h"

static int failures;

static void check(const char *name, int got, int want)
{
    if (got != want) {
        printf("FAIL %s: got %d, want %d\n", name, got, want);
        failures++;
    }
}

int main(void)
{
    const int NONE = FOLLOW_MON_EMERGE_NONE;
    const int PLAIN = FOLLOW_MON_EMERGE_PLAIN;
    const int RELEASE = FOLLOW_MON_EMERGE_RELEASE;

    // Visible spawns: behind first, then the sides, never in front. South
    // and east are the regressions -- those are a building exit and a
    // stair, and the old probe order hit the front tile second for both.
    static const int expected[4][3] = {
        [DIR_NORTH] = { DIR_SOUTH, DIR_WEST, DIR_EAST },
        [DIR_SOUTH] = { DIR_NORTH, DIR_WEST, DIR_EAST },
        [DIR_WEST] = { DIR_EAST, DIR_NORTH, DIR_SOUTH },
        [DIR_EAST] = { DIR_WEST, DIR_NORTH, DIR_SOUTH },
    };
    for (int facing = DIR_NORTH; facing <= DIR_EAST; facing++) {
        int dirs[3] = { -1, -1, -1 };
        int count = FollowMonTransition_SpawnDirs(facing, dirs);
        char name[64];
        snprintf(name, sizeof(name), "spawn_dirs_count_facing_%d", facing);
        check(name, count, 3);
        for (int i = 0; i < 3; i++) {
            snprintf(name, sizeof(name), "spawn_dirs_facing_%d_%d", facing, i);
            check(name, dirs[i], expected[facing][i]);
            snprintf(name, sizeof(name), "spawn_never_in_front_facing_%d_%d", facing, i);
            check(name, dirs[i] == facing, 0);
        }
    }
    {
        int dirs[3];
        FollowMonTransition_SpawnDirs(DIR_NONE, dirs);
        check("spawn_dirs_invalid_facing_falls_back_south", dirs[0], DIR_NORTH);
    }

    // Leaving: a permitted place means a plain reveal on the far side, a
    // place that disallowed the follower means the release effect, and a
    // state that's already pending isn't downgraded by another leg.
    check("transition_permitted", FollowMonTransition_AfterTransition(NONE, 0), PLAIN);
    check("transition_from_suppressing_place", FollowMonTransition_AfterTransition(NONE, 1), RELEASE);
    check("transition_keeps_pending_release", FollowMonTransition_AfterTransition(RELEASE, 0), RELEASE);
    check("transition_keeps_pending_plain", FollowMonTransition_AfterTransition(PLAIN, 0), PLAIN);
    check("transition_suppressed_upgrades_plain", FollowMonTransition_AfterTransition(PLAIN, 1), RELEASE);

    // Arriving: a destination that disallows the follower suppresses it
    // whatever the transition intended, a pending state is honored as-is
    // even when a tile beside the player is free (that's the guess that
    // caused the bug), and nowhere to stand means waiting co-located.
    check("spawn_ordinary_visible", FollowMonTransition_AfterSpawn(NONE, 0, 1), NONE);
    check("spawn_boxed_in_waits_plainly", FollowMonTransition_AfterSpawn(NONE, 0, 0), PLAIN);
    check("spawn_suppressing_destination", FollowMonTransition_AfterSpawn(NONE, 1, 1), RELEASE);
    check("spawn_suppressing_destination_upgrades_plain", FollowMonTransition_AfterSpawn(PLAIN, 1, 1), RELEASE);
    check("spawn_honors_pending_plain_despite_free_tile", FollowMonTransition_AfterSpawn(PLAIN, 0, 1), PLAIN);
    check("spawn_honors_pending_release_despite_free_tile", FollowMonTransition_AfterSpawn(RELEASE, 0, 1), RELEASE);

    check("unchanged_lead_keeps_release", FollowMonTransition_ForLead(RELEASE, 0), RELEASE);
    check("smaller_lead_inherits_wait_not_release", FollowMonTransition_ForLead(RELEASE, 1), PLAIN);
    check("new_lead_still_disallowed", FollowMonTransition_AfterSpawn(FollowMonTransition_ForLead(RELEASE, 1), 1, 1), RELEASE);
    check("visible_lead_swap_stays_visible", FollowMonTransition_ForLead(NONE, 1), NONE);

    // Whole trips, in the order follow_mon.c drives them. The field
    // teardown between the two calls changes nothing, which is the point:
    // the state lives in FollowMonState, not in the field.
    // A normal follower walks out of a house, or down a stair.
    check("trip_house_exit_plain",
        FollowMonTransition_AfterSpawn(FollowMonTransition_AfterTransition(NONE, 0), 0, 1), PLAIN);
    // An oversized follower is put away indoors and released outdoors.
    check("trip_oversized_indoors_then_out_release",
        FollowMonTransition_AfterSpawn(FollowMonTransition_AfterTransition(RELEASE, 1), 0, 1), RELEASE);
    // The same follower going back in stays suppressed.
    check("trip_oversized_back_indoors_release",
        FollowMonTransition_AfterSpawn(FollowMonTransition_AfterTransition(NONE, 0), 1, 1), RELEASE);
    // Door into an elevator, then a scripted ride to another floor: the
    // second spawn sees the state the door left, still plain.
    check("trip_elevator_ride_stays_plain",
        FollowMonTransition_AfterSpawn(
            FollowMonTransition_AfterSpawn(FollowMonTransition_AfterTransition(NONE, 0), 0, 1), 0, 1),
        PLAIN);

    // Revealing: the first voluntary step in a permitted place, and
    // nothing else. Forced steps (ice, slopes) leave the follower waiting;
    // turns and blocked attempts never reach the hook at all.
    check("reveal_plain_voluntary", FollowMonTransition_ShouldReveal(PLAIN, 0, 1), 1);
    check("reveal_release_voluntary", FollowMonTransition_ShouldReveal(RELEASE, 0, 1), 1);
    check("reveal_forced_step_no", FollowMonTransition_ShouldReveal(PLAIN, 0, 0), 0);
    check("reveal_forced_step_release_no", FollowMonTransition_ShouldReveal(RELEASE, 0, 0), 0);
    check("reveal_while_suppressed_no", FollowMonTransition_ShouldReveal(RELEASE, 1, 1), 0);
    check("reveal_visible_follower_no", FollowMonTransition_ShouldReveal(NONE, 0, 1), 0);

    if (failures) {
        printf("%d follower transition check(s) failed\n", failures);
        return 1;
    }
    printf("All follower transition checks passed.\n");
    return 0;
}
"""


def check_transition_hooks():
    """Every ordinary transition initiator must hide the follower first.

    Half the bug was coverage: the door in front of the player and the
    south/east/west warp entrances called FollowMon_OnPlayerWarp, while a
    stair or door underfoot, escalators and north warp entrances didn't.
    Warp panels, scripted warps and Fly are not ordinary entrances.
    """
    path = os.path.join(REPO_ROOT, "src", "overlay005", "field_control.c")
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    initiator = re.compile(r"\b(sub_02056BDC|sub_02056C18)\(")
    failures = []
    found = 0
    for i, line in enumerate(lines):
        if not initiator.search(line) or line.strip().startswith("//"):
            continue
        found += 1
        previous = [ln.strip() for ln in lines[max(0, i - 3) : i] if ln.strip()]
        if not previous or previous[-1] != "FollowMon_OnPlayerWarp(fieldSystem);":
            failures.append(f"field_control.c:{i + 1}: {line.strip()} has no follower hook before it")
    if found < 6:
        failures.append(f"expected at least 6 ordinary transition initiators, found {found}")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print(f"All {found} ordinary transition initiators hide the follower first.")
    return 1 if failures else 0


def main():
    if check_transition_hooks():
        return 1
    compiler = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not compiler:
        print("SKIP: no host C compiler found")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "test_follow_mon_transition.c")
        exe = os.path.join(tmp, "test_follow_mon_transition")
        with open(src, "w", encoding="utf-8") as f:
            f.write(HARNESS)
        subprocess.run(
            [
                compiler,
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                os.path.join(REPO_ROOT, "include"),
                src,
                "-o",
                exe,
            ],
            check=True,
        )
        return subprocess.run([exe]).returncode


if __name__ == "__main__":
    sys.exit(main())
