"""Verify original tests and clients against a recorded manifest or the reference checkout."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reference',type=Path)
    args = parser.parse_args()
    manifest_path = ROOT/'doc/upstream-manifest.json'
    if args.reference:
        original = args.reference.resolve()
        entries = {}
        for folder in ('fe/test','fe/access','fe/bench'):
            for source in sorted((original/folder).glob('*.py')):
                relative = source.relative_to(original).as_posix()
                actual = ROOT/relative
                if digest(source) != digest(actual):
                    raise RuntimeError(f'Original file modified: {relative}')
                entries[relative] = digest(source)
        manifest = {'source':'https://gitea.shuishan.net.cn/10225501413/CDMS.Xuan_ZHOU.2025Autumn.DaSE',
                    'commit':'8440d3063b6abd47e948d1841fc427d4fffa34f3',
                    'upstream_book_db_bytes':(original/'fe/data/book.db').stat().st_size,
                    'files':entries}
        manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for relative,expected in manifest['files'].items():
        if digest(ROOT/relative) != expected:
            raise RuntimeError(f'Hash mismatch: {relative}')
    print(f"Verified {len(manifest['files'])} unchanged upstream Python files")


if __name__ == '__main__':
    main()
