// Wide battle overlay. The simulator's background draw list runs after
// the 3D scene, under the system UI, including headless GPU captures.
#define IMGUI_DEFINE_MATH_OPERATORS
#include <simulator/imgui/imgui.hpp>
#include "../../subprojects/libntr/libraries/sim/include/imgui_internal.h"
#include "port/mega_cinematic.h"

#include <algorithm>
#include <cmath>

namespace {
constexpr float tau = 6.2831853f;
using V = ImVec2;
struct Shot {
    int time, x, y, top, ground, sourceX, sourceY;
};
Shot shot;
ImGuiID hookId;

float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
float sat(float t) { return clampf(t, 0.0f, 1.0f); }
float ramp(float t, float a, float b)
{
    float u = sat((t - a) / (b - a));
    return u * u * (3 - 2 * u);
}
V polar(float angle, float radius)
{
    return V(cosf(angle), sinf(angle)) * radius;
}
ImU32 ink(unsigned rgb, float a = 1)
{
    return IM_COL32(rgb >> 16, (rgb >> 8) & 255, rgb & 255, int(255 * sat(a)));
}

// Smooth radial falloff, one shared center and a transparent rim.
void glow(ImDrawList *d, V p, float r, unsigned rgb, float alpha)
{
    if (r < 1 || alpha <= 0) return;
    constexpr int n = 32;
    const ImVec2 uv = d->_Data->TexUvWhitePixel;
    d->PrimReserve(3 * n, n + 1);
    const unsigned base = d->_VtxCurrentIdx;
    d->PrimWriteVtx(p, uv, ink(rgb, alpha));
    for (int i = 0; i < n; ++i) {
        d->PrimWriteVtx(p + polar(i * tau / n, r), uv, ink(rgb, 0));
        d->PrimWriteIdx(base);
        d->PrimWriteIdx(base + i + 1);
        d->PrimWriteIdx(base + (i + 1) % n + 1);
    }
}

void glint(ImDrawList *d, V p, float size, float alpha)
{
    if (size < 1 || alpha <= 0) return;
    glow(d, p, size * 1.3f, 0xff86ee, alpha * 0.85f);
    for (int i = 0; i < 4; i++) {
        V v = polar(i * tau / 4, size);
        V w = V(v.y, -v.x) * 0.095f;
        d->AddTriangleFilled(p - w, p + v, p + w, ink(0xfffcff, alpha));
    }
}

void backdrop(ImDrawList *d, V c, V ground, float s, float t)
{
    float alpha = ramp(t, -12, 34);
    float wipe = ramp(t, 259, 277);
    if (alpha <= 0 || wipe >= 1) return;
    // A soft pool of light leaves the subject in color. As the effect
    // clears, the inner edge travels down to the feet and expands.
    const float r = wipe * 320 * s;
    V center = c + (ground - c) * ramp(t, 251, 259);
    float cover = ramp(t, 39, 76) * (1 - ramp(t, 127, 144));
    float inner = (0.04f + cover * 0.77f) * (1 - ramp(t, 250, 259));
    const float widths[] = { 0, 41, 84, 122, 430 };
    const float opacity[] = { inner, inner, 0.65f, 0.86f, 0.95f };
    constexpr int count = 80;
    const V uv = d->_Data->TexUvWhitePixel;
    d->PrimReserve(6*4*count, 5*count);
    unsigned base = d->_VtxCurrentIdx;
    for (int j = 0; j < 5; ++j) {
        float rad = r + widths[j]*s*(j == 4 ? 1.0f : 1 - ramp(t, 250, 259)*0.98f);
        for (int i = 0; i < count; ++i) {
            d->PrimWriteVtx(center + polar(tau*i/count, rad), uv, ink(0x650d37, opacity[j]*alpha));
            if (j == 0) continue;
            unsigned a = base + (j-1)*count + i, b = base + (j-1)*count + (i+1)%count;
            d->PrimWriteIdx(a); d->PrimWriteIdx(a+count); d->PrimWriteIdx(b);
            d->PrimWriteIdx(b); d->PrimWriteIdx(a+count); d->PrimWriteIdx(b+count);
        }
    }
    if (wipe > 0) d->AddCircle(ground, r, ink(0xffeaf4, 0.85f), count, s * 2);
    float rays = alpha * (1 - ramp(t, 245, 260));
    for (int i = 0; i < 42 && rays > 0; ++i) {
        float a = i * 2.4f + t * 0.0015f;
        float w = 0.006f + 0.025f * (i % 5) / 4;
        float pulse = 0.5f + 0.5f * sinf(i * 8 + t * 0.11f);
        V origin = c + polar(a, (46 + 48 * pulse) * s);
        d->AddTriangleFilled(origin, c + polar(a - w, 330*s), c + polar(a + w, 330*s),
            ink(0xff88b9, rays * (0.05f + 0.17f * pulse)));
    }
    for (int i = 0; i < 30; ++i) {
        float u = fmodf((t + 20 + i * 43) / 81, 1.0f);
        glint(d, c + polar(i * 2.4f, (52 + u * 104)*s), (2 + i % 4)*s, rays * sinf(tau * u * 0.5f));
    }
}

// Thick tapered lines need round joins at the scale of the charge vortex.
void stroke(ImDrawList *d, V prev, V p, ImU32 color, float width)
{
    d->AddLine(prev, p, color, width);
    if (width > 3) d->AddCircleFilled(p, width*0.5f, color, 10);
}

void charge(ImDrawList *d, V c, V source, float s, float r, float t)
{
    if (t < 0 || t > 135) return;
    float pulse = 1 - ramp(t, 12, 44);
    glint(d, c, (15 + 15 * pulse)*s, pulse);
    glint(d, source, 10*s, pulse);
    constexpr unsigned hues[] = { 0xff69bc, 0x92dbff, 0xe1a2ff };
    for (int i = 0; i < 3; ++i) {
        float head = (t - 4 - i*3) / 27;
        if (head <= 0 || head >= 2) continue;
        V last = source;
        for (int j = 1; j <= 36; j++) {
            float u = j / 36.0f;
            V p = source + (c - source) * u;
            p.y += sinf(u * tau * 0.5f) * (i - 1) * 24 * s + 7*s*sinf(u * tau);
            float a = ramp(head - u, 0, 0.12f) * (1 - ramp(head - u, 0.55f, 1));
            d->AddLine(last, p, ink(hues[i], a * 0.72f), 4*s);
            d->AddLine(last, p, ink(0xffeeff, a), 1.25f*s);
            last = p;
        }
    }
    float grow = ramp(t, 29, 66);
    if (grow <= 0) return;
    glow(d, c, r * (grow + 0.42f), 0xef3dce, 0.85f);
    if (t < 75) {
        d->AddCircleFilled(c, r * grow, ink(0x270b4f), 72);
        for (int layer = 0; layer < 2; ++layer) {
          for (int i = 0; i < 3; ++i) {
            V prev = c;
            for (int j = 1; j <= 55; j++) {
                float u = j / 55.0f;
                V p = c + polar(t * 0.16f + i * tau/3 - 5*u, r * grow * u * 0.91f);
                float width = (0.08f + 0.32f*u) * (1 - ramp(u, 0.76f, 1));
                stroke(d, prev, p, ink(layer ? 0xffefff : hues[i]), r * grow * width * (layer ? 0.4f : 1));
                prev = p;
            }
          }
        }
    }
}

// A continuous shell built from the same fractured panels that fly apart.
// Irregular interior seams converge on an off-center impact point.
void shell(ImDrawList *d, V c, float s, float r, float t)
{
    if (t < 62 || t >= 164) return;
    const float split = sat((t - 133) / 29);
    const float crack = ramp(t, 87, 132);
    const float alpha = ramp(t, 62, 68) * (1 - ramp(split, 0.56f, 1));
    if (split == 0) d->AddCircleFilled(c, r, ink(0xfff8ff, alpha), 96);
    constexpr float angles[] = { 0, 0.71f, 1.64f, 2.5f, 3.06f, 4.18f, 4.89f, 5.49f, tau };
    constexpr unsigned shellColor[] = { 0xe3a5bc, 0xca8eab, 0xe1b1c3, 0xf4cbcc,
                                        0xffe6db, 0xffefe1, 0xffdcda, 0xf5bfc7 };
    for (int i = 0; i < 8; ++i) {
        float a = angles[i], b = angles[i+1], mid = (a+b)/2;
        float spin = (i%2 ? 1 : -1) * split * (1.3f + i%3);
        V pivot = polar(mid, 0.62f);
        V offset = polar(mid, split * (2.2f + (i%4) * 0.31f)) + V(0, split * split * 1.1f);
        auto at = [&](V q) {
            V v = q - pivot;
            V spun = V(v.x*cosf(spin) - v.y*sinf(spin), v.x*sinf(spin) + v.y*cosf(spin));
            return c + (pivot + offset + spun * (1 - split * 0.40f)) * r;
        };
        auto seam = [&](int n) { return at(polar(angles[n] + (n%2 ? 0.21f : -0.18f), 0.54f)); };
        V p[14];
        p[0] = at(V(-0.18f, -0.11f));
        p[1] = seam(i);
        for (int j = 0; j <= 10; j++) p[2+j] = at(polar(a+(b-a)*j/10, 1));
        p[13] = seam(i+1);
        d->AddConcavePolyFilled(p, 14, ink(shellColor[i], alpha * ramp(t, 68, 79)));
        if (split > 0) {
            V edge = V(1.6f, 3.5f)*s;
            d->AddQuadFilled(p[0], p[1], p[1]+edge, p[0]+edge, ink(0xff69c9, alpha));
        }
        d->AddPolyline(p + 2, 11, ink(0x50204b, alpha), 1.65f*s);
        float open = ramp(crack, 0.105f * (i%6), 0.93f);
        if (open > 0) {
            d->AddPolyline(p, 3, ink(0x441436, open * alpha), s * (0.7f + 3*open));
            d->AddPolyline(p, 3, ink(0xfff7fe, open * alpha), s * 1.8f * open);
        }
    }
    if (split == 0) {
        d->AddEllipseFilled(c + V(-0.38f,-0.58f)*r, V(0.20f,0.10f)*r, ink(0xffffff, alpha*0.75f), -0.65f);
        d->AddCircle(c, r*1.02f, ink(0xff97d4, alpha), 96, 1.1f*s);
    }
}

void orbit(ImDrawList *d, V c, float r, float t)
{
    float strength = ramp(t, 24, 49) * (1 - ramp(t, 110, 133));
    if (strength <= 0) return;
    for (int i = 0; i < 3; i++) {
        float tilt = i * 1.05f + t * 0.012f;
        V axis = polar(tilt, r * 1.15f);
        V up(-axis.y, axis.x);
        V prev;
        for (int j = 0; j <= 40; j++) {
            float u = j / 40.0f;
            float a = (t * 0.112f - u*4.6f) * (i == 1 ? -1 : 1);
            V p = c + axis*cosf(a) + up*(0.41f*sinf(a));
            if (j && (sinf(a) > 0 || (p-c).x*(p-c).x + (p-c).y*(p-c).y > r*r)) {
                stroke(d, prev, p, ink(i == 1 ? 0xd3249b : 0x6824c6, strength), r * 0.094f * (1-u));
                d->AddLine(prev, p, ink(0xffeaff, strength), r * 0.044f * (1-u));
            }
            prev = p;
        }
    }
}

void groundAura(ImDrawList *d, V p, float s, float r, float t)
{
    float a = ramp(t, 30, 65) * (1 - ramp(t, 132, 157));
    if (a <= 0) return;
    for (int j = 0; j < 3; ++j) {
        float u = fmodf((t+10*j)/30,1.0f);
        V radius = V(r*1.34f, 15*s)*(0.66f+0.43f*u);
        d->AddEllipseFilled(p, radius, ink(0xfa2484,0.35f*a*(1-u)));
        d->AddEllipse(p, radius, ink(0xff8fcc, a*(1-u)), 0, 64, s*1.6f);
    }
    for (int i = 0; i < 54; ++i) {
        float u = fmodf((t+i*13)/37,1.0f);
        float angle = i*2.4f + t*0.019f;
        V q = p + V(cosf(angle)*r*1.16f, sinf(angle)*13*s);
        float h = s * (22 + i%5 * 6) * u;
        V tip = q + V(sinf(angle+u*4)*8*s, -h);
        d->AddTriangleFilled(q-V(5*s,0),tip,q+V(5*s,0),ink(0xff328e,a*(1-u)));
        glint(d, tip, s*2, a*(1-u));
    }
}

void impact(ImDrawList *d, V c, float s, float t)
{
    float age = t - 133;
    if (age < 0 || age > 55) return;
    float u = age / 55;
    for (int i = 0; i < 38; ++i) {
        float a = i * 2.4f;
        float dist = 20 + (150 + 18 * (i % 7)) * (2*u-u*u);
        V p = c + polar(a, dist*s) + V(0, 95*u*u*s);
        float length = (1-u) * (2 + i%6) * s;
        d->AddTriangleFilled(p + polar(a, length*1.8f), p + polar(a+2, length*0.52f),
            p + polar(a-2, length), ink(i%2 ? 0xffafd9 : 0xfff4e2, 1-u));
    }
    if (age < 17) {
        float fade = 1 - ramp(age, 0, 17);
        glow(d, c, 184*s, 0xffecfe, fade);
        d->AddCircle(c, (32 + age*9)*s, ink(0xffddff, fade), 72, 3*s);
        d->AddRectFilled(d->GetClipRectMin(), d->GetClipRectMax(), ink(0xfff5fc, 0.72f * (1-ramp(age, 0, 6))));
    }
}

// One bit per texel from the project's 32x32 SPA emblem (symbol_sample
// in tools/mega_evolution/make_mega_evolution_spa.py). The moving spectrum
// is shaded independently of the geometry.
void emblem(ImDrawList *d, V p, float s, float t)
{
    static constexpr unsigned mask[] = {
        0x70000,0x7c000,0x7f000,0x7fc00,0x3fe00,0x39f80,0x387c0,0x38fc0,
        0x7bfe0,0xffce0,0x1ff0f0,0x3f80f0,0x7e03f0,0xf00ff0,0x1e07fe0,0x3c3ffe0,
        0x7fff1c0,0x7ff83c0,0xffe0f80,0xfe01f00,0xf00fe00,0xf07f800,0xf7ff000,0x7ffe000,
        0x7fbc000,0x3e38000,0x1fb8000,0xff0000,0x7f8000,0x3f8000,0xf8000,0
    };
    if (t < 199 || t >= 261) return;
    float alpha = ramp(t, 199, 204) * (1 - ramp(t, 251, 261));
    float flare = 1 - ramp(t, 202, 214);
    glow(d, p, s*(46 + 24*flare), 0xff86f3, alpha);
    for (int i = 0; i < 18; ++i) {
        float a = i*tau/18 + t*0.021f;
        d->AddTriangleFilled(p + polar(a-0.31f, 14*s), p + polar(a+0.31f, 14*s),
            p + polar(a,(i%2 ? 22 : 30)*s), ink(0xfffafe, alpha*0.94f));
    }
    d->AddCircleFilled(p, 17*s, ink(0xfffeff, alpha), 40);
    float pixel = s * (0.94f + flare*0.28f);
    for (int y = 0; y < 31; ++y) {
        for (int x = 1; x < 31; ++x) {
            if (!(mask[y] & (1u<<x))) continue;
            V q = p + V(x-16.0f, y-15.5f)*pixel;
            float hue = fmodf((x + 0.46f*y)*0.023f + 0.008f*(t-199), 1.0f);
            float red, green, blue;
            ImGui::ColorConvertHSVtoRGB(hue, 0.82f, 1, red, green, blue);
            unsigned rgb = IM_COL32(int(red*255),int(green*255),int(blue*255),int(alpha*255));
            bool edge = y == 0 || !(mask[y-1] & mask[y+1] & (mask[y]<<1) & (mask[y]>>1) & (1u<<x));
            d->AddRectFilled(q, q + V(pixel+0.5f,pixel+0.5f), edge ? ink(0x27143b,alpha) : rgb);
        }
    }
    glint(d, p, s*44, alpha * flare);
}

void render(ImGuiContext *, ImGuiContextHook *)
{
    float t = float(shot.time);
    if (t < -12 || t >= 277) return;
    ImDrawList *d = ImGui::GetBackgroundDrawList();
    V screen = ImGui::GetIO().DisplaySize;
    float s = std::min(screen.y/192, screen.x*9/16/192);
    if (s <= 0) return;
    V size(192*s*16/9, 192*s);
    V origin = (screen-size)*0.5f;
    auto project = [&](int x, int y) { return origin + V(x*size.x/256, y*s); };
    V c = project(shot.x, shot.y);
    float r = clampf((shot.y - shot.top)*1.19f, 53.0f, 78.0f)*s;
    d->PushClipRect(origin, origin+size, true);
    backdrop(d, c, project(shot.x, shot.ground), s, t);
    groundAura(d, project(shot.x, shot.ground), s, r, t);
    charge(d, c, project(shot.sourceX, shot.sourceY), s, r, t);
    shell(d, c, s, r, t);
    orbit(d, c, r, t);
    if (t >= 127 && t < 133)
        d->AddRectFilled(origin, origin+size, ink(0x1f0727, 0.46f*ramp(t,127,132)));
    impact(d, c, s, t);
    emblem(d, project(shot.x, std::max(24,shot.top-22)), s, t);
    d->PopClipRect();
}
} // namespace

void MegaCinematic_Draw(int time, int x, int y, int top, int ground, int sourceX, int sourceY)
{
    shot = {time, x, y, top, ground, sourceX, sourceY};
    if (!hookId && ImGui::GetCurrentContext()) {
        ImGuiContextHook hook;
        hook.Type = ImGuiContextHookType_NewFramePost;
        hook.Callback = render;
        hookId = ImGui::AddContextHook(ImGui::GetCurrentContext(), &hook);
    }
}

void MegaCinematic_Clear(void)
{
    if (hookId && ImGui::GetCurrentContext())
        ImGui::RemoveContextHook(ImGui::GetCurrentContext(), hookId);
    hookId = 0;
}

int MegaCinematic_Active(void)
{
    return hookId != 0;
}
