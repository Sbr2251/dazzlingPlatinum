"""Stage the Windows game data without spawning several MSYS processes per file."""
import csv
import shutil
import sys
from pathlib import Path


def stage(manifest: Path, build: Path, output: Path) -> None:
    with manifest.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            target = row["Target File"].lstrip("/")
            source = build / row["Source File"]
            dest = output / target
            if Path(target).is_absolute() or ".." in Path(target).parts:
                raise ValueError(f"Invalid game data path: {target}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Require a readable source even when a previous build is present.
            info = source.stat()
            if dest.is_file() and (dest.stat().st_size, dest.stat().st_mtime_ns) == (info.st_size, info.st_mtime_ns):
                continue
            shutil.copy2(source, dest)


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
