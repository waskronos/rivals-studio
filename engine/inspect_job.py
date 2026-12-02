"""Read-only diagnostic summary for a retained generation workspace.
Does not run the packer, read game archives or enable packages.
"""
import re
import sys
from pathlib import Path
from packer_guard import RAW_FALLBACK, critical_line

def inspect(job):
    lines = []
    for name in ('packer.stdout.log', 'packer.stderr.log'):
        p = job / name
        if not p.is_file():
            print(f'MISSING: {name}')
            continue
        lines.extend(p.read_text(encoding='utf-8', errors='replace').splitlines())
    fallback = [x for x in lines if RAW_FALLBACK.fullmatch(x.strip())]
    critical = [x for x in lines if not RAW_FALLBACK.fullmatch(x.strip()) and critical_line(x)]
    print(f'Mapping-related fallback messages: {len(fallback)}')
    print(f'Other known critical diagnostic messages: {len(critical)}')
    for x in critical[:30]: print(x)
    print('Relevant conversion and mesh diagnostics:')
    for x in lines:
        if re.search(r'\[MaterialTags\]|\[HiddenMaterials\]|Converted \d+/\d+|Packages:|Assets converted:|\[CreateModIoStore\]\s+Assets:|SUCCESS: Created IoStore',x): print(x)
    print('Output inventory (not internal validation):')
    for p in sorted((job/'output').glob('*')):
        if p.is_file() and p.suffix.lower() in ('.pak','.utoc','.ucas'):
            print(f'{p.name}: {p.stat().st_size} bytes')
    print('No files changed. Package remains unverified.')

if __name__ == '__main__':
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        raise SystemExit('Usage: python inspect_job.py <retained job folder>')
    inspect(Path(sys.argv[1]))
