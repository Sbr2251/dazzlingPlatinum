"""Validate and embed the indexed 2x trainer sheets in the native game."""
import json
import sys
from pathlib import Path

from gen5_extract.dsgfx import read_png_indexed


def compile_sheet(path):
    name = path.parent.name
    art = read_png_indexed(path)
    original = read_png_indexed(path.with_name("front.png"))
    cells = json.loads(path.with_name("front_cell.json").read_text(encoding="utf-8"))
    # Cynthia has an unused empty cell at the end of her bank.
    while cells["cells"] and not cells["cells"][-1]["oamCount"]:
        cells["cells"].pop()
    if art.w != 160 or art.h != len(cells["cells"]) * 160:
        raise ValueError(f"{path}: expected one 160x160 frame per cell")
    if max(art.pix) > 15 or art.palette[:16] != original.palette[:16]:
        raise ValueError(f"{path}: use the original 16 palette entries in order")
    frames = []
    for i in range(0, len(art.pix), 160 * 160):
        frame = art.pix[i:i + 160 * 160]
        if not any(frame):
            raise ValueError(f"{path}: empty frame {len(frames)}")
        rows = [",".join(map(str, frame[j:j + 80])) for j in range(0, len(frame), 80)]
        frames.append("{\n" + ",\n".join(rows) + "\n}")
    return f"static const u8 sFrames_{name}[][160 * 160] = {{\n" + ",\n".join(frames) + "\n};\n"


if __name__ == "__main__":
    sheets = [Path(arg) for arg in sys.argv[2:]]
    with Path(sys.argv[1]).open("w", encoding="ascii", newline="\n") as out:
        for sheet in sheets:
            out.write(compile_sheet(sheet))
        out.write("static const TrainerSheet sSheets[] = {\n")
        for sheet in sheets:
            name = sheet.parent.name
            out.write(f"    {{ TRAINER_CLASS_{name.upper()}, NELEMS(sFrames_{name}), sFrames_{name} }},\n")
        out.write("};\n")
