"""The level editor: paint tiles with the mouse, test the level, save it."""
import arcade
from arcade.shape_list import ShapeElementList, create_lines, create_rectangle_filled

from . import assets
from .config import SCREEN_HEIGHT, SCREEN_WIDTH, SKIES, TEXT_COLOR, TILE, UI_CYAN, UI_GOLD, UI_MUTED
from .hero import clamp, hero_art
from .levels import (
    EMPTY, MAX_COLS, MAX_ROWS, MIN_COLS, MIN_ROWS, TILES, Level, check, custom_path, find_slopes,
)
from .sprites import ENEMIES, ITEMS
from .ui import CachedPanel, readable, set_text
from .world import LADDER, LADDER_TOP, SPIKE

KEY = arcade.key
SIDE = 188                    # width of the tile palette
TOP = SCREEN_HEIGHT - 44      # bottom of the toolbar
BOTTOM = 28                   # height of the help line
UNDO_LIMIT = 200
NAME_LIMIT = 30
PAN_SPEED = 900
PAN_KEYS = {KEY.LEFT: (-1, 0), KEY.A: (-1, 0), KEY.RIGHT: (1, 0), KEY.D: (1, 0),
            KEY.UP: (0, 1), KEY.W: (0, 1), KEY.DOWN: (0, -1), KEY.S: (0, -1)}
# Platforms share one picture in the game, so the editor tints them to tell them apart
TINTS = {"=": (255, 190, 120), "M": (120, 225, 255), "V": (205, 160, 255), "Z": (170, 235, 255)}
WHITE = (255, 255, 255)
CTRL = KEY.MOD_CTRL | KEY.MOD_COMMAND


def picture(ch, above=EMPTY):
    """The texture that stands for a tile."""
    if ch == "#":
        return assets.dirt() if above == "#" else assets.grass()
    if ch == "I":
        return assets.ice(above in "I#")
    if ch == "H":
        return assets.texture(LADDER if above == "H" else LADDER_TOP)
    if ch == "G":
        return arcade.texture.make_soft_square_texture(TILE, (70, 200, 255, 255), 230, 230)
    if ch == "T":
        return assets.target(False)
    if ch == "D":
        return assets.door()
    if ch == "o":
        return assets.snowflake()
    if ch == "P":
        return hero_art()[0].idle[0]
    if ch in "=MV":
        return assets.grass()
    return assets.texture({"^": SPIKE, "E": ENEMIES + "slimeBlue.png", "B": "brute_idle.png",
                           "Z": ENEMIES + "bee.png", "C": ITEMS + "flagYellow1.png",
                           "F": ITEMS + "flagGreen1.png"}[ch])


PICTURES = {}


def cached_picture(ch, above):
    covered = above if (ch, above) in (("#", "#"), ("I", "I"), ("I", "#"), ("H", "H")) else EMPTY
    if (ch, covered) not in PICTURES:
        PICTURES[ch, covered] = picture(ch, covered)
    return PICTURES[ch, covered]


def fit(texture, size):
    return size / max(texture.width, texture.height)


class EditorView(arcade.View):
    def __init__(self, level):
        super().__init__()
        self.level = level
        self.saved_rows = list(level.rows)
        self.saved_look = (level.name, level.sky)
        self.undo_stack, self.redo_stack = [], []
        self.brush = "#"
        self.hover = None
        self.mouse = (0, 0)
        self.last_cell = None         # where the current stroke has got to
        self.stroke = None            # the character being painted, while a button is held
        self.box_start = None         # first corner, while dragging out a rectangle
        self.panning = False
        self.pan_keys = set()
        self.typing = None            # the text so far, while the name box is open
        self.save_after_typing = False
        self.confirm_leave = False

        self.camera = arcade.Camera2D()
        self.tiles = arcade.SpriteList()
        self.shown = {}               # cell -> (look, sprite)
        self.toolbar = CachedPanel(self._build_toolbar)
        self.palette = CachedPanel(self._build_palette)
        self.name_box = CachedPanel(self._build_name_box)
        self.icons = arcade.SpriteList()
        for i, ch in enumerate(TILES):
            left, bottom, _, _ = self._palette_rect(i)
            texture = cached_picture(ch, EMPTY)
            icon = arcade.Sprite(texture, fit(texture, 22), left + 16, bottom + 14)
            icon.color = TINTS.get(ch, WHITE)
            self.icons.append(icon)
        self.help = arcade.Text("", 10, 9, UI_MUTED, 11)
        self._size_changed()
        self.refresh()
        self._look_at_start()

    # ---------- the level ----------
    @property
    def unsaved(self):
        return self.level.rows != self.saved_rows or (self.level.name, self.level.sky) != self.saved_look

    def tile_at(self, cell):
        return self.level.rows[cell[0]][cell[1]]

    def set_cells(self, cells, ch):
        """Change some tiles. The caller has already remembered the old state for undo."""
        level, changes = self.level, {}
        for r, c in cells:
            if 0 <= r < level.height and 0 <= c < level.width:
                changes.setdefault(r, set()).add(c)
        if not changes:
            return
        rows = level.rows
        if ch == "P":     # there is only ever one start
            r = min(changes)
            changes = {r: {min(changes[r])}}
            rows = [row.replace("P", EMPTY) for row in rows]
        else:
            rows = list(rows)
        for r, columns in changes.items():
            rows[r] = "".join(ch if c in columns else old for c, old in enumerate(rows[r]))
        if rows != level.rows:
            level.rows = rows
            self.refresh()

    def remember(self):
        self.undo_stack.append(self.level.rows)
        del self.undo_stack[:-UNDO_LIMIT]
        self.redo_stack.clear()

    def forget_if_unchanged(self):
        """An edit that changed nothing should not need undoing."""
        if self.undo_stack and self.undo_stack[-1] == self.level.rows:
            self.undo_stack.pop()

    def step_history(self, source, target):
        if source and self.stroke is None:
            target.append(self.level.rows)
            self.level.rows = source.pop()
            self._size_changed()
            self.refresh()

    def resize(self, columns=0, rows=0):
        """Add or remove columns inside the right edge, and rows inside the top edge."""
        level = self.level
        columns = clamp(level.width + columns, MIN_COLS, MAX_COLS) - level.width
        rows = clamp(level.height + rows, MIN_ROWS, MAX_ROWS) - level.height
        if not columns and not rows:
            self.window.toast.show(f"Levels can be {MIN_COLS} x {MIN_ROWS} to {MAX_COLS} x {MAX_ROWS}")
            return
        self.remember()
        grid = level.rows
        if columns > 0:      # ground carries on into the new columns
            grid = [row[:-1] + ("#" if row[-2] == "#" else EMPTY) * columns + row[-1] for row in grid]
        elif columns < 0:
            grid = [row[:columns - 1] + row[-1] for row in grid]
        if rows > 0:         # so do the side walls
            wall = "".join(ch if ch == "#" and c in (0, len(grid[0]) - 1) else EMPTY
                           for c, ch in enumerate(grid[1]))
            grid = [grid[0]] + [wall] * rows + grid[1:]
        elif rows < 0:
            grid = [grid[0]] + grid[1 - rows:]
        level.rows = grid
        self._size_changed()
        self.refresh()

    # ---------- showing the level ----------
    def refresh(self):
        """Update only the sprites whose look has changed."""
        rows = self.level.rows
        slopes, covered = find_slopes(rows)
        looks = {}
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch == EMPTY or (r, c) in covered:
                    continue
                if (r, c) in slopes:
                    looks[r, c] = ("slope", slopes[r, c])
                else:
                    looks[r, c] = (ch, cached_picture(ch, rows[r - 1][c] if r else EMPTY))
        height = len(rows)
        for cell in [cell for cell, (look, _) in self.shown.items() if looks.get(cell) != look]:
            self.shown.pop(cell)[1].remove_from_sprite_lists()
        for (r, c), look in looks.items():
            if (r, c) in self.shown:
                continue
            kind, what = look
            x, y = (c + 0.5) * TILE, (height - r - 0.5) * TILE
            if kind == "slope":
                texture, scale = assets.slope(*what), TILE / 128
                x += (what[1] - 1) * TILE / 2
            else:
                texture, scale = what, fit(what, TILE)
            sprite = arcade.Sprite(texture, scale, x, y)
            sprite.color = TINTS.get(kind, WHITE)
            self.tiles.append(sprite)
            self.shown[r, c] = look, sprite

    def _size_changed(self):
        """Redraw the grid. Rows are measured from the bottom, so sprites are placed afresh."""
        size = (self.level.width, self.level.height)
        if getattr(self, "grid_size", None) == size:
            return
        self.grid_size = size
        self.tiles.clear()
        self.shown.clear()
        w, h = size[0] * TILE, size[1] * TILE
        points = []
        for x in range(0, w + 1, TILE):
            points += [(x, 0), (x, h)]
        for y in range(0, h + 1, TILE):
            points += [(0, y), (w, y)]
        self.paper, self.grid = ShapeElementList(), ShapeElementList()
        self.paper.append(create_rectangle_filled(w / 2, h / 2, w, h, (28, 44, 78, 255)))
        self.grid.append(create_lines(points, (150, 190, 230, 40)))

    def _look_at_start(self):
        for r, row in enumerate(self.level.rows):
            if "P" in row:
                self.camera.position = row.index("P") * TILE, (self.level.height - r) * TILE
        self.move_camera(0, 0)

    def move_camera(self, dx, dy):
        """Keep the level in the space between the panels."""
        zoom = self.camera.zoom
        x, y = self.camera.position
        x, y = x + dx, y + dy

        def limit(value, size, before, after, screen):
            low = (screen / 2 - before) / zoom - TILE
            high = size - (screen / 2 - after) / zoom + TILE
            return (low + high) / 2 if low > high else clamp(value, low, high)

        self.camera.position = (
            limit(x, self.level.width * TILE, SIDE, 0, SCREEN_WIDTH),
            limit(y, self.level.height * TILE, BOTTOM, SCREEN_HEIGHT - TOP, SCREEN_HEIGHT))

    def world_point(self, x, y):
        zoom, (cx, cy) = self.camera.zoom, self.camera.position
        return cx + (x - SCREEN_WIDTH / 2) / zoom, cy + (y - SCREEN_HEIGHT / 2) / zoom

    def cell_at(self, x, y):
        """(row, column) under a point on the screen; may be outside the level."""
        wx, wy = self.world_point(x, y)
        return self.level.height - 1 - int(wy // TILE), int(wx // TILE)

    def over_level(self, x, y):
        r, c = self.cell_at(x, y)
        return (x > SIDE and BOTTOM < y < TOP and self.typing is None
                and 0 <= r < self.level.height and 0 <= c < self.level.width)

    # ---------- panels ----------
    @staticmethod
    def _palette_rect(i):
        return 8, TOP - 38 - i * 30, SIDE - 16, 28

    def _build_palette(self, panel, brush, hover, size, sky):
        panel.box(0, BOTTOM, SIDE, TOP - BOTTOM, (8, 16, 36, 245), (74, 114, 164, 160))
        for i, (ch, (name, _)) in enumerate(TILES.items()):
            rect = self._palette_rect(i)
            panel.button(f"tile {ch}", rect, hover=hover, active=ch == brush)
            panel.label(name, rect[0] + 36, rect[1] + 14, UI_GOLD if ch == brush else TEXT_COLOR, 11, anchor="left")
        for bottom, text, less, more in ((60, f"Width {size[0]}", "columns -1", "columns 1"),
                                         (32, f"Height {size[1]}", "rows -1", "rows 1")):
            panel.label(text, 12, bottom + 12, anchor="left")
            panel.button(less, (104, bottom, 34, 24), "-", hover=hover, size=14)
            panel.button(more, (144, bottom, 34, 24), "+", hover=hover, size=14)

    def _build_toolbar(self, panel, name, unsaved, sky, can_undo, can_redo, hover, leaving):
        panel.box(0, TOP, SCREEN_WIDTH, SCREEN_HEIGHT - TOP, (8, 16, 36, 245), (74, 114, 164, 160))
        panel.box(0, 0, SCREEN_WIDTH, BOTTOM, (8, 16, 36, 245), (74, 114, 164, 160))
        left = 8
        for key, text, width in (("leave", "Leave without saving?" if leaving else "Back", 160 if leaving else 60),
                                 ("save", "Save", 60), ("test", "Test (F5)", 90),
                                 ("undo", "Undo", 60), ("redo", "Redo", 60), ("sky", f"Sky: {sky}", 130)):
            faded = (key == "undo" and not can_undo) or (key == "redo" and not can_redo)
            panel.button(key, (left, TOP + 7, width, 30), text, hover=hover,
                         active=key == "test" or (key == "leave" and leaving),
                         color=(90, 110, 140) if faded else TEXT_COLOR)
            left += width + 8
        panel.button("rename", (left, TOP + 7, SCREEN_WIDTH - left - 8, 30),
                     f"{name or 'Untitled'}{'  (not saved)' if unsaved else ''}", hover=hover, color=UI_GOLD)

    def _build_name_box(self, panel, text, hover):
        x, y = SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2
        panel.box(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT, (4, 6, 18, 175))
        panel.box(x - 220, y - 90, 440, 180, (10, 20, 44, 250), UI_CYAN, 2)
        panel.label("Name your level", x, y + 60, size=16, bold=True)
        panel.box(x - 190, y - 6, 380, 40, (4, 10, 24, 255), UI_GOLD)
        shown = readable(text)
        panel.label(f"{text}|" if shown == text else f"|{shown}", x, y + 14, size=15)
        panel.button("name_ok", (x - 190, y - 66, 180, 38), "OK  (Enter)", hover=hover, active=True)
        panel.button("name_cancel", (x + 10, y - 66, 180, 38), "Cancel  (Esc)", hover=hover)

    def on_draw(self):
        self.clear()
        level = self.level
        with self.camera.activate():
            self.paper.draw()
            self.tiles.draw()
            self.grid.draw()
            self._draw_cursor()
        self.palette.draw(self.brush, self.hover, (level.width, level.height), level.sky)
        self.icons.draw()
        self.toolbar.draw(level.title, self.unsaved or not level.path, level.sky, bool(self.undo_stack), bool(self.redo_stack),
                          self.hover, self.confirm_leave)
        set_text(self.help, self._help_text())
        self.help.draw()
        if self.typing is not None:
            self.name_box.draw(self.typing, self.hover)
        self.window.toast.draw()

    def _draw_cursor(self):
        if self.box_start:
            (r1, c1), (r2, c2) = self.box_start, self.cell_at(*self.mouse)
        elif self.over_level(*self.mouse):
            (r1, c1) = (r2, c2) = self.cell_at(*self.mouse)
        else:
            return
        left, top = min(c1, c2) * TILE, (self.level.height - min(r1, r2)) * TILE
        rect = arcade.LBWH(left, top - (abs(r1 - r2) + 1) * TILE, (abs(c1 - c2) + 1) * TILE, (abs(r1 - r2) + 1) * TILE)
        arcade.draw_rect_filled(rect, (*UI_GOLD, 50))
        arcade.draw_rect_outline(rect, UI_GOLD, 2)

    def _help_text(self):
        if self.hover and self.hover.startswith("tile "):
            name, hint = TILES[self.hover[5:]]
            return f"{name}: {hint}"
        text = ("Left-drag: paint   Right-drag: erase   Shift+drag: fill a box   "
                "Arrows/WASD or middle-drag: move   Wheel: zoom   Ctrl+Z/Y: undo/redo")
        if self.over_level(*self.mouse):
            r, c = self.cell_at(*self.mouse)
            under = TILES.get(self.tile_at((r, c)), ("Empty",))[0]
            text += f"   |   {c + 1}, {self.level.height - r}: {under}"
        return text

    # ---------- actions ----------
    def _do(self, action, amount=1):
        if action != "leave":
            self.confirm_leave = False
        if action.startswith("tile "):
            self.brush = action[5:]
        elif action.startswith(("columns ", "rows ")):
            what, step = action.split()
            self.resize(**{what: int(step) * amount})
            self.move_camera(0, 0)
        elif action == "undo":
            self.step_history(self.undo_stack, self.redo_stack)
        elif action == "redo":
            self.step_history(self.redo_stack, self.undo_stack)
        elif action == "sky":
            names = list(SKIES)
            self.level.sky = names[(names.index(self.level.sky) + 1) % len(names)]
        elif action == "save":
            self.save()
        elif action == "rename":
            self.ask_name(save=False)
        elif action == "name_ok":
            self.finish_typing()
        elif action == "name_cancel":
            self.typing = None
        elif action == "test":
            self.test()
        elif action == "leave":
            if self.unsaved and not self.confirm_leave:
                self.confirm_leave = True
            else:
                self.window.show_level_list()

    def test(self):
        errors, warnings = check(self.level)
        if errors:
            self.window.toast.show(errors[0], 3.0)
            return
        if warnings:
            self.window.toast.show(warnings[0], 5.0)
        self.end_stroke()
        self.pan_keys.clear()
        self.panning = False
        self.window.play_level(self.level, lambda: self.window.show_view(self))

    def save(self):
        """Save under the level's name; a renamed level replaces its old file."""
        level, old = self.level, self.level.path
        path = custom_path(level.name)
        if not path:
            self.ask_name(save=True)
            return
        if path != old and path.exists():
            self.window.toast.show("You already have a level with that name", 3.0)
            self.ask_name(save=True)
            return
        try:
            level.save(path)
            if old and old != path:
                old.unlink(missing_ok=True)
        except OSError:
            self.window.toast.show("Save failed (disk error)", 3.0)
            return
        self.saved_rows, self.saved_look = level.rows, (level.name, level.sky)
        errors, warnings = check(level)
        problems = errors + warnings
        self.window.toast.show(f"Saved. Note: {problems[0]}" if problems else f"Saved {level.title}", 3.0)

    def ask_name(self, save):
        self.end_stroke()
        self.pan_keys.clear()
        self.typing = self.level.name
        self.save_after_typing = save

    def finish_typing(self):
        name = self.typing.strip()
        if not custom_path(name):
            self.window.toast.show("Type a name with letters or numbers")
            return
        self.level.name = name
        self.typing = None
        if self.save_after_typing:
            self.save()

    # ---------- painting ----------
    def start_stroke(self, ch, box):
        self.confirm_leave = False
        self.remember()
        self.stroke = ch
        self.last_cell = self.cell_at(*self.mouse)
        if box and ch != "P":
            self.box_start = self.last_cell
        else:
            self.set_cells([self.last_cell], ch)

    def continue_stroke(self):
        """Paint every cell between the last mouse position and this one, so fast strokes have no gaps."""
        cell = self.cell_at(*self.mouse)
        if self.box_start or cell == self.last_cell:
            return
        (r1, c1), (r2, c2) = self.last_cell, cell
        steps = max(abs(r2 - r1), abs(c2 - c1))
        line = [(round(r1 + (r2 - r1) * i / steps), round(c1 + (c2 - c1) * i / steps)) for i in range(1, steps + 1)]
        self.set_cells(line[-1:] if self.stroke == "P" else line, self.stroke)
        self.last_cell = cell

    def end_stroke(self):
        if self.stroke is None:
            return
        if self.box_start:
            (r1, c1), (r2, c2) = self.box_start, self.cell_at(*self.mouse)
            self.set_cells([(r, c) for r in range(min(r1, r2), max(r1, r2) + 1)
                            for c in range(min(c1, c2), max(c1, c2) + 1)], self.stroke)
        self.stroke = self.box_start = None
        self.forget_if_unchanged()

    # ---------- input ----------
    def button_at(self, x, y):
        if self.typing is not None:
            return self.name_box.button_at(x, y)
        return self.toolbar.button_at(x, y) or self.palette.button_at(x, y)

    def on_update(self, dt):
        dt = self.window.tick(dt)
        if self.pan_keys:
            dx = sum(PAN_KEYS[key][0] for key in self.pan_keys)
            dy = sum(PAN_KEYS[key][1] for key in self.pan_keys)
            step = PAN_SPEED * dt / self.camera.zoom
            self.move_camera(dx * step, dy * step)

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse = (x, y)
        self.hover = self.button_at(x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        self.on_mouse_motion(x, y, 0, 0)
        if button == arcade.MOUSE_BUTTON_LEFT and self.hover:
            self._do(self.hover, 10 if modifiers & KEY.MOD_SHIFT else 1)
            self.hover = self.button_at(x, y)
        elif self.over_level(x, y) and self.stroke is None:
            if button == arcade.MOUSE_BUTTON_MIDDLE:
                self.panning = True
            else:
                erase = button == arcade.MOUSE_BUTTON_RIGHT
                self.start_stroke(EMPTY if erase else self.brush, bool(modifiers & KEY.MOD_SHIFT))

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        self.mouse = (x, y)
        if self.panning:
            self.move_camera(-dx / self.camera.zoom, -dy / self.camera.zoom)
        elif self.stroke is not None:
            self.continue_stroke()

    def on_mouse_release(self, x, y, button, modifiers):
        self.mouse = (x, y)
        if button == arcade.MOUSE_BUTTON_MIDDLE:
            self.panning = False
        else:
            self.end_stroke()

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        """Zoom around the mouse."""
        if self.typing is not None:
            return
        before = self.world_point(x, y)
        self.camera.zoom = clamp(self.camera.zoom * 1.15 ** scroll_y, 0.2, 2.0)
        after = self.world_point(x, y)
        self.move_camera(before[0] - after[0], before[1] - after[1])

    def on_text(self, text):
        if self.typing is not None and text.isprintable():
            self.typing = (self.typing + text)[:NAME_LIMIT]

    def on_key_press(self, key, modifiers):
        if self.typing is not None:
            if key in (KEY.ENTER, KEY.NUM_ENTER):
                self._do("name_ok")
            elif key == KEY.ESCAPE:
                self._do("name_cancel")
            elif key == KEY.BACKSPACE:
                self.typing = self.typing[:-1]
        elif modifiers & CTRL:
            again = key == KEY.Z and modifiers & KEY.MOD_SHIFT
            action = "redo" if again else {KEY.Z: "undo", KEY.Y: "redo", KEY.S: "save"}.get(key)
            if action:
                self._do(action)
        elif key == KEY.F5:
            self._do("test")
        elif key == KEY.ESCAPE:
            self._do("leave")
        elif key in PAN_KEYS:
            self.pan_keys.add(key)

    def on_key_release(self, key, modifiers):
        self.pan_keys.discard(key)

    def on_hide_view(self):
        self.pan_keys.clear()
