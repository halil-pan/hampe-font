# SPDX-License-Identifier: OFL-1.1
"""Package validated fonts, source, preview and notices for a release."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/releases')
    args = parser.parse_args()
    config = json.loads((ROOT / 'font-project.json').read_text())
    report = json.loads((ROOT / 'dist/build-report.json').read_text())
    validation = json.loads((ROOT / 'dist/validation.json').read_text())
    if report['version'] != config['version'] or len(report['fonts']) != 6:
        raise ValueError('Build report must contain six faces of the current version')
    if len(validation['fonts']) != 6 or not all(row['passed'] and row['woff2RoundTripPassed'] for row in validation['fonts']):
        raise ValueError('All six font faces must pass validation before packaging')
    for row in report['fonts']:
        for folder, name, key in [('ttf', row['file'], 'ttfSha256'), ('woff2', Path(row['file']).with_suffix('.woff2').name, 'woff2Sha256')]:
            path = ROOT / 'dist' / folder / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != row[key]:
                raise ValueError('Binary does not match build report: ' + name)
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output.resolve() / f"Hampe-{config['version']}.zip"
    files = []
    for path in sorted(ROOT.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in {'.git', '.cache', '.build', '.venv', '__pycache__', '.DS_Store'} for part in rel.parts):
            continue
        root_files = {'.gitignore', 'README.md', 'LICENSE', 'OFL.txt', 'UPSTREAM-NOTICES.txt', 'FONTLOG.md', 'QA.md', 'font-project.json', 'sources.lock.json', 'requirements.txt', 'web.css', 'specimen.html', 'ligature-proof.html'}
        allowed = (len(rel.parts) == 1 and rel.name in root_files) or rel.parts[0] in {'scripts', 'licenses', 'docs'}
        allowed |= rel.parts[:2] in {('dist', 'ttf'), ('dist', 'woff2')} or (len(rel.parts) == 2 and rel.parts[0] == 'dist' and rel.suffix == '.json')
        if allowed:
            files.append((path, rel))
    manifest = '\n'.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + rel.as_posix() for path, rel in files) + '\n'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path, rel in files:
            output.write(path, Path('hampe-fonts') / rel)
        output.writestr('hampe-fonts/SHA256SUMS.txt', manifest)
    with zipfile.ZipFile(archive) as output:
        if output.testzip() is not None:
            raise ValueError('Release ZIP integrity check failed')
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(checksum + '  ' + archive.name + '\n')
    print(json.dumps({'archive': str(archive), 'bytes': archive.stat().st_size, 'sha256': checksum}))

if __name__ == '__main__':
    main()
