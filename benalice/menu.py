"""Title screen: difficulty, new game, continue, level editor."""
import math

import arcade

from . import saves
from .config import (
    DIFFICULTY_ORDER, DIFFICULTY_TABLE, SCREEN_HEIGHT, SCREEN_WIDTH, TEXT_COLOR, UI_AMBER, UI_CARD,
    UI_CARD_ACTIVE, UI_CARD_HOVER, UI_CYAN, UI_GOLD, UI_MUTED, rules,
)
from .ui import CachedPanel, Panel

KEY = arcade.key
MIDDLE = SCREEN_WIDTH / 2


class MenuView(arcade.View):
    def __init__(self):
        super().__init__()
        self.choice = DIFFICULTY_ORDER.index(self.save["difficulty"] if self.save else rules.key)
        self.focus = "continue" if self.save else "new_game"
        self.hover = None
        self.confirm_timer = 0.0
        self.bats = [dict(x=140.0, y=470.0, speed=46.0, phase=0.0, scale=1.0),
                     dict(x=860.0, y=240.0, speed=-36.0, phase=2.2, scale=0.8),
                     dict(x=510.0, y=545.0, speed=28.0, phase=4.1, scale=0.65)]
        self.title = Panel()
        self._build_title()
        self.controls = CachedPanel(self._build_controls)

    @property
    def save(self):
        return self.window.save_data

    @property
    def actions(self):
        return (["continue"] if self.save else []) + ["new_game", "editor"]

    # ---------- drawing ----------
    def _build_title(self):
        panel = self.title
        panel.box(MIDDLE - 420, 92, 840, 505, (6, 13, 30, 182), (112, 186, 238, 175), 2)
        panel.label("BEN & ALICE", MIDDLE + 3, 542, (0, 118, 188, 135), 52, bold=True)
        panel.label("BEN & ALICE", MIDDLE, 545, TEXT_COLOR, 52, bold=True)
        levels = self.window.campaign
        panel.label(f"Tag-Team Basalt Platformer  •  {len(levels)} Levels: {levels[0].title} to {levels[-1].title}",
                    MIDDLE, 498, UI_MUTED, 14)
        for x, text, accent in ((MIDDLE - 150, "BEN  •  Archer  (Targets T)", UI_CYAN),
                                (MIDDLE + 150, "ALICE  •  Swordfighter  (Doors D)", UI_AMBER)):
            panel.box(x - 135, 452, 270, 28, (12, 22, 44, 210), (*accent, 155), 1.5)
            panel.label(text, x, 466, size=12)
        panel.label("SELECT DIFFICULTY", MIDDLE, 424, UI_MUTED, bold=True)
        panel.box(40, 20, SCREEN_WIDTH - 80, 48, (8, 16, 36, 225), (74, 114, 164, 160))
        panel.label("A/D or ←/→: Move   |   Space/W: Jump   |   F/X: Attack   |   Tab/Q: Switch   |   "
                    "E: Call Partner   |   F5: Save   |   P/Esc: Pause   |   R: Checkpoint", MIDDLE, 44, UI_MUTED)

    def _build_controls(self, panel, choice, focus, hover, saved_at, confirming):
        for i, key in enumerate(DIFFICULTY_ORDER):
            info, selected = DIFFICULTY_TABLE[key], i == choice
            left, y = MIDDLE - 383 + i * 262, 288 + (5 if selected else 0)
            name = f"diff_{key}"
            panel.buttons[name] = (left, y, 242, 116)
            hot = hover == name
            panel.box(left, y, 242, 116, UI_CARD_ACTIVE if selected else UI_CARD_HOVER if hot else UI_CARD,
                      UI_GOLD if selected else (140, 205, 245, 220) if hot else (76, 112, 158, 165),
                      3 if selected else 1.5)
            panel.label(f"{i + 1}. {info['label'].upper()}", left + 121, y + 92,
                        UI_GOLD if selected else TEXT_COLOR, 17, bold=True)
            for n, line in enumerate((f"{info['lives']} lives  •  {info['ammo']} arrows",
                                      f"{info['brute_hp']}-HP brutes  •  {info['extra_lives']} yellow cake",
                                      f"Enemy speed {info['enemy_speed']}x")):
                panel.label(line, left + 121, y + 62 - n * 21, TEXT_COLOR if selected else UI_MUTED)

        save = self.save
        titles = {"continue": "CONTINUE GAME", "new_game": "NEW GAME", "editor": "LEVEL EDITOR"}
        widths = {"continue": 330, "new_game": 220 if save else 330, "editor": 220}
        left = MIDDLE - (sum(widths[a] for a in self.actions) + 20 * (len(self.actions) - 1)) / 2
        for action in self.actions:
            width = widths[action]
            two_lines = action == "continue"
            panel.button(action, (left, 186, width, 68), "" if two_lines else titles[action],
                         hover=hover, active=focus == action, size=18, bold=True)
            if two_lines:
                level = self.window.campaign[save["level_index"]].title
                panel.label(titles[action], left + width / 2, 230, size=18, bold=True)
                panel.label(f"Lv {save['level_index'] + 1}: {level}  •  "
                            f"{DIFFICULTY_TABLE[save['difficulty']]['label']}", left + width / 2, 206, UI_GOLD)
            left += width + 20

        if save:
            panel.label(f"Score {save['score']}  •  Lives {save['lives']}  •  Arrows {save['ammo']}  •  "
                        f"Saved {save['saved_at']}", MIDDLE, 156, UI_MUTED)
            panel.button("clear_save", (MIDDLE - 110, 118, 220, 26),
                         "Click / Delete again to confirm" if confirming else "Clear Saved Game  (Delete)",
                         hover=hover, active=confirming, size=10)
        else:
            panel.label("No saved game yet  —  press F5 in-game to save", MIDDLE, 145, (128, 158, 192))

    def on_draw(self):
        self.clear()
        sky = self.window.sky
        sky.draw(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        for bat in self.bats:
            x, s = bat["x"], bat["scale"]
            y = bat["y"] + math.sin(sky.time * 3.0 + bat["phase"]) * 9.0
            tip = y + math.sin(sky.time * 9.5 + bat["phase"]) * 9.0 * s
            for side in (-1, 1):
                arcade.draw_triangle_filled(x, y, x + side * 24 * s, tip, x + side * 8 * s, y - 6 * s,
                                            (120, 198, 245, 95))
            arcade.draw_circle_filled(x, y, 4 * s, (165, 225, 255, 125))
        self.title.draw()
        self.controls.draw(self.choice, self.focus, self.hover, self.save and self.save["saved_at"],
                           self.confirm_timer > 0)
        self.window.toast.draw()

    def on_update(self, dt):
        dt = self.window.tick(dt)
        self.confirm_timer = max(0.0, self.confirm_timer - dt)
        for bat in self.bats:
            bat["x"] = (bat["x"] + bat["speed"] * dt + 55) % (SCREEN_WIDTH + 110) - 55

    # ---------- input ----------
    def _do(self, action):
        if action is None:
            return
        if action.startswith("diff_"):
            self.choice = DIFFICULTY_ORDER.index(action[5:])
        elif action == "continue":
            if not self.window.continue_game():
                self.focus = "new_game"
        elif action == "new_game":
            self.window.new_game(DIFFICULTY_ORDER[self.choice])
        elif action == "editor":
            rules.apply(DIFFICULTY_ORDER[self.choice])
            self.window.show_level_list()
        elif action == "clear_save" and self.save:
            if self.confirm_timer > 0:
                saves.delete()
                self.window.save_data = None
                self.confirm_timer = 0.0
                self.focus = "new_game"
                self.window.toast.show("Saved game cleared")
            else:
                self.confirm_timer = 3.0

    def on_mouse_motion(self, x, y, dx, dy):
        self.hover = self.controls.button_at(x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self._do(self.controls.button_at(x, y))

    def on_key_press(self, key, modifiers):
        if key in (KEY.LEFT, KEY.A):
            self.choice = (self.choice - 1) % len(DIFFICULTY_ORDER)
        elif key in (KEY.RIGHT, KEY.D):
            self.choice = (self.choice + 1) % len(DIFFICULTY_ORDER)
        elif key in (KEY.UP, KEY.W, KEY.DOWN, KEY.S, KEY.TAB):
            step = -1 if key in (KEY.UP, KEY.W) else 1
            self.focus = self.actions[(self.actions.index(self.focus) + step) % len(self.actions)]
        elif key in (KEY.ENTER, KEY.SPACE):
            self._do(self.focus)
        elif key in (KEY.KEY_1, KEY.KEY_2, KEY.KEY_3):
            self.choice = key - KEY.KEY_1
        elif key == KEY.DELETE:
            self._do("clear_save")
