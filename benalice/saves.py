"""The saved game: one small JSON file next to the game, checked before it is trusted."""
import json
import os
from datetime import datetime

from .assets import USER_ROOT
from .config import DIFFICULTY_TABLE

SAVE_VERSION = 2
SAVE_PATH = USER_ROOT / "ben_alice_save_v31.json"


def write(state):
    """Save atomically, so a crash mid-save cannot corrupt the file. Returns what was saved, or None."""
    data = {"version": SAVE_VERSION, "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"), **state}
    tmp = SAVE_PATH.with_suffix(".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, SAVE_PATH)
        return data
    except OSError:
        delete(tmp)
        return None


def read(level_count):
    """The saved game, or None if there is none or it does not make sense."""
    try:
        data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        if data["version"] != SAVE_VERSION or data["difficulty"] not in DIFFICULTY_TABLE:
            return None
        level, lives = int(data["level_index"]), int(data["lives"])
        if not 0 <= level < level_count or lives < 1:
            return None
        score = max(0, int(data.get("score", 0)))
        return {
            "version": SAVE_VERSION,
            "saved_at": str(data.get("saved_at", "")),
            "difficulty": data["difficulty"],
            "level_index": level,
            "score": score,
            "level_start_score": max(0, int(data.get("level_start_score", score))),
            "lives": lives,
            "ammo": max(0, int(data.get("ammo", 0))),
            "active_index": 1 if data.get("active_index") == 1 else 0,
            "checkpoint": _checkpoint(data.get("checkpoint")),
            "opened_gate_xs": [float(x) for x in data.get("opened_gate_xs", [])],
            "broken_doors": [(float(x), float(y)) for x, y in data.get("broken_doors", [])],
            "cleared_targets": [(float(x), float(y)) for x, y in data.get("cleared_targets", [])],
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _checkpoint(cp):
    if not cp:
        return None
    return {"x": float(cp["x"]), "bottom": float(cp["bottom"]),
            "score": max(0, int(cp["score"])), "ammo": max(0, int(cp["ammo"]))}


def delete(path=None):
    try:
        (path or SAVE_PATH).unlink(missing_ok=True)
    except OSError:
        pass
