# SPDX-License-Identifier: OFL-1.1
"""Verify actual font binaries, upstream outlines, cmap coverage and shaping."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from build import CJK_PUNCTUATION, ROOT

SAMPLE = 'Hampe ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789 pīnyīn lǜ 中文文渊圆体永国口骨直令，。！？；：“”‘’（）【】《》、……—— ,.!?;:\'"()[]{}<>/\\@#$%&*+-=_~'

def outline(font, cp):
    glyph = font.getBestCmap()[cp]
    pen = DecomposingRecordingPen(font.getGlyphSet())
    font.getGlyphSet()[glyph].draw(pen)
    return pen.value

def shape(path, text, features=None, language=None, script=None):
    command = ['hb-shape', '--output-format=json', '--no-glyph-names']
    if features:
        command.append('--features=' + features)
    if language:
        command.append('--language=' + language)
    if script:
        command.append('--script=' + script)
    result = subprocess.run(command + ['--', str(path), text], capture_output=True, text=True, check=True)
    records = json.loads(result.stdout)
    assert records and all(int(row['g']) > 0 for row in records), (path.name, text, records)
    return records

def feature_names_valid(font):
    ids = {r.nameID for r in font['name'].names}
    for tag in ('GSUB', 'GPOS'):
        if tag not in font:
            continue
        for record in font[tag].table.FeatureList.FeatureRecord:
            params = record.Feature.FeatureParams
            if not params:
                continue
            for attribute in ('UINameID', 'SubfamilyNameID', 'FeatUILabelNameID', 'FeatUITooltipTextNameID', 'SampleTextNameID', 'FirstParamUILabelNameID'):
                value = getattr(params, attribute, 0)
                assert not value or value in ids, (record.FeatureTag, attribute, value)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--fonts', nargs='+', help='Optional file stems for focused validation')
    args = parser.parse_args()
    config = json.loads((ROOT / 'font-project.json').read_text())
    if not args.fonts:
        expected = {f'Hampe{variant}-{style}.ttf' for variant in ('Sans', 'Mono') for style in config['weights']}
        actual = {path.name for path in (args.dist / 'ttf').glob('*.ttf')}
        assert actual == expected, ('Expected six font faces', expected - actual, actual - expected)
    reports = []
    for path in sorted((args.dist / 'ttf').glob('*.ttf')):
        if args.fonts and path.stem not in args.fonts:
            continue
        font = TTFont(path, checkChecksums=2, recalcTimestamp=False)
        # Force all tables to decode; reading only cmap would miss broken layout tables.
        for tag in font.keys():
            _ = font[tag]
        cmap = font.getBestCmap()
        assert set(map(ord, SAMPLE)) <= set(cmap), path.name
        mono = 'Mono' in path.name
        style = path.stem.rsplit('-', 1)[1]
        stem = 'GoeistMono' if mono else 'Goeist'
        latin = TTFont(ROOT / '.cache' / f'{stem}-{style}.woff2')
        cjk = TTFont(ROOT / '.cache' / f'WenYuanRoundedSC-{style}.ttf')
        assert set(cmap) == set(latin.getBestCmap()) | set(cjk.getBestCmap())
        ascii_checked = 0
        for cp in range(32, 127):
            assert outline(font, cp) == outline(latin, cp), (path.name, chr(cp), 'Latin outline')
            assert font['hmtx'][cmap[cp]][0] == latin['hmtx'][latin.getBestCmap()[cp]][0]
            ascii_checked += 1
        han = [cp for cp in cmap if 0x4e00 <= cp <= 0x9fff or 0x3400 <= cp <= 0x4dbf or 0x20000 <= cp <= 0x3347f]
        assert all(font['hmtx'][cmap[cp]][0] == (1200 if mono else 1000) for cp in han)
        for cp in map(ord, '中文永国口骨直令，。！？'):
            if not mono:
                assert outline(font, cp) == outline(cjk, cp), (path.name, chr(cp), 'Chinese outline')
            else:
                original = cjk['glyf'][cjk.getBestCmap()[cp]]
                final = font['glyf'][cmap[cp]]
                for attr in ['xMin', 'xMax', 'yMin', 'yMax']:
                    assert abs(getattr(final, attr) - getattr(original, attr) * 1.2) <= 1, (path.name, chr(cp), attr)
        if mono:
            assert font['post'].isFixedPitch == 1
            assert all(advance % 600 == 0 for advance, _ in font['hmtx'].metrics.values())
            assert all(font['hmtx'][cmap[cp]][0] == 1200 for cp in CJK_PUNCTUATION if cp in cmap)
        feature_names_valid(font)
        family = 'Hampe Mono' if mono else 'Hampe Sans'
        assert font['name'].getDebugName(16) == family
        assert font['name'].getDebugName(5) == 'Version ' + config['version']
        assert font['name'].getDebugName(6) == 'Hampe' + ('Mono' if mono else 'Sans') + '-' + style
        assert font['OS/2'].usWeightClass == config['weights'][style]
        assert font['OS/2'].fsType == 0
        assert font['OS/2'].usWinAscent >= font['head'].yMax
        assert font['OS/2'].usWinDescent >= -font['head'].yMin
        copyright_notice = font['name'].getDebugName(0)
        for expected in ['Aniket Pawar', 'Vercel', 'basement.studio', 'Geist Project Authors', 'Takushun Wu', 'Adobe', 'Tamcy', 'Shanggu', 'Noto', 'Emran Alhaddad', 'SN Pro', 'Hampe']:
            assert expected in copyright_notice, (path.name, expected)
        shape_checked = False
        ligatures_checked = 0
        language_ligatures_checked = 0
        if shutil.which('hb-shape'):
            strings = ['中文 English 0123456789，。！？', 'const hello = "你好，世界！";', '0O 1lI rn m {} [] () != === ->', 'AVATAR To office pīnyīn lǜ', 'a\u0301 e\u0308']
            for text in strings:
                rows = shape(path, text)
                if mono and text != 'a\u0301 e\u0308':
                    expected = sum(font['hmtx'][cmap[ord(c)]][0] for c in text)
                    assert sum(row['ax'] for row in rows) == expected, (path.name, text, rows, expected)
            if mono:
                assert sum(r['ax'] for r in shape(path, '中文')) == sum(r['ax'] for r in shape(path, 'ABCD')) == 2400
                reverse = {g: chr(cp) for cp, g in latin.getBestCmap().items() if 32 <= cp < 127}
                source_table = latin['GSUB'].table
                for feature in source_table.FeatureList.FeatureRecord:
                    if feature.FeatureTag != 'liga':
                        continue
                    for index in feature.Feature.LookupListIndex:
                        for sub in source_table.LookupList.Lookup[index].SubTable:
                            for first, ligatures in sub.ligatures.items():
                                for ligature in ligatures:
                                    components = [first] + ligature.Component
                                    text = ''.join(reverse[g] for g in components)
                                    enabled = shape(path, text)
                                    disabled = shape(path, text, 'liga=0')
                                    assert len(enabled) == 1 and len(disabled) == len(components), (path.name, text, 'Ligature must remain enabled')
                                    width = len(components) * 600
                                    assert sum(r['ax'] for r in enabled) == sum(r['ax'] for r in disabled) == width, (path.name, text, 'Ligature width')
                                    for language in ('en', 'zh-CN', 'zh-TW'):
                                        localized = shape(path, text, language=language, script='latn')
                                        assert len(localized) == 1 and sum(r['ax'] for r in localized) == width, (path.name, language, text, 'Localized programming ligature')
                                        language_ligatures_checked += 1
                                    output_glyph = font['glyf'][font.getGlyphOrder()[int(enabled[0]['g'])]]
                                    source_glyph = latin['glyf'][ligature.LigGlyph]
                                    original_coords = source_glyph.getCoordinates(latin['glyf'])[0]
                                    final_coords = output_glyph.getCoordinates(font['glyf'])[0]
                                    shift = width - latin['hmtx'][ligature.LigGlyph][0]
                                    assert list(final_coords) == [(x + shift, y) for x, y in original_coords], (path.name, text, 'Original ligature ink changed')
                                    ligatures_checked += 1
                assert ligatures_checked > 0
            shape_checked = True
        web = args.dist / 'woff2' / (path.stem + '.woff2')
        if not args.fonts:
            assert web.exists(), ('Missing WOFF2', path.name)
        if web.exists():
            decoded = TTFont(web)
            assert decoded.getBestCmap() == cmap
            assert decoded['hmtx'].metrics == font['hmtx'].metrics
            for tag in ('GSUB', 'GPOS'):
                assert decoded.getTableData(tag) == font.getTableData(tag), (path.name, tag, 'WOFF2 layout tables changed')
        reports.append({'file': path.name, 'characters': len(cmap), 'hanChecked': len(han), 'asciiOutlinesChecked': ascii_checked, 'ligaturesPreservedAndChecked': ligatures_checked, 'languageLigatureChecks': language_ligatures_checked, 'chineseShapeSource': 'WenYuan Rounded SC', 'harfbuzzPassed': shape_checked, 'woff2RoundTripPassed': web.exists(), 'passed': True})
    assert reports, 'No output fonts found'
    output = {'fonts': reports, 'scope': 'Binary tables, coverage, names, copyright, source outlines, CJK widths, shaping and WOFF2 round trip. Platform checks recorded separately.'}
    (args.dist / 'validation.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps(output, indent=2))

if __name__ == '__main__':
    main()
