"""
Ben & Alice - a tag-team platformer with a level editor.

Install:  pip install arcade
Run:      python Ben_and_Alice_plat.py

Controls:
  Left/Right or A/D   Move the active hero
  Space/Up/W          Jump
  Up/Down or W/S      Climb ladders
  F or X              Attack (Ben shoots an arrow, Alice slashes her sword)
  TAB or Q            Switch active hero (Ben <-> Alice)
  E                   Call partner to your side
  F5                  Save game
  P or ESC            Pause
  R                   Retry from the last checkpoint

Where things are:
  levels/             The game's levels, as text files you can read
  my_levels/          Levels you make in the editor
  benalice/config.py  Speeds, timings, difficulty and colours
  benalice/hero.py    How Ben and Alice move
  benalice/play.py    The rules of the game
  benalice/editor.py  The level editor
"""
from benalice.app import main

if __name__ == "__main__":
    main()
