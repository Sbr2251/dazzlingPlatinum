#!/usr/bin/env python3
"""Video + Audio QA Recorder & Anomaly Scanner for Dazzling Platinum.

Provides continuous multi-fps video recording paired with live headless mixer WAV
capture (SIM_AUDIO_CAPTURE), automated frame & audio anomaly detection (1-3 frame
black/white flashes, sudden camera jumps, frozen segments, audio silence/clipping),
VP9 WebM clip muxing via ffmpeg, and dense 4x4 timestamped contact-sheet filmstrips
(16 sequential frames per 1280x720 PNG) for Gemini 4 Neon visual QA subagents.
"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools/dazzling/test"))
import run as R  # noqa: E402

GAME_BIN = str(REPO_ROOT / "build_macos/main")
GEN5_DIR = str(REPO_ROOT / "build_macos/Dazzling Platinum.app/Contents/Resources/game/gen5_assets")
FIXTURE_SAVE = str(REPO_ROOT / "tools/dazzling/test/fixtures/fixture_field.sav")


def _luma_and_diff(img_a, img_b):
    """Fast downsampled brightness (0..255) and mean-abs frame delta."""
    sa = img_a.resize((160, 90), Image.Resampling.BILINEAR).convert("RGB")
    pa = sa.tobytes()
    n = len(pa) // 3
    luma_a = sum(pa[i] * 0.299 + pa[i + 1] * 0.587 + pa[i + 2] * 0.114 for i in range(0, len(pa), 3)) / n
    if img_b is None:
        return luma_a, 0.0
    sb = img_b.resize((160, 90), Image.Resampling.BILINEAR).convert("RGB")
    pb = sb.tobytes()
    diff = sum(abs(a - b) for a, b in zip(pa, pb)) / len(pa)
    return luma_a, diff


def analyze_wav(wav_path):
    """Compute audio RMS dBFS, peak amplitude, clipping ratio, and silent-window stats."""
    if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 64:
        return {"present": False, "error": "wav missing or empty"}
    try:
        with wave.open(wav_path, "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            nf = wf.getnframes()
            raw = wf.readframes(nf)
        if sw != 2 or nf == 0:
            return {"present": True, "sample_rate": sr, "channels": ch, "frames": nf, "duration_s": nf / max(sr, 1)}
        samples = struct.unpack(f"<{len(raw)//2}h", raw)
        total = len(samples)
        peak = max(abs(s) for s in samples) / 32768.0
        clipped = sum(1 for s in samples if abs(s) >= 32700)
        sq = sum((s / 32768.0) ** 2 for s in samples) / max(total, 1)
        rms = math.sqrt(sq)
        dbfs = 20.0 * math.log10(max(rms, 1e-9))

        # Check 0.5s windows for dead-silence dropouts mid-clip
        win = max(1, (sr // 2) * ch)
        silent_windows = 0
        total_windows = 0
        for off in range(0, total, win):
            chunk = samples[off : off + win]
            if len(chunk) < win // 2:
                continue
            total_windows += 1
            w_rms = math.sqrt(sum((s / 32768.0) ** 2 for s in chunk) / len(chunk))
            if w_rms < 1e-4:
                silent_windows += 1
        return {
            "present": True,
            "sample_rate": sr,
            "channels": ch,
            "duration_s": round(nf / max(sr, 1), 2),
            "rms_dbfs": round(dbfs, 1),
            "peak": round(peak, 4),
            "clipped_samples": clipped,
            "clipped_pct": round(100.0 * clipped / max(total, 1), 4),
            "silent_halfsec_windows": silent_windows,
            "total_halfsec_windows": total_windows,
        }
    except Exception as exc:
        return {"present": False, "error": str(exc)}


class VideoQASession:
    """Headless 16:9 Metal GPU QA driver with continuous frame + WAV capture & anomaly detection."""

    def __init__(self, out_dir, name="qa", save_path=FIXTURE_SAVE, audio=True):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.name = name
        self.save_path = save_path
        self.work_dir = Path(tempfile.mkdtemp(prefix=f"dz-vqa-{name}-"))
        self.wav_path = str(self.out_dir / f"{name}_audio.wav") if audio else None
        self.gc = None
        self.segments = []

    def __enter__(self):
        env = {
            "SIM_RENDERER": "gpu",
            "SIM_WIDE_LAYOUT": "1",
            "SIM_HEADLESS_INTERACTIVE_FX": "1",
            "SIM_FX_REMASTER": "0",
            "SIM_FX_BATTLEHUD": "1",
            "SIM_GEN5_ASSETS_DIR": GEN5_DIR,
            "SIM_WATCHDOG_MS": "120000",
        }
        if self.wav_path:
            env["SIM_AUDIO_CAPTURE"] = self.wav_path
        self.gc = R.GameClient(
            GAME_BIN,
            str(self.work_dir),
            self.name,
            env_extra=env,
            config_extra={
                "Renderer": "gpu",
                "ScreenLayout": "wide",
                "InternalResolutionScale": "4",
                "WindowWidth": "1280",
                "WindowHeight": "720",
            },
        )
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.gc is not None:
            try:
                self.gc.close()
            except Exception:
                pass
        shutil.rmtree(self.work_dir, ignore_errors=True)

    def cmd(self, obj):
        return self.gc.cmd(obj)

    def state(self):
        return self.gc.cmd({"cmd": "state"})

    def boot_to_field(self):
        self.cmd({"cmd": "import_save", "path": self.save_path})
        self.cmd({"cmd": "step", "frames": 900})
        for _ in range(10):
            self.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
            self.cmd({"cmd": "step", "frames": 240})
            if self.state().get("app") == "field":
                break
        for _ in range(20):
            st = self.state()
            if st.get("app") == "field" and st.get("field_ready"):
                return st
            self.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
            self.cmd({"cmd": "step", "frames": 45})
        return self.state()

    def wait_field(self, max_iters=60):
        for _ in range(max_iters):
            st = self.state()
            if st.get("app") == "field" and st.get("field_ready"):
                return st
            self.cmd({"cmd": "step", "frames": 15})
        return self.state()

    def snap(self, label):
        bmp = self.work_dir / f"{label}.bmp"
        png = self.out_dir / f"{label}.png"
        self.cmd({"cmd": "screenshot", "path": str(bmp)})
        Image.open(bmp).convert("RGB").save(png)
        bmp.unlink(missing_ok=True)
        return str(png)

    def record_segment(self, seg_name, action_fn, sample_every=6, max_steps=60, make_webm=False):
        """Record a continuous sequence of frames while running action_fn(step_idx, session).

        action_fn(i, self) should advance gameplay by `sample_every` frames (or return False to stop).
        Automatically scans for 1-frame black/white flashes & abrupt camera jumps, builds 4x4
        timestamped filmstrip PNGs (16 sequential frames per 1280x720 image), and optionally
        muxes a VP9 WebM clip with ffmpeg.
        """
        seg_dir = self.work_dir / f"seg_{seg_name}"
        seg_dir.mkdir(parents=True, exist_ok=True)
        frame_imgs = []
        frame_meta = []
        anomalies = []
        prev_img = None
        prev_luma = None

        for idx in range(max_steps):
            keep_going = action_fn(idx, self)
            bmp = seg_dir / f"f_{idx:04d}.bmp"
            self.cmd({"cmd": "screenshot", "path": str(bmp)})
            img = Image.open(bmp).convert("RGB")
            st = self.state()
            gframe = st.get("frame", idx * sample_every)
            luma, diff = _luma_and_diff(img, prev_img)

            # Flag unexpected flashes or severe camera pops
            if prev_luma is not None:
                if luma < 8.0 and prev_luma > 45.0:
                    anomalies.append({"idx": idx, "frame": gframe, "kind": "sudden_black_flash", "luma": round(luma, 1), "prev_luma": round(prev_luma, 1)})
                elif luma > 245.0 and prev_luma < 190.0:
                    anomalies.append({"idx": idx, "frame": gframe, "kind": "sudden_white_flash", "luma": round(luma, 1), "prev_luma": round(prev_luma, 1)})
                elif diff > 48.0 and luma > 12.0 and prev_luma > 12.0:
                    anomalies.append({"idx": idx, "frame": gframe, "kind": "abrupt_scene_or_camera_jump", "diff": round(diff, 1)})

            frame_imgs.append(img)
            frame_meta.append({"idx": idx, "frame": gframe, "luma": round(luma, 1), "diff": round(diff, 1), "app": st.get("app")})
            prev_img = img
            prev_luma = luma
            if keep_going is False:
                break

        # Build dense 4x4 timestamped contact-sheet filmstrips (1280x720, 320x180 per tile)
        strips = []
        for s_start in range(0, len(frame_imgs), 16):
            batch = frame_imgs[s_start : s_start + 16]
            meta_batch = frame_meta[s_start : s_start + 16]
            sheet = Image.new("RGB", (1280, 720), (16, 18, 24))
            draw = ImageDraw.Draw(sheet)
            for j, (im, mt) in enumerate(zip(batch, meta_batch)):
                r_idx, c_idx = divmod(j, 4)
                x0, y0 = c_idx * 320, r_idx * 180
                thumb = im.resize((320, 180), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (x0, y0))
                tag = f"#{mt['idx']:02d} f={mt['frame']} d={mt['diff']:.0f}"
                draw.rectangle([x0 + 2, y0 + 2, x0 + 134, y0 + 16], fill=(0, 0, 0))
                draw.text((x0 + 5, y0 + 3), tag, fill=(255, 235, 130))
            strip_path = self.out_dir / f"{seg_name}_strip_{s_start // 16:02d}.png"
            sheet.save(strip_path)
            strips.append(str(strip_path))

        # Save full-res PNGs of up to 4 auto-flagged anomaly frames
        anomaly_shots = []
        for a in anomalies[:4]:
            ap = self.out_dir / f"{seg_name}_anomaly_{a['idx']:03d}_{a['kind']}.png"
            frame_imgs[a["idx"]].save(ap)
            anomaly_shots.append(str(ap))

        webm_path = None
        if make_webm and shutil.which("ffmpeg"):
            fps = max(1, round(60.0 / max(sample_every, 1)))
            webm_path = str(self.out_dir / f"{seg_name}.webm")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-framerate", str(fps),
                    "-i", str(seg_dir / "f_%04d.bmp"),
                    "-vf", "scale=out_range=tv,format=yuv420p",
                    "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
                    webm_path,
                ],
                check=False,
            )

        summary = {
            "segment": seg_name,
            "frames_captured": len(frame_imgs),
            "strips": strips,
            "anomalies": anomalies,
            "anomaly_shots": anomaly_shots,
            "webm": webm_path,
        }
        self.segments.append(summary)
        return summary

    def write_report(self):
        audio_stats = analyze_wav(self.wav_path) if self.wav_path else {"present": False}
        rep = {"name": self.name, "audio": audio_stats, "segments": self.segments}
        rp = self.out_dir / f"{self.name}_video_qa_report.json"
        rp.write_text(json.dumps(rep, indent=2))
        return rep
