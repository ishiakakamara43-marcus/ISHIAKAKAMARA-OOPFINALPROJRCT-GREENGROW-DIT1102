# PyInstaller build recipe for GreenGrow.
# Build with:  pyinstaller GreenGrow.spec
# Sets the .exe file icon to assets/images/greengrow.ico (no application code is changed).
from pathlib import Path

ROOT = Path(SPECPATH)
ICON = str(ROOT / "assets" / "images" / "greengrow.ico")

a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        ("assets", "assets"),
        ("avatars", "avatars"),
        ("user_images", "user_images"),
        ("database", "database"),
        ("config.example.ini", "."),
    ],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GreenGrow",
    console=False,      # windowed app, no console window
    icon=ICON,          # <-- custom GreenGrow icon on the .exe
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="GreenGrow",
)
