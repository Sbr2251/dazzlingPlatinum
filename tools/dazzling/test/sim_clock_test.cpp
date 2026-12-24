// Fake-clock tests for the fixed-step frame pacer (sim_clock.c). The helper
// is pure arithmetic, so this program feeds it simulated timestamps and
// display behaviour and checks the game speed that comes out; it never
// sleeps and needs no display.
//
// Build from the repo root, then run /tmp/sim_clock_test:
//   g++ -std=c++17 -O2 -Wall -Wextra -Werror -Isubprojects/libntr/include
//       tools/dazzling/test/sim_clock_test.cpp
//       subprojects/libntr/libraries/sim/src/sim_clock.c -o /tmp/sim_clock_test
// The helper also wants a strict C pass, because MinGW and clang disagree
// with glibc gcc about a few conversions:
//   gcc -std=c99 -Wall -Wextra -Wconversion -Wshadow -Werror
//       -Isubprojects/libntr/include -c subprojects/libntr/libraries/sim/src/sim_clock.c

#include <simulator/sim_clock.h>

#include <cstdint>
#include <cstdio>
#include <initializer_list>

namespace {

int gFailures = 0;
int gChecks = 0;

void Check(bool ok, const char *what, long long got, long long want) {
  ++gChecks;
  if (!ok) {
    ++gFailures;
    std::printf("FAIL %s: got %lld, want %lld\n", what, got, want);
  }
}

void Eq(const char *what, long long got, long long want) {
  Check(got == want, what, got, want);
}

constexpr int64_t kMs = 1000000;
constexpr int64_t kSec = 1000000000;

// The deadline arithmetic exactly as sim_main.cpp carried it inline, in
// timespec form with its static remainder. The extracted helper has to
// produce the identical trace for every input below, because the extraction
// changes no behaviour at all.
struct InlinePacer {
  bool valid = false;
  int64_t sec = 0;
  long nsec = 0;
  uint32_t remainder = 0;

  void Reset() { valid = false; }

  int64_t Advance(int64_t nowNs, bool fastForward, bool paused, double speed) {
    uint64_t target;
    if (fastForward && !paused) {
      target = (uint64_t)(1000000000.0 / (60.0 * speed));
      remainder = 0;
    } else {
      target = 1000000000ull / 60u;
      remainder += (uint32_t)(1000000000ull % 60u);
      if (remainder >= 60u) { ++target; remainder -= 60u; }
    }
    const int64_t nowSec = nowNs / kSec;
    const long nowNsec = (long)(nowNs % kSec);
    if (!valid) { sec = nowSec; nsec = nowNsec; valid = true; }
    int64_t behind = (nowSec - sec) * 1000000000 + (nowNsec - nsec);
    if (behind > 50000000 || behind < -(int64_t)target) { sec = nowSec; nsec = nowNsec; }
    nsec += (long)target;
    while (nsec >= 1000000000) { nsec -= 1000000000; sec++; }
    return sec * kSec + nsec;
  }
};

struct Pair {
  SIM_Clock clock;
  InlinePacer old;
  Pair() { SIM_Clock_Init(&clock); }
  int64_t Advance(const char *what, int64_t now, bool ff, bool paused, double speed) {
    int64_t got = SIM_Clock_AdvanceVblankTick(&clock, now, ff, paused, speed);
    Eq(what, got, old.Advance(now, ff, paused, speed));
    return got;
  }
  void Reset() { SIM_Clock_ResetPhase(&clock); old.Reset(); }
};

void TestExactCadence() {
  // The initial phase is wherever the first timestamp lands, and the
  // rational period has to come out exact over a second and over a minute.
  const int64_t start = 123456789012345LL;
  Pair p;
  int64_t now = start;
  int64_t deadline = 0;
  for (int i = 0; i < 3600; ++i) {
    deadline = p.Advance("exact cadence trace", now, false, false, 4.0);
    if (i == 0) Eq("initial phase", deadline, start + 16666666);
    if (i == 59) Eq("60 periods make one second", deadline, start + kSec);
    now = deadline;  // the caller slept exactly to the deadline
  }
  Eq("3600 periods make one minute", deadline, start + 60 * kSec);
  Eq("no remainder left after whole seconds", p.clock.remainder, 0);
  Eq("wait from a second timestamp", SIM_Clock_WaitNs(deadline, deadline - 5 * kMs), 5 * kMs);
  Eq("a passed deadline waits nothing", SIM_Clock_WaitNs(deadline, deadline + 3 * kMs), -3 * kMs);
}

void TestHitchBoundaries() {
  const int64_t start = 500 * kSec;
  // Half a frame late is an ordinary hitch: the lattice holds, so the next
  // tick waits less instead of the whole game slipping.
  {
    Pair p;
    int64_t d1 = p.Advance("hitch", start, false, false, 4.0);
    int64_t d2 = p.Advance("hitch", d1 + 8 * kMs, false, false, 4.0);
    Eq("hitch keeps the lattice", d2, start + 33333333);
  }
  // Exactly 50 ms behind still holds the lattice; one nanosecond more
  // rebases to the caller.
  {
    Pair p;
    int64_t d1 = p.Advance("50ms", start, false, false, 4.0);
    int64_t d2 = p.Advance("50ms", d1 + 50 * kMs, false, false, 4.0);
    Eq("50 ms behind holds", d2, start + 33333333);
  }
  {
    Pair p;
    int64_t d1 = p.Advance("stall", start, false, false, 4.0);
    int64_t stall = d1 + 50 * kMs + 1;
    int64_t d2 = p.Advance("stall", stall, false, false, 4.0);
    Eq("past 50 ms rebases", d2, stall + 16666667);
  }
  // Arriving more than one period early means the phase no longer describes
  // the caller (a burst of unpaced frames, say), so the clock rebases there
  // too. Exactly one period early doesn't.
  {
    Pair p;
    int64_t d1 = p.Advance("early", start, false, false, 4.0);
    int64_t d2 = p.Advance("early", d1 - 16666667, false, false, 4.0);
    Eq("one period early holds", d2, start + 33333333);
  }
  {
    Pair p;
    int64_t d1 = p.Advance("burst", start, false, false, 4.0);
    int64_t burst = d1 - 16666668;
    int64_t d2 = p.Advance("burst", burst, false, false, 4.0);
    Eq("earlier than a period rebases", d2, burst + 16666667);
  }
}

void TestTrace() {
  // A long deterministic trace mixing everything the pacer meets: work that
  // finishes early, hitches, stalls, bursts, resets (iOS resume and the
  // not-paced branch), pause, and fast-forward at three speeds. Every
  // deadline has to match the inline arithmetic exactly.
  Pair p;
  int64_t now = 9876543210987LL;
  uint32_t rng = 12345;
  const int64_t gaps[] = {0, 1 * kMs, 4 * kMs, 11 * kMs, 16 * kMs,
                          16666667, 20 * kMs, 33 * kMs, 49 * kMs,
                          51 * kMs, 120 * kMs, 2 * kSec};
  const double speeds[] = {1.5, 2.3, 4.0, 16.0};
  for (int i = 0; i < 200000; ++i) {
    rng = rng * 1664525u + 1013904223u;
    now += gaps[(rng >> 16) % 12] + (int64_t)(rng % 997);
    if (i % 4093 == 4092) p.Reset();
    const bool ff = (i / 7000) % 3 == 1;
    const bool paused = (i / 5000) % 5 == 3;  // includes paused fast-forward
    p.Advance("mixed trace", now, ff, paused, speeds[(i / 7000) % 4]);
  }
}

void TestModes() {
  const int64_t start = 10 * kSec;
  // Paused fast-forward paces at the plain base cadence, and it doesn't
  // clear the fractional carry the way an accelerated tick does.
  {
    Pair p;
    int64_t d = p.Advance("paused ff", start, true, true, 4.0);
    Eq("paused fast-forward is 60 Hz", d, start + 16666666);
    Eq("paused tick keeps the carry", p.clock.remainder, 40);
    d = p.Advance("resumed ff", d, true, false, 4.0);
    Eq("4x period", d, start + 16666666 + 4166666);
    Eq("accelerated tick clears the carry", p.clock.remainder, 0);
  }
  // Capped fast-forward rates: the deadline lattice alone has to produce
  // 60 * speed ticks a second.
  for (double speed : {1.5, 4.0, 16.0}) {
    Pair p;
    int64_t now = start;
    int ticks = 0;
    while (now < start + kSec) {
      now = p.Advance("fast-forward rate", now, true, false, speed);
      ++ticks;
    }
    const long long want = (long long)(60.0 * speed);
    Check(ticks >= want && ticks <= want + 1, "fast-forward ticks per second", ticks, want);
  }
  // The deadline gate, in full. Uncapped fast-forward and the player's cap
  // switch always win, which is what keeps automation and headless unpaced.
  for (int paced = 0; paced < 2; ++paced)
    for (int cap = 0; cap < 2; ++cap)
      for (int ff = 0; ff < 2; ++ff)
        for (int uncapped = 0; uncapped < 2; ++uncapped)
          Eq("deadline gate",
             SIM_Clock_ShouldUseDeadline(paced, cap, ff, uncapped),
             paced && cap && !(ff && uncapped));
  // An uncapped stretch leaves no phase behind, so pacing resumes from the
  // first paced timestamp rather than from a stale lattice.
  {
    Pair p;
    int64_t d = p.Advance("before uncapped", start, false, false, 4.0);
    for (int i = 0; i < 1000; ++i) {
      Eq("uncapped bypass", SIM_Clock_ShouldUseDeadline(1, 1, 1, 1), 0);
      p.Reset();  // what the caller's not-paced branch does each frame
    }
    int64_t resume = d + 7 * kMs;
    Eq("phase restarts after uncapped", p.Advance("after uncapped", resume, false, false, 4.0),
       resume + 16666667);  // the carry from the first tick survives the reset
  }
  // A vblank tick isn't a game update.
  Eq("60 Hz logic ticks per update", SIM_Clock_VblankTicksPerGameUpdate(1), 1);
  Eq("30 Hz logic ticks per update", SIM_Clock_VblankTicksPerGameUpdate(0), 2);
}

}  // namespace

int main() {
  TestExactCadence();
  TestHitchBoundaries();
  TestTrace();
  TestModes();
  std::printf("sim_clock_test: %d checks, %d failures\n", gChecks, gFailures);
  return gFailures ? 1 : 0;
}
