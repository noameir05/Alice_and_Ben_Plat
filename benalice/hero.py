"""Ben and Alice: movement, sliding, climbing and animation."""
import random
from dataclasses import dataclass
from functools import cache

import arcade

from . import assets
from .config import (
    COYOTE_TIME, GRAVITY, ICE_ACCEL, ICE_FRICTION, JUMP_SPEED, MAX_FALL_SPEED, PLAYER_SPEED,
    SLIDE_ACCEL, SLIDE_BOOST, SLIDE_BRAKE, SLIDE_MAX_SPEED, SWORD_TIME, WALK_FRAME_TIME,
)

HIT_WIDTH, HIT_HEIGHT = 26, 42


@dataclass
class Controls:
    """Which controls are held down right now."""
    left: bool = False
    right: bool = False
    up: bool = False
    down: bool = False
    attack: bool = False

    @property
    def direction(self):
        return self.right - self.left


def clamp(value, low, high):
    return max(low, min(high, value))


class HeroArt:
    def __init__(self, key, name, role, scale, melee, action):
        self.name, self.role, self.scale, self.melee = name, role, scale, melee

        def load(pose):
            return assets.hero_pair(key, f"{key}_{pose}")

        self.idle, self.jump, self.fall = load("idle"), load("jump"), load("fall")
        self.walk = [load(f"walk{i}") for i in range(8)]
        self.action = [load(pose) for pose in action]


@cache
def hero_art():
    return (HeroArt("ben", "Ben", "Archer", 0.55, False, ["release"]),
            HeroArt("alice", "Alice", "Swordfighter", 0.60, True, ["slash0", "slash1", "slash2"]))


class Hero:
    """An invisible box that obeys physics (body) with a picture following it (visual)."""

    def __init__(self, art, x, y, world):
        self.art = art
        self.world = world
        self.body = arcade.SpriteSolidColor(HIT_WIDTH, HIT_HEIGHT, center_x=x, center_y=y, color=(0, 0, 0, 0))
        self.visual = arcade.Sprite(art.idle[0], scale=art.scale)
        self.physics = arcade.PhysicsEnginePlatformer(
            self.body, platforms=world.moving_platforms, walls=world.walls,
            ladders=world.ladders, gravity_constant=GRAVITY)
        self.facing_left = False
        self.walk_timer = 0.0
        self.shoot_cooldown = 0.0
        self.shoot_pose_timer = 0.0
        self.attack_hit = set()
        self.settle(grounded=False)

    def settle(self, grounded):
        """Come to a complete stop, dropping any half-finished move."""
        self.body.change_x = self.body.change_y = 0
        self.grounded = grounded
        self.slope = None
        self.slope_vx = 0.0
        self.jumping = False
        self.coyote_timer = self.jump_buffer = self.shoot_buffer = self.attack_timer = 0.0
        self.sync_visual()

    @property
    def aim(self):
        return -1 if self.facing_left else 1

    def bounce(self):
        self.body.change_y = JUMP_SPEED * 0.6
        self.jumping = True

    # ---------- one step of movement ----------
    def step(self, dt, controls):
        """Move one frame. `controls` is None for the hero who is waiting.

        Returns where the feet were before moving, and any snow spray kicked up.
        """
        body, world = self.body, self.world
        old_slope = self.slope
        on_ladder = self.physics.is_on_ladder()
        climbing = jumped = False
        if controls:
            climbing = on_ladder and (controls.up or controls.down)
            self._run(controls, climbing)
            if on_ladder:
                self._climb(controls)
            jumped = self._try_jump(dt, on_ladder, old_slope)
        else:
            body.change_x = 0
            self.slope_vx = 0.0
            if on_ladder:
                body.change_y = 0

        if self.slope and not jumped and not climbing and abs(body.change_x) > 0.01:
            self._step_onto_flat()

        old_bottom = body.bottom
        self.physics.update()
        self.unstick()
        self._stay_in_world()

        on_floor = self.physics.can_jump() and body.change_y <= 0
        found = None
        if not jumped and not climbing and body.change_y <= 2.5:
            found = self._find_slope(old_slope, old_bottom, on_floor)
        spray = None
        if found:
            spray = self._ride(*found, old_slope, old_bottom, on_floor, controls is not None)
        else:
            self.slope = None
            if old_slope and on_floor and controls:
                body.change_x = self.slope_vx * 0.92   # carry slide speed onto the flat
            elif not old_slope:
                self.slope_vx = 0.0

        self.grounded = on_floor or self.slope is not None
        if self.grounded:
            self.jumping = False
        return old_bottom, spray

    def _run(self, controls, climbing):
        body, want = self.body, controls.direction
        if self.slope and not climbing:
            vx = self.slope_vx + self.slope.downhill * SLIDE_ACCEL
            if want:
                # Holding uphill also speeds you up. Use `want *` for the brake to slow down instead.
                vx += self.slope.downhill * (SLIDE_BOOST if want == self.slope.downhill else SLIDE_BRAKE)
            body.change_x = self.slope_vx = clamp(vx, -SLIDE_MAX_SPEED, SLIDE_MAX_SPEED)
        elif self.grounded and not self.slope and self._on_ice():
            if want and body.change_x * want < PLAYER_SPEED:
                body.change_x = want * min(PLAYER_SPEED, body.change_x * want + ICE_ACCEL)
            else:
                body.change_x *= ICE_FRICTION
                if not want and abs(body.change_x) < 0.08:
                    body.change_x = 0
        else:
            body.change_x = want * PLAYER_SPEED

    def _on_ice(self):
        y = self.body.bottom - 4
        return any(arcade.get_sprites_at_point((x, y), self.world.ice_tiles)
                   for x in (self.body.left + 4, self.body.right - 4))

    def _climb(self, controls):
        body = self.body
        self.jumping = False
        if controls.up == controls.down:
            body.change_y = 0
            return
        self.slope = None
        self.slope_vx = 0.0
        if controls.down:
            body.change_y = -PLAYER_SPEED
        elif arcade.get_sprites_at_point((body.center_x, body.top + 4), self.world.ladders):
            body.change_y = PLAYER_SPEED
        else:
            # At the top: hop off, unless there is a ceiling in the way
            blocked = any(self.world.wall_at(x, body.top + 8)
                          for x in (body.left + 2, body.center_x, body.right - 2))
            body.change_y = 0 if blocked else JUMP_SPEED * 0.55

    def _try_jump(self, dt, on_ladder, was_sliding):
        self.coyote_timer = COYOTE_TIME if self.grounded else self.coyote_timer - dt
        self.jump_buffer -= dt
        if self.jump_buffer <= 0 or not (self.coyote_timer > 0 or on_ladder):
            return False
        self.body.change_y = JUMP_SPEED
        if was_sliding:
            self.body.change_x = clamp(self.slope_vx, -PLAYER_SPEED * 1.4, PLAYER_SPEED * 1.4)
        self.jump_buffer = self.coyote_timer = 0
        self.jumping = True
        self.slope = None
        self.slope_vx = 0.0
        return True

    def _step_onto_flat(self):
        """Lift the feet over a flush tile edge at the end of a slide so they never snag."""
        body = self.body
        x = body.change_x + (body.right + 2 if body.change_x > 0 else body.left - 2)
        if self.world.wall_at(x, body.center_y) or self.world.wall_at(x, body.top + 4):
            return
        for wall in arcade.get_sprites_at_point((x, body.bottom + 4), self.world.walls):
            if 0 <= wall.top - body.bottom <= 18:
                body.bottom = wall.top + 0.5
                break

    def _stay_in_world(self):
        body = self.body
        if body.left < 0:
            body.left = 0
            body.change_x = max(0, body.change_x)
        elif body.right > self.world.width:
            body.right = self.world.width
            body.change_x = min(0, body.change_x)
        if body.top > self.world.height:
            body.top = self.world.height
            body.change_y = min(0, body.change_y)
        body.change_y = max(-MAX_FALL_SPEED, body.change_y)

    def _find_slope(self, was_sliding, old_bottom, on_floor):
        """(slope, surface height) under the feet, preferring one directly below over one just beside."""
        x, feet = self.body.center_x, self.body.bottom
        reach_down, reach_up = (28.0, 20.0) if was_sliding else (18.0, 12.0)
        under = beside = None
        for slope in self.world.slopes:
            if not slope.ramp_left - 8 <= x <= slope.ramp_right + 8:
                continue
            y = slope.surface_y(x)
            if not was_sliding and old_bottom < y - 10:
                continue   # jumping up from underneath
            if y - reach_down <= feet <= y + reach_up:
                if slope.ramp_left <= x <= slope.ramp_right:
                    if under is None or y > under[1]:
                        under = slope, y
                elif beside is None or y > beside[1]:
                    beside = slope, y
        if under:
            return under
        if beside and was_sliding and on_floor and old_bottom <= beside[1] + 2:
            return None    # reached the flat floor at the bottom
        return beside

    def _ride(self, slope, y, was_sliding, old_bottom, on_floor, active):
        """Stick to a slide. Returns snow spray if going fast enough."""
        body = self.body
        if on_floor and old_bottom > y + 14:
            self.slope = None      # standing on a higher floor right next to it
            return None
        if not self.world.wall_at(body.center_x, y + (body.top - body.bottom) - 2):
            body.bottom = y
            body.change_y = 0
        self.slope = slope
        self.jumping = False
        if not active:
            return None
        if not was_sliding:
            body.change_x = self.slope_vx = body.change_x + slope.downhill * 0.6
        if abs(body.change_x) > 1.8 and random.random() < 0.65:
            way = 1.0 if body.change_x > 0 else -1.0
            return dict(x=body.center_x - way * 10, y=body.bottom + 3,
                        vx=-way * random.uniform(0.8, 2.4), vy=random.uniform(1.0, 2.8),
                        r=random.uniform(2.0, 3.8), life=0.32)
        return None

    def unstick(self):
        """Nudge out of walls if physics ever leaves the hero inside one."""
        if not self._hits_wall():
            return
        nudges = ([(0, up) for up in range(2, 20, 2)]
                  + [(dx, 0) for dx in (2, -2, 4, -4, 6, -6, 8, -8)]
                  + [(dx, up) for up in range(2, 14, 2) for dx in (4, -4, 8, -8)])
        x, y = self.body.position
        for dx, dy in nudges:
            self.body.position = x + dx, y + dy
            if not self._hits_wall():
                if not dx:
                    self.body.change_y = max(0, self.body.change_y)
                elif not dy:
                    self.body.change_x = 0
                return
        self.body.position = x, y

    def _hits_wall(self):
        return bool(arcade.check_for_collision_with_list(self.body, self.world.walls))

    # ---------- looks ----------
    def sync_visual(self):
        self.visual.position = self.body.center_x, self.body.bottom + self.visual.height / 2

    def animate(self, dt, is_active):
        speed = self.body.change_x
        if abs(speed) > 0.1:
            self.facing_left = speed < 0
        art = self.art
        walking = False
        if art.melee and self.attack_timer > 0:
            elapsed = SWORD_TIME - self.attack_timer
            pose = art.action[min(len(art.action) - 1, int(elapsed / (SWORD_TIME / len(art.action))))]
        elif not art.melee and self.shoot_pose_timer > 0 and self.grounded:
            pose = art.action[0]
        elif self.slope and abs(speed) > 0.6:
            pose = art.idle
        elif not self.grounded and not self.physics.is_on_ladder():
            pose = art.jump if self.body.change_y > 0 else art.fall
        elif abs(speed) < 0.1:
            pose = art.idle
        else:
            walking = True
            self.walk_timer += dt
            pose = art.walk[int(self.walk_timer / WALK_FRAME_TIME) % len(art.walk)]
        if not walking:
            self.walk_timer = 0.0
        self.visual.texture = pose[self.facing_left]
        self.visual.alpha = 255 if is_active else 195
        self.sync_visual()
