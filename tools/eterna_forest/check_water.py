"""Check motion in the native game's forest water with a stationary camera."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tools/dazzling/test"
sys.path.insert(0, str(TESTS))
import run

# Top-screen crops at the runner's default 2x resolution. Keep the waterfall
# faces separate from the foam so a moving pool cannot hide a frozen cascade.
VIEWS = {
    "upper": ((46, 40), {"falls": (212, 3, 298, 50)}),
    "middle": ((50, 52), {
        "falls": (82, 61, 178, 135),
        "foam": (80, 142, 178, 155),
        "pool": (94, 162, 161, 180),
        "river": (30, 252, 182, 339),
        "shore": (193, 265, 200, 285),
        "ripple": (110, 238, 128, 244),
        "bank": (302, 80, 440, 132),
    }),
    "lower": ((50, 60), {"falls": (76, 83, 177, 158)}),
    "bridge": ((46, 81), {"stream": (165, 224, 340, 286)}),
}


def check(game, directory):
    scenario = json.loads((TESTS / "scenarios/visual_overworld_eterna_forest_after_vespiquen.json").read_text())
    scenario["name"] = "eterna_water"
    steps = [step for step in scenario["steps"] if "screenshot" not in step]
    for view, ((x, z), _) in VIEWS.items():
        steps.append({"warp": {"map": "MAP_HEADER_ETERNA_FOREST", "x": x, "z": z, "dir": "DIR_NORTH"}})
        steps.append({"step": 125})
        # Cover the 48-tick river cycle without locking to
        # the faster 16-tick spray and waterfall cycles.
        for tick in range(0, 48, 3):
            steps.extend([{"screenshot": f"{view}_{tick}"}, {"step": 3}])
    scenario["steps"] = steps
    path = directory / "scenario.json"
    path.write_text(json.dumps(scenario))
    _, passed, message, client = run.run_scenario(
        path, str(game), work_root=str(directory), env_extra={"SIM_HEADLESS_INTERACTIVE_FX": "1"}
    )
    if client is None or not passed:
        raise SystemExit(message)
    shots = Path(client.dir)
    for view, (_, crops) in VIEWS.items():
        frames = []
        for tick in range(0, 48, 3):
            with Image.open(shots / f"{view}_{tick}.bmp") as image:
                frames.append(np.asarray(image.crop((0, 0, 512, 384)).convert("RGB")))
        # A partial texture upload leaves whole rows frozen even when the
        # upper part is animated. Measure the least active row in each crop.
        variation = np.ptp(frames, axis=0).max(axis=2)
        for layer, (x, y, right, bottom) in crops.items():
            changed = variation[y:bottom, x:right] > 7
            minimum = changed.mean(axis=1).min()
            print(f"{view} {layer}  {changed.mean():.1%} moving, least active row {minimum:.1%}")
            if layer == "bank":
                if changed.mean() > 0.01:
                    raise SystemExit("Bank moved during capture. Check the camera and crop positions.")
            elif minimum < 0.5:
                raise SystemExit(f"Frozen band in {view} {layer}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=ROOT / "build_macos/main")
    with tempfile.TemporaryDirectory() as tmp:
        check(parser.parse_args().game, Path(tmp))
