"""Level files: reading, writing, checking, and working out which ice becomes a slide.

A level is a small text file:

    name: Frostfield
    sky: frostfield
    ---
    ##########
    #P  o   F#
    ##########

The main game's levels are in levels/, in file-name order. Yours are saved in my_levels/.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from .assets import ROOT, USER_ROOT
from .config import SCREEN_HEIGHT, SCREEN_WIDTH, SKIES, TILE
from .ui import readable

CAMPAIGN_DIR = ROOT / "levels"
CUSTOM_DIR = USER_ROOT / "my_levels"

# Smallest size that still fills the window
MIN_COLS = -(-SCREEN_WIDTH // TILE)
MIN_ROWS = -(-SCREEN_HEIGHT // TILE)
MAX_COLS, MAX_ROWS = 300, 60

# What each character in a level file means: (name, hint)
TILES = {
    "#": ("Ground", "Solid block"),
    "I": ("Ice", "Slippery. Diagonal steps of ice turn into slides"),
    "H": ("Ladder", "Climb with Up/Down"),
    "^": ("Spikes", "Deadly to touch"),
    "=": ("Crumbling", "Falls away when stood on, then comes back"),
    "M": ("Lift sideways", "Platform that moves left and right"),
    "V": ("Lift up/down", "Platform that moves up and down"),
    "o": ("Snowflake", "Points and +1 arrow. With 5 or more, some become extra-life cakes"),
    "T": ("Target", "Ben shoots it to open the nearest gate, preferring gates to its right"),
    "G": ("Gate", "Opened by a target. Gates in one column open together"),
    "D": ("Cracked door", "Only Alice's sword breaks it"),
    "E": ("Slime", "Walks back and forth"),
    "B": ("Brute", "Tough, and charges at you"),
    "Z": ("Frost bat", "Flies back and forth"),
    "C": ("Checkpoint", "Heroes restart here after losing a life"),
    "P": ("Start", "Where Ben and Alice begin (only one)"),
    "F": ("Goal flag", "Reach it to finish the level"),
}
EMPTY = " "


@dataclass
class Level:
    name: str
    rows: list
    sky: str = "frostfield"
    path: Path | None = None

    @property
    def title(self):
        """The name, ready to be shown on screen."""
        return readable(self.name)

    @property
    def width(self):
        return len(self.rows[0])

    @property
    def height(self):
        return len(self.rows)

    def count(self, ch):
        return sum(row.count(ch) for row in self.rows)

    @classmethod
    def load(cls, path):
        header, separator, body = Path(path).read_text(encoding="utf-8").partition("\n---\n")
        rows = body.rstrip("\n").split("\n")
        if not separator or not any(rows):
            raise ValueError(f"{Path(path).name} is not a level file")
        info = dict(line.split(":", 1) for line in header.splitlines() if ":" in line)
        width = max(map(len, rows))
        if width > MAX_COLS or len(rows) > MAX_ROWS:
            raise ValueError(f"{Path(path).name} is too big (the limit is {MAX_COLS} x {MAX_ROWS})")
        rows = ["".join(ch if ch in TILES else EMPTY for ch in row).ljust(width) for row in rows]
        sky = info.get("sky", "").strip()
        return cls(info.get("name", "").strip() or Path(path).stem, rows,
                   sky if sky in SKIES else "frostfield", Path(path))

    def save(self, path):
        """Write to a temporary file first, so a crash cannot leave half a level behind."""
        path = Path(path)
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(f"name: {self.name}\nsky: {self.sky}\n---\n" + "\n".join(self.rows) + "\n",
                       encoding="utf-8", newline="\n")
        os.replace(tmp, path)
        self.path = path

    @classmethod
    def blank(cls, cols=60, rows=18):
        """An empty walled room with a floor, a start and a goal."""
        grid = [list("#" + EMPTY * (cols - 2) + "#") for _ in range(rows)]
        grid[0] = grid[-1] = grid[-2] = list("#" * cols)
        grid[-3][3] = "P"
        grid[-3][-4] = "F"
        return cls("", ["".join(row) for row in grid])


def load_folder(folder):
    """(levels, names of files that could not be read), in file-name order."""
    levels, broken = [], []
    for path in sorted(folder.glob("*.txt")):
        try:
            levels.append(Level.load(path))
        except (OSError, ValueError):
            broken.append(path.name)
    return levels, broken


def custom_path(name):
    """File for a level name, or None if the name has nothing usable in it."""
    slug = "".join(ch if ch.isalnum() else "_" for ch in name.strip().lower()).strip("_")
    # The prefix also keeps clear of names Windows reserves, such as "con"
    return CUSTOM_DIR / f"level_{slug}.txt" if slug else None


def check(level):
    """(errors that stop the level being played, warnings worth knowing about)"""
    errors, warnings = [], []
    if not level.count("P"):
        errors.append("Add a Start tile first")
    if not level.count("F"):
        errors.append("Add a Goal flag first")
    gate_columns = {c for row in level.rows for c, ch in enumerate(row) if ch == "G"}
    if len(gate_columns) > level.count("T"):
        warnings.append(f"{len(gate_columns)} gate columns but only {level.count('T')} targets to open them")
    return errors, warnings


def find_slopes(rows):
    """Find the diagonal runs of ice that become slides.

    Returns ({(row, col): (direction, width in tiles)}, cells covered by a neighbour's slide).
    Direction "right" goes down to the right, "left" goes down to the left.
    """
    height, w = len(rows), len(rows[0])

    def at(r, c):
        return rows[r][c] if 0 <= r < height and 0 <= c < w else ""

    # Runs of side-by-side ice, ignoring the bottom two rows (the floor): cell -> run length
    runs, run_at = [], {}
    for r in range(height - 2):
        row, c = rows[r], rows[r].find("I")
        while c != -1:
            end = c
            while end < w and row[end] == "I":
                end += 1
            runs.append((r, c, end - c))
            run_at.update(((r, cc), end - c) for cc in range(c, end))
            c = row.find("I", end)
    # Exactly two tiles wide and not touching ground: the usual step of a slide
    pairs = {(r, c) for r, c, n in runs if n == 2 and at(r, c - 1) != "#" and at(r, c + 2) != "#"}

    def link(pair, cell):
        """How strongly a neighbouring step suggests this is part of a diagonal."""
        if pair in pairs:
            return 5
        n = run_at.get(cell, 0)
        return 0 if n == 0 else 1 if n >= 4 else 2

    slopes, covered = {}, set()
    for r, c, n in runs:
        if n > 2 or at(r, c - 1) == "#" or at(r, c + n) == "#":
            continue
        coin_left, coin_right = at(r, c - 1) == "o", at(r, c + n) == "o"
        if n == 2:
            if any((r + 1, c + d) in pairs for d in (-1, 0, 1)):
                continue
            right = link((r + 1, c + 2), (r + 1, c + 2)) + link((r - 1, c - 2), (r - 1, c - 1))
            left = link((r + 1, c - 2), (r + 1, c - 1)) + link((r - 1, c + 2), (r - 1, c + 2))
            if coin_right and not coin_left:
                right += 2
            elif coin_left and not coin_right:
                left += 2
            if max(right, left) >= 3:
                slopes[r, c] = ("right" if right >= left else "left", 2)
                covered.add((r, c + 1))
        else:
            if (r + 1, c) in run_at or at(r + 1, c) == "#" or (r + 1, c - 1) in pairs or (r + 1, c) in pairs:
                continue
            right = (r + 1, c + 1) in run_at or (r - 1, c - 1) in run_at
            left = (r + 1, c - 1) in run_at or (r - 1, c + 1) in run_at
            if right and left:
                go_left = (coin_left and not coin_right) or at(r, c - 1) == "H"
                slopes[r, c] = ("left" if go_left else "right", 1)
            elif right or left:
                slopes[r, c] = ("right" if right else "left", 1)

    # Make every step of a slide agree with the steps it is joined to
    for _ in range(2):
        for (r, c), (_, n) in list(slopes.items()):
            if n != 2:
                continue
            right = sum(slopes.get(cell, " ")[0] == "right" for cell in ((r - 1, c - 2), (r + 1, c + 2)))
            left = sum(slopes.get(cell, " ")[0] == "left" for cell in ((r - 1, c + 2), (r + 1, c - 2)))
            if right != left:
                slopes[r, c] = ("right" if right > left else "left", 2)
    return slopes, covered
