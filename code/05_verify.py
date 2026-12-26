"""Verify the recalculated statistics and each regenerated PNG."""
import sys
import subprocess
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "final"
NAMES = ["fig01_1", "fig01_2", "fig02_1", "fig02_2", "fig02_3", "fig03_1",
         "fig03_2", "fig04_1", "fig04_2", "fig05", "fig06", "fig07_1",
         "fig07_2", "fig08", "fig09_1", "fig09_2", "figA"]
subprocess.run([sys.executable, str(ROOT / "additional_analysis" / "verify.py"),
                str(OUT / "recalculated.json")], check=True)
for name in NAMES:
    path = ROOT / "figures" / (name + ".png")
    with Image.open(path) as img:
        assert img.width >= 800 and img.height >= 400, name
        img.verify()
print(f"PASS {len(NAMES)} PNG files")
