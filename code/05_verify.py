"""Verify the recalculated statistics and each regenerated PNG."""
import sys
import subprocess
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "final"
NAMES = ["fig01_1", "fig01_2", "fig02_1", "fig02_2", "fig02_3", "fig03_1",
         "fig03_2", "fig04_1", "fig04_2", "fig05", "fig06", "fig07_1",
         "fig07_2", "fig08", "fig09_1", "fig09_2", "fig10_appendix"]
subprocess.run([sys.executable, str(ROOT / "code" / "additional_analysis" / "verify.py"),
                str(OUT / "recalculated.json")], check=True)
for name in NAMES:
    path = ROOT / "figures" / (name + ".png")
    with Image.open(path) as img:
        assert img.format == "PNG" and 1500 <= img.width <= 1700 and img.height >= 400, name
        img.verify()
    with Image.open(path) as img:
        rgba = img.convert("RGBA")
        assert rgba.getchannel("A").getextrema() == (255, 255), name
        assert all(rgba.getpixel(p) == (255, 255, 255, 255) for p in
                   [(0, 0), (img.width-1, 0), (0, img.height-1), (img.width-1, img.height-1)]), name
print(f"PASS {len(NAMES)} PNG files")
