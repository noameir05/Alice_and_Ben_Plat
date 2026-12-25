"""Image loading. Each picture is read from disk once and then shared by every sprite."""
import sys
from functools import cache
from pathlib import Path

import arcade
from PIL import Image, ImageDraw

from .config import TILE

# The game's own files. In the .exe these are unpacked to a temporary folder on every start...
ROOT = Path(__file__).resolve().parent.parent
# ...so the player's files (saved game, own levels) go next to the .exe instead.
USER_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT


def find(*names):
    """Path of the first of these files that exists in the game folder."""
    for name in names:
        if (ROOT / name).exists():
            return ROOT / name
    raise FileNotFoundError(f"Missing game image: {names[0]} (looked in {ROOT})")


@cache
def texture(*names):
    """Load a picture by file name (later names are fallbacks) or arcade ":resources:" path."""
    return arcade.load_texture(names[0] if names[0].startswith(":") else find(*names))


@cache
def texture_pair(*names):
    """(facing right, facing left) versions of a right-facing picture."""
    tex = texture(*names)
    return tex, tex.flip_left_right()


def hero_pair(hero, name):
    """Hero art may sit in its own folder or loose in the game folder."""
    return texture_pair(f"{hero}_sprites/{name}.png", f"{name}.png")


def grass():
    return texture("basalt_top.png")


def dirt():
    return texture("basalt_fill.png")


def snowflake():
    return texture("snowflake.png")


def cake():
    return texture("Yellow_cake.png", "yellow_cake.png")


def slope(direction, width_tiles):
    suffix = "_1t" if width_tiles == 1 else ""
    return texture(f"ice_slope_{direction}{suffix}.png")


@cache
def ice(covered):
    """Ice block with its frosty edge lines painted in, so they cost nothing to draw."""
    base = texture("snow_fill.png") if covered else texture("Snow_ground.png", "snow_ground.png")
    image = base.image.convert("RGBA")
    w, h = image.size
    k = w / TILE
    lines = Image.new("RGBA", image.size)
    pen = ImageDraw.Draw(lines)
    pen.line([(2 * k, 2 * k), (w - 2 * k, 2 * k)], fill=(220, 248, 255, 220), width=round(3 * k))
    image = Image.alpha_composite(image, lines)
    lines = Image.new("RGBA", image.size)
    ImageDraw.Draw(lines).line([(4 * k, 8 * k), (12 * k, h - 8 * k)], fill=(160, 225, 255, 160), width=round(2 * k))
    image = Image.alpha_composite(image, lines)
    return arcade.Texture(image, hit_box_points=base.hit_box_points)


def _boxed(image, w, h):
    """Texture of w x h pixels with a plain rectangular hit box, from an oversized drawing."""
    x, y = w / 2, h / 2
    return arcade.Texture(image.resize((w, h), Image.Resampling.LANCZOS),
                          hit_box_points=((-x, -y), (x, -y), (x, y), (-x, y)))


@cache
def target(hit):
    rings = [(18, (80, 220, 120)), (8, (240, 255, 240))] if hit else \
            [(18, (235, 55, 55)), (12, (250, 250, 250)), (6, (235, 55, 55))]
    image = Image.new("RGBA", (144, 144))
    pen = ImageDraw.Draw(image)
    for radius, color in rings:
        r = radius * 4
        pen.ellipse([72 - r, 72 - r, 71 + r, 71 + r], fill=(*color, 255))
    return _boxed(image, 36, 36)


@cache
def door():
    w, h = TILE - 6, TILE
    image = Image.new("RGBA", (w * 4, h * 4), (155, 110, 75, 255))
    pen = ImageDraw.Draw(image)
    middle = (w * 2, h * 2)
    for end, width in (((8, 4), 3), ((w - 8, h - 6), 3), ((10, h - 12), 2)):
        pen.line([(end[0] * 4, end[1] * 4), middle], fill=(45, 25, 15, 255), width=width * 4)
    return _boxed(image, w, h)
