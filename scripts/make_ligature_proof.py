# SPDX-License-Identifier: OFL-1.1
import base64
import logging
from io import BytesIO
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
logging.basicConfig(level=logging.ERROR)
faces = []
for alias, path in [('Hampe Mono', ROOT / 'dist/ttf/HampeMono-Regular.ttf'), ('Original Goeist Mono', ROOT / '.cache/GoeistMono-Regular.woff2')]:
    font = TTFont(path, recalcTimestamp=False)
    options = subset.Options()
    options.name_IDs = ['*']
    options.name_languages = ['*']
    options.layout_features = ['*']
    options.recalc_timestamp = False
    sub = subset.Subsetter(options=options)
    sub.populate(unicodes=list(range(32, 127)))
    sub.subset(font)
    font.flavor = 'woff2'
    output = BytesIO()
    font.save(output)
    encoded = base64.b64encode(output.getvalue()).decode()
    faces.append(f'@font-face{{font-family:"{alias}";src:url("data:font/woff2;base64,{encoded}") format("woff2");font-weight:400;font-style:normal}}')
template = (ROOT / 'scripts/ligature-proof.template.html').read_text()
(ROOT / 'ligature-proof.html').write_text(template.replace('/* FONT_FACES */', '\n'.join(faces)))
print(ROOT / 'ligature-proof.html')
