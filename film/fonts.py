"""Pin optical size and weight for consistent text metrics across machines."""

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

for w in [450, 620, 750, 900]:
    f = TTFont("assets/dm-sans.woff2")
    instantiateVariableFont(f, {"opsz": 14 if w < 700 else 40, "wght": w}, inplace=True)
    f.flavor = None
    f.save(f"build/dm{w}.ttf")
