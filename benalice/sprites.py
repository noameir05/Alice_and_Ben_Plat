"""Everything in a level that is not a hero: platforms, doors, enemies, flags and arrows."""
import math
import random

import arcade

from . import assets
from .config import (
    ARROW_SCALE, ARROW_SCORE, BAT_BOB_AMP, BAT_BOB_SPEED, BAT_RANGE, BAT_SCORE, BAT_SPEED,
    BRUTE_CHARGE_SPEED, BRUTE_SCALE, BRUTE_SCORE, BRUTE_SIGHT, BRUTE_SPEED, CRUMBLE_TIME,
    ENEMY_FRAME_TIME, FLAG_FRAME_TIME, MOVING_DIST, MOVING_SPEED, RESPAWN_TIME,
    SLIME_STOMP_SCORE, SWORD_STUN, TILE, TILE_SCALE, rules,
)

ITEMS = ":resources:images/items/"
ENEMIES = ":resources:images/enemies/"


def tile(texture, x, y):
    return arcade.Sprite(texture, scale=TILE_SCALE, center_x=x, center_y=y)


# ---------- platforms ----------
class CrumblePlatform(arcade.Sprite):
    def __init__(self, x, y):
        super().__init__(assets.grass(), scale=TILE_SCALE, center_x=x, center_y=y)
        self.origin_x, self.origin_y = x, y
        self.state = "solid"
        self.timer = 0.0

    def trigger(self):
        if self.state == "solid":
            self.state = "shaking"
            self.timer = CRUMBLE_TIME

    def step(self, dt, heroes):
        if self.state == "solid":
            return
        self.timer -= dt
        if self.state == "shaking":
            self.center_x = self.origin_x + random.uniform(-2.5, 2.5)
            if self.timer <= 0:
                self.state = "gone"
                self.timer = RESPAWN_TIME
                self.alpha = 0
                self.position = self.origin_x, -9999
        elif self.timer <= 0:
            if any(self._would_trap(hero.body) for hero in heroes):
                self.timer = 0.1
                return
            self.state = "solid"
            self.alpha = 255
            self.position = self.origin_x, self.origin_y

    def _would_trap(self, body):
        half = TILE / 2
        return (body.right > self.origin_x - half and body.left < self.origin_x + half
                and body.top > self.origin_y - half and body.bottom < self.origin_y + half)


class MovingPlatform(arcade.Sprite):
    """Travels back and forth between boundaries; the physics engine does the moving."""

    def __init__(self, x, y, axis):
        super().__init__(assets.grass(), scale=TILE_SCALE, center_x=x, center_y=y)
        self.axis = axis
        if axis == "x":
            self.change_x = MOVING_SPEED
            self.boundary_left, self.boundary_right = x - MOVING_DIST, x + MOVING_DIST
        else:
            self.change_y = MOVING_SPEED
            self.boundary_bottom, self.boundary_top = y - MOVING_DIST, y + MOVING_DIST


class IceSlope(arcade.Sprite):
    """Triangular slide. "right" goes down to the right, "left" goes down to the left."""

    def __init__(self, x, y, direction, width_tiles):
        super().__init__(assets.slope(direction, width_tiles), scale=TILE_SCALE, center_x=x, center_y=y)
        self.slope_dir = direction
        self.downhill = 1.0 if direction == "right" else -1.0
        # Exact edges, whatever padding the picture has
        self.run = TILE * width_tiles
        self.ramp_left, self.ramp_right = x - self.run / 2, x + self.run / 2
        self.ramp_bottom, self.ramp_top = y - TILE / 2, y + TILE / 2

    def surface_y(self, x):
        """Height of the slide at x, or at its nearest end if x is outside it."""
        t = max(0.0, min(1.0, (x - self.ramp_left) / self.run))
        return self.ramp_top - t * TILE if self.downhill > 0 else self.ramp_bottom + t * TILE


# ---------- puzzle pieces ----------
class Target(arcade.Sprite):
    """Only Ben's arrows can trigger it. Opens a gate."""

    def __init__(self, x, y):
        super().__init__(assets.target(False), center_x=x, center_y=y)
        self.hit_done = False

    def mark_hit(self):
        self.hit_done = True
        self.texture = assets.target(True)


class Gate(arcade.SpriteSolidColor):
    def __init__(self, x, y):
        super().__init__(TILE - 8, TILE, center_x=x, center_y=y, color=(70, 200, 255, 220))


class CrackedDoor(arcade.Sprite):
    """Only Alice's sword can shatter it."""

    def __init__(self, x, y):
        super().__init__(assets.door(), center_x=x, center_y=y)


# ---------- enemies ----------
class Enemy(arcade.Sprite):
    """Shared behaviour: walk, turn at walls and ledges, die in one hit."""

    pictures = ()              # two picture names, drawn facing left
    scale_factor = 0.45
    stomp_score = kill_score = 0

    def __init__(self, x, y):
        self.frames = [assets.texture_pair(name) for name in self.pictures]
        super().__init__(self.frames[0][0], scale=self.scale_factor)
        self.center_x = x
        self.bottom = y
        self.timer = 0.0

    def show(self, frame, facing_right):
        # Art drawn facing left has its pair the other way round
        self.texture = self.frames[frame][1 if facing_right else 0]

    def take_hit(self, damage):
        """Returns True if this finishes the enemy off."""
        return True

    def stomped(self):
        return self.take_hit(1)

    def stunned_by_sword(self):
        pass

    def step(self, dt, prey, walls):
        self._walk(walls)
        self.timer += dt
        self.show(int(self.timer / ENEMY_FRAME_TIME) % 2, self.change_x > 0)

    def _walk(self, walls, charging=False):
        self.center_x += self.change_x
        if arcade.check_for_collision_with_list(self, walls):
            self.center_x -= self.change_x
            if not charging:
                self.change_x *= -1
            return
        ahead = 1 if self.change_x > 0 else -1
        edge = self.center_x + ahead * ((self.right - self.left) / 2 + 2)
        if not arcade.get_sprites_at_point((edge, self.bottom - 4), walls):
            if charging:
                self.center_x -= self.change_x
            else:
                self.change_x *= -1


class Slime(Enemy):
    pictures = (ENEMIES + "slimeBlue.png", ENEMIES + "slimeBlue_move.png")
    stomp_score, kill_score = SLIME_STOMP_SCORE, ARROW_SCORE

    def __init__(self, x, bottom):
        super().__init__(x, bottom)
        self.change_x = rules.enemy_speed


class Brute(Enemy):
    """Takes several hits and charges when it sees the active hero."""

    pictures = ("brute_idle.png", "brute_move.png")
    scale_factor = BRUTE_SCALE
    stomp_score = kill_score = BRUTE_SCORE

    def __init__(self, x, bottom):
        super().__init__(x, bottom)
        self.change_x = BRUTE_SPEED
        self.hp = self.max_hp = rules.brute_hp
        self.charging = False
        self.flash = self.stomp_cooldown = self.stun = 0.0
        self.face = 1

    def show(self, frame, facing_right):
        super().show(frame, not facing_right)   # this art is drawn facing right

    def take_hit(self, damage):
        self.hp -= damage
        self.flash = 0.18
        return self.hp <= 0

    def stomped(self):
        if self.stomp_cooldown > 0:
            return False
        self.stomp_cooldown = 0.5
        return self.take_hit(1)

    def stunned_by_sword(self):
        self.stun = SWORD_STUN

    def _think(self, prey):
        self.charging = False
        if self.stun > 0:
            self.change_x = 0
            return
        dx = prey.center_x - self.center_x
        if abs(prey.center_y - self.center_y) < 70 and abs(dx) < BRUTE_SIGHT:
            self.charging = True
            self.face = 1 if dx > 0 else -1
            self.change_x = BRUTE_CHARGE_SPEED * self.face
        else:
            if self.change_x != 0:
                self.face = 1 if self.change_x > 0 else -1
            self.change_x = BRUTE_SPEED * self.face

    def step(self, dt, prey, walls):
        self._think(prey)
        self._walk(walls, self.charging)
        self.timer += dt
        self.flash -= dt
        self.stomp_cooldown -= dt
        self.stun -= dt
        frame = int(self.timer / (0.12 if self.charging else 0.3)) % 2 if self.stun <= 0 else 0
        self.show(frame, self.face > 0)
        self.color = (255, 110, 110, 255) if self.flash > 0 else (255, 255, 255, 255)


class FrostBat(Enemy):
    """Patrols in mid-air, bobbing up and down."""

    pictures = (ENEMIES + "bee.png",)
    stomp_score, kill_score = BAT_SCORE, ARROW_SCORE

    def __init__(self, x, y):
        super().__init__(x, y)
        self.position = self.origin_x, self.origin_y = x, y
        self.change_x = BAT_SPEED
        self.phase = random.uniform(0, 6.28)
        self.color = (170, 235, 255, 255)

    def step(self, dt, prey, walls):
        self.timer += dt
        x = self.center_x + self.change_x
        if abs(x - self.origin_x) > BAT_RANGE:
            self.change_x *= -1
            x = self.origin_x + math.copysign(BAT_RANGE, x - self.origin_x)
        self.position = x, self.origin_y + math.sin(self.timer * BAT_BOB_SPEED + self.phase) * BAT_BOB_AMP
        self.show(0, self.change_x > 0)


# ---------- flags & arrows ----------
class Flag(arcade.Sprite):
    """A waving flag."""

    pictures = (ITEMS + "flagGreen1.png", ITEMS + "flagGreen2.png")

    def __init__(self, x, bottom):
        super().__init__(assets.texture(self.pictures[0]), scale=0.5, center_x=x)
        self.bottom = bottom
        self.timer = 0.0

    def animate(self, dt):
        self.timer += dt
        self.texture = assets.texture(self.pictures[int(self.timer / FLAG_FRAME_TIME) % 2])


class Checkpoint(Flag):
    """Lies down until a hero reaches it, then waves."""

    pictures = (ITEMS + "flagYellow1.png", ITEMS + "flagYellow2.png")

    def __init__(self, x, bottom):
        super().__init__(x, bottom)
        self.texture = assets.texture(ITEMS + "flagRed_down.png")
        self.bottom = bottom
        self.active = False

    def animate(self, dt):
        if self.active:
            super().animate(dt)


class Arrow(arcade.Sprite):
    def __init__(self, x, y, direction):
        right, left = assets.texture_pair("ben_sprites/arrow.png", "arrow.png")
        super().__init__(right if direction > 0 else left, scale=ARROW_SCALE, center_x=x, center_y=y)
        self.direction = direction
        self.travelled = 0.0
