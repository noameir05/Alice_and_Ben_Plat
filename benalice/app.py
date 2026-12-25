"""The window, and switching between the menu, the game and the editor."""
import arcade

from . import saves
from .config import SCREEN_HEIGHT, SCREEN_TITLE, SCREEN_WIDTH, rules
from .levels import CAMPAIGN_DIR, load_folder
from .sky import Sky
from .ui import Toast


class App(arcade.Window):
    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
        self.campaign, broken = load_folder(CAMPAIGN_DIR)
        if broken or not self.campaign:
            raise SystemExit(f"Cannot read the game's levels in {CAMPAIGN_DIR}: {', '.join(broken) or 'none found'}")
        self.sky = Sky()
        self.toast = Toast()
        self.save_data = saves.read(len(self.campaign))
        self.show_menu()

    def tick(self, dt):
        """Clocks that run on every screen. Returns the time step to use."""
        dt = min(dt, 0.05)
        self.sky.time += dt
        self.toast.timer = max(0.0, self.toast.timer - dt)
        return dt

    # ---------- screens ----------
    def show_menu(self):
        from .menu import MenuView
        self.show_view(MenuView())

    def new_game(self, difficulty):
        from .play import PlayView
        rules.apply(difficulty)
        self.show_view(PlayView(self.campaign, self.show_menu, campaign=True))

    def continue_game(self):
        """Returns False if there is no usable save."""
        from .play import PlayView
        self.save_data = saves.read(len(self.campaign))
        if not self.save_data:
            self.toast.show("No valid save found")
            return False
        rules.apply(self.save_data["difficulty"])
        self.show_view(PlayView(self.campaign, self.show_menu, campaign=True, saved=self.save_data))
        return True

    def play_level(self, level, on_exit):
        """Play one level on its own, without touching the saved game."""
        from .play import PlayView
        self.show_view(PlayView([level], on_exit, campaign=False))

    def show_level_list(self):
        from .level_list import LevelListView
        self.show_view(LevelListView())

    def edit_level(self, level):
        from .editor import EditorView
        self.show_view(EditorView(level))


def main():
    App()
    arcade.run()
