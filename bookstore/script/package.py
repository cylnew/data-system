"""Create a portable assignment package from an explicit allowlist; omit credentials/runtime."""
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    student = json.loads((ROOT/'doc/student.json').read_text(encoding='utf-8'))
    members = student['members']
    ids = '-'.join(m['student_id'] for m in members)
    names = '-'.join(m['name'] for m in members)
    safe = lambda value: re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',value)
    output = ROOT.parent/'dist'
    output.mkdir(exist_ok=True)
    target = output/f'2025_autumn_ECNU_PJ2_{safe(ids)}_{safe(names)}.zip'
    files = []
    for folder in ('be','fe','tests','script','doc','reports'):
        for source in (ROOT/folder).rglob('*'):
            relative = source.relative_to(ROOT)
            if not source.is_file() or any(p in ('__pycache__','.pytest_cache') for p in relative.parts):
                continue
            if source.suffix in ('.pyc','.pyo') or 'initial' in source.name:
                continue
            if source.name.startswith('.env'):
                continue
            files.append(source)
    for name in ('README.md','AI_USAGE_LOG.md','requirements.txt','requirements-lock.txt',
                 'pytest.ini','conftest.py','compose.yaml','.env.example'):
        files.append(ROOT/name)
    for required in ('doc/REPORT.pdf','doc/REPORT.md','reports/junit.xml','reports/coverage.json'):
        if not (ROOT/required).exists():
            raise RuntimeError(f'Missing deliverable: {required}')
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(ROOT.parent/'README.md','README.md')
        for name in ('.gitignore','.gitattributes'):
            archive.write(ROOT.parent/name,name)
        for source in sorted(files):
            archive.write(source,'bookstore/'+source.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert not any('/.env' in name and not name.endswith('.env.example') for name in archive.namelist())
        count=len(archive.namelist())
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(digest+'  '+target.name+'\n',encoding='utf-8')
    print(f'Created {target.name}: {count} files, {target.stat().st_size} bytes')
    print('SHA-256: '+digest)


if __name__ == '__main__':
    main()
