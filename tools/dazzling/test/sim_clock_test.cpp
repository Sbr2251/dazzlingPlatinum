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
#include <vector>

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
          for (int failed = 0; failed < 2; ++failed)
            Eq("deadline gate",
               SIM_Clock_ShouldUseDeadline(paced, cap, ff, uncapped, failed),
               (paced || failed) && cap && !(ff && uncapped));
  // An uncapped stretch leaves no phase behind, so pacing resumes from the
  // first paced timestamp rather than from a stale lattice.
  {
    Pair p;
    int64_t d = p.Advance("before uncapped", start, false, false, 4.0);
    for (int i = 0; i < 1000; ++i) {
      Eq("uncapped bypass", SIM_Clock_ShouldUseDeadline(1, 1, 1, 1, 1), 0);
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

void Near(const char *what, long long got, long long want, long long slack) {
  Check(got >= want - slack && got <= want + slack, what, got, want);
}

// One simulated display and the pacer loop sim_main.cpp runs against it:
// game work, the policy and deadline, then a present. A blocking present
// lands on the first refresh at or after the request, and OpenGL's real swap
// interval also holds it to that many refreshes after the previous swap,
// while SDL GPU treats any non-zero interval as vsync on. The reported rate
// is what the platform sample says and can differ from the actual one,
// which is how an unspecified mode gets tested.
struct Sim {
  SIM_Clock clock;
  SIM_Clock_PacingState state;
  int64_t t = 0;
  int32_t actualMilliHz = 60000;
  int32_t reportedMilliHz = 60000;
  uint32_t displayId = 1;
  int32_t width = 1920, height = 1080;
  bool gl = false, blocking = true, cap = true, vsync = true;
  bool swapFailed = false;   // the driver refused vsync; swaps are free
  bool ff = false, uncapped = false, paused = false, headless = false;
  double ffSpeed = 4.0;
  int64_t work = 4 * kMs;         // comfortably under budget
  int64_t refreshPhase = 3 * kMs; // deliberately off the deadline lattice
  int64_t lastRefresh = -1;
  long long sleeps = 0, resets = 0;
  int lastSwapInterval = -1;
  std::vector<int64_t> presents;

  Sim() { SIM_Clock_Init(&clock); state = SIM_Clock_PacingState(); }

  int64_t RefreshTime(int64_t k) const {
    return refreshPhase + k * 1000000000000LL / actualMilliHz;
  }
  void MoveToDisplay(uint32_t id, int32_t milliHz) {
    displayId = id;
    actualMilliHz = reportedMilliHz = milliHz;
    refreshPhase = t + 5 * kMs;
    lastRefresh = -1;
  }
  void Step() { Step(work); }
  void Step(int64_t workNs) {
    t += workNs;
    SIM_Clock_Display display{ displayId, width, height, 1, 1000, reportedMilliHz };
    const SIM_Clock_Display *sample = nullptr;
    int32_t refresh = 0;
    if (!ff && vsync && !headless) { sample = &display; refresh = reportedMilliHz; }
    const SIM_Clock_PacingPolicy policy =
        SIM_Clock_PolicyForRefresh(refresh, vsync, ff, headless);
    lastSwapInterval = policy.swap_interval;
    if (SIM_Clock_NotePacingState(&state, ff, paused, sample)) {
      SIM_Clock_ResetPhase(&clock);
      ++resets;
    }
    if (SIM_Clock_ShouldUseDeadline(policy.deadline_paced, cap, ff, uncapped, swapFailed)) {
      const int64_t deadline =
          SIM_Clock_AdvanceVblankTick(&clock, t, ff, paused, ffSpeed);
      const int64_t wait = SIM_Clock_WaitNs(deadline, t);
      if (wait > 0) { ++sleeps; t += wait; }
    } else {
      SIM_Clock_ResetPhase(&clock);
    }
    if (blocking && !swapFailed && policy.swap_interval > 0 && actualMilliHz > 0) {
      const int interval = gl ? policy.swap_interval : 1;
      int64_t k = t <= refreshPhase
                      ? 0
                      : (t - refreshPhase) * actualMilliHz / 1000000000000LL;
      while (RefreshTime(k) < t) ++k;
      while (k > 0 && RefreshTime(k - 1) >= t) --k;
      if (lastRefresh >= 0 && k < lastRefresh + interval) k = lastRefresh + interval;
      t = RefreshTime(k);
      lastRefresh = k;
    }
    presents.push_back(t);
  }
  void RunUntil(int64_t until) { while (t < until) Step(); }
  long long PresentsIn(int64_t from, int64_t to) const {
    long long n = 0;
    for (int64_t p : presents) if (p > from && p <= to) ++n;
    return n;
  }
  // Ticks in a settled ten-second window, which is the game speed a player
  // would feel (one update per tick at 60 Hz logic, one per two at 30).
  long long Speed() {
    RunUntil(13 * kSec);
    return PresentsIn(2 * kSec, 12 * kSec);
  }
};

Sim At(int32_t milliHz, bool gl, bool blocking) {
  Sim sim;
  sim.actualMilliHz = sim.reportedMilliHz = milliHz;
  sim.gl = gl;
  sim.blocking = blocking;
  return sim;
}

void TestPolicy() {
  struct Row { int32_t milliHz; int swap; int deadline; };
  const Row rows[] = {
      {0, 1, 0},      // unspecified: no guess
      {50000, 1, 0},  // below the band, a sleep can't supply presents
      {59940, 1, 0}, {60000, 1, 0}, {61000, 1, 0},  // the near-60 band
      {61001, 1, 1},  {62000, 1, 1}, {75000, 1, 1},
      {90000, 1, 1},  {99000, 1, 1}, {99999, 1, 1},
      {100000, 2, 1}, {120000, 2, 1}, {144000, 2, 1},  // existing policy
  };
  for (const Row &r : rows) {
    const SIM_Clock_PacingPolicy p = SIM_Clock_PolicyForRefresh(r.milliHz, 1, 0, 0);
    Eq("policy swap interval", p.swap_interval, r.swap);
    Eq("policy deadline", p.deadline_paced, r.deadline);
  }
  SIM_Clock_PacingPolicy p = SIM_Clock_PolicyForRefresh(75000, 0, 0, 0);
  Eq("vsync off interval", p.swap_interval, 0);
  Eq("vsync off keeps the capped deadline", p.deadline_paced, 1);
  p = SIM_Clock_PolicyForRefresh(75000, 1, 1, 0);
  Eq("fast-forward interval", p.swap_interval, 0);
  Eq("fast-forward deadline", p.deadline_paced, 1);
  p = SIM_Clock_PolicyForRefresh(144000, 1, 0, 1);
  Eq("headless interval", p.swap_interval, 0);
  Eq("headless has no deadline", p.deadline_paced, 0);
}

void TestPacingStateChanges() {
  SIM_Clock_PacingState st = SIM_Clock_PacingState();
  SIM_Clock_Display d{1, 1920, 1080, 1, 1000, 75000};
  Eq("first frame sets no reset", SIM_Clock_NotePacingState(&st, 0, 0, &d), 0);
  Eq("steady state", SIM_Clock_NotePacingState(&st, 0, 0, &d), 0);
  Eq("pause", SIM_Clock_NotePacingState(&st, 0, 1, &d), 1);
  Eq("still paused", SIM_Clock_NotePacingState(&st, 0, 1, &d), 0);
  Eq("resume", SIM_Clock_NotePacingState(&st, 0, 0, &d), 1);
  Eq("fast-forward starts, no sample", SIM_Clock_NotePacingState(&st, 1, 0, nullptr), 1);
  Eq("fast-forward holds", SIM_Clock_NotePacingState(&st, 1, 0, nullptr), 0);
  // A display move made while nothing sampled it still counts afterwards.
  d.display_id = 2;
  Eq("fast-forward ends on another display", SIM_Clock_NotePacingState(&st, 0, 0, &d), 1);
  Eq("settled there", SIM_Clock_NotePacingState(&st, 0, 0, &d), 0);
  SIM_Clock_Display mode = d; mode.height = 1440;
  Eq("mode change", SIM_Clock_NotePacingState(&st, 0, 0, &mode), 1);
  SIM_Clock_Display rate = mode; rate.refresh_milli_hz = 90000;
  Eq("rate change", SIM_Clock_NotePacingState(&st, 0, 0, &rate), 1);
  SIM_Clock_Display density = rate; density.pixel_density_milli = 2000;
  Eq("density change", SIM_Clock_NotePacingState(&st, 0, 0, &density), 1);
}

void TestDisplaySpeeds() {
  // Every rate against both backends and both present behaviours. The
  // counts get printed because they're the evidence: there's no 75 or
  // 90 Hz display on the test machine, so the arithmetic is what's checked.
  const int32_t rates[] = {50000, 59940, 60000, 62000, 75000,
                           90000, 99000, 100000, 120000, 144000};
  std::printf("ticks in 10 s (4 ms of work a frame):\n");
  std::printf("  refresh  gpu/block  gpu/free  gl/block  gl/free\n");
  for (int32_t rate : rates) {
    long long counts[4];
    int i = 0;
    for (bool gl : {false, true})
      for (bool blocking : {true, false}) {
        Sim sim = At(rate, gl, blocking);
        counts[i++] = sim.Speed();
        if (rate > 61000 && rate < 100000)
          Eq("62-99 Hz keeps swap interval 1", sim.lastSwapInterval, 1);
      }
    std::printf("  %6.2f  %9lld %9lld %9lld %8lld\n", rate / 1000.0,
                counts[0], counts[1], counts[2], counts[3]);
    if (rate == 50000) {
      // A blocking 50 Hz swapchain can't present 60 times a second, and no
      // deadline changes that. Free presents aren't paced at all here,
      // exactly as before this change.
      Eq("50 Hz blocking stays 50", counts[0], 500);
      Eq("50 Hz blocking stays 50 on GL", counts[2], 500);
      Eq("50 Hz free runs at work rate", counts[1], 2500);
    } else if (rate == 59940 || rate == 60000) {
      Near("near-60 blocking is vsync paced", counts[0], 600, 1);
      Near("near-60 blocking is vsync paced on GL", counts[2], 600, 1);
      Eq("near-60 free is unchanged", counts[1], 2500);
    } else if (rate == 100000) {
      // The >=100 Hz policy stays as it was. SDL GPU reads interval 2 as
      // vsync on, so the deadline gives 60; OpenGL really waits two
      // refreshes, so a 100 Hz GL display was and remains under speed.
      Near("100 Hz GPU", counts[0], 600, 1);
      Near("100 Hz free", counts[1], 600, 1);
      Near("100 Hz GL keeps the old interval-2 speed", counts[2], 481, 12);
    } else {
      // 62/75/90/99 are the fix, and 120/144 must not regress. No 37.5 or
      // 45 Hz interval-2 behaviour anywhere in the new band.
      for (long long c : counts) Near("deadline holds 60", c, 600, 1);
    }
  }
  // Refresh phase doesn't matter, because the deadline is absolute: a
  // blocking present that ran long shortens the next wait instead of adding
  // a second full one.
  for (int64_t phase : {0 * kMs, 1 * kMs, 7 * kMs, 13 * kMs})
    for (int32_t rate : {62000, 75000, 90000, 99000}) {
      Sim sim = At(rate, false, true);
      sim.refreshPhase = phase;
      Near("any refresh phase holds 60", sim.Speed(), 600, 1);
    }
  // An unspecified mode gets no guess, whatever the display really does.
  Sim unknown = At(75000, false, true);
  unknown.reportedMilliHz = 0;
  Eq("unknown rate stays vsync only", unknown.Speed(), 750);
  Eq("unknown rate never sleeps", unknown.sleeps, 0);
  Sim unknown60 = At(60000, false, true);
  unknown60.reportedMilliHz = 0;
  Eq("unknown 60 Hz", unknown60.Speed(), 600);
}

void TestFailedVsync() {
  // The driver refused swap control, so swaps are free at every rate. The
  // display policy doesn't change -- near 60 and unknown still ask for
  // interval 1 with no deadline of their own -- and the separate fallback
  // is what keeps a capped game at 60.
  for (int32_t rate : {50000, 59940, 60000, 62000, 75000, 120000}) {
    Sim sim = At(rate, true, true);
    sim.swapFailed = true;
    Near("failed vsync keeps the cap", sim.Speed(), 600, 1);
  }
  Sim unknown = At(75000, true, true);
  unknown.reportedMilliHz = 0;
  unknown.swapFailed = true;
  Near("failed vsync at an unknown rate", unknown.Speed(), 600, 1);
  Eq("unknown still asks for interval 1", unknown.lastSwapInterval, 1);
  Sim capOff = At(60000, true, true);
  capOff.swapFailed = true;
  capOff.cap = false;
  Eq("cap off beats a failed setter", capOff.Speed(), 2500);
  Eq("cap off never sleeps", capOff.sleeps, 0);
  Sim headless = At(60000, true, true);
  headless.swapFailed = true;
  headless.headless = true;
  headless.ff = headless.uncapped = true;   // what headless sets in the game
  headless.Speed();
  Eq("control never paced by a failed setter", headless.sleeps, 0);
  // Recovery: the deadline paced the broken stretch, then vsync took over
  // and the settled window contains no sleeps at all.
  Sim rec = At(60000, true, true);
  rec.swapFailed = true;
  rec.RunUntil(2 * kSec);
  Check(rec.sleeps > 100, "broken stretch was deadline paced", rec.sleeps, 100);
  rec.swapFailed = false;
  const long long sleeps = rec.sleeps;
  Near("recovered vsync holds 60", rec.Speed(), 600, 1);
  Eq("no sleeps after recovery", rec.sleeps, sleeps);
}

void TestTogglesAndHitches() {
  Sim capOff = At(75000, false, true);
  capOff.cap = false;
  Eq("cap off honours the player's choice", capOff.Speed(), 750);
  Sim vsyncOff = At(75000, false, true);
  vsyncOff.vsync = false;
  Near("capped vsync off", vsyncOff.Speed(), 600, 1);
  Sim ff = At(75000, false, true);
  ff.ff = true;
  Near("fast-forward 4x", ff.Speed(), 2400, 2);
  Sim headless = At(144000, false, true);
  headless.headless = true;
  headless.Speed();
  Eq("lockstep and headless never sleep on the wall clock", headless.sleeps, 0);
  Sim uncapped = At(144000, false, true);
  uncapped.ff = uncapped.uncapped = true;
  uncapped.Speed();
  Eq("uncapped automation never sleeps", uncapped.sleeps, 0);

  // Work that misses deadlines: the game slows by the work, with no
  // catch-up logic ticks and no burst afterwards.
  Sim heavy = At(75000, false, true);
  heavy.work = 20 * kMs;
  Check(heavy.Speed() < 600, "over-budget work slows the game", heavy.PresentsIn(2 * kSec, 12 * kSec), 600);
  Sim hitching = At(75000, false, true);
  for (int i = 0; hitching.t < 13 * kSec; ++i)
    hitching.Step(i % 60 == 59 ? 40 * kMs : 4 * kMs);
  Near("a 40 ms hitch every second absorbs into the lattice",
       hitching.PresentsIn(2 * kSec, 12 * kSec), 600, 1);
  Sim stalled = At(90000, false, true);
  for (int i = 0; stalled.t < 13 * kSec; ++i)
    stalled.Step(i == 300 ? 500 * kMs : 4 * kMs);
  Near("the rate is exact again after a stall",
       stalled.PresentsIn(8 * kSec, 12 * kSec), 240, 1);

  // Moving the window to a faster display mid-run resets the phase and the
  // new display still gets 60, in both directions.
  Sim moved = At(60000, false, true);
  moved.RunUntil(5 * kSec);
  moved.MoveToDisplay(2, 75000);
  moved.RunUntil(13 * kSec);
  Near("60 to 75 Hz display move", moved.PresentsIn(6 * kSec, 12 * kSec), 360, 1);
  Check(moved.resets >= 1, "display move resets the phase", moved.resets, 1);
  Sim movedBack = At(90000, true, true);
  movedBack.RunUntil(5 * kSec);
  movedBack.MoveToDisplay(2, 60000);
  movedBack.RunUntil(13 * kSec);
  Near("90 to 60 Hz display move on GL", movedBack.PresentsIn(6 * kSec, 12 * kSec), 360, 1);
  Sim modeChange = At(75000, false, true);
  modeChange.RunUntil(5 * kSec);
  modeChange.height = 1440;
  modeChange.actualMilliHz = modeChange.reportedMilliHz = 99000;
  modeChange.lastRefresh = -1;
  modeChange.RunUntil(13 * kSec);
  Near("mode change to 99 Hz", modeChange.PresentsIn(6 * kSec, 12 * kSec), 360, 1);

  // Pause ticks stay at 60 on a 75 Hz display (no game update runs in them),
  // and resuming doesn't carry a stale phase into play.
  Sim paused = At(75000, false, true);
  paused.RunUntil(3 * kSec);
  paused.paused = true;
  paused.RunUntil(5 * kSec);
  Near("paused rendering is still paced", paused.PresentsIn(3 * kSec, 5 * kSec), 120, 1);
  paused.paused = false;
  paused.RunUntil(13 * kSec);
  Near("resume holds 60", paused.PresentsIn(6 * kSec, 12 * kSec), 360, 1);
  Check(paused.resets >= 2, "pause and resume reset the phase", paused.resets, 2);

  // Fast-forward and cap toggles in one run.
  Sim toggles = At(90000, false, true);
  toggles.RunUntil(3 * kSec);
  toggles.ff = true;
  toggles.RunUntil(5 * kSec);
  Near("fast-forward stretch", toggles.PresentsIn(4 * kSec, 5 * kSec), 240, 1);
  toggles.ff = false;
  toggles.RunUntil(7 * kSec);
  Near("back to normal speed", toggles.PresentsIn(5 * kSec, 7 * kSec), 120, 1);
  toggles.cap = false;
  toggles.RunUntil(9 * kSec);
  Near("cap off stretch", toggles.PresentsIn(7 * kSec, 9 * kSec), 180, 1);
  toggles.cap = true;
  toggles.RunUntil(13 * kSec);
  Near("cap back on", toggles.PresentsIn(10 * kSec, 12 * kSec), 120, 1);
  Check(toggles.resets >= 2, "fast-forward transitions reset", toggles.resets, 2);

  // Legacy 30 Hz logic waits twice per update, so a 75 Hz display gives 30
  // updates a second rather than 37.5.
  Sim legacy = At(75000, false, true);
  const long long ticks = legacy.Speed();
  Near("30 Hz logic updates", ticks / SIM_Clock_VblankTicksPerGameUpdate(0), 300, 1);
}


void TestPresentDeadline() {
  // The fast-forward present throttle runs on this separate deadline. A
  // capped multiplier produces ticks well inside a refresh, and only the
  // tick that reaches the next display slot may present.
  for (int32_t refresh : {60000, 90000, 120000, 59940, 144000}) {
    for (double speed : {1.5, 4.0, 16.0}) {
      SIM_Clock clock;
      SIM_Clock_Init(&clock);
      const int64_t tick = (int64_t)(1000000000.0 / (60.0 * speed));
      long long presents = 0, ticks = 0;
      for (int64_t t = 0; t < 10 * kSec; t += tick) {
        ++ticks;
        if (SIM_Clock_PresentDue(&clock, t, refresh)) ++presents;
      }
      const long long slots = refresh / 100;   // refreshes in ten seconds
      // Never more presents than display slots, and never fewer than the
      // ticks can fill: 1.5x on a 120 Hz display has a tick for most slots
      // but not all of them.
      Check(presents <= slots + 1, "presents never exceed display slots", presents, slots);
      Check(presents >= (ticks < slots ? ticks * 9 / 10 : slots - 1),
            "presents fill the slots the ticks reach", presents, slots);
      std::printf("present %6.2f Hz at %4.1fx: %lld ticks, %lld presents\n",
                  refresh / 1000.0, speed, ticks, presents);
    }
  }
  SIM_Clock clock;
  SIM_Clock_Init(&clock);
  Eq("first frame always shows", SIM_Clock_PresentDue(&clock, 5 * kSec, 60000), 1);
  Eq("inside the refresh doesn't", SIM_Clock_PresentDue(&clock, 5 * kSec + 4 * kMs, 60000), 0);
  Eq("the next slot does", SIM_Clock_PresentDue(&clock, 5 * kSec + 17 * kMs, 60000), 1);
  // Missed slots are skipped, not caught up as a burst of presents.
  Eq("a hitch shows one frame", SIM_Clock_PresentDue(&clock, 5 * kSec + 60 * kMs, 60000), 1);
  Eq("and the next tick waits again", SIM_Clock_PresentDue(&clock, 5 * kSec + 61 * kMs, 60000), 0);
  // A stall rebases, so the lattice doesn't owe the display anything.
  Eq("a stall shows", SIM_Clock_PresentDue(&clock, 6 * kSec, 60000), 1);
  Eq("then paces from there", SIM_Clock_PresentDue(&clock, 6 * kSec + 4 * kMs, 60000), 0);
  Eq("unspecified refresh shows everything", SIM_Clock_PresentDue(&clock, 6 * kSec, 0), 1);
  // The rational period stays exact: 59.94 Hz slots don't drift over a minute.
  SIM_Clock_Init(&clock);
  long long presents = 0;
  for (int64_t t = 0; t <= 60 * kSec; t += kMs)
    presents += SIM_Clock_PresentDue(&clock, t, 59940);
  Near("59.94 Hz slots in a minute", presents, 3597, 2);
}


}  // namespace

int main() {
  TestExactCadence();
  TestHitchBoundaries();
  TestTrace();
  TestModes();
  TestPolicy();
  TestPacingStateChanges();
  TestDisplaySpeeds();
  TestFailedVsync();
  TestTogglesAndHitches();
  TestPresentDeadline();
  std::printf("sim_clock_test: %d checks, %d failures\n", gChecks, gFailures);
  return gFailures ? 1 : 0;
}
