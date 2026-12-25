"""Turns a level's text grid into sprites."""
import arcade

from . import assets, sprites
from .config import TILE, rules
from .levels import find_slopes

LADDER = ":resources:images/tiles/ladderMid.png"
LADDER_TOP = ":resources:images/tiles/ladderTop.png"
SPIKE = ":resources:images/tiles/spikes.png"
SOLID = "#IGD"   # what stops a moving platform


class World:
    """All the sprites of one level, sorted into lists by what they do."""

    def __init__(self, level):
        self.rows = rows = level.rows
        self.width = level.width * TILE
        self.height = level.height * TILE
        self.start = (TILE * 2, TILE * 4)

        # The spatial hash makes "what is here?" fast for lists whose sprites mostly stay put
        self.walls = arcade.SpriteList(use_spatial_hash=True)
        self.ice_tiles = arcade.SpriteList(use_spatial_hash=True)
        self.ladders = arcade.SpriteList(use_spatial_hash=True)
        self.hazards = arcade.SpriteList(use_spatial_hash=True)
        self.coins = arcade.SpriteList(use_spatial_hash=True)
        self.extra_lives = arcade.SpriteList(use_spatial_hash=True)
        self.slopes = arcade.SpriteList()
        self.crumble_platforms = arcade.SpriteList()
        self.moving_platforms = arcade.SpriteList()
        self.targets = arcade.SpriteList()
        self.gates = arcade.SpriteList()
        self.cracked_doors = arcade.SpriteList()
        self.enemies = arcade.SpriteList()
        self.flags = arcade.SpriteList()
        self.checkpoints = arcade.SpriteList()
        self.arrows = arcade.SpriteList()

        self._slopes, self._covered = find_slopes(rows)
        for r, row in enumerate(rows):
            y = (len(rows) - r - 1) * TILE + TILE / 2
            for c, ch in enumerate(row):
                if ch != " ":
                    self._place(ch, r, c, c * TILE + TILE / 2, y)
        self._swap_coins_for_cakes()

    def _place(self, ch, r, c, x, y):
        above = self.rows[r - 1][c] if r > 0 else " "
        floor = y - TILE / 2
        if ch == "#":
            self.walls.append(sprites.tile(assets.dirt() if above == "#" else assets.grass(), x, y))
        elif ch == "I":
            self._place_ice(r, c, x, y, above)
        elif ch == "H":
            self.ladders.append(sprites.tile(assets.texture(LADDER if above == "H" else LADDER_TOP), x, y))
        elif ch == "^":
            self.hazards.append(sprites.tile(assets.texture(SPIKE), x, y - 10))
        elif ch == "=":
            self._add_solid(sprites.CrumblePlatform(x, y), self.crumble_platforms)
        elif ch in "MV":
            platform = sprites.MovingPlatform(x, y, "x" if ch == "M" else "y")
            self._limit_travel(platform, r, c)
            self.moving_platforms.append(platform)
        elif ch == "T":
            self.targets.append(sprites.Target(x, y))
        elif ch == "G":
            self._add_solid(sprites.Gate(x, y), self.gates)
        elif ch == "D":
            self._add_solid(sprites.CrackedDoor(x, y), self.cracked_doors)
        elif ch == "o":
            self.coins.append(arcade.Sprite(assets.snowflake(), scale=0.3, center_x=x, center_y=y))
        elif ch == "E":
            self.enemies.append(sprites.Slime(x, floor))
        elif ch == "B":
            self.enemies.append(sprites.Brute(x, floor))
        elif ch == "Z":
            self.enemies.append(sprites.FrostBat(x, y))
        elif ch == "F":
            self.flags.append(sprites.Flag(x, floor))
        elif ch == "C":
            self.checkpoints.append(sprites.Checkpoint(x, floor))
        elif ch == "P":
            self.start = (x, y)

    def _add_solid(self, sprite, group):
        group.append(sprite)
        self.walls.append(sprite)

    def _place_ice(self, r, c, x, y, above):
        if (r, c) in self._covered:
            return
        if (r, c) in self._slopes:
            direction, width = self._slopes[r, c]
            self.slopes.append(sprites.IceSlope(x + (width - 1) * TILE / 2, y, direction, width))
        else:
            self._add_solid(sprites.tile(assets.ice(above in "I#"), x, y), self.ice_tiles)

    def _limit_travel(self, platform, r, c):
        """Stop moving platforms at walls, with room for a hero under ceilings."""
        rows, cols = len(self.rows), len(self.rows[0])
        x, y = platform.position
        if platform.axis == "x":
            for cc in range(c - 1, -1, -1):
                if self.rows[r][cc] in SOLID:
                    platform.boundary_left = max(platform.boundary_left, (cc + 1) * TILE + 1)
                    break
            for cc in range(c + 1, cols):
                if self.rows[r][cc] in SOLID:
                    platform.boundary_right = min(platform.boundary_right, cc * TILE - 1)
                    break
            if platform.boundary_right - platform.boundary_left <= TILE:
                platform.change_x = 0
        else:
            ceiling, floor = (rows + 2) * TILE, -TILE * 2
            for rr in range(r - 1, -1, -1):
                if self.rows[rr][c] in SOLID:
                    ceiling = (rows - rr - 1) * TILE
                    break
            for rr in range(r + 1, rows):
                if self.rows[rr][c] in SOLID:
                    floor = (rows - rr) * TILE
                    break
            platform.boundary_top = min(platform.boundary_top, max(y + TILE / 2, ceiling - (TILE + 4)))
            platform.boundary_bottom = max(platform.boundary_bottom, min(y - TILE / 2, floor + 2))
            if platform.boundary_top - platform.boundary_bottom <= TILE:
                platform.change_y = 0

    def _swap_coins_for_cakes(self):
        """A few snowflakes, spread over the later part of the level, become extra-life cakes."""
        n, cakes = len(self.coins), rules.extra_lives
        if n <= 4:
            return
        spots = [0.55] if cakes == 1 else [0.35 + 0.45 * i / (cakes - 1) for i in range(cakes)]
        by_x = sorted(self.coins, key=lambda coin: coin.center_x)
        for spot in spots:
            coin = by_x[min(int(n * spot), n - 1)]
            self.extra_lives.append(arcade.Sprite(assets.cake(), scale=0.36,
                                                  center_x=coin.center_x, center_y=coin.center_y + 4))
            coin.remove_from_sprite_lists()

    # ---------- questions ----------
    def wall_at(self, x, y):
        return bool(arcade.get_sprites_at_point((x, y), self.walls))

    def gate_columns(self):
        """Gates grouped by column; a column opens as one."""
        columns = []
        for gate in self.gates:
            for column in columns:
                if abs(column[0].center_x - gate.center_x) < TILE * 0.6:
                    column.append(gate)
                    break
            else:
                columns.append([gate])
        return columns

    def door_stack(self, door):
        """The unbroken vertical run of doors that this one belongs to."""
        column = sorted((d for d in self.cracked_doors if abs(d.center_x - door.center_x) < TILE * 0.6),
                        key=lambda d: d.center_y)
        stack = []
        for d in column:
            if stack and d.center_y - stack[-1].center_y > TILE * 1.15:
                if door in stack:
                    break
                stack = []
            stack.append(d)
        return stack

    def forget_before(self, x):
        """After a restart, what the heroes already passed stays collected and defeated."""
        for group in (self.coins, self.extra_lives, self.enemies):
            for sprite in list(group):
                if sprite.center_x < x - TILE / 2:
                    sprite.remove_from_sprite_lists()
        for checkpoint in self.checkpoints:
            if checkpoint.center_x <= x + 1:
                checkpoint.active = True
                checkpoint.animate(0)

    def restore(self, gate_xs, doors, targets):
        """Re-open what a saved game had already opened."""
        for gate in list(self.gates):
            if any(abs(gate.center_x - x) < TILE * 0.6 for x in gate_xs):
                gate.remove_from_sprite_lists()

        def matches(sprite, places):
            return any(abs(sprite.center_x - x) < 8 and abs(sprite.center_y - y) < 8 for x, y in places)

        for door in list(self.cracked_doors):
            if matches(door, doors):
                door.remove_from_sprite_lists()
        for target in self.targets:
            if matches(target, targets):
                target.mark_hit()
