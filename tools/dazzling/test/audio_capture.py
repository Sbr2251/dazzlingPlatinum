#!/usr/bin/env python3
"""Shared plumbing for the audio tests: a lockstep session that records its mix.

SIM_AUDIO_CAPTURE writes one stereo sample per 512-cycle mix step, and the
lockstep frame advances the sound clock by exactly 16,756,991 cycles scaled
by 60, so a frame number names a sample index without any guessing. A test
therefore marks the frame it issued a command on and reads that stretch of
the recording back after the game closes.

The recording is the mix before the device resampler (32,728 Hz), which is
the right place to compare builds: it doesn't depend on the output rate.
"""

import array
import math
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
from repro_lib import ReproSession  # noqa: E402

RATE = 32728
CYCLES_PER_SECOND = 16756991
CYCLES_PER_SAMPLE = 512 * 60  # the lockstep accumulator's own scaling
FIXTURE_SAVE = os.path.join(ROOT, "tools", "dazzling", "test", "fixtures", "fixture_field.sav")


def sample_at_frame(frame):
    """Stereo samples the mixer has written once `frame` frames have run."""
    return frame * CYCLES_PER_SECOND // CYCLES_PER_SAMPLE


def build_dir(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    for name in ("build_linux_dev", "build_macos", "build_macos_release", "build_linux_release"):
        if os.path.exists(os.path.join(ROOT, name, "main")):
            return os.path.join(ROOT, name)
    raise SystemExit("no build found; build first or pass --build-dir")


class Capture:
    """One recorded run, read as interleaved stereo 16-bit samples."""

    def __init__(self, path):
        with open(path, "rb") as f:
            data = f.read()
        if data[:4] != b"RIFF":
            raise ValueError("%s is not a WAV file" % path)
        self.samples = array.array("h")
        self.samples.frombytes(data[44:44 + (len(data) - 44) // 4 * 4])

    def frames(self):
        return len(self.samples) // 2

    def segment(self, start_frame, end_frame):
        """The samples between two game frames, as (left, right) lists."""
        a = sample_at_frame(start_frame) * 2
        b = min(sample_at_frame(end_frame) * 2, len(self.samples))
        chunk = self.samples[a:max(a, b)]
        return chunk[0::2], chunk[1::2]

    def stats(self, start_frame, end_frame):
        left, right = self.segment(start_frame, end_frame)
        return {
            "samples": len(left),
            "peak": max([abs(v) for v in left] + [abs(v) for v in right] + [0]),
            "rms": rms(left + right),
            "rms_left": rms(left),
            "rms_right": rms(right),
            "clipped": sum(1 for v in left + right if abs(v) >= 32767),
            "nonzero": sum(1 for v in left + right if v),
        }


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def session(wav_path, build=None, save=FIXTURE_SAVE, extra_env=None):
    env = {"SIM_AUDIO_CAPTURE": os.path.abspath(wav_path), "SIM_G2_GPU": "0"}
    env.update(extra_env or {})
    return ReproSession(build_dir=build_dir(build), layout=None, renderer="gl", cine=False,
                        resolution_scale=1, save=save, extra_env=env)


def sound(game, **request):
    request["cmd"] = "sound"
    reply = game.cmd(request)
    if not reply.get("ok"):
        raise RuntimeError("sound %s failed: %s" % (request, reply))
    return reply


def wait_for(game, frames, done, chunk=30):
    """Step until done(status) holds or the frame budget runs out.

    Returns (status, frames stepped), so a test can say how long a sound
    actually took rather than only that it ended.
    """
    stepped = 0
    status = sound(game, action="status")
    while stepped < frames and not done(status):
        game.step(chunk)
        stepped += chunk
        status = sound(game, action="status")
    return status, stepped
