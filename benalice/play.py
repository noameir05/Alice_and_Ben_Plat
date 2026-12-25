"""Playing a level: input, combat, puzzles, scoring, camera and the pause screen."""
import math
import random

import arcade

from . import saves
from .config import (
    ARROW_RANGE, ARROW_REGEN_TIME, ARROW_SPEED, ARROWS_PER_SNOWFLAKE, BANNER_TIME, CAMERA_LERP,
    HITSTOP_TIME, JUMP_BUFFER_TIME, JUMP_CUT_SPEED, SCREEN_HEIGHT, SCREEN_WIDTH, SHAKE_MAG, SHAKE_TIME,
    SHOOT_BUFFER_TIME, SHOOT_POSE_TIME, SWORD_ACTIVE, SWORD_COOLDOWN, SWORD_DAMAGE, SWORD_REACH,
    SWORD_TIME, TEXT_COLOR, TILE, UI_CYAN, rules,
)
from .hero import Controls, Hero, clamp, hero_art
from .sprites import Arrow, Brute
from .ui import CachedPanel, set_text
from .world import World

KEY = arcade.key
HELD_KEYS = {
    KEY.LEFT: "left", KEY.A: "left", KEY.RIGHT: "right", KEY.D: "right",
    KEY.UP: "up", KEY.W: "up", KEY.DOWN: "down", KEY.S: "down",
    KEY.F: "attack", KEY.X: "attack",
}
JUMP_KEYS = (KEY.UP, KEY.W, KEY.SPACE)
touching = arcade.check_for_collision_with_list


def place(sprite):
    """How saved games refer to a door or target."""
    return round(sprite.center_x, 1), round(sprite.center_y, 1)


class PlayView(arcade.View):
    """Plays a list of levels in order.

    With campaign=True progress is saved. Otherwise it is a trial run (from the level editor)
    that never touches the saved game. on_exit is called to leave.
    """

    def __init__(self, levels, on_exit, campaign, saved=None):
        super().__init__()
        self.levels = levels
        self.on_exit = on_exit
        self.campaign = campaign
        self.paused = False
        self.hover = None
        self.controls = Controls()
        self.lives = rules.lives
        self.camera = arcade.Camera2D()
        self.hud = arcade.Text("", 15, SCREEN_HEIGHT - 35, TEXT_COLOR, 19)
        self.hint = arcade.Text(
            "TAB/Q: Switch   E: Call   F/X: Attack   F5: Save   P/ESC: Pause   |   Ben: Targets (T)  Alice: Doors (D)",
            SCREEN_WIDTH / 2, 16, (170, 205, 240), 13, anchor_x="center")
        self.message = arcade.Text("", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, TEXT_COLOR, 36,
                                   anchor_x="center", anchor_y="center")
        self.pause_panel = CachedPanel(self._build_pause)
        if saved:
            self.resume(saved)
        else:
            self.load_level(0, 0)

    @property
    def active_hero(self):
        return self.heroes[self.active_index]

    @property
    def waiting_hero(self):
        return self.heroes[1 - self.active_index]

    # ---------- starting, restarting and saving ----------
    def load_level(self, index, score, respawn=None):
        self.level_index = index
        self.level = level = self.levels[index]
        self.window.sky.set(level.sky)
        self.world = world = World(level)
        self.score = self.level_start_score = score
        self.ammo = rules.ammo
        self.checkpoint = respawn
        self.opened_gate_xs, self.broken_doors, self.cleared_targets = set(), set(), set()
        self.game_over = self.out_of_lives = self.won = False
        self.arrow_regen_timer = self.hitstop = self.shake_timer = 0.0
        self.controls.attack = False
        self.beams = []
        self.spray = []
        self.show_banner(f"Level {index + 1}: {level.title}" if self.campaign else level.title, BANNER_TIME)

        x, y = world.start
        self.heroes = [Hero(art, x + i * TILE * 0.9, y, world) for i, art in enumerate(hero_art())]
        self.active_index = 0
        self.hero_visuals = arcade.SpriteList()
        self.hero_visuals.extend(hero.visual for hero in self.heroes)
        if respawn:
            self._respawn(respawn)
        self.camera.position = self._camera_target()

    def _respawn(self, checkpoint):
        for i, hero in enumerate(self.heroes):
            hero.body.center_x = checkpoint["x"] + i * TILE * 0.8
            hero.body.bottom = checkpoint["bottom"] + 1
            if touching(hero.body, self.world.walls):
                hero.body.center_x = checkpoint["x"]
            hero.unstick()
            hero.sync_visual()
        self.score, self.ammo = checkpoint["score"], checkpoint["ammo"]
        self.world.forget_before(checkpoint["x"])
        self.show_banner("Try again!", 1.2)

    def restart(self):
        self.paused = False
        if self.won or self.out_of_lives:
            self.lives = rules.lives
            self.load_level(0, 0)
        else:
            self.load_level(self.level_index, self.level_start_score, self.checkpoint)

    def resume(self, data):
        """Pick up from a saved game."""
        self.load_level(data["level_index"], data["level_start_score"], data["checkpoint"])
        self.level_start_score = data["level_start_score"]
        self.score, self.lives, self.ammo = data["score"], data["lives"], data["ammo"]
        self.active_index = data["active_index"]
        self.opened_gate_xs = set(data["opened_gate_xs"])
        self.broken_doors = set(data["broken_doors"])
        self.cleared_targets = set(data["cleared_targets"])
        self.world.restore(self.opened_gate_xs, self.broken_doors, self.cleared_targets)
        self.camera.position = self._camera_target()
        self.show_banner(f"Resumed Lv {self.level_index + 1}: {self.level.title}", 1.6)
        self.window.toast.show(f"Resumed {self.level.title}")

    def save(self, message):
        if not self.campaign:
            self.window.toast.show("Only the main game can be saved")
            return
        if self.game_over or self.won:
            return
        data = saves.write({
            "difficulty": rules.key,
            "level_index": self.level_index,
            "score": self.score,
            "level_start_score": self.level_start_score,
            "lives": self.lives,
            "ammo": self.ammo,
            "active_index": self.active_index,
            "checkpoint": self.checkpoint,
            "opened_gate_xs": sorted(self.opened_gate_xs),
            "broken_doors": sorted(self.broken_doors),
            "cleared_targets": sorted(self.cleared_targets),
        })
        if data:
            self.window.save_data = data
            self.window.toast.show(f"{message} (Lv {self.level_index + 1})")
        else:
            self.window.toast.show("Save failed (disk error)", 3.0)

    def leave(self):
        if self.campaign and not self.game_over and not self.won:
            self.save("Game saved")
        self.on_exit()

    def show_banner(self, text, seconds):
        self.banner_text, self.banner_timer = text, seconds

    # ---------- drawing ----------
    def on_draw(self):
        self.clear()
        self.window.default_camera.use()
        self.window.sky.draw(*self.camera.position)
        world = self.world
        with self.camera.activate():
            for group in (world.hazards, world.walls, world.slopes, world.moving_platforms, world.ladders,
                          world.coins, world.extra_lives, world.flags, world.checkpoints, world.targets,
                          world.enemies, world.arrows):
                group.draw()
            self._draw_health_bars()
            self._draw_beams()
            self.hero_visuals.draw()
            for flake in self.spray:
                arcade.draw_circle_filled(flake["x"], flake["y"], flake["r"],
                                          (215, 246, 255, int(220 * flake["life"] / 0.32)))
            hero = self.active_hero.visual
            x, y = hero.center_x, hero.top + 14 + math.sin(self.window.sky.time * 6.0) * 4.0
            arcade.draw_triangle_filled(x, y - 8, x - 8, y + 4, x + 8, y + 4, (255, 225, 90, 255))
        self._draw_hud()
        if self.paused:
            self.pause_panel.draw(self.hover)
        self.window.toast.draw()

    def _draw_health_bars(self):
        near = SCREEN_WIDTH / 2 + 60
        for enemy in self.world.enemies:
            if not isinstance(enemy, Brute) or abs(enemy.center_x - self.camera.position[0]) > near:
                continue
            left, bottom, left_over = enemy.center_x - 22, enemy.top + 4, max(0.0, enemy.hp / enemy.max_hp)
            color = ((110, 235, 240) if left_over > 0.5 else (255, 190, 70) if left_over > 0.25 else (240, 80, 80))
            arcade.draw_rect_filled(arcade.LBWH(left - 1.5, bottom - 1.5, 47, 9), (16, 12, 24, 230))
            arcade.draw_rect_filled(arcade.LBWH(left, bottom, 44 * left_over, 6), color)

    def _draw_beams(self):
        """The flash from a target to the gate it opened."""
        for x1, y1, x2, y2, left in self.beams:
            arcade.draw_line(x1, y1, x2, y2, (90, 230, 255, int(170 * left)), 9)
            arcade.draw_line(x1, y1, x2, y2, (255, 245, 195, int(255 * left)), 3)
            arcade.draw_circle_outline(x2, y2, 16 + (1.0 - left) * 44, (110, 240, 255, int(255 * left)), 3)

    def _draw_hud(self):
        arrows = f"{self.ammo}"
        if self.ammo == 0:
            arrows = f"0 ({max(0.0, ARROW_REGEN_TIME - self.arrow_regen_timer):.1f}s)"
        where = f"Level {self.level_index + 1}/{len(self.levels)}" if self.campaign else "Trial run"
        set_text(self.hud, f"{where}   Score: {self.score}   Lives: {self.lives}   Arrows: {arrows}   "
                           f"[{self.active_hero.art.name} active | TAB -> {self.waiting_hero.art.name}]")
        self.hud.draw()
        self.hint.draw()

        text = None
        if self.won:
            text = (f"You win!  Score: {self.score}  -  press R" if self.campaign
                    else "Level complete!  R: again   Esc: go back")
        elif self.out_of_lives:
            text = "Out of lives - press R to start over"
        elif self.game_over:
            text = f"Ouch! {self.lives} {'life' if self.lives == 1 else 'lives'} left - press R"
        elif self.banner_timer > 0:
            text = self.banner_text
        if text and not self.paused:
            set_text(self.message, text)
            self.message.draw()

    def _build_pause(self, panel, hover):
        x, y = SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2
        panel.box(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT, (4, 6, 18, 175))
        panel.box(x - 195, y - 170, 390, 340, (10, 20, 44, 248), UI_CYAN, 2)
        panel.label("PAUSED", x, y + 128, size=28, bold=True)
        items = [("resume", "Resume  (Esc / P)"), ("save", "Save Game  (F5)"),
                 ("restart", "Restart Checkpoint  (R)"),
                 ("leave", "Save & Main Menu  (M)" if self.campaign else "Stop Playing  (M)")]
        if not self.campaign:
            del items[1]
        for i, (key, text) in enumerate(items):
            panel.button(key, (x - 145, y + 52 - i * 58, 290, 46), text, hover=hover, size=14)

    # ---------- one frame ----------
    def on_update(self, dt):
        dt = self.window.tick(dt)
        self.banner_timer -= dt
        if self.paused:
            return
        world = self.world
        for flag in world.flags:
            flag.animate(dt)
        for checkpoint in world.checkpoints:
            checkpoint.animate(dt)
        if self.game_over or self.won:
            return
        if self.hitstop > 0:
            self.hitstop -= dt
            return

        self._refill_quiver(dt)
        self._fade_effects(dt)
        active = self.active_hero
        for hero in self.heroes:
            old_bottom, spray = hero.step(dt, self.controls if hero is active else None)
            if spray:
                self.spray.append(spray)
            if hero is active and self._touch_things(hero, old_bottom, dt):
                return     # a new level has started
            hero.animate(dt, hero is active)
        for enemy in world.enemies:
            enemy.step(dt, active.body, world.walls)
        self._attack(active, dt)
        for arrow in list(world.arrows):
            self._fly(arrow, dt)
        self._move_camera(dt)

    def _refill_quiver(self, dt):
        """One free arrow when empty, so Ben can never get stuck at a gate."""
        if self.ammo:
            self.arrow_regen_timer = 0.0
            return
        self.arrow_regen_timer += dt
        if self.arrow_regen_timer >= ARROW_REGEN_TIME:
            self.arrow_regen_timer = 0.0
            self.ammo = 1
            self.show_banner("Quiver refilled (+1 arrow)", 1.1)

    def _fade_effects(self, dt):
        for flake in self.spray:
            flake["x"] += flake["vx"]
            flake["y"] += flake["vy"]
            flake["vy"] -= 0.12
            flake["life"] -= dt
        self.spray = [flake for flake in self.spray if flake["life"] > 0]
        self.beams = [(*ends, left - dt) for *ends, left in self.beams if left > dt]

    def _touch_things(self, hero, old_bottom, dt):
        """Everything the active hero can run into. Returns True if the level changed."""
        world, body = self.world, hero.body
        if touching(body, world.hazards):
            self.die()
        for platform in world.crumble_platforms:
            platform.step(dt, self.heroes)
            if (hero.grounded and abs(body.center_x - platform.center_x) < TILE * 0.6
                    and abs(body.bottom - platform.top) < 6):
                platform.trigger()
        for coin in touching(body, world.coins):
            coin.remove_from_sprite_lists()
            self.score += 10
            self.ammo += ARROWS_PER_SNOWFLAKE
        for cake in touching(body, world.extra_lives):
            cake.remove_from_sprite_lists()
            self.lives += 1
            self.score += 100
            self.show_banner("+1 Extra Life!", 1.4)
        for checkpoint in world.checkpoints:
            if (not checkpoint.active and abs(body.center_x - checkpoint.center_x) < 50
                    and abs(body.center_y - checkpoint.center_y) < 70):
                checkpoint.active = True
                self.checkpoint = dict(x=checkpoint.center_x, bottom=checkpoint.bottom,
                                       score=self.score, ammo=self.ammo)
                self.show_banner("Checkpoint!", 1.4)
                if self.campaign:
                    self.save("Checkpoint saved!")
        for enemy in touching(body, world.enemies):
            if body.change_y < 0 and old_bottom >= enemy.top - 12:
                self.impact()
                if enemy.stomped():
                    self._defeat(enemy, enemy.stomp_score)
                hero.bounce()
            else:
                self.die()
        if body.center_y < -200:
            self.die()
        if not self.game_over and touching(body, world.flags):
            self.finish_level()
            return True
        return False

    def _move_camera(self, dt):
        shake_x = shake_y = 0.0
        if self.shake_timer > 0:
            self.shake_timer -= dt
            shake_x = random.uniform(-SHAKE_MAG, SHAKE_MAG)
            shake_y = random.uniform(-SHAKE_MAG, SHAKE_MAG)
        x, y = arcade.math.lerp_2d(self.camera.position, self._camera_target(), CAMERA_LERP)
        self.camera.position = (x + shake_x, y + shake_y)

    def _camera_target(self):
        """Centre on the active hero without showing past the level's edges."""
        x, y = self.active_hero.body.position
        half_w, half_h = SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2
        return (clamp(x, half_w, max(half_w, self.world.width - half_w)),
                clamp(y, half_h, max(half_h, self.world.height - half_h)))

    def impact(self, hitstop=HITSTOP_TIME, shake=SHAKE_TIME):
        self.hitstop = max(self.hitstop, hitstop)
        self.shake_timer = max(self.shake_timer, shake)

    def die(self):
        if not self.game_over:
            self.game_over = True
            self.lives -= 1
            self.out_of_lives = self.lives <= 0
            self.impact(hitstop=0.06, shake=0.22)

    def finish_level(self):
        if self.level_index + 1 < len(self.levels):
            self.load_level(self.level_index + 1, self.score)
            self.save("Progress saved")
            return
        self.won = True
        if self.campaign:
            saves.delete()
            self.window.save_data = None
            self.window.toast.show("Victory! Save cleared.")

    # ---------- combat & puzzles ----------
    def _defeat(self, enemy, score):
        enemy.remove_from_sprite_lists()
        self.score += score

    def _attack(self, hero, dt):
        hero.shoot_cooldown -= dt
        hero.shoot_pose_timer -= dt
        hero.shoot_buffer -= dt
        ready = (self.controls.attack or hero.shoot_buffer > 0) and hero.shoot_cooldown <= 0
        if hero.art.melee:
            hero.attack_timer = max(0.0, hero.attack_timer - dt)
            if ready and hero.attack_timer <= 0:
                hero.attack_timer = SWORD_TIME
                hero.attack_hit = set()
                hero.shoot_cooldown = SWORD_COOLDOWN
                hero.shoot_buffer = 0
            if SWORD_ACTIVE[0] <= SWORD_TIME - hero.attack_timer <= SWORD_ACTIVE[1]:
                self._swing(hero)
        elif ready and self.ammo > 0:
            self.world.arrows.append(Arrow(hero.body.center_x + hero.aim * 18, hero.body.bottom + 24, hero.aim))
            hero.shoot_pose_timer = SHOOT_POSE_TIME
            hero.shoot_cooldown = rules.cooldown
            hero.shoot_buffer = 0
            self.ammo -= 1

    def _swing(self, hero):
        body = hero.body
        left, right = sorted((body.center_x - hero.aim * 6, body.center_x + hero.aim * SWORD_REACH))
        bottom, top = body.bottom - 8, body.top + 16

        def reached(sprites):
            return [s for s in sprites if s.left < right and s.right > left and s.bottom < top and s.top > bottom]

        doors = reached(self.world.cracked_doors)
        if doors:
            for door in self.world.door_stack(doors[0]):
                self.broken_doors.add(place(door))
                door.remove_from_sprite_lists()
            self.impact(hitstop=0.06, shake=0.18)
            self.show_banner("Door shattered!", 1.0)
        if any(not target.hit_done for target in reached(self.world.targets)):
            self.show_banner("Only Ben's arrow can hit Targets!", 1.2)
        for enemy in reached(self.world.enemies):
            if enemy in hero.attack_hit:
                continue
            hero.attack_hit.add(enemy)
            self.impact()
            enemy.stunned_by_sword()
            if enemy.take_hit(SWORD_DAMAGE):
                self._defeat(enemy, enemy.kill_score)

    def _fly(self, arrow, dt):
        """Move an arrow in short hops so it can never skip past something thin."""
        distance = ARROW_SPEED * dt * 60
        hops = max(1, math.ceil(distance / 12))
        for _ in range(hops):
            arrow.center_x += arrow.direction * distance / hops
            arrow.travelled += distance / hops
            if self._arrow_hits(arrow):
                arrow.remove_from_sprite_lists()
                return

    def _arrow_hits(self, arrow):
        world = self.world
        targets = touching(arrow, world.targets)
        if targets:
            for target in targets:
                if not target.hit_done:
                    self._hit_target(target)
            return True
        if touching(arrow, world.cracked_doors):
            self.show_banner("Only Alice's sword can shatter Doors!", 1.2)
            return True
        if (arrow.travelled > ARROW_RANGE or not -50 <= arrow.center_x <= world.width + 50
                or touching(arrow, world.walls)):
            return True
        enemies = touching(arrow, world.enemies)
        if enemies:
            self.impact()
            for enemy in enemies:
                if enemy.take_hit(1):
                    self._defeat(enemy, enemy.kill_score)
        return bool(enemies)

    def _hit_target(self, target):
        target.mark_hit()
        self.cleared_targets.add(place(target))
        self.impact(hitstop=0.05, shake=0.14)
        self.score += 50
        columns = []
        for gates in self.world.gate_columns():
            x = sum(g.center_x for g in gates) / len(gates)
            y = sum(g.center_y for g in gates) / len(gates)
            columns.append((x, y, gates))
        if not columns:
            self.show_banner("Target hit!", 1.6)
            return
        # The nearest gate to the right opens, or the nearest anywhere if there is none
        tx, ty = target.position
        x, y, gates = min([c for c in columns if c[0] > tx] or columns,
                          key=lambda c: math.hypot(c[0] - tx, c[1] - ty))
        self.opened_gate_xs.add(round(x, 1))
        for gate in gates:
            gate.remove_from_sprite_lists()
        self.beams.append((tx, ty, x, y, 1.0))
        far = TILE * 1.5
        where = [word for word, true in (("above", y - ty > far), ("below", ty - y > far),
                                         ("right", x - tx > far), ("left", tx - x > far)) if true]
        self.show_banner(f"Target hit! Gate opened{' (' + ' & '.join(where) + ')' if where else ''}!", 1.6)

    # ---------- switching heroes ----------
    def switch_hero(self):
        old = self.active_hero
        old.body.change_x = 0
        if old.physics.is_on_ladder():
            old.body.change_y = 0
        old.slope_vx = 0.0
        self.active_index = 1 - self.active_index
        self.controls.attack = False
        for hero in self.heroes:
            hero.jump_buffer = hero.shoot_buffer = 0.0
        art = self.active_hero.art
        self.show_banner(f"Now playing: {art.name} ({art.role})", 1.0)

    def call_partner(self):
        """Bring the waiting hero over, unless that would skip a locked gate or door."""
        hero, other, world = self.active_hero, self.waiting_hero, self.world
        if not hero.grounded or touching(hero.body, world.hazards):
            self.show_banner("Stand on safe ground to call partner (E)", 1.2)
            return
        near, far = sorted((hero.body.center_x, other.body.center_x))
        if any(near < s.center_x < far for group in (world.gates, world.cracked_doors) for s in group):
            self.show_banner("Can't call partner past a locked gate or door!", 1.4)
            return
        half = other.body.width / 2
        before = other.body.position
        feet = hero.body.bottom
        for dx in (-TILE * 0.85, TILE * 0.85, 0):
            x = clamp(hero.body.center_x + dx, half + 4, world.width - half - 4)
            other.body.center_x = x
            other.body.bottom = feet + 0.5
            if (not touching(other.body, world.walls) and not touching(other.body, world.hazards)
                    and self._has_floor(other.body, x, feet, half)):
                other.settle(grounded=True)
                self.show_banner(f"{other.art.name} joined {hero.art.name}!", 1.2)
                return
        other.body.position = before
        self.show_banner("No safe spot beside you to call partner!", 1.2)

    def _has_floor(self, body, x, feet, half):
        world = self.world
        return (any(world.wall_at(px, feet - 6) for px in (x, x - half + 2, x + half - 2))
                or arcade.get_sprites_at_point((x, feet - 6), world.moving_platforms)
                or arcade.get_sprites_at_point((x, body.center_y), world.ladders)
                or any(s.ramp_left - 4 <= x <= s.ramp_right + 4 and abs(s.surface_y(x) - feet) <= 18
                       for s in world.slopes))

    # ---------- input ----------
    def _do(self, action):
        if action == "resume":
            self.paused = False
        elif action == "save":
            self.save("Game saved")
        elif action == "restart":
            self.restart()
        elif action == "leave":
            self.leave()

    def on_mouse_motion(self, x, y, dx, dy):
        if self.paused:
            self.hover = self.pause_panel.button_at(x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        if self.paused and button == arcade.MOUSE_BUTTON_LEFT:
            self._do(self.pause_panel.button_at(x, y))

    def on_key_press(self, key, modifiers):
        if key == KEY.F5:
            self._do("save")
        elif self.paused:
            self._do({KEY.ESCAPE: "resume", KEY.P: "resume", KEY.R: "restart", KEY.M: "leave"}.get(key))
        elif key in (KEY.ESCAPE, KEY.P):
            if self.won or self.out_of_lives:
                self.leave()
            else:
                self.controls = Controls()
                self.paused = True
        elif key == KEY.R:
            self.restart()
        elif key in (KEY.TAB, KEY.Q, KEY.E):
            if not self.game_over and not self.won:
                self.call_partner() if key == KEY.E else self.switch_hero()
        else:
            hero = self.active_hero
            if key in HELD_KEYS:
                setattr(self.controls, HELD_KEYS[key], True)
            if key == KEY.SPACE or (key in JUMP_KEYS and not hero.physics.is_on_ladder()):
                hero.jump_buffer = JUMP_BUFFER_TIME
            if key in (KEY.F, KEY.X):
                hero.shoot_buffer = SHOOT_BUFFER_TIME

    def on_key_release(self, key, modifiers):
        if key in HELD_KEYS:
            setattr(self.controls, HELD_KEYS[key], False)
        body = self.active_hero.body
        if key in JUMP_KEYS and self.active_hero.jumping and body.change_y > JUMP_CUT_SPEED:
            body.change_y = JUMP_CUT_SPEED
