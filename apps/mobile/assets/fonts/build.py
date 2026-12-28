"""Builds the app's three reading fonts: STIX Two Text, plus the math signs it lacks from STIX Two Math.

Only needed when src/math/runs.ts learns new signs:
    npm pack @expo-google-fonts/stix-two-math && tar xzf *.tgz
    uv run --with fonttools --with brotli assets/fonts/build.py package/400Regular/STIXTwoMath_400Regular.ttf
"""

import io
import re
import sys
from pathlib import Path

from fontTools.merge import Merger
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
TEXT = HERE.parents[1] / "node_modules/@expo-google-fonts/stix-two-text"
signs = {ord(c) for c in (HERE.parents[1] / "src/math/runs.ts").read_text() if ord(c) > 126}
signs |= set(range(0x1D538, 0x1D56C)) | set(range(0x1D49C, 0x1D537)) | set(range(0x1D7D8, 0x1D7E2))  # 𝔼, 𝒪, 𝔤, 𝟙


def subset(font, chars, features):
    options = Options(layout_features=features, notdef_outline=True, hinting=False, drop_tables=["MATH", "DSIG", "GDEF"] if not features else ["DSIG"])
    s = Subsetter(options)
    s.populate(unicodes=chars)
    s.subset(font)
    return font


def saved(font):
    f = io.BytesIO()
    font.save(f)
    f.seek(0)
    return f


for folder, name in [("400Regular", "Regular"), ("400Regular_Italic", "Italic"), ("600SemiBold", "SemiBold")]:
    text = TTFont(next((TEXT / folder).glob("*.ttf")))
    have = set(text.getBestCmap())
    math = subset(TTFont(sys.argv[1]), signs - have, [])
    lack = signs - have - set(math.getBestCmap())
    merged = Merger().merge([saved(subset(text, have, ["kern", "mark", "mkmk", "ccmp", "liga"])), saved(math)])
    for table in ("hhea", "OS/2"):  # keep the text font's line height, not the taller math one
        for field in ("ascent", "descent", "lineGap", "sTypoAscender", "sTypoDescender", "sTypoLineGap", "usWinAscent", "usWinDescent"):
            if hasattr(text[table], field):
                setattr(merged[table], field, getattr(text[table], field))
    out = HERE / f"Florilegium-{name}.ttf"
    for record in merged["name"].names:
        if record.nameID in (1, 3, 4, 6, 16):
            record.string = f"Florilegium {name}" if record.nameID in (3, 4) else f"Florilegium-{name}" if record.nameID == 6 else "Florilegium"
    merged.save(out)
    merged.flavor = "woff2"
    merged.save(out.with_suffix(".woff2"))
    print(f"{name}: {len(merged.getBestCmap())} characters, {out.stat().st_size // 1024} KB ttf, {out.with_suffix('.woff2').stat().st_size // 1024} KB woff2; in neither font: {''.join(map(chr, sorted(lack)))}")
