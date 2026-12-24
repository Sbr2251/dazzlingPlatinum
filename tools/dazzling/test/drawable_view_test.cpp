// Synthetic density tests for the logical-to-drawable view conversion.
// High pixel density stays off, so there's no denser display to check this
// on; the arithmetic is what's under test, and drawable_view_test.py also
// injects a denser drawable into the running game.
//
// Build from the repo root, then run /tmp/drawable_view_test:
//   g++ -std=c++17 -O2 -Wall -Wextra -Werror -DSDK_64BIT -DSDK_BUILD_LINUX
//       -Isubprojects/libntr/include tools/dazzling/test/drawable_view_test.cpp
//       -o /tmp/drawable_view_test

#include <simulator/sim_render_backend.hpp>

#include <cmath>
#include <cstdio>

namespace {
using SIM::Render::DrawableViewRect;
using SIM::Render::Rect;
int failures, checks;

void Eq(const char *what, Rect got, Rect want) {
  ++checks;
  if (got.x != want.x || got.y != want.y || got.w != want.w || got.h != want.h) {
    ++failures;
    printf("FAIL %s: got {%d,%d,%d,%d}, want {%d,%d,%d,%d}\n", what,
           got.x, got.y, got.w, got.h, want.x, want.y, want.w, want.h);
  }
}
void Check(bool ok, const char *what) {
  ++checks;
  if (!ok) { ++failures; printf("FAIL %s\n", what); }
}
}  // namespace

int main() {
  // 1:1 has to stay bit-identical, including a view that reaches past the
  // window, because that's every frame the game renders today.
  Eq("1:1 letterboxed", DrawableViewRect({77, 13, 853, 479}, 1024, 576, 1024, 576),
     {77, 13, 853, 479});
  Eq("1:1 out of bounds untouched", DrawableViewRect({-4, 0, 1100, 576}, 1024, 576, 1024, 576),
     {-4, 0, 1100, 576});

  // Whole and fractional densities, with odd edges throughout.
  Eq("2x", DrawableViewRect({77, 13, 853, 479}, 1024, 576, 2048, 1152),
     {154, 26, 1706, 958});
  Eq("3x full window", DrawableViewRect({0, 0, 1024, 576}, 1024, 576, 3072, 1728),
     {0, 0, 3072, 1728});
  Eq("phone 3x with a safe-area inset",
     DrawableViewRect({154, 0, 698, 393}, 852, 393, 2556, 1179), {462, 0, 2094, 1179});
  Eq("1.5x odd edges", DrawableViewRect({77, 13, 853, 479}, 1024, 576, 1536, 864),
     {116, 20, 1279, 718});
  Eq("1.25x one axis only", DrawableViewRect({77, 13, 853, 479}, 1024, 576, 1280, 576),
     {96, 13, 1067, 479});
  Eq("unequal axes", DrawableViewRect({100, 50, 500, 300}, 800, 600, 1600, 900),
     {200, 75, 1000, 450});
  Eq("denser logical than drawable",
     DrawableViewRect({154, 26, 1706, 958}, 2048, 1152, 1024, 576), {77, 13, 853, 479});

  // Edge rounding, not origin and size rounding: neighbours keep their
  // shared edge, and the last view still reaches the drawable edge.
  const Rect a = DrawableViewRect({0, 0, 333, 100}, 1000, 100, 1500, 100);
  const Rect b = DrawableViewRect({333, 0, 334, 100}, 1000, 100, 1500, 100);
  const Rect c = DrawableViewRect({667, 0, 333, 100}, 1000, 100, 1500, 100);
  Check(a.x + a.w == b.x, "shared edge a|b");
  Check(b.x + b.w == c.x, "shared edge b|c");
  Check(c.x + c.w == 1500, "last view reaches the drawable edge");
  Eq("tiny view doesn't vanish", DrawableViewRect({1, 1, 1, 1}, 3, 3, 5, 5), {2, 2, 1, 1});

  // Bounds and degenerate sizes.
  Eq("clamped into the drawable", DrawableViewRect({-40, -10, 1200, 700}, 1024, 576, 2048, 1152),
     {0, 0, 2048, 1152});
  Eq("zero logical", DrawableViewRect({0, 0, 0, 0}, 0, 0, 2048, 1152), {0, 0, 0, 0});
  Eq("zero drawable", DrawableViewRect({77, 13, 853, 479}, 1024, 576, 0, 0), {0, 0, 0, 0});
  Eq("minimized height only", DrawableViewRect({77, 13, 853, 479}, 1024, 0, 2048, 0),
     {154, 0, 1706, 0});
  Eq("negative size", DrawableViewRect({500, 300, -100, -50}, 1024, 576, 2048, 1152),
     {1000, 600, 0, 0});

  // The panel, main-screen and touch rects are published normalized from
  // logical coordinates, and the post and HUD passes read them that way. A
  // converted view therefore has to land on the same fractions, or the
  // composite and the overlays that draw over it would drift apart.
  for (int density = 100; density <= 300; density += 25) {
    const int lw = 1024, lh = 576;
    const int dw = lw * density / 100, dh = lh * density / 100;
    for (Rect view : {Rect{77, 13, 853, 479}, Rect{0, 0, 1024, 576},
                      Rect{512, 288, 512, 288}, Rect{3, 5, 1017, 569}}) {
      const Rect d = DrawableViewRect(view, lw, lh, dw, dh);
      const double pixel = 1.0 / dw + 1e-9;
      Check(std::fabs((double)d.x / dw - (double)view.x / lw) <= pixel,
            "normalized left edge round trip");
      Check(std::fabs((double)(d.x + d.w) / dw - (double)(view.x + view.w) / lw) <= pixel,
            "normalized right edge round trip");
      Check(std::fabs((double)d.y / dh - (double)view.y / lh) <= 1.0 / dh + 1e-9,
            "normalized top edge round trip");
      // A logical touch at a view corner or centre names the same DS point
      // whatever the drawable does, since nothing rescales hit targets.
      const double touchU = (view.x + view.w / 2.0 - view.x) / view.w;
      const double drawU = (d.x + d.w / 2.0 - d.x) / d.w;
      Check(std::fabs(touchU - drawU) < 1e-9, "touch centre round trip");
    }
  }

  printf("drawable_view_test: %d checks, %d failures\n", checks, failures);
  return failures ? 1 : 0;
}
