# SPDX-License-Identifier: OFL-1.1
"""Embed sample-only subsets of the ACTUAL merged fonts in a portable preview."""
import base64
import json
import logging
from io import BytesIO
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
template = (ROOT / 'scripts/specimen.template.html').read_text()
config = json.loads((ROOT / 'font-project.json').read_text())
template = template.replace('{{FONT_VERSION}}', config['version'])
data = {
    'punctuation': '，。！？；：“”‘’（）【】《》、……——',
    'ascii': ',.!?;:\'" () [] {} <> / \\ @ # $ % & * + - = _ ~',
    'code': 'const name = "你好，Hampe";\nconst ready = name.length === 8;\n// != === -> <= >= 0O 1lI'
}
points = set(map(ord, template + json.dumps(data, ensure_ascii=False))) | set(range(32, 127))
data['sample'] = ''.join(map(chr, sorted(points)))
logging.basicConfig(level=logging.ERROR)
faces = []
for variant in ('Sans', 'Mono'):
    for style, weight in [('Regular', 400), ('Medium', 500), ('Bold', 700)]:
        font = TTFont(ROOT / 'dist/ttf' / f'Hampe{variant}-{style}.ttf', recalcTimestamp=False)
        if font['name'].getDebugName(5) != 'Version ' + config['version']:
            raise ValueError('Specimen input font version does not match project configuration')
        options = subset.Options()
        options.name_IDs = ['*']
        options.name_languages = ['*']
        options.layout_features = ['*']
        options.recalc_timestamp = False
        sub = subset.Subsetter(options=options)
        sub.populate(unicodes=sorted(points & set(font.getBestCmap())))
        sub.subset(font)
        font.flavor = 'woff2'
        output = BytesIO()
        font.save(output)
        encoded = base64.b64encode(output.getvalue()).decode()
        faces.append(f'@font-face{{font-family:"Hampe {variant}";src:url("data:font/woff2;base64,{encoded}") format("woff2");font-weight:{weight};font-style:normal;font-display:swap}}')
standalone = template.replace('/* FONT_FACES */', '\n'.join(faces)).replace('/* SPECIMEN_DATA */', json.dumps(data, ensure_ascii=False))
(ROOT / 'specimen.html').write_text(standalone)
site = ROOT / 'docs'
site.mkdir(exist_ok=True)
(site / 'index.html').write_text(standalone)
(site / '.nojekyll').touch()
for notice in ('OFL.txt', 'UPSTREAM-NOTICES.txt'):
    (site / notice).write_bytes((ROOT / notice).read_bytes())
(ROOT / '.build').mkdir(exist_ok=True)
full = template.replace('/* FONT_FACES */', '@import url("../web.css");').replace('/* SPECIMEN_DATA */', json.dumps(data, ensure_ascii=False))
(ROOT / '.build/specimen-full.html').write_text(full)
print(json.dumps({'file': str(ROOT / 'specimen.html'), 'bytes': len(standalone.encode())}))
