"""Pack Design B's run cycle and four shrink poses using the shared intro layout."""
from pathlib import Path

import boy_intro


if __name__ == "__main__":
    boy_intro.main(
        Path(__file__).with_suffix(".png"),
        frames=(14, 15, 16, 17, 46, 47, 48, 49),
        palette_id=18,
        movie_tiles=50,
        movie_palette=53,
    )
