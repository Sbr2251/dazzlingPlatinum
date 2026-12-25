// Test harness for the simulator's 3D command handling.
//
// test_sim_g3.py compiles this file together with the real command
// processor, command handler, global state, draw call and texture cache
// from subprojects/libntr, so the tests below run the shipped code
// rather than a copy of it. Only the parts a command test has no use
// for are stubbed here: the render backend records every draw instead
// of drawing it, and the hardware registers the code touches are plain
// globals.
//
//   sim_g3_harness stack       matrix stack bounds
//   sim_g3_harness boxtest     box visibility against an exact clipper
//   sim_g3_harness dump        prints the recorded draws and final
//                              state for the streams in RunStreams
//   sim_g3_harness listbounds  truncated, unaligned and owned lists
//   sim_g3_harness lighting    every normal and light lane
//   sim_g3_harness opcodes F   every opcode in g3.h, sizes from F
//
// The mode a run uses comes from the environment, exactly as it does in
// the game: SIM_G3_FAST_DL, SIM_CORRECTED_LIGHTING and, for the harness
// only, SIM_G3_TEST_CAPTURE.

#include <simulator/sim_g3_CommandHandler.hpp>
#include <simulator/sim_g3_GlobalState.hpp>
#include <simulator/sim_render_backend.hpp>
#include <simulator/drawmsg.h>
#include <simulator/sim_g3_texnotify.h>
#include <simulator/sim.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

using namespace SIM::G3;

// ---------------------------------------------------------------- stubs

extern "C" {
REGType32v s_reg_G3X_GXSTAT;
REGType16v s_reg_G3X_DISP3DCNT;
REGType32v s_reg_G3X_FOG_COLOR;
REGType16v s_reg_G3X_FOG_OFFSET;
REGType32v s_reg_G3X_CLIPMTX_RESULT_0;
REGType32v s_reg_G3X_CLIPMTX_RESULT_1;
REGType32v s_reg_G3X_CLIPMTX_RESULT_2;
REGType32v s_reg_G3X_CLIPMTX_RESULT_3;
REGType32v s_reg_G3X_CLIPMTX_RESULT_4;
REGType32v s_reg_G3X_CLIPMTX_RESULT_5;
REGType32v s_reg_G3X_CLIPMTX_RESULT_6;
REGType32v s_reg_G3X_CLIPMTX_RESULT_7;
REGType32v s_reg_G3X_CLIPMTX_RESULT_8;
REGType32v s_reg_G3X_CLIPMTX_RESULT_9;
REGType32v s_reg_G3X_CLIPMTX_RESULT_10;
REGType32v s_reg_G3X_CLIPMTX_RESULT_11;
REGType32v s_reg_G3X_CLIPMTX_RESULT_12;
REGType32v s_reg_G3X_CLIPMTX_RESULT_13;
REGType32v s_reg_G3X_CLIPMTX_RESULT_14;
REGType32v s_reg_G3X_CLIPMTX_RESULT_15;
volatile uint8_t SIM_FogTable[32];

void SIM_Perf_G3Draw(unsigned long long) {}
void SIM_Perf_G3Flush(void) {}
void SIM_Perf_G3Texture(int) {}
int SIM_Lights_GetOcclMask(void) { return 0; }

// The same conversion sim_main.cpp does, so colours in the dump are the
// colours the game produces.
void SIM_u16ToRGB(u16 in, u8 *r, u8 *g, u8 *b) {
    *r = ((in & 0x1F) * 527 + 23) >> 6;
    *g = (((in >> 5) & 0x1F) * 527 + 23) >> 6;
    *b = (((in >> 10) & 0x1F) * 527 + 23) >> 6;
}

void MTX_Copy33To44_(const MtxFx33 *src, MtxFx44 *dst) {
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) dst->m[i][j] = src->m[i][j];
}
void MTX_Copy43To44_(const MtxFx43 *src, MtxFx44 *dst) {
    for (int i = 0; i < 4; i++)
        for (int j = 0; j < 3; j++) dst->m[i][j] = src->m[i][j];
}
SIM_config_type *SIM_GetConfigPtr() {
    static SIM_config_type config = {};
    static const bool once = [] {
        config.correctedLighting = getenv("SIM_G3_TEST_CONFIG_LIGHTING") != nullptr;
        return true;
    }();
    (void)once;
    return &config;
}
} // extern "C"

namespace SIM::Remaster {
bool CaptureArmed() {
    static const bool armed = [] {
        const char *e = getenv("SIM_G3_TEST_CAPTURE");
        return e != nullptr && e[0] == '1';
    }();
    return armed;
}
int CurrentTag() { return CaptureArmed() ? 1 : 0; }
int TextureClass(unsigned int) { return 0; }
} // namespace SIM::Remaster

namespace SIM::Render::TexPack {
void SetPendingSource(const std::uint8_t *, std::size_t, const std::uint8_t *,
                      std::size_t, int, int, int, std::uint32_t) {}
} // namespace SIM::Render::TexPack

// Every draw the code under test submits, in order, with the state that
// went with it.
struct RecordedDraw {
    SIM::Render::G3DrawState state;
    std::vector<RenderVertex> verts;
    std::vector<float> fogColor, fogDepth, fogDensity;
};
static std::vector<RecordedDraw> gDraws;
static unsigned long long gTextures = 0;

namespace {

class RecordingBackend : public SIM::Render::Backend {
 public:
    const char *Name() const override { return "recording"; }
    void PreWindowCreate(int) override {}
    std::uint64_t WindowFlags() const override { return 0; }
    bool Init(SDL_Window *, const SIM::Render::InitParams &) override { return true; }
    void G3BeginFrame(const SIM::Render::G3FrameParams &) override {}
    void G3EndFrame() override {}
    void G3ClearTarget() override {}
    void G3Draw(const SIM::Render::G3DrawState &state, const RenderVertex *verts,
                std::size_t count) override {
        RecordedDraw draw;
        draw.state = state;
        draw.verts.assign(verts, verts + count);
        if (state.fogEnabled) {
            draw.fogColor.assign(state.fogColor, state.fogColor + 4);
            draw.fogDepth.assign(state.fogDepthBoundary, state.fogDepthBoundary + 32);
            draw.fogDensity.assign(state.fogDensity, state.fogDensity + 32);
        }
        // The fog pointers belong to the caller's draw call, so the copy
        // above is what the dump reads.
        draw.state.fogColor = draw.state.fogDepthBoundary = draw.state.fogDensity = nullptr;
        gDraws.push_back(std::move(draw));
    }
    SIM::Render::TextureHandle CreateTexture(int, int, const void *) override {
        return ++gTextures;
    }
    void UpdateTexture(SIM::Render::TextureHandle, int, int, const void *) override {}
    void DestroyTexture(SIM::Render::TextureHandle) override {}
    void SetInternalResolution(int) override {}
    void BeginCompositeFrame(const SIM::Render::FrameParams &) override {}
    bool RenderGpuLayers(const SIM::Render::G2GpuData &) override { return false; }
    void CompositeEngine(const SIM::Render::G2CompositeInput &) override {}
    void DrawHiResOverlay(const SIM::Render::HiResOverlayInput &) override {}
    void RenderPost(const SIM::Render::PostFXParams &) override {}
    void ApplyUpscaleFilter(int) override {}
    void Present() override {}
    void GetFrameSize(int *w, int *h) override { *w = 256; *h = 384; }
    bool ReadPixels(int, int, int, int, u8 *) override { return false; }
    void BeginCapture() override {}
    void EndCapture() override {}
    bool ReadCapture(int, u8 *) override { return false; }
    bool Read3DTarget(int, int, u8 *) override { return false; }
    void DrawVramDisplay(const u8 *, int, float, int, const RenderVertex *, int) override {}
    void ImGuiInit(SDL_Window *) override {}
    void ImGuiNewFrame() override {}
    void ImGuiRender(ImDrawData *) override {}
    void SetSwapInterval(int) override {}
    int GetSwapInterval() override { return 0; }
    void DebugMarker(const char *, int) override {}
};

int gFailures = 0;
int gChecks = 0;

void Check(bool ok, const std::string &what) {
    gChecks++;
    if (!ok) {
        gFailures++;
        fprintf(stderr, "FAIL %s\n", what.c_str());
    }
}

// A matrix a test can recognise again: the identity with a marker in
// the translation row.
MtxFx44 MarkedMatrix(fx32 marker) {
    MtxFx44 m = {};
    m.m[0][0] = m.m[1][1] = m.m[2][2] = m.m[3][3] = FX32_ONE;
    m.m[3][0] = marker;
    m.m[3][1] = marker * 2;
    return m;
}

bool SameMatrix(const MtxFx44 &a, const MtxFx44 &b) {
    return memcmp(&a, &b, sizeof(MtxFx44)) == 0;
}

void SetCurrent(GXMtxMode mode, const MtxFx44 &m) {
    GlobalState &g = GetGlobalState();
    g.SetMatrixMode(mode);
    if (mode == GX_MTXMODE_PROJECTION) g.SetProjectionMatrix(m);
    else if (mode == GX_MTXMODE_TEXTURE) g.SetTextureMatrix(m);
    else {
        g.SetPositionMatrix(m);
        // The vector matrix gets its own marker, so a test can tell
        // whether the paired stack moved with the position stack.
        MtxFx44 v = m;
        v.m[3][0] += 100000;
        g.SetVectorMatrix(v);
    }
}

MtxFx44 Current(GXMtxMode mode) {
    GlobalState &g = GetGlobalState();
    if (mode == GX_MTXMODE_PROJECTION) return g.GetProjectionMatrix();
    if (mode == GX_MTXMODE_TEXTURE) return g.GetTextureMatrix();
    return g.GetPositionMatrix();
}

void ResetState() {
    GetGlobalState().Init();
    GetGlobalState().SetMatrixMode(GX_MTXMODE_PROJECTION);
    s_reg_G3X_GXSTAT = 0;
    s_reg_G3X_DISP3DCNT = 0;
    s_reg_G3X_FOG_COLOR = 0;
    s_reg_G3X_FOG_OFFSET = 0;
    gDraws.clear();
}

// -------------------------------------------------------- matrix stacks

struct StackCase {
    GXMtxMode mode;
    const char *name;
    int pushCapacity; // how many pushes the stack holds
    int indexedSize;  // how many slots store/restore may name
};

void TestStack(const StackCase &c) {
    GlobalState &g = GetGlobalState();
    using Fault = GlobalState::MatrixStackFault;
    const std::string n = c.name;

    // Indexed slots: 0 and the last one work, the size and beyond
    // change nothing and don't fall back onto the last slot.
    ResetState();
    g.SetMatrixMode(c.mode);
    SetCurrent(c.mode, MarkedMatrix(111));
    g.StoreMatrix(0);
    SetCurrent(c.mode, MarkedMatrix(222));
    g.StoreMatrix((u8)(c.indexedSize - 1));
    SetCurrent(c.mode, MarkedMatrix(333));
    g.RestoreMatrix(0);
    // A one-slot stack's first and last slot are the same matrix.
    Check(SameMatrix(Current(c.mode), MarkedMatrix(c.indexedSize == 1 ? 222 : 111)),
          n + " restore 0");
    g.RestoreMatrix((u8)(c.indexedSize - 1));
    Check(SameMatrix(Current(c.mode), MarkedMatrix(222)), n + " restore last");
    for (int idx : {c.indexedSize, c.indexedSize + 1, 31, 255}) {
        if (idx < c.indexedSize) continue;
        SetCurrent(c.mode, MarkedMatrix(444));
        g.StoreMatrix((u8)idx);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(444)),
              n + " store " + std::to_string(idx) + " leaves current alone");
        g.RestoreMatrix((u8)idx);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(444)),
              n + " restore " + std::to_string(idx) + " is rejected, not aliased");
        g.RestoreMatrix((u8)(c.indexedSize - 1));
        Check(SameMatrix(Current(c.mode), MarkedMatrix(222)),
              n + " store " + std::to_string(idx) + " did not overwrite the last slot");
    }
    Check(g.MatrixStackFaultCount(c.mode, Fault::StoreIndex) > 0, n + " store faults counted");
    Check(g.MatrixStackFaultCount(c.mode, Fault::RestoreIndex) > 0, n + " restore faults counted");

    // Zero-pop at depth zero reloads slot 0. Shipped code does this
    // thousands of times a run, so the behaviour has to survive.
    ResetState();
    g.SetMatrixMode(c.mode);
    SetCurrent(c.mode, MarkedMatrix(555));
    g.StoreMatrix(0);
    SetCurrent(c.mode, MarkedMatrix(666));
    g.PopMatrix(0);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(555)), n + " zero-pop at depth 0 reloads slot 0");

    // Fill the stack, then a zero-pop. A stack whose pointer names a
    // real slot reloads it; one past the end reloads nothing instead
    // of reading past the array.
    ResetState();
    g.SetMatrixMode(c.mode);
    for (int i = 0; i < c.pushCapacity; i++) {
        SetCurrent(c.mode, MarkedMatrix(1000 + i));
        g.PushMatrix();
    }
    Check(g.MatrixStackFaultCount(c.mode, Fault::PushOverflow) == 0,
          n + " filling the stack is not a fault");
    if (c.indexedSize > c.pushCapacity) {
        SetCurrent(c.mode, MarkedMatrix(777));
        g.StoreMatrix((u8)c.pushCapacity);
        SetCurrent(c.mode, MarkedMatrix(888));
        g.PopMatrix(0);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(777)),
              n + " zero-pop at full push depth reloads the indexed slot it names");
    } else {
        SetCurrent(c.mode, MarkedMatrix(888));
        g.PopMatrix(0);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(888)),
              n + " zero-pop at full depth reloads nothing");
        Check(g.MatrixStackFaultCount(c.mode, Fault::ZeroPopOutOfRange) == 1,
              n + " zero-pop at full depth counted");
    }
    // Either way the whole stack still pops back in order.
    for (int i = c.pushCapacity - 1; i >= 0; i--) {
        g.PopMatrix(1);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(1000 + i)),
              n + " pop back to " + std::to_string(i));
    }

    // Pushes past the end, then balanced pops: the extra pairs spend
    // themselves, and the matrices the stack really holds are still
    // there underneath in order.
    ResetState();
    g.SetMatrixMode(c.mode);
    for (int i = 0; i < c.pushCapacity; i++) {
        SetCurrent(c.mode, MarkedMatrix(2000 + i));
        g.PushMatrix();
    }
    for (int i = 0; i < 3; i++) {
        SetCurrent(c.mode, MarkedMatrix(9000 + i));
        g.PushMatrix();
    }
    Check(g.MatrixStackFaultCount(c.mode, Fault::PushOverflow) == 3, n + " three overpushes counted");
    g.PopMatrix(0);
    Check(g.MatrixStackFaultCount(c.mode, Fault::ZeroPopOutOfRange) == 1,
          n + " zero-pop past the end counted");
    SetCurrent(c.mode, MarkedMatrix(9500));
    g.PopMatrix(1);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(9500)),
          n + " a rejected push's pop does not consume a valid parent");
    g.PopMatrix(2);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(9500)),
          n + " the remaining rejected pushes absorb their pops");
    for (int i = c.pushCapacity - 1; i >= 0; i--) {
        g.PopMatrix(1);
        Check(SameMatrix(Current(c.mode), MarkedMatrix(2000 + i)),
              n + " stack intact under the overpushes at " + std::to_string(i));
    }

    // One pop spanning rejected pushes and real depth lands on the
    // right slot.
    ResetState();
    g.SetMatrixMode(c.mode);
    for (int i = 0; i < c.pushCapacity; i++) {
        SetCurrent(c.mode, MarkedMatrix(3000 + i));
        g.PushMatrix();
    }
    g.PushMatrix();
    g.PushMatrix();
    g.PopMatrix(3); // two rejected, one real
    Check(SameMatrix(Current(c.mode), MarkedMatrix(3000 + c.pushCapacity - 1)),
          n + " pop spanning rejected and real depth");

    // Underflow keeps its old recovery: identity, pointer back at
    // zero, and the stack works again afterwards.
    ResetState();
    g.SetMatrixMode(c.mode);
    SetCurrent(c.mode, MarkedMatrix(4000));
    g.PushMatrix();
    SetCurrent(c.mode, MarkedMatrix(4001));
    g.PopMatrix(5);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(0)), n + " underflow recovers to identity");
    Check(g.MatrixStackFaultCount(c.mode, Fault::PopUnderflow) == 1, n + " underflow counted");
    SetCurrent(c.mode, MarkedMatrix(4002));
    g.PushMatrix();
    SetCurrent(c.mode, MarkedMatrix(4003));
    g.PopMatrix(1);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(4002)), n + " stack works after underflow");
    // A pop larger than rejected pushes plus real depth underflows too.
    for (int i = 0; i < c.pushCapacity + 2; i++) {
        SetCurrent(c.mode, MarkedMatrix(5000 + i));
        g.PushMatrix();
    }
    g.PopMatrix(255);
    Check(SameMatrix(Current(c.mode), MarkedMatrix(0)), n + " pop 255 underflows to identity");
}

int RunStack() {
    GlobalState &g = GetGlobalState();
    using Fault = GlobalState::MatrixStackFault;
    // Projection pushes one deep while slot 1 stays a real indexed
    // slot; position and vector share 31 slots; texture has one.
    TestStack({GX_MTXMODE_PROJECTION, "projection", 1, 2});
    TestStack({GX_MTXMODE_POSITION, "position", 31, 31});
    TestStack({GX_MTXMODE_POSITION_VECTOR, "position-vector", 31, 31});
    TestStack({GX_MTXMODE_TEXTURE, "texture", 1, 1});

    // The paired stacks move together, and the two position modes
    // share one pointer.
    ResetState();
    SetCurrent(GX_MTXMODE_POSITION, MarkedMatrix(10));
    g.PushMatrix();
    SetCurrent(GX_MTXMODE_POSITION_VECTOR, MarkedMatrix(20));
    g.PushMatrix();
    SetCurrent(GX_MTXMODE_POSITION_VECTOR, MarkedMatrix(30));
    g.SetMatrixMode(GX_MTXMODE_POSITION);
    g.PopMatrix(1);
    Check(SameMatrix(g.GetPositionMatrix(), MarkedMatrix(20)), "paired pop position");
    MtxFx44 v = MarkedMatrix(20);
    v.m[3][0] += 100000;
    Check(SameMatrix(g.GetVectorMatrix(), v), "paired pop vector");
    g.PopMatrix(1);
    Check(SameMatrix(g.GetPositionMatrix(), MarkedMatrix(10)), "shared pointer reaches the first push");

    // The sequence the G3D library runs to mix model nodes: save the
    // projection in slot 1, work in identity, restore it. Slot 0 of
    // the position stack holds a node matrix throughout, and has to
    // come back untouched.
    ResetState();
    SetCurrent(GX_MTXMODE_POSITION_VECTOR, MarkedMatrix(6000));
    g.StoreMatrix(0);
    SetCurrent(GX_MTXMODE_PROJECTION, MarkedMatrix(7000));
    g.StoreMatrix(0);
    SetCurrent(GX_MTXMODE_PROJECTION, MarkedMatrix(7001));
    g.StoreMatrix(1);
    g.IdentityMatrix();
    g.SetMatrixMode(GX_MTXMODE_POSITION_VECTOR);
    g.RestoreMatrix(0);
    Check(SameMatrix(g.GetPositionMatrix(), MarkedMatrix(6000)),
          "node mixing leaves position slot 0 alone");
    g.SetMatrixMode(GX_MTXMODE_PROJECTION);
    g.RestoreMatrix(1);
    Check(SameMatrix(g.GetProjectionMatrix(), MarkedMatrix(7001)), "node mixing restores projection slot 1");
    g.RestoreMatrix(0);
    Check(SameMatrix(g.GetProjectionMatrix(), MarkedMatrix(7000)), "projection slot 0 kept its own matrix");
    Check(g.MatrixStackFaultCount(GX_MTXMODE_PROJECTION, Fault::StoreIndex) == 0,
          "node mixing is not a fault");

    // A rejected pop still runs the clip update a pop always runs,
    // because the result registers are how the game reads the clip
    // matrix back.
    ResetState();
    SetCurrent(GX_MTXMODE_PROJECTION, MarkedMatrix(5000));
    SetCurrent(GX_MTXMODE_POSITION_VECTOR, MarkedMatrix(8000));
    for (int i = 0; i < 31; i++) g.PushMatrix();
    const MtxFx44 before = g.GetClipMatrix();
    s_reg_G3X_CLIPMTX_RESULT_12 = 0;
    g.PopMatrix(0); // rejected: the pointer names one past the end
    Check(SameMatrix(g.GetClipMatrix(), before), "rejected zero-pop keeps a consistent clip matrix");
    Check((fx32)s_reg_G3X_CLIPMTX_RESULT_12 == g.GetClipMatrix().m[3][0],
          "clip result registers are refreshed by a rejected pop");

    printf("stack: %d checks, %d failures\n", gChecks, gFailures);
    return gFailures ? 1 : 0;
}

// ------------------------------------------------------------ box test

bool RunBoxTest(s16 x, s16 y, s16 z, s16 w, s16 h, s16 d) {
    // The other status bits aren't the box test's to touch.
    s_reg_G3X_GXSTAT = 0x12345678;
    BoxTest(x, y, z, w, h, d);
    Check((s_reg_G3X_GXSTAT & ~2u) == (0x12345678u & ~2u), "box test leaves the other GXSTAT bits alone");
    return (s_reg_G3X_GXSTAT & 2u) != 0;
}

void SetClipMatrix(const MtxFx44 &m) {
    GlobalState &g = GetGlobalState();
    g.SetPositionMatrix(MarkedMatrix(0));
    g.SetProjectionMatrix(m);
}

MtxFx44 Identity() { return MarkedMatrix(0); }

// w is -z, and the near plane sits at z = -4096, so boxes closer than
// that, behind the camera, and crossing the plane all have somewhere
// to go.
MtxFx44 Perspective() {
    MtxFx44 m = Identity();
    m.m[2][2] = -FX32_ONE;
    m.m[3][2] = -8192;
    m.m[2][3] = -FX32_ONE;
    m.m[3][3] = 0;
    return m;
}

int RunBoxTests() {
    ResetState();
    SetClipMatrix(Identity()); // clip space is the box itself, w = 4096
    Check(RunBoxTest(-100, -100, -100, 200, 200, 200), "box inside");
    Check(RunBoxTest(0, 0, 0, 0, 0, 0), "zero-size box inside");
    Check(RunBoxTest(-16000, -16000, -16000, 32000, 32000, 32000), "box enclosing the frustum");

    const char *axes[] = {"x", "y", "z"};
    for (int axis = 0; axis < 3; axis++) {
        for (int side = -1; side <= 1; side += 2) {
            const std::string n = std::string(axes[axis]) + (side < 0 ? " low " : " high ");
            s16 lo[3] = {-100, -100, -100};
            s16 size[3] = {200, 200, 200};
            auto test = [&](int at, int extent) {
                lo[axis] = (s16)at;
                size[axis] = (s16)extent;
                return RunBoxTest(lo[0], lo[1], lo[2], size[0], size[1], size[2]);
            };
            if (side > 0) {
                Check(!test(5000, 200), n + "outside");
                Check(test(4000, 200), n + "straddling the plane");
                Check(test(4096, 200), n + "touching the plane from outside");
                Check(!test(4097, 200), n + "one unit past the plane");
                Check(test(4096, 0), n + "zero-size on the plane");
            } else {
                Check(!test(-5200, 200), n + "outside");
                Check(test(-4200, 200), n + "straddling the plane");
                Check(test(-4296, 200), n + "touching the plane from outside");
                Check(!test(-4297, 200), n + "one unit past the plane");
                Check(test(-4096, 0), n + "zero-size on the plane");
            }
        }
    }
    // One corner exactly on a frustum corner, the rest outside.
    Check(RunBoxTest(4096, 4096, -100, 500, 500, 200), "corner touching a frustum corner");
    Check(!RunBoxTest(4097, 4096, -100, 500, 500, 200), "corner one unit off in x");
    Check(RunBoxTest(4096, 4096, 4096, 500, 500, 500), "corner touching in all three axes");
    // Negative extents still describe the same eight corners.
    Check(RunBoxTest(100, 100, 100, -200, -200, -200), "negative extents inside");
    Check(!RunBoxTest(6000, 100, 100, -200, -200, -200), "negative extents outside");
    // The s16 extremes, with the far corner wrapping as it always has.
    Check(RunBoxTest(-32768, -100, -100, 100, 200, 200) == false, "s16 low extreme outside");
    Check(RunBoxTest(32600, -100, -100, 100, 200, 200) == false, "s16 high extreme outside");

    SetClipMatrix(Perspective());
    Check(RunBoxTest(-100, -100, -8192, 200, 200, 200), "perspective box in front");
    Check(!RunBoxTest(-100, -100, 4096, 200, 200, 200), "box behind the camera");
    Check(!RunBoxTest(-100, -100, 100, 200, 200, 200), "box just behind the camera");
    Check(!RunBoxTest(-100, -100, -2000, 200, 200, 200), "box closer than the near plane");
    Check(RunBoxTest(-100, -100, -4096, 200, 200, 0), "box exactly on the near plane");
    Check(RunBoxTest(-100, -100, -6000, 200, 200, 4000), "box crossing the near plane");
    Check(RunBoxTest(-100, -100, -8192, 200, 200, 16000),
          "box running from in front to behind the camera");
    Check(!RunBoxTest(20000, -100, -8192, 200, 200, 200), "perspective box off to the side");
    Check(RunBoxTest(-16000, -16000, -16000, 32000, 32000, 8000),
          "perspective box enclosing the view");

    // w at the ends of s32: negating it must not overflow.
    MtxFx44 m = Identity();
    m.m[3][3] = (fx32)0x80000000;
    SetClipMatrix(m);
    Check(!RunBoxTest(-100, -100, -100, 200, 200, 200), "w at s32 minimum");
    m.m[3][3] = 0x7fffffff;
    SetClipMatrix(m);
    Check(RunBoxTest(-100, -100, -100, 200, 200, 200), "w at s32 maximum");
    m.m[3][3] = 0;
    SetClipMatrix(m);
    Check(RunBoxTest(-100, -100, -100, 200, 200, 200), "w zero, box across the origin");
    Check(!RunBoxTest(100, -100, -100, 200, 200, 200), "w zero, box to one side");
    // A transform that collapses everything can't be judged, so the
    // box draws.
    SetClipMatrix(MtxFx44{});
    Check(RunBoxTest(5000, 5000, 5000, 200, 200, 200), "degenerate transform counts as visible");

    // Random boxes under sheared and perspective matrices, checked
    // two ways: an independently written conservative test has to
    // agree exactly, and an exact face clipper must never find a
    // visible face on a box the real test rejected.
    unsigned int rng = 12345;
    auto next = [&]() {
        rng = rng * 1664525u + 1013904223u;
        return (int)(rng >> 16);
    };
    auto between = [&](int lo, int hi) { return lo + next() % (hi - lo + 1); };
    int rejected = 0, accepted = 0, exactVisible = 0;
    for (int iter = 0; iter < 4000; iter++) {
        MtxFx44 mat = Identity();
        mat.m[0][1] = between(-4, 4) * 512;
        mat.m[1][0] = between(-4, 4) * 512;
        mat.m[2][0] = between(-4, 4) * 512;
        mat.m[2][1] = between(-4, 4) * 512;
        mat.m[3][0] = between(-4000, 4000);
        mat.m[3][1] = between(-4000, 4000);
        if (iter % 2) { // half the runs get a perspective w
            mat.m[2][2] = -FX32_ONE;
            mat.m[3][2] = -8192;
            mat.m[2][3] = -FX32_ONE;
            mat.m[3][3] = 0;
        }
        SetClipMatrix(mat);
        const s16 x = (s16)between(-14000, 8000), y = (s16)between(-14000, 8000);
        const s16 z = (s16)(iter % 2 ? between(-16000, 6000) : between(-14000, 8000));
        const s16 w = (s16)between(0, 9000), h = (s16)between(0, 9000), d = (s16)between(0, 9000);
        const bool got = RunBoxTest(x, y, z, w, h, d);

        // The same eight corners, transformed the same way.
        const s16 xs[2] = {x, (s16)(x + w)}, ys[2] = {y, (s16)(y + h)}, zs[2] = {z, (s16)(z + d)};
        double corner[8][4];
        for (int i = 0; i < 8; i++) {
            const fx32 in[4] = {xs[i & 1], ys[(i >> 1) & 1], zs[(i >> 2) & 1], FX32_ONE};
            for (int j = 0; j < 4; j++) {
                fx32 sum = 0;
                for (int k = 0; k < 4; k++) sum = sum + FX_Mul(in[k], mat.m[k][j]);
                corner[i][j] = sum;
            }
        }
        bool conservative = true;
        for (int comp = 0; comp < 3; comp++) {
            int below = 0, above = 0;
            for (int i = 0; i < 8; i++) {
                below += corner[i][comp] < -corner[i][3];
                above += corner[i][comp] > corner[i][3];
            }
            if (below == 8 || above == 8) conservative = false;
        }
        Check(got == conservative, "random box matches the conservative oracle");
        got ? accepted++ : rejected++;

        // Exact face clipping in double precision.
        static const int faces[6][4] = {{0,1,3,2},{4,5,7,6},{0,1,5,4},
                                        {2,3,7,6},{0,2,6,4},{1,3,7,5}};
        bool faceVisible = false;
        for (auto &face : faces) {
            std::vector<std::vector<double>> poly;
            for (int idx : face) poly.push_back({corner[idx][0], corner[idx][1],
                                                corner[idx][2], corner[idx][3]});
            for (int plane = 0; plane < 6 && !poly.empty(); plane++) {
                const int comp = plane / 2;
                const double sign = plane % 2 ? -1.0 : 1.0;
                auto dist = [&](const std::vector<double> &v) {
                    return v[3] + sign * v[comp];
                };
                std::vector<std::vector<double>> out;
                for (size_t i = 0; i < poly.size(); i++) {
                    const auto &a = poly[i];
                    const auto &b = poly[(i + 1) % poly.size()];
                    const double da = dist(a), db = dist(b);
                    if (da >= 0) out.push_back(a);
                    if ((da >= 0) != (db >= 0)) {
                        const double t = da / (da - db);
                        std::vector<double> v(4);
                        for (int k = 0; k < 4; k++) v[k] = a[k] + t * (b[k] - a[k]);
                        out.push_back(v);
                    }
                }
                poly = out;
            }
            if (!poly.empty()) faceVisible = true;
        }
        if (faceVisible) {
            exactVisible++;
            Check(got, "a box with an exactly visible face is never rejected");
        }
    }
    printf("boxtest random: %d accepted, %d rejected, %d with a visible face\n",
           accepted, rejected, exactVisible);
    Check(accepted > 200 && rejected > 200, "random boxes cover both answers");
    printf("boxtest: %d checks, %d failures\n", gChecks, gFailures);
    return gFailures ? 1 : 0;
}

// ------------------------------------------------------ command streams
//
// The same streams run through the direct decoder and through the
// ordinary dispatcher, and test_sim_g3.py compares the two dumps byte
// for byte. Anything the decoders could disagree about is in here:
// every vertex form at its signed limits, relative vertices carrying
// across lists and immediate commands, strips split across lists,
// matrix and material changes between vertices, texture-coordinate
// transforms, fog, transparency, box tests, and vertices the near
// plane clips.

struct ListOp {
    u8 op;
    std::vector<u32> words;
};

std::vector<u8> PackList(const std::vector<ListOp> &ops) {
    std::vector<u8> out;
    for (size_t i = 0; i < ops.size(); i += 4) {
        for (int j = 0; j < 4; j++) {
            out.push_back(i + j < ops.size() ? ops[i + j].op : (u8)G3OP_NOP);
        }
        for (int j = 0; j < 4 && i + j < ops.size(); j++) {
            for (u32 word : ops[i + j].words) {
                const size_t at = out.size();
                out.resize(at + 4);
                memcpy(out.data() + at, &word, 4);
            }
        }
    }
    return out;
}

void RunList(const std::vector<ListOp> &ops) {
    const std::vector<u8> bytes = PackList(ops);
    SIM_ProcessGXDisplayList((const u32 *)bytes.data(), (u32)bytes.size());
}

u32 Word16(int a, int b) { return (u32)(u16)a | ((u32)(u16)b << 16); }
ListOp Op(u8 op, std::vector<u32> words = {}) { return {op, std::move(words)}; }
ListOp Vtx16(int x, int y, int z, int pad = 0x5a5a) {
    return Op(G3OP_VTX_16, {Word16(x, y), Word16(z, pad)});
}
ListOp ColorOp(u32 c) { return Op(G3OP_COLOR, {c}); }
ListOp TexOp(int s, int t) { return Op(G3OP_TEXCOORD, {Word16(s, t)}); }
ListOp NormalOp(u32 lanes) { return Op(G3OP_NORMAL, {lanes}); }
ListOp BeginOp(int prim) { return Op(G3OP_BEGIN, {(u32)prim}); }
ListOp ModeOp(int mode) { return Op(G3OP_MTX_MODE, {(u32)mode}); }

std::vector<u32> MatrixWords(const MtxFx44 &m, int rows, int cols) {
    std::vector<u32> words;
    for (int i = 0; i < rows; i++)
        for (int j = 0; j < cols; j++) words.push_back((u32)m.m[i][j]);
    return words;
}

u32 FloatBits(float f) {
    u32 bits;
    memcpy(&bits, &f, 4);
    return bits;
}

void DumpState(const char *stage) {
    GlobalState &g = GetGlobalState();
    printf("stage %s draws=%zu\n", stage, gDraws.size());
    for (size_t i = 0; i < gDraws.size(); i++) {
        const RecordedDraw &d = gDraws[i];
        printf(" draw %zu tex=%llu wrap=%d/%d poly=%d cull=%d depth=%d,%d transp=%d "
               "fog=%d tag=%d mat=%d alpha=%d occl=%d verts=%zu\n",
               i, (unsigned long long)d.state.texture, (int)d.state.wrapS,
               (int)d.state.wrapT, d.state.polygonMode, (int)d.state.cull,
               (int)d.state.depthFunc, d.state.depthWrite, d.state.transparent,
               d.state.fogEnabled, d.state.drawTag, d.state.materialClass,
               d.state.alphaInt, d.state.allowOcclCutout, d.verts.size());
        for (float f : d.fogColor) printf("  fogc %08x\n", FloatBits(f));
        for (size_t k = 0; k < d.fogDepth.size(); k++)
            printf("  fogt %08x %08x\n", FloatBits(d.fogDepth[k]), FloatBits(d.fogDensity[k]));
        for (const RenderVertex &v : d.verts) {
            printf("  v %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\n",
                   FloatBits(v.x), FloatBits(v.y), FloatBits(v.z), FloatBits(v.w),
                   FloatBits(v.s), FloatBits(v.t), FloatBits(v.r), FloatBits(v.g),
                   FloatBits(v.b), FloatBits(v.a), FloatBits(v.vx), FloatBits(v.vy),
                   FloatBits(v.vz), FloatBits(v.invW));
        }
    }
    gDraws.clear();
    auto matrix = [](const char *name, const MtxFx44 &m) {
        printf(" %s", name);
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++) printf(" %d", m.m[i][j]);
        printf("\n");
    };
    matrix("proj", g.GetProjectionMatrix());
    matrix("pos", g.GetPositionMatrix());
    matrix("vec", g.GetVectorMatrix());
    matrix("tex", g.GetTextureMatrix());
    matrix("clip", g.GetClipMatrix());
    printf(" clipregs %d %d %d %d\n", (fx32)s_reg_G3X_CLIPMTX_RESULT_0,
           (fx32)s_reg_G3X_CLIPMTX_RESULT_5, (fx32)s_reg_G3X_CLIPMTX_RESULT_10,
           (fx32)s_reg_G3X_CLIPMTX_RESULT_15);
    printf(" mode=%d prim=%d index=%d ready=%d tri=%u quad=%u wbuf=%d swap=%d gxstat=%08x\n",
           (int)g.GetMatrixMode(), (int)g.GetPrimitiveType(),
           g.GetCurrentIndexInPolygon(), g.GetPolygonReady(),
           g.GetTriStripTriangleIndex(), g.GetQuadStripQuadIndex(),
           g.GetUseWBuffering(), g.GetSwapBuffersCalledThisFrame(),
           (u32)s_reg_G3X_GXSTAT);
    for (int i = 0; i < 4; i++) {
        const FixedPointVertex v = g.GetPolygonVertex(i);
        printf(" poly%d %d %d %d %d %08x %08x %08x %08x %08x %08x %d %d %d\n", i,
               v.x, v.y, v.z, v.w, FloatBits(v.s), FloatBits(v.t), FloatBits(v.r),
               FloatBits(v.g), FloatBits(v.b), FloatBits(v.a), v.vx, v.vy, v.vz);
    }
    auto rgb = [](const char *name, RGBBytes c) {
        printf(" %s %d %d %d\n", name, c.r, c.g, c.b);
    };
    rgb("vtxcolor", g.GetVertexColor());
    rgb("diffuse", g.GetDiffuseColor());
    rgb("ambient", g.GetAmbientColor());
    rgb("specular", g.GetSpecularColor());
    rgb("emission", g.GetEmissionColor());
    for (int i = 0; i < 4; i++) {
        const FloatVec3 v = g.GetLightVector(i);
        printf(" light%d %d %d %d %08x %08x %08x\n", i, g.GetLightColor(i).r,
               g.GetLightColor(i).g, g.GetLightColor(i).b, FloatBits(v.x),
               FloatBits(v.y), FloatBits(v.z));
    }
    DrawCall *dc = g.CurrentDrawCallPtr();
    const TexImageParam &tp = dc->TexImageParamRef();
    const PolygonAttr &at = dc->PolygonAttrRef();
    printf(" nextuv %08x %08x texparam %u %d %d %d %d %u %u %d %d %d pltt=%u\n",
           FloatBits(g.GetNextTexCoordS()), FloatBits(g.GetNextTexCoordT()),
           tp.textureOffset, tp.repeatS, tp.repeatT, tp.flipS, tp.flipT,
           tp.textureSSize, tp.textureTSize, tp.textureFormat, tp.color0,
           tp.texCordTransform, dc->GetTexPaletteBase());
    printf(" attr %d %d %d %d %d %d %d %d %08x %d %d pending=%zu\n", at.lightFlag,
           at.polygonMode, at.cullMode, at.translucentDepth, at.renderFar,
           at.singleDotDisp, at.depthTest, at.fogEnable, FloatBits(at.alpha),
           at.alphaInt, at.polygonId, dc->GetRenderVertsCount());
}


int RunStreams() {
    ResetState();
    GlobalState &g = GetGlobalState();
    g.SetVramTex(GX_VRAM_TEX_0_A);
    g.SetVramTexPalette(GX_VRAM_TEXPLTT_0_F);
    for (size_t i = 0; i < 8192; i++) {
        s_SIM_TEX_VRAM[i] = (uint8_t)(i * 37 + 11);
        s_SIM_TEX_PLTT[i % 4096] = (uint8_t)(i * 17 + 3);
    }

    MtxFx44 proj = Identity();
    proj.m[0][0] = proj.m[1][1] = proj.m[2][2] = 1024;
    MtxFx44 pos = Identity();
    pos.m[3][0] = 300;
    pos.m[3][1] = -200;
    pos.m[0][1] = 256;
    const u32 texParam = (3u << 20) | (2u << 23) | (3u << 26) | (1u << 16); // 64x32 PLTT16
    const u32 attrOpaque = 0xf | (31u << 16) | (0u << 6);
    RunList({
        ModeOp(GX_MTXMODE_PROJECTION), Op(G3OP_MTX_LOAD_4x4, MatrixWords(proj, 4, 4)),
        ModeOp(GX_MTXMODE_POSITION_VECTOR), Op(G3OP_MTX_LOAD_4x4, MatrixWords(pos, 4, 4)),
        Op(G3OP_TEXIMAGE_PARAM, {texParam}), Op(G3OP_TEXPLTT_BASE, {0}),
        Op(G3OP_POLYGON_ATTR, {attrOpaque}),
        Op(G3OP_DIF_AMB, {0x7fff7ff0u}), Op(G3OP_SPE_EMI, {0x12345678u & 0x7fff7fffu}),
        Op(G3OP_LIGHT_VECTOR, {(0x200u) | (0x1ffu << 10) | (0x3ffu << 20)}),
        Op(G3OP_LIGHT_VECTOR, {(0x100u) | (0x200u << 10) | (1u << 30)}),
        Op(G3OP_LIGHT_VECTOR, {(0x3ffu) | (0x3ffu << 10) | (0x200u << 20) | (2u << 30)}),
        Op(G3OP_LIGHT_VECTOR, {(0u) | (0x1ffu << 20) | (3u << 30)}),
        Op(G3OP_LIGHT_COLOR, {0x7fff}), Op(G3OP_LIGHT_COLOR, {0x4210 | (1u << 30)}),
        Op(G3OP_LIGHT_COLOR, {0x1234 | (2u << 30)}), Op(G3OP_LIGHT_COLOR, {0x7c00 | (3u << 30)}),
        Op(G3OP_VIEWPORT, {0x00c0f0ffu}), Op(G3OP_DUMMY_COMMAND), Op(0x99),
    });

    // Every vertex form, at the ends of s16 and across the diff wrap,
    // with colour, normals and texture coordinates between them.
    RunList({
        BeginOp(GX_BEGIN_TRIANGLES),
        ColorOp(0xabcdef12u), TexOp(-32768, 32767), Vtx16(32767, -32768, 0),
        Op(G3OP_VTX_DIFF, {0x1ffu | (0x200u << 10) | (0x3ffu << 20) | (2u << 30)}),
        TexOp(1600, -800), Op(G3OP_VTX_10, {0x3ffu | (0x200u << 10) | (0x1ffu << 20)}),
        NormalOp(0x200u | (0x1ffu << 10) | (0x3ffu << 20)),
        Op(G3OP_VTX_XY, {Word16(-4000, 4000)}), Op(G3OP_VTX_XZ, {Word16(4000, -2000)}),
        Op(G3OP_VTX_YZ, {Word16(-4000, 2000)}),
        NormalOp(0), Vtx16(0, 0, -16000), Vtx16(8000, 0, 0), Vtx16(0, 8000, 0),
        Op(G3OP_END),
    });
    // A relative vertex in the next list continues from the last one,
    // and so does an immediate command after that.
    RunList({BeginOp(GX_BEGIN_TRIANGLES),
             Op(G3OP_VTX_DIFF, {100u | (0x3ceu << 10)}),
             Op(G3OP_VTX_XY, {Word16(1000, 1000)}), Vtx16(-1000, 500, 0), Op(G3OP_END)});
    {
        draw_msg_t msg{};
        msg.type = DRAW_CMD_G3_VTXDIFF;
        msg.data.numU32 = 0x200u | (0x1ffu << 10);
        SIM_HandleG3Command(&msg); // starts a polygon on its own
    }
    RunList({Op(G3OP_VTX_YZ, {Word16(2000, 0)}), Vtx16(0, 0, 0), Op(G3OP_END)});
    g.FlushDrawCall();
    DumpState("forms");

    // All four primitives, strips split across lists and across a
    // material change, so the carry has to survive both.
    unsigned int rng = 999;
    auto next = [&]() {
        rng = rng * 1664525u + 1013904223u;
        return (int)(rng >> 16);
    };
    for (int prim = 0; prim < 4; prim++) {
        std::vector<ListOp> ops = {BeginOp(prim)};
        for (int i = 0; i < 37; i++) {
            if (i % 5 == 0) ops.push_back(ColorOp((u32)next()));
            if (i % 7 == 0) ops.push_back(NormalOp((u32)next() & 0x3fffffffu));
            if (i % 3 == 0) ops.push_back(TexOp(next() % 4000 - 2000, next() % 4000 - 2000));
            const int x = next() % 16000 - 8000, y = next() % 16000 - 8000;
            const int z = next() % 8000 - 2000;
            switch (i % 6) {
            case 0: ops.push_back(Vtx16(x, y, z, next())); break;
            case 1: ops.push_back(Op(G3OP_VTX_XY, {Word16(x, y)})); break;
            case 2: ops.push_back(Op(G3OP_VTX_XZ, {Word16(x, z)})); break;
            case 3: ops.push_back(Op(G3OP_VTX_YZ, {Word16(y, z)})); break;
            case 4:
                ops.push_back(Op(G3OP_VTX_DIFF,
                                 {(u32)(next() & 0x3ff) | ((u32)(next() & 0x3ff) << 10) |
                                  ((u32)(next() & 0x3ff) << 20)}));
                break;
            case 5:
                ops.push_back(Op(G3OP_VTX_10, {(u32)(next() & 0x3ff) |
                                               ((u32)(next() & 0x3ff) << 10) |
                                               ((u32)(next() & 0x3ff) << 20)}));
                break;
            }
            if (i == 18) {
                // Split the strip here: a new list, then a material
                // change, then the rest of the vertices.
                RunList(ops);
                ops.clear();
                RunList({Op(G3OP_DIF_AMB, {0x42104210u}), Op(G3OP_LIGHT_COLOR, {0x1234})});
            }
        }
        ops.push_back(Op(G3OP_END));
        RunList(ops);
        g.FlushDrawCall();
        DumpState(("primitive" + std::to_string(prim)).c_str());
    }

    // Matrix work between vertices, texture-coordinate transforms,
    // fog, a texture change that flushes, and transparency.
    s_reg_G3X_DISP3DCNT = (1 << 7) | (3 << 8);
    s_reg_G3X_FOG_COLOR = 0x1234 | (20u << 16);
    s_reg_G3X_FOG_OFFSET = 0x4000;
    for (int i = 0; i < 32; i++) SIM_FogTable[i] = (uint8_t)(i * 4);
    MtxFx44 tex = Identity();
    tex.m[0][0] = 2048; tex.m[1][1] = 8192; tex.m[3][0] = 100; tex.m[1][0] = 300;
    RunList({
        ModeOp(GX_MTXMODE_TEXTURE), Op(G3OP_MTX_LOAD_4x4, MatrixWords(tex, 4, 4)),
        ModeOp(GX_MTXMODE_POSITION_VECTOR),
        Op(G3OP_TEXIMAGE_PARAM, {texParam | (1u << 30)}),
        BeginOp(GX_BEGIN_QUADS), TexOp(1600, 800), Vtx16(-4000, -4000, 0),
        Op(G3OP_MTX_PUSH), Op(G3OP_MTX_TRANS, {1000, (u32)-500, 250}),
        Op(G3OP_MTX_SCALE, {2048, 8192, 4096}),
        TexOp(-1600, 2400), Vtx16(4000, -4000, 0),
        Op(G3OP_MTX_STORE, {5}), Op(G3OP_MTX_IDENTITY),
        Vtx16(4000, 4000, 0), Op(G3OP_MTX_RESTORE, {5}),
        Op(G3OP_MTX_POP, {1}), Vtx16(-4000, 4000, 0), Op(G3OP_END),
        Op(G3OP_BOX_TEST, {Word16(-100, -100), Word16(-100, 200), Word16(200, 200)}),
    });
    DumpState("matrices-and-fog");
    RunList({
        Op(G3OP_TEXIMAGE_PARAM, {(2u << 20) | (2u << 23) | (4u << 26) | (64u)}),
        Op(G3OP_TEXPLTT_BASE, {32}),
        Op(G3OP_POLYGON_ATTR, {0x3 | (16u << 16) | (2u << 6) | (1u << 15)}),
        BeginOp(GX_BEGIN_TRIANGLES), ColorOp(0x7fff),
        Vtx16(-8000, -8000, 0), Vtx16(8000, -8000, 0), Vtx16(0, 8000, 0),
        Op(G3OP_END), Op(G3OP_SWAP_BUFFERS, {2}),
    });
    g.FlushDrawCall();          // transparent: deferred, not drawn yet
    DumpState("transparent-pending");
    g.DrawTransparentItems();
    DumpState("transparent-drawn");

    // Perspective w, near-plane clipping, and a long mixed run.
    s_reg_G3X_DISP3DCNT = 0;
    RunList({
        ModeOp(GX_MTXMODE_PROJECTION),
        Op(G3OP_MTX_LOAD_4x4, MatrixWords(Perspective(), 4, 4)),
        ModeOp(GX_MTXMODE_POSITION_VECTOR), Op(G3OP_MTX_IDENTITY),
        Op(G3OP_POLYGON_ATTR, {attrOpaque}),
        BeginOp(GX_BEGIN_TRIANGLE_STRIP),
    });
    std::vector<ListOp> ops;
    for (int i = 0; i < 600; i++) {
        if (i % 4 == 0) ops.push_back(NormalOp((u32)next() & 0x3fffffffu));
        if (i % 4 == 1) ops.push_back(TexOp(next() % 8000 - 4000, next() % 8000 - 4000));
        if (i % 50 == 49) {
            ops.push_back(Op(G3OP_MTX_TRANS, {(u32)(next() % 200 - 100), 0, 0}));
            ops.push_back(Op(G3OP_DIF_AMB, {(u32)next() & 0x7fff7fffu}));
        }
        const int x = next() % 24000 - 12000, y = next() % 24000 - 12000;
        const int z = -(next() % 14000) + 2000; // some clipped, some behind
        if (i % 3 == 0) ops.push_back(Vtx16(x, y, z));
        else if (i % 3 == 1) ops.push_back(Op(G3OP_VTX_XY, {Word16(x, y)}));
        else ops.push_back(Op(G3OP_VTX_DIFF, {(u32)(next() & 0x3ff) |
                                              ((u32)(next() & 0x3ff) << 10) |
                                              ((u32)(next() & 0x3ff) << 20)}));
        if (ops.size() > 200) {
            RunList(ops);
            ops.clear();
        }
    }
    ops.push_back(Op(G3OP_END));
    RunList(ops);
    g.FlushDrawCall();
    DumpState("perspective");

    printf("STATS commands=%llu listOps=%llu fastListOps=%llu truncated=%llu\n",
           gG3Stats.commands, gG3Stats.listOps, gG3Stats.fastListOps,
           gG3Stats.truncatedLists);
    return gFailures ? 1 : 0;
}

// Truncated, unaligned and owned lists. Every prefix of a real list
// runs in its own exact-size allocation, so a read past the end is a
// sanitizer failure rather than a plausible answer.
int RunListBounds() {
    ResetState();
    GlobalState &g = GetGlobalState();
    const std::vector<ListOp> ops = {
        ModeOp(GX_MTXMODE_POSITION_VECTOR), Op(G3OP_MTX_IDENTITY),
        Op(G3OP_MTX_TRANS, {10, 20, 30}), BeginOp(GX_BEGIN_TRIANGLES),
        ColorOp(0x1234), TexOp(100, 200), NormalOp(0x12345), Vtx16(1000, 2000, 0),
        Op(G3OP_VTX_DIFF, {5u | (6u << 10)}), Op(G3OP_MTX_POP, {0}),
        Op(G3OP_BOX_TEST, {Word16(-1, -2), Word16(-3, 4), Word16(5, 6)}),
        Op(G3OP_END),
    };
    const std::vector<u8> bytes = PackList(ops);
    for (size_t len = 0; len <= bytes.size(); len++) {
        ResetState();
        u8 *exact = (u8 *)malloc(len ? len : 1);
        memcpy(exact, bytes.data(), len);
        SIM_ProcessGXDisplayList((const u32 *)exact, (u32)len);
        free(exact);
        g.FlushDrawCall();
    }
    // The same list at every alignment has to give the same state.
    std::string reference;
    for (int shift = 0; shift < 8; shift++) {
        ResetState();
        std::vector<u8> padded(shift + bytes.size(), 0xa5);
        memcpy(padded.data() + shift, bytes.data(), bytes.size());
        SIM_ProcessGXDisplayList((const u32 *)(padded.data() + shift), (u32)bytes.size());
        g.FlushDrawCall();
        char buf[256];
        snprintf(buf, sizeof(buf), "%zu %d %d %08x %d", gDraws.size(),
                 g.GetPositionMatrix().m[3][0], g.GetCurrentIndexInPolygon(),
                 (u32)s_reg_G3X_GXSTAT, g.GetPolygonVertex(0).x);
        if (shift == 0) reference = buf;
        Check(reference == buf, "unaligned list at shift " + std::to_string(shift));
    }
    // Ownership: a heap list without the caller-owned bit is freed
    // exactly once, truncated or not, and a caller-owned one isn't
    // touched. The sanitizer's leak and double-free checks are the
    // assertion here.
    for (size_t len : {bytes.size(), bytes.size() - 3, (size_t)5, (size_t)0}) {
        ResetState();
        draw_msg_t msg{};
        msg.type = DRAW_CMD_G3_CMD_LIST;
        msg.data.ptr = malloc(len ? len : 1);
        memcpy(msg.data.ptr, bytes.data(), len);
        msg.size = (u32)len;
        SIM_HandleG3Command(&msg);
    }
    {
        ResetState();
        draw_msg_t msg{};
        msg.type = DRAW_CMD_G3_CMD_LIST;
        msg.data.ptr = nullptr;
        msg.size = 16; // no list at all
        SIM_HandleG3Command(&msg);
        msg.size = 16 | 0x80000000u;
        SIM_HandleG3Command(&msg);
    }
    printf("listbounds: %d checks, %d failures, truncated=%llu\n", gChecks, gFailures,
           gG3Stats.truncatedLists);
    return gFailures ? 1 : 0;
}

// ------------------------------------------------------------- lighting

float ExpectedComponent(int lane, bool corrected) {
    if (corrected) {
        int value = lane & 0x3ff;
        if (value & 0x200) value -= 1024;
        return (float)value / 512.0f;
    }
    return (float)(u8)(lane & 0x3ff) / 511.0f;
}

int RunLighting() {
    ResetState();
    GlobalState &g = GetGlobalState();
    const char *env = getenv("SIM_CORRECTED_LIGHTING");
    const bool corrected = env ? (env[0] == '1' && env[1] == '\0')
                               : getenv("SIM_G3_TEST_CONFIG_LIGHTING") != nullptr;

    // Every lane value on every axis, with neighbours that would show
    // up if a lane bled into the next one, and all four light IDs.
    for (int axis = 0; axis < 3; axis++) {
        for (int lane = 0; lane < 1024; lane++) {
            int lanes[3] = {(lane * 7 + 1) & 0x3ff, (lane * 13 + 0x200) & 0x3ff,
                            (0x3ff - lane) & 0x3ff};
            lanes[axis] = lane;
            const int id = lane % 4;
            const u32 data = (u32)lanes[0] | ((u32)lanes[1] << 10) |
                             ((u32)lanes[2] << 20) | ((u32)id << 30);
            if (lane % 97 == 0) {
                RunList({Op(G3OP_LIGHT_VECTOR, {data})}); // through a list too
            } else {
                LightVector(data);
            }
            const FloatVec3 v = g.GetLightVector(id);
            const float got[3] = {v.x, v.y, v.z};
            for (int a = 0; a < 3; a++) {
                Check(FloatBits(got[a]) == FloatBits(ExpectedComponent(lanes[a], corrected)),
                      "light lane axis " + std::to_string(a) + " value " +
                          std::to_string(lanes[a]) + " id " + std::to_string(id));
            }
        }
    }
    // The values that tell the two readings apart.
    const struct { int lane; float corrected; } spots[] = {
        {0x000, 0.0f}, {0x100, 0.5f}, {0x1ff, 511.0f / 512.0f},
        {0x200, -1.0f}, {0x300, -0.5f}, {0x3ff, -1.0f / 512.0f},
    };
    for (auto &spot : spots) {
        LightVector((u32)spot.lane | (1u << 30));
        const float want = corrected ? spot.corrected
                                     : ExpectedComponent(spot.lane, false);
        Check(FloatBits(g.GetLightVector(1).x) == FloatBits(want),
              "spot lane " + std::to_string(spot.lane));
    }

    // Normals through the shading itself: one white light along -x,
    // diffuse only, so the vertex colour is the diffuse level. Every
    // x lane runs, half of them through a display list.
    g.SetVectorMatrix(Identity());
    g.SetDiffuseColor(RGBBytes{{255, 255, 255}});
    g.SetAmbientColor(RGBBytes{{0, 0, 0}});
    g.SetSpecularColor(RGBBytes{{0, 0, 0}});
    g.SetEmissionColor(RGBBytes{{0, 0, 0}});
    g.SetLightColor(0, RGBBytes{{255, 255, 255}});
    FloatVec3 light = {};
    light.x = -1.0f;
    g.SetLightVector(0, light);
    PolygonAttr attr = g.CurrentDrawCallPtr()->PolygonAttrRef();
    attr.lightFlag = 1;
    g.CurrentDrawCallPtr()->SetPolygonAttr(attr);
    for (int lane = 0; lane < 1024; lane++) {
        if (lane % 2) RunList({NormalOp((u32)lane)});
        else Normal((u32)lane);
        float level = ExpectedComponent(lane, corrected); // -(-1 * nx)
        if (level < 0.0f) level = 0.0f;
        if (level > 1.0f) level = 1.0f;
        const u8 want = (u8)(level * 255.0f);
        Check(g.GetVertexColor().r == want && g.GetVertexColor().g == want,
              "normal lane " + std::to_string(lane));
    }
    // Aligned and opposed pairs on each axis.
    for (int axis = 0; axis < 3; axis++) {
        FloatVec3 dir = {};
        (axis == 0 ? dir.x : axis == 1 ? dir.y : dir.z) = -1.0f;
        g.SetLightVector(0, dir);
        Normal(0x1ffu << (axis * 10)); // nearly +1, facing the light
        const int facing = g.GetVertexColor().r;
        Normal(0x200u << (axis * 10)); // -1 corrected, 0 legacy
        const int away = g.GetVertexColor().r;
        if (corrected) {
            Check(facing > 250 && away == 0,
                  "opposed and aligned on axis " + std::to_string(axis));
        } else {
            Check(facing == (u8)((255.0f / 511.0f) * 255.0f) && away == 0,
                  "legacy axis " + std::to_string(axis));
        }
    }
    printf("lighting corrected=%d: %d checks, %d failures\n", corrected, gChecks, gFailures);
    return gFailures ? 1 : 0;
}

// --------------------------------------------------------- every opcode
//
// test_sim_g3.py reads the opcodes and their word counts out of
// include/nitro/gx/g3.h and passes them in a file, so this case can't
// agree with a wrong size table by copying it. Each command runs
// followed by a marker colour, which only lands if the decoder
// consumed exactly the words the header promises, and then every
// cut-short length of the same list has to register as truncated
// without dispatching the marker. Commands with no effect here still
// have words in the list, and those are the ones this catches.

std::vector<u32> SafeParams(int op, int words) {
    std::vector<u32> out(words, 0);
    MtxFx44 identity = Identity();
    switch (op) {
    case G3OP_MTX_MODE: out = {GX_MTXMODE_POSITION_VECTOR}; break;
    case G3OP_MTX_LOAD_4x4:
    case G3OP_MTX_MULT_4x4: out = MatrixWords(identity, 4, 4); break;
    case G3OP_MTX_LOAD_4x3:
    case G3OP_MTX_MULT_4x3: out = MatrixWords(identity, 4, 3); break;
    case G3OP_MTX_MULT_3x3: out = MatrixWords(identity, 3, 3); break;
    case G3OP_MTX_SCALE: out = {FX32_ONE, FX32_ONE, FX32_ONE}; break;
    case G3OP_MTX_TRANS: out = {1, 2, 3}; break;
    case G3OP_COLOR: out = {0x001f}; break; // red, so the marker shows
    case G3OP_POLYGON_ATTR: out = {31u << 16}; break;
    case G3OP_SWAP_BUFFERS: out = {2}; break;
    case G3OP_SHININESS:
        for (int i = 0; i < words; i++) out[i] = 0x11111111u * (u32)(i + 1);
        break;
    case G3OP_POS_TEST: out = {0x001f, 0x2222}; break;
    case G3OP_VEC_TEST: out = {0x001f}; break; // red if it's read as a colour
    default: break;
    }
    out.resize(words, 0);
    return out;
}

void ResetForList() {
    ResetState();
    GetGlobalState().SetVramTex(GX_VRAM_TEX_NONE);
    GetGlobalState().SetVramTexPalette(GX_VRAM_TEXPLTT_NONE);
    GetGlobalState().SetVertexColor(RGBBytes{{0, 0, 0}});
    gG3Stats = G3Stats{};
    gG3Stats.initialized = true;
    gG3Stats.enabled = true;
}

int RunOpcodes(const char *path) {
    FILE *file = fopen(path, "r");
    if (!file) {
        fprintf(stderr, "opcodes: can't read %s\n", path);
        return 2;
    }
    char name[64];
    int op, words, commands = 0;
    while (fscanf(file, "%63s %d %d", name, &op, &words) == 3) {
        commands++;
        const std::vector<u8> bytes = PackList({
            Op((u8)op, SafeParams(op, words)),
            ColorOp(0x7c00), // the marker: blue
            Op(G3OP_NOP), Op(G3OP_NOP),
        });
        Check((int)bytes.size() == 4 + words * 4 + 4,
              std::string(name) + " packed size");
        ResetForList();
        SIM_ProcessGXDisplayList((const u32 *)bytes.data(), (u32)bytes.size());
        const RGBBytes color = GetGlobalState().GetVertexColor();
        Check(color.r == 0 && color.g == 0 && color.b == 255,
              std::string(name) + " leaves the cursor on the marker");
        Check(gG3Stats.listOps == 4 && gG3Stats.truncatedLists == 0,
              std::string(name) + " decodes as four ops, not truncated");
        for (size_t len = 0; len < bytes.size(); len++) {
            ResetForList();
            u8 *exact = (u8 *)malloc(len ? len : 1);
            memcpy(exact, bytes.data(), len);
            SIM_ProcessGXDisplayList((const u32 *)exact, (u32)len);
            free(exact);
            const RGBBytes cut = GetGlobalState().GetVertexColor();
            Check(gG3Stats.truncatedLists == (len == 0 ? 0u : 1u),
                  std::string(name) + " at " + std::to_string(len) + " bytes");
            Check(!(cut.r == 0 && cut.g == 0 && cut.b == 255),
                  std::string(name) + " marker doesn't run at " +
                      std::to_string(len) + " bytes");
        }
    }
    fclose(file);

    // The swap word has to be this command's own. A leading swap has
    // nothing before it, and a hot op before one leaves a word with
    // the opposite depth bit where the old conversion used to look.
    for (int swap : {0, 1, 2, 3}) {
        ResetForList();
        RunList({Op(G3OP_SWAP_BUFFERS, {(u32)swap})});
        Check(GetGlobalState().GetUseWBuffering() == ((swap & 2) != 0) &&
                  GetGlobalState().GetSwapBuffersCalledThisFrame(),
              "leading swap " + std::to_string(swap));
        ResetForList();
        RunList({ModeOp(0), ColorOp((swap & 2) ? 0 : 2),
                 Op(G3OP_SWAP_BUFFERS, {(u32)swap}), Op(G3OP_NOP)});
        Check(GetGlobalState().GetUseWBuffering() == ((swap & 2) != 0),
              "swap " + std::to_string(swap) + " after a hot op with the opposite bit");
        ResetForList();
        RunList({BeginOp(0), Vtx16(2, 0, 0), Op(G3OP_SWAP_BUFFERS, {(u32)swap})});
        Check(GetGlobalState().GetUseWBuffering() == ((swap & 2) != 0),
              "swap " + std::to_string(swap) + " after a vertex");
    }
    // Astra's exact reproductions.
    ResetForList();
    {
        const u32 list[] = {0x00502010u, 0, 2, 2};
        SIM_ProcessGXDisplayList(list, sizeof(list));
    }
    Check(GetGlobalState().GetUseWBuffering(), "reviewed swap list selects W buffering");
    ResetForList();
    {
        const u32 list[] = {0x00002072u, 0x001f, 0x7c00};
        SIM_ProcessGXDisplayList(list, sizeof(list));
    }
    const RGBBytes color = GetGlobalState().GetVertexColor();
    Check(color.b == 255 && color.r == 0 && gG3Stats.listOps == 4,
          "reviewed vector-test list reaches the blue marker in four ops");
    printf("opcodes: %d commands, %d checks, %d failures\n", commands, gChecks, gFailures);
    return gFailures ? 1 : 0;
}

} // namespace

namespace SIM::Render::detail {
Backend *gBackend = nullptr;
}

int main(int argc, char **argv) {
    static RecordingBackend backend;
    SIM::Render::detail::gBackend = &backend;
    GetGlobalState().Init();
    const std::string what = argc > 1 ? argv[1] : "stack";
    if (what == "stack") return RunStack();
    if (what == "boxtest") return RunBoxTests();
    if (what == "dump") return RunStreams();
    if (what == "listbounds") return RunListBounds();
    if (what == "lighting") return RunLighting();
    if (what == "opcodes" && argc > 2) return RunOpcodes(argv[2]);
    fprintf(stderr, "unknown test %s\n", what.c_str());
    return 2;
}
