"""The animated background.

Shapes that never change are sent to the graphics card once per level. Moving dots are sprites,
so each group is drawn in one go instead of one shape at a time.
"""
import math
import random

import arcade
from arcade.shape_list import (
    ShapeElementList, create_ellipse_filled, create_line, create_rectangle_filled,
    create_rectangle_outline, create_triangles_filled_with_colors,
)

from . import assets
from .config import SCREEN_HEIGHT, SCREEN_WIDTH, SKIES

SKY_W, SKY_H = 1200, 800
SKY_PARALLAX = 0.03
SKYLINE_PARALLAX = 0.08
SKYLINE_W = 600            # the skyline repeats every this many pixels
DOT = 64                   # size of the dot picture that stars and snow are scaled from
RISING = ("shatter", "throne")


def _box(left, bottom, w, h, color):
    return create_rectangle_filled(left + w / 2, bottom + h / 2, w, h, color)


def _disc(x, y, radius, color):
    return create_ellipse_filled(x, y, radius * 2, radius * 2, color)


def _triangle(a, b, c, color):
    return create_triangles_filled_with_colors((a, b, c), (color, color, color))


def _shapes(*items):
    shapes = ShapeElementList()
    for item in items:
        shapes.append(item)
    return shapes


class Sky:
    def __init__(self):
        self.time = 0.0
        self.name = None
        rng = random.Random(7)
        self.backdrop = arcade.SpriteList()
        for _ in range(2):
            sprite = arcade.Sprite(assets.texture("night_sky.png"))
            sprite.width, sprite.height = SKY_W, SKY_H
            self.backdrop.append(sprite)

        dot = arcade.make_circle_texture(DOT, (255, 255, 255, 255))
        self.stars = [(rng.uniform(20, SKY_W - 20), rng.uniform(250, SKY_H - 30),
                       rng.uniform(0, 6.28), rng.uniform(1.2, 2.6)) for _ in range(22)]
        self.halos, self.cores = arcade.SpriteList(), arcade.SpriteList()
        for _ in self.stars:
            self.halos.append(arcade.Sprite(dot))
            self.cores.append(arcade.Sprite(dot))

        self.motes = [(rng.uniform(0, SCREEN_WIDTH), rng.uniform(0, SCREEN_HEIGHT), rng.uniform(1.5, 3.2),
                       rng.uniform(18, 48), rng.uniform(0, 6.28)) for _ in range(28)]
        self.mote_sprites = arcade.SpriteList()
        for _, _, radius, _, _ in self.motes:
            self.mote_sprites.append(arcade.Sprite(dot, scale=radius * 2 / DOT))

        self.aurora = arcade.SpriteList()
        self.set("frostfield")

    def set(self, name):
        """Switch to one of the skies in config.SKIES."""
        if name == self.name:
            return
        self.name = name
        self.theme = theme = SKIES[name]
        arcade.set_background_color(theme["bg"])
        for sprite in self.backdrop:
            sprite.color = theme["tint"]
        for group in (self.halos, self.cores):
            for sprite in group:
                sprite.color = theme["stars"]
        for sprite in self.mote_sprites:
            sprite.color = (*theme["accent"], 85)
        self.feature = self._build_feature()
        self.skyline = _shapes(*self._skyline_shapes())
        self.shards = self._build_shards() if name == "shatter" else []
        self.aurora.clear()
        if name == "glacier":
            for band in range(3):
                for _ in range(0, SCREEN_WIDTH, 80):
                    self.aurora.append(arcade.SpriteSolidColor(80, 18, color=(*theme["accent"], 60 - band * 14)))

    def _build_feature(self):
        """Glow along the horizon, plus this sky's moon or halo."""
        accent, moon, bg = self.theme["accent"], self.theme["moon"], self.theme["bg"]
        shapes = [_box(0, 0, SCREEN_WIDTH, 250, (*self.theme["horizon"], 95)),
                  _box(0, 0, SCREEN_WIDTH, 130, (*accent, 32))]
        if self.name == "frostfield":
            shapes += [_disc(810, 505, 86, (*moon, 28)), _disc(810, 505, 56, (*moon, 60)),
                       _disc(810, 505, 42, (*moon, 235))]
        elif self.name == "obsidian":
            shapes += [_disc(240, 500, 52, (*accent, 35)), _disc(240, 500, 36, (*moon, 220)),
                       _disc(254, 510, 32, (*bg, 255))]
        elif self.name == "shatter":
            shapes += [_disc(760, 495, 76, (*accent, 30)),
                       _disc(760, 495, 49, (*accent, 210)), _disc(760, 495, 43, (*bg, 255))]
        elif self.name == "throne":
            middle = SCREEN_WIDTH / 2
            shapes += [_disc(middle, 410, 140, (*accent, 22)), _disc(middle, 410, 85, (*accent, 38))]
        return _shapes(*shapes)

    def _skyline_shapes(self):
        far, accent = (*self.theme["horizon"], 200), self.theme["accent"]
        if self.name == "frostfield":
            yield _triangle((0, 0), (190, 210), (380, 0), far)
            yield _triangle((260, 0), (450, 250), (640, 0), far)
        elif self.name == "highlands":
            for x, h, w in ((40, 270, 90), (190, 320, 110), (360, 230, 85), (490, 290, 100)):
                yield _triangle((x - w / 2, 0), (x, h), (x + w / 2, 0), far)
        elif self.name == "obsidian":
            for x, h, w in ((60, 220, 52), (140, 300, 44), (250, 190, 60), (360, 330, 50), (470, 250, 56)):
                yield _box(x, 0, w, h, far)
                yield create_line(x, h, x + w, h, (*accent, 90), 2)
        elif self.name == "glacier":
            for x, h, w in ((50, 290, 120), (220, 350, 150), (420, 270, 130)):
                yield _triangle((x - w / 2, 0), (x, h), (x + w / 2, 0), far)
                yield create_line(x, h, x + w * 0.15, h * 0.45, (*accent, 75), 3)
        elif self.name == "throne":
            for x, h, w in ((110, 330, 74), (420, 360, 86)):
                yield _box(x, 0, w, h, far)
                yield create_rectangle_outline(x + w / 2, h / 2, w, h, (*accent, 70), 2)

    def _build_shards(self):
        """Floating rocks; each bobs separately."""
        far, glow = (*self.theme["horizon"], 200), (*self.theme["accent"], 55)
        shards = []
        for x, y, w, h in ((80, 190, 48, 95), (210, 270, 36, 70), (360, 210, 56, 110), (500, 290, 40, 80)):
            left, right = (x - w / 2, y), (x + w / 2, y)
            shards.append((x, _shapes(_triangle(left, (x, y + h), right, far),
                                      _triangle(left, (x, y - h * 0.45), right, glow))))
        return shards

    def draw(self, camera_x, camera_y):
        self._place_stars(camera_x, camera_y)
        self.backdrop.draw()
        self.halos.draw()
        self.cores.draw()
        self.feature.draw()
        if self.aurora:
            self._place_aurora()
            self.aurora.draw()
        self._draw_skyline(camera_x)
        self._place_motes()
        self.mote_sprites.draw()

    def _place_stars(self, camera_x, camera_y):
        left = -((camera_x * SKY_PARALLAX) % SKY_W)
        slack = SKY_H - SCREEN_HEIGHT
        bottom = max(-slack, min(0.0, -slack / 2 - (camera_y - SCREEN_HEIGHT / 2) * 0.05))
        for i, sprite in enumerate(self.backdrop):
            sprite.position = left + SKY_W * (i + 0.5), bottom + SKY_H / 2
        for (x, y, phase, speed), halo, core in zip(self.stars, self.halos, self.cores):
            glow = 0.5 + 0.5 * math.sin(self.time * speed + phase)
            x += left if left + x >= 0 else left + SKY_W   # the copy that is on screen
            halo.position = core.position = x, bottom + y
            halo.scale = (2.6 + 1.6 * glow) * 2 / DOT
            halo.alpha = int(30 * glow)
            core.scale = (0.8 + 0.9 * glow) * 2 / DOT
            core.alpha = int(70 + 185 * glow)

    def _place_aurora(self):
        ribbon = iter(self.aurora)
        for band in range(3):
            def height(x):
                return 460 + band * 42 + math.sin(x * 0.008 + self.time * 0.6 + band * 1.4) * 28
            for x in range(0, SCREEN_WIDTH, 80):
                y1, y2 = height(x), height(x + 80)
                piece = next(ribbon)
                piece.position = x + 40, (y1 + y2) / 2
                piece.angle = -math.degrees(math.atan2(y2 - y1, 80))
                piece.width = math.hypot(80, y2 - y1)

    def _draw_skyline(self, camera_x):
        x = -((camera_x * SKYLINE_PARALLAX) % SKYLINE_W) - SKYLINE_W
        while x < SCREEN_WIDTH:
            if self.skyline:
                self.skyline.center_x = x
                self.skyline.draw()
            for shard_x, shapes in self.shards:
                shapes.position = x, math.sin(self.time * 1.1 + shard_x * 0.05) * 6
                shapes.draw()
            x += SKYLINE_W

    def _place_motes(self):
        """Falling snow, or rising embers."""
        way = 0.6 if self.name in RISING else -0.6
        for (x, y, _, speed, phase), sprite in zip(self.motes, self.mote_sprites):
            sprite.position = ((x + math.sin(self.time * 0.8 + phase) * 20) % SCREEN_WIDTH,
                               (y + way * self.time * speed) % SCREEN_HEIGHT)
