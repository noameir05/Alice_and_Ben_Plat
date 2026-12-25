"""Choosing a level to play or edit."""
import arcade

from .config import SCREEN_HEIGHT, SCREEN_WIDTH, UI_AMBER, UI_GOLD, UI_MUTED
from .levels import CUSTOM_DIR, Level, check, load_folder
from .ui import CachedPanel

ROWS = 8
ROW_H = 46


class LevelListView(arcade.View):
    def __init__(self):
        super().__init__()
        self.hover = None
        self.scroll = 0
        self.confirm = None      # the level whose Delete button was clicked once
        self.panel = CachedPanel(self._build)
        self.version = 0         # goes up when the list changes, so the panel is rebuilt
        self.reload()

    def reload(self):
        self.custom, broken = load_folder(CUSTOM_DIR)
        self.levels = self.custom + self.window.campaign
        self.version += 1
        self.scroll_by(0)
        if broken:
            self.window.toast.show(f"Could not read: {', '.join(broken)}", 5.0)

    def scroll_by(self, amount):
        self.scroll = max(0, min(len(self.levels) - ROWS, self.scroll + amount))

    def _build(self, panel, version, scroll, hover, confirm):
        panel.box(80, 70, SCREEN_WIDTH - 160, SCREEN_HEIGHT - 110, (6, 13, 30, 215), (112, 186, 238, 175), 2)
        panel.label("LEVEL EDITOR", SCREEN_WIDTH / 2, 572, size=28, bold=True)
        panel.label("Make your own level, or open one of the game's levels as a starting point.",
                    SCREEN_WIDTH / 2, 538, UI_MUTED, 12)
        for i, level in enumerate(self.levels[scroll:scroll + ROWS]):
            n, bottom = scroll + i, 474 - i * ROW_H
            mine = level in self.custom
            panel.box(110, bottom, 780, ROW_H - 6, (12, 22, 46, 190))
            panel.label(level.title, 126, bottom + 20, size=14, anchor="left")
            panel.label("Yours" if mine else "From the game", 470, bottom + 20, UI_GOLD if mine else UI_MUTED)
            panel.label(f"{level.width} x {level.height}", 570, bottom + 20, UI_MUTED)
            if mine:
                panel.button(f"play {n}", (630, bottom + 5, 70, 30), "Play", hover=hover)
                panel.button(f"edit {n}", (710, bottom + 5, 70, 30), "Edit", hover=hover)
                sure = confirm == n
                panel.button(f"delete {n}", (790, bottom + 5, 86, 30), "Sure?" if sure else "Delete",
                             hover=hover, active=sure, color=UI_AMBER)
            else:
                panel.button(f"edit {n}", (710, bottom + 5, 166, 30), "Edit a copy", hover=hover)
        if len(self.levels) > ROWS:
            panel.label(f"{scroll + 1}-{min(len(self.levels), scroll + ROWS)} of {len(self.levels)}   "
                        "(scroll for more)", SCREEN_WIDTH / 2, 140, UI_MUTED)
        panel.button("new", (110, 84, 220, 42), "New level", hover=hover, active=True, size=15, bold=True)
        panel.button("back", (670, 84, 220, 42), "Main menu  (Esc)", hover=hover, size=14)

    def on_draw(self):
        self.clear()
        self.window.sky.draw(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        self.panel.draw(self.version, self.scroll, self.hover, self.confirm)
        self.window.toast.draw()

    def on_update(self, dt):
        self.window.tick(dt)

    def on_mouse_motion(self, x, y, dx, dy):
        self.hover = self.panel.button_at(x, y)

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        self.confirm = None
        self.scroll_by(-int(scroll_y))

    def on_mouse_press(self, x, y, button, modifiers):
        key = self.panel.button_at(x, y)
        if button != arcade.MOUSE_BUTTON_LEFT or not key:
            return
        asked, self.confirm = self.confirm, None
        action, _, n = key.partition(" ")
        if action == "back":
            self.window.show_menu()
            return
        if action == "new":
            self.window.edit_level(Level.blank())
            return
        level = self.levels[int(n)]
        if action == "edit":
            if level not in self.custom:
                level = Level(f"{level.name} copy", list(level.rows), level.sky)
            self.window.edit_level(level)
        elif action == "play":
            errors, _ = check(level)
            if errors:
                self.window.toast.show(errors[0])
            else:
                self.window.play_level(level, lambda: self.window.show_view(self))
        elif asked != int(n):
            self.confirm = int(n)
        else:
            try:
                level.path.unlink()
                self.window.toast.show(f"Deleted {level.title}")
            except OSError:
                self.window.toast.show("Could not delete that file", 3.0)
            self.reload()

    def on_key_press(self, key, modifiers):
        if key == arcade.key.ESCAPE:
            self.window.show_menu()
        elif key in (arcade.key.UP, arcade.key.DOWN):
            self.scroll_by(-1 if key == arcade.key.UP else 1)
