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
//   sim_g3_harness stack    matrix stack bounds
//   sim_g3_harness dump     prints the recorded draws and final state
//                           for the command streams in RunStreams
//
// The mode a run uses comes from the environment, exactly as it does in
// the game: SIM_G3_FAST_DL, SIM_CORRECTED_LIGHTING and, for the harness
// only, SIM_G3_TEST_CAPTURE.

#include <simulator/sim_g3_CommandHandler.hpp>
#include <simulator/sim_g3_GlobalState.hpp>
#include <simulator/sim_render_backend.hpp>
#include <simulator/drawmsg.h>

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
    fprintf(stderr, "unknown test %s\n", what.c_str());
    return 2;
}
