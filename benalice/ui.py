"""Panels, buttons and messages, built once and redrawn cheaply until something changes."""
import re

import arcade
from arcade.shape_list import ShapeElementList, create_rectangle_filled, create_rectangle_outline
from pyglet.graphics import Batch

from .config import (
    SCREEN_HEIGHT, SCREEN_WIDTH, TEXT_COLOR, UI_CARD, UI_CARD_ACTIVE, UI_CARD_HOVER, UI_CYAN, UI_GOLD,
)


def inside(x, y, rect):
    left, bottom, width, height = rect
    return left <= x <= left + width and bottom <= y <= bottom + height


def readable(text):
    """Put Hebrew into screen order. The text drawing runs left to right only, which would
    show it back to front. Numbers and Latin words inside keep their own direction."""
    if not any("\u0590" <= ch <= "\u05ff" for ch in text):
        return text
    parts = re.findall(r"[0-9A-Za-z]+(?:[ .,'-]+[0-9A-Za-z]+)*|.", text)
    return "".join(parts[::-1]).translate(str.maketrans("()[]", ")(]["))


def set_text(label, text):
    """Laying out text is slow, so only do it when the words really changed."""
    if label.text != text:
        label.text = text


class Panel:
    """A set of boxes, labels and buttons. All labels are drawn on top of all boxes."""

    def __init__(self):
        self.shapes = ShapeElementList()
        self.batch = Batch()
        self.labels = []
        self.buttons = {}

    def box(self, left, bottom, width, height, fill=None, outline=None, border=1):
        x, y = left + width / 2, bottom + height / 2
        if fill:
            self.shapes.append(create_rectangle_filled(x, y, width, height, fill))
        if outline:
            self.shapes.append(create_rectangle_outline(x, y, width, height, outline, border))

    def label(self, text, x, y, color=TEXT_COLOR, size=11, bold=False, anchor="center"):
        self.labels.append(arcade.Text(text, x, y, color, size, anchor_x=anchor, anchor_y="center",
                                       bold=bold, batch=self.batch))

    def button(self, key, rect, text="", *, hover=None, active=False, size=12, color=TEXT_COLOR, bold=False):
        """`hover` is the key of the button under the mouse."""
        hot = hover == key
        self.buttons[key] = rect
        self.box(*rect, UI_CARD_ACTIVE if active else UI_CARD_HOVER if hot else UI_CARD,
                 UI_GOLD if active else UI_CYAN if hot else (76, 112, 158, 165), 2 if active or hot else 1.5)
        if text:
            self.label(text, rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, color, size, bold)

    def button_at(self, x, y):
        return next((key for key, rect in self.buttons.items() if inside(x, y, rect)), None)

    def draw(self):
        if self.shapes:
            self.shapes.draw()
        self.batch.draw()


class CachedPanel:
    """Rebuilds a panel only when the state it shows has changed."""

    def __init__(self, build):
        self.build = build
        self.state = None
        self.panel = Panel()

    def draw(self, *state):
        if state != self.state:
            self.panel = Panel()
            self.build(self.panel, *state)
            self.state = state
        self.panel.draw()

    def button_at(self, x, y):
        return self.panel.button_at(x, y)


class Toast:
    """A short message near the top that fades away."""

    def __init__(self):
        self.timer = 0.0
        self.label = arcade.Text("", SCREEN_WIDTH / 2, SCREEN_HEIGHT - 65, TEXT_COLOR, 13,
                                 anchor_x="center", anchor_y="center", bold=True)

    def show(self, text, duration=2.0):
        set_text(self.label, text)
        self.timer = duration

    def draw(self):
        if self.timer <= 0:
            return
        alpha = int(min(1.0, self.timer / 0.5) * 235)
        width = max(310, self.label.content_width + 40)
        rect = arcade.LBWH((SCREEN_WIDTH - width) / 2, SCREEN_HEIGHT - 84, width, 38)
        arcade.draw_rect_filled(rect, (12, 42, 74, alpha))
        arcade.draw_rect_outline(rect, (*UI_CYAN, alpha), border_width=1.5)
        if self.label.color[3] != alpha:
            self.label.color = (*TEXT_COLOR, alpha)
        self.label.draw()
