# SPDX-License-Identifier: OFL-1.1
"""Build static Hampe Sans/Mono TTF and WOFF2 from locked, unmodified upstreams."""
import argparse
import copy
import hashlib
import html
import json
import logging
import re
import unicodedata
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
from pathlib import Path

from fontTools import subset
from fontTools.merge import Merger, Options as MergeOptions
from fontTools.misc.transform import Transform
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.ttProgram import Program
from fetch_sources import fetch_sources

ROOT = Path(__file__).resolve().parents[1]
CJK_PUNCTUATION = {ord(c) for c in '—‘’“”…、。〈〉《》「」『』【】〔〕〖〗〘〙〚〛〝〞〟'}
DROP_TABLES = ['STAT', 'BASE', 'vhea', 'vmtx', 'VORG', 'meta', 'DSIG']
MONO_LAYOUT = ['ccmp', 'locl', 'mark', 'mkmk']

def remap_feature_names(font, start):
    ids = sorted({record.nameID for record in font['name'].names if record.nameID >= 256})
    mapping = {old: start + index for index, old in enumerate(ids)}
    records = []
    for record in font['name'].names:
        if record.nameID in mapping:
            clone = copy.deepcopy(record)
            clone.nameID = mapping[record.nameID]
            records.append(clone)
    for tag in ('GSUB', 'GPOS'):
        if tag not in font or not font[tag].table.FeatureList:
            continue
        for feature in font[tag].table.FeatureList.FeatureRecord:
            params = feature.Feature.FeatureParams
            if params:
                for attribute in ('UINameID', 'SubfamilyNameID', 'FeatUILabelNameID', 'FeatUITooltipTextNameID', 'SampleTextNameID', 'FirstParamUILabelNameID'):
                    old = getattr(params, attribute, 0)
                    if old in mapping:
                        setattr(params, attribute, mapping[old])
    return records

def source_language_systems(font):
    result = {}
    for tag in ('GSUB', 'GPOS'):
        if tag not in font:
            continue
        table = font[tag].table
        result[tag] = {}
        for record in table.ScriptList.ScriptRecord:
            script = record.Script
            default = script.DefaultLangSys
            result[tag][record.ScriptTag] = {
                'languages': {item.LangSysTag for item in script.LangSysRecord},
                'common_features': {table.FeatureList.FeatureRecord[index].FeatureTag for index in default.FeatureIndex if table.FeatureList.FeatureRecord[index].FeatureTag != 'locl'} if default else set(),
            }
    return result

def inherit_source_features_for_added_languages(font, original):
    """CJK-added language systems must retain the western font's common features.

    LangSys tables are complete feature lists, not overrides of DefaultLangSys.
    Preserve original language-specific behavior and do not inherit default locl.
    """
    for tag, originals in original.items():
        if tag not in font:
            continue
        table = font[tag].table
        for record in table.ScriptList.ScriptRecord:
            source = originals.get(record.ScriptTag)
            script = record.Script
            if source is None or script.DefaultLangSys is None:
                continue
            defaults = {index for index in script.DefaultLangSys.FeatureIndex if table.FeatureList.FeatureRecord[index].FeatureTag in source['common_features']}
            for language in script.LangSysRecord:
                if language.LangSysTag in source['languages']:
                    continue
                system = language.LangSys
                system.FeatureIndex = sorted(set(system.FeatureIndex) | defaults)
                system.FeatureCount = len(system.FeatureIndex)

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def strip_tables(font):
    for tag in DROP_TABLES:
        if tag in font:
            del font[tag]

def subset_font(font, codepoints, mono_cjk=False):
    options = subset.Options()
    options.layout_features = MONO_LAYOUT if mono_cjk else ['*']
    options.layout_scripts = ['*']
    options.name_IDs = ['*']
    options.name_languages = ['*']
    options.name_legacy = True
    options.notdef_outline = not mono_cjk
    options.recalc_timestamp = False
    sub = subset.Subsetter(options=options)
    sub.populate(unicodes=sorted(codepoints))
    sub.subset(font)
    font.flavor = None
    strip_tables(font)
    return font

def repair_mono_ligatures(font):
    """Retain the original multi-cell ink, align its origin and restore its advance."""
    table = font['GSUB'].table
    wanted = {}
    for feature in table.FeatureList.FeatureRecord:
        if feature.FeatureTag not in ('liga', 'clig', 'dlig'):
            continue
        for index in feature.Feature.LookupListIndex:
            lookup = table.LookupList.Lookup[index]
            for original in lookup.SubTable:
                sub = getattr(original, 'ExtSubTable', original)
                if not hasattr(sub, 'ligatures'):
                    continue
                for first, ligatures in sub.ligatures.items():
                    for ligature in ligatures:
                        components = [first] + ligature.Component
                        advance = sum(font['hmtx'][glyph][0] for glyph in components)
                        old = wanted.get(ligature.LigGlyph)
                        if old is not None and old != advance:
                            raise ValueError('Ligature has incompatible component widths: ' + ligature.LigGlyph)
                        wanted[ligature.LigGlyph] = advance
    replacements = {}
    for name, advance in wanted.items():
        old_advance, old_lsb = font['hmtx'][name]
        shift = advance - old_advance
        if not shift:
            continue
        original = font['glyf'][name]
        coordinates, endpoints, flags = original.getCoordinates(font['glyf'])
        glyph = Glyph()
        glyph.numberOfContours = len(endpoints)
        glyph.coordinates = coordinates.copy()
        glyph.endPtsOfContours = list(endpoints)
        glyph.flags = bytearray(flags)
        glyph.program = Program()
        glyph.program.fromBytecode([])
        # Upstream ligatures are drawn backwards from their final character cell.
        # Translation preserves every point and curve; only the origin changes.
        glyph.coordinates.translate((shift, 0))
        glyph.recalcBounds(font['glyf'])
        replacements[name] = glyph
        font['hmtx'][name] = (advance, old_lsb + shift)
    for name, glyph in replacements.items():
        font['glyf'][name] = glyph
    return len(wanted)

def anchor_transform(anchor, transform):
    if anchor is not None:
        anchor.XCoordinate, anchor.YCoordinate = map(round, transform.transformPoint((anchor.XCoordinate, anchor.YCoordinate)))

def transform_mark_anchors(font, transforms):
    if 'GPOS' not in font:
        return
    for lookup in font['GPOS'].table.LookupList.Lookup:
        for original in lookup.SubTable:
            table = original.ExtSubTable if lookup.LookupType == 9 else original
            typ = original.ExtensionLookupType if lookup.LookupType == 9 else lookup.LookupType
            if typ not in (4, 5, 6):
                continue
            coverage = table.Mark1Coverage if typ == 6 else table.MarkCoverage
            array = table.Mark1Array if typ == 6 else table.MarkArray
            for glyph, record in zip(coverage.glyphs, array.MarkRecord):
                if glyph in transforms:
                    anchor_transform(record.MarkAnchor, transforms[glyph])
            if typ == 4:
                for glyph, record in zip(table.BaseCoverage.glyphs, table.BaseArray.BaseRecord):
                    if glyph in transforms:
                        for anchor in record.BaseAnchor:
                            anchor_transform(anchor, transforms[glyph])
            elif typ == 5:
                for glyph, attach in zip(table.LigatureCoverage.glyphs, table.LigatureArray.LigatureAttach):
                    if glyph in transforms:
                        for component in attach.ComponentRecord:
                            for anchor in component.LigatureAnchor:
                                anchor_transform(anchor, transforms[glyph])
            else:
                for glyph, record in zip(table.Mark2Coverage.glyphs, table.Mark2Array.Mark2Record):
                    if glyph in transforms:
                        for anchor in record.Mark2Anchor:
                            anchor_transform(anchor, transforms[glyph])

def mono_cjk(font, cell, scale):
    # This scales outlines AND OpenType positioning, then restores the shared em.
    old_upem = font['head'].unitsPerEm
    scale_upem(font, round(old_upem * scale))
    font['head'].unitsPerEm = old_upem
    mapped = defaultdict(list)
    for cp, glyph in font.getBestCmap().items():
        mapped[glyph].append(cp)
    glyphset = font.getGlyphSet()
    transforms = {}
    replacements = {}
    for glyph in font.getGlyphOrder():
        advance, lsb = font['hmtx'][glyph]
        cps = mapped.get(glyph, [])
        targets = set()
        for cp in cps:
            char = chr(cp)
            if unicodedata.category(char) in ('Mn', 'Me', 'Cf'):
                targets.add(0)
            elif cp in CJK_PUNCTUATION or unicodedata.east_asian_width(char) in ('F', 'W'):
                targets.add(cell * 2)
            else:
                targets.add(cell)
        if len(targets) > 1:
            # Shared whitespace aliases may differ in Unicode width; use the larger cell.
            target = max(targets)
        elif targets:
            target = targets.pop()
        else:
            target = 0 if advance == 0 else max(cell, round(advance / cell) * cell)
        sx = min(1, target / advance) if advance and target else 1
        dx = (target - advance * sx) / 2 if advance and target else 0
        transform = Transform(sx, 0, 0, 1, dx, 0)
        if sx != 1 or dx:
            recording = DecomposingRecordingPen(glyphset)
            glyphset[glyph].draw(recording)
            pen = TTGlyphPen(None)
            recording.replay(TransformPen(pen, transform))
            replacements[glyph] = pen.glyph()
            transforms[glyph] = transform
        font['hmtx'][glyph] = (target, round(lsb * sx + dx))
    for glyph, replacement in replacements.items():
        font['glyf'][glyph] = replacement
    transform_mark_anchors(font, transforms)

def copyright_text(config, source_copyrights):
    goeist = (ROOT / 'licenses/Goeist-OFL.txt').read_text().split('This Font Software')[0].strip()
    wenyuan = (ROOT / 'licenses/WenYuan-LICENSE.md').read_text().split('This Font Software')[0]
    wenyuan = html.unescape(re.sub('<[^>]+>', '', wenyuan)).replace('\u00a0', '').strip()
    return '\n\n'.join([f"Copyright 2026 {config['copyrightOwner']} (integration and build system).", goeist, wenyuan, *sorted(set(source_copyrights))])

def set_names_and_metrics(font, config, variant, style, weight, copyrights):
    family = config['family'] + ' ' + variant
    postscript = config['family'].replace(' ', '') + variant + '-' + style
    legacy_family = family if style in ('Regular', 'Bold') else family + ' ' + style
    legacy_style = style if style in ('Regular', 'Bold') else 'Regular'
    font['name'] = newTable('name')
    font['name'].names = []
    values = {0: copyrights, 1: legacy_family, 2: legacy_style,
              3: config['version'] + ';HAMP;' + postscript, 4: family + ' ' + style,
              5: 'Version ' + config['version'], 6: postscript,
              8: config['copyrightOwner'],
              9: 'Upstream designers and contributors are acknowledged in the copyright notice and bundled licenses.',
              10: 'OFL derivative combining Goeist and WenYuan Rounded SC. Latin from Goeist; CJK from WenYuan Rounded SC.',
              13: 'Licensed under the SIL Open Font License, Version 1.1. See the bundled OFL.txt and licenses directory for complete notices and conditions.',
              14: 'https://openfontlicense.org/open-font-license-official-text/', 16: family, 17: style}
    for name_id, text in values.items():
        font['name'].setName(text, name_id, 3, 1, 0x409)
        # Unicode names avoid legacy Macintosh encoding loss of Chinese notices.
        font['name'].setName(text, name_id, 0, 4, 0)
    epoch = int(config['sourceDateEpoch']) + 2082844800
    font.recalcTimestamp = False
    font['head'].created = font['head'].modified = epoch
    font['head'].fontRevision = 0.1
    font['head'].macStyle = 1 if weight >= 700 else 0
    os2 = font['OS/2']
    os2.usWeightClass = weight
    os2.usWidthClass = 5
    os2.fsType = 0
    os2.achVendID = 'HAMP'
    os2.fsSelection = 128 | (32 if weight >= 700 else 64 if weight == 400 else 0)
    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)
    if variant == 'Mono':
        font['post'].isFixedPitch = 1
        os2.panose.bProportion = 9
        os2.xAvgCharWidth = config['monoCell']
    else:
        font['post'].isFixedPitch = 0
        os2.panose.bProportion = 0
        os2.recalcAvgCharWidth(font)
    # Common line metrics across weights; font-wide Win metrics retain outlying accents.
    ascent, descent = (1160, -295) if variant == 'Sans' else (1392, -346)
    font['hhea'].ascent, font['hhea'].descent, font['hhea'].lineGap = ascent, descent, 0
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = ascent, descent, 0
    os2.usWinAscent = max(ascent, font['head'].yMax)
    os2.usWinDescent = max(-descent, -font['head'].yMin)
    return postscript

def build_one(config, cache, output, work, variant, style, weight, woff2=True):
    logging.basicConfig(level=logging.ERROR)
    stem = 'Goeist' if variant == 'Sans' else 'GoeistMono'
    latin = TTFont(cache / f'{stem}-{style}.woff2', recalcTimestamp=False)
    chinese = TTFont(cache / f'WenYuanRoundedSC-{style}.ttf', recalcTimestamp=False)
    notices = [f['name'].getDebugName(0) for f in (latin, chinese)]
    keep_latin = set(latin.getBestCmap()) - CJK_PUNCTUATION
    keep_chinese = set(chinese.getBestCmap()) - keep_latin
    assert keep_latin.isdisjoint(keep_chinese)
    ligature_count = repair_mono_ligatures(latin) if variant == 'Mono' else 0
    latin = subset_font(latin, keep_latin)
    chinese = subset_font(chinese, keep_chinese, mono_cjk=variant == 'Mono')
    if variant == 'Mono':
        # Goeist Mono's missing-glyph box is 500 units; keep it on the 600-unit grid.
        _, notdef_lsb = latin['hmtx']['.notdef']
        latin['hmtx']['.notdef'] = (config['monoCell'], notdef_lsb)
        mono_cjk(chinese, config['monoCell'], config['monoCjkScale'])
    feature_names = remap_feature_names(latin, 256) + remap_feature_names(chinese, 1024)
    original_language_systems = source_language_systems(latin)
    temporary = []
    for label, font in [('latin', latin), ('cjk', chinese)]:
        path = work / f'{variant}-{style}-{label}.ttf'
        font.save(path)
        temporary.append(str(path))
    merged = Merger(MergeOptions(drop_tables=DROP_TABLES)).merge(temporary)
    inherit_source_features_for_added_languages(merged, original_language_systems)
    copyrights = copyright_text(config, notices)
    filename = set_names_and_metrics(merged, config, variant, style, weight, copyrights)
    merged['name'].names.extend(feature_names)
    assert set(merged.getBestCmap()) == keep_latin | keep_chinese
    assert len(merged.getGlyphOrder()) < 65536
    ttf = output / 'ttf' / (filename + '.ttf')
    merged.save(ttf)
    record = {'file': ttf.name, 'family': config['family'] + ' ' + variant,
              'style': style, 'weight': weight, 'characters': len(merged.getBestCmap()),
              'glyphs': len(merged.getGlyphOrder()), 'latinCharacters': len(keep_latin),
              'cjkSourceCharacters': len(keep_chinese), 'ttfSha256': sha256(ttf)}
    if variant == 'Mono':
        record['ligaturesRepaired'] = ligature_count
    if woff2:
        web = output / 'woff2' / (filename + '.woff2')
        webfont = TTFont(ttf, recalcTimestamp=False)
        webfont.flavor = 'woff2'
        webfont.save(web)
        record['woff2Sha256'] = sha256(web)
    return record

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--weights', nargs='+', default=None)
    parser.add_argument('--variants', nargs='+', choices=['Sans', 'Mono'], default=['Sans', 'Mono'])
    parser.add_argument('--no-woff2', action='store_true')
    parser.add_argument('--jobs', type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    config = json.loads((ROOT / 'font-project.json').read_text())
    cache = fetch_sources()
    output = args.output.resolve()
    work = ROOT / '.build'
    for folder in [output / 'ttf', output / 'woff2', work]:
        folder.mkdir(parents=True, exist_ok=True)
    records = []
    with ProcessPoolExecutor(max_workers=args.jobs) as executor:
        futures = [executor.submit(build_one, config, cache, output, work, variant, style, weight, not args.no_woff2)
                   for variant in args.variants for style, weight in config['weights'].items()
                   if not args.weights or style in args.weights]
        for future in as_completed(futures):
            record = future.result()
            records.append(record)
            print(json.dumps(record), flush=True)
    # Focused builds can retain already validated variants in the same output tree.
    built = {record['file'] for record in records}
    for path in sorted((output / 'ttf').glob('*.ttf')):
        if path.name in built:
            continue
        font = TTFont(path, recalcTimestamp=False)
        if font['name'].getDebugName(5) != 'Version ' + config['version']:
            raise ValueError('Stale font version in output directory: ' + path.name)
        variant = 'Mono' if 'Mono' in path.stem else 'Sans'
        style = path.stem.rsplit('-', 1)[1]
        western = TTFont(cache / f"{'GoeistMono' if variant == 'Mono' else 'Goeist'}-{style}.woff2")
        latin_count = len(set(western.getBestCmap()) - CJK_PUNCTUATION)
        record = {'file': path.name, 'family': font['name'].getDebugName(16), 'style': style, 'weight': font['OS/2'].usWeightClass,
                  'characters': len(font.getBestCmap()), 'glyphs': len(font.getGlyphOrder()), 'latinCharacters': latin_count,
                  'cjkSourceCharacters': len(font.getBestCmap()) - latin_count, 'ttfSha256': sha256(path)}
        web = output / 'woff2' / (path.stem + '.woff2')
        if web.exists():
            record['woff2Sha256'] = sha256(web)
        records.append(record)
    records.sort(key=lambda row: row['file'])
    (output / 'build-report.json').write_text(json.dumps({'version': config['version'], 'fonts': records}, indent=2) + '\n')

if __name__ == '__main__':
    main()
