# Builds dist/BenAndAlice.exe (Windows, one file, no Python needed):
#   pip install arcade pyinstaller
#   pyinstaller BenAndAlice.spec
from glob import glob
from pathlib import Path

import arcade

# The pictures the game borrows from arcade, which PyInstaller does not pack by itself
IMAGES = "resources/assets/images"
borrowed = [(str(Path(arcade.__file__).parent / IMAGES / folder), f"arcade/{IMAGES}/{folder}")
            for folder in ("items", "enemies", "tiles")]

a = Analysis(
    ["Ben_and_Alice_plat.py"],
    datas=[(png, ".") for png in glob("*.png")] + [("levels/*.txt", "levels")] + borrowed,
)
exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas,
    name="BenAndAlice",
    icon="ben_preview.png",
    console=False,
    upx=False,
)
