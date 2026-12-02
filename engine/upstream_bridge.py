"""RivalsStudio adapter for the MIT-licensed Nyaku Rivals-Swapper engine.
Fetches only the pinned, verified source modules; no executables are downloaded.
The game archives are read only. No signature or anti-cheat changes are made.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import re
import urllib.request

# Isolated Python mode excludes the script directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from packer_guard import guarded_run

REV = 'c5dc28a278aca13010e8cf50644f93f34fd8c331'
ROOT_URL = f'https://raw.githubusercontent.com/nyakuoff/Rivals-Swapper/{REV}/'
FILES = {
    'LICENSE': '3395234d57651e74d99df18db332a46907cb8470',
    'src/__init__.py': '6aa70b1cef31e515b5eff3b0dea882d4fba03ff5',
    'src/_paths.py': '620715c023be146746dd20bc8d09ff6748f210fa',
    'src/retoc_wrapper.py': '0f67d8d47619a6da8118076ca949a15b458e7624',
    'src/skin_database.py': 'cdec8407fae58e5e3f28de962a28ff1c732014cf',
    'src/swap_engine.py': '612a1f058c58f3012082e776d4ad19784ea38bc7',
    'src/uasset_patcher.py': '910e23b441290e47159618ac47e7562f9b340a37',
    'src/uassettool_wrapper.py': '404957955500f5e9ac93b1cf75fc2f2ddefb573c',
}
SECRET = ''
def redact(s):
    s = str(s)
    return re.sub(re.escape(SECRET), '[redacted]', s, flags=re.I) if SECRET else s

def event(kind, **kwargs):
    print(json.dumps({'kind': kind, **kwargs}, ensure_ascii=True), flush=True)

def log(message):
    s = redact(message)
    event('log', message=s)
    # Upstream may continue after a failed binary patch. Stop instead.
    if 'WARNING:' in s.upper() and ('PATCH' in s.upper() or 'NAME MAP' in s.upper()):
        raise RuntimeError('Asset reference patch failed; packaging stopped')

def blob_hash(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()

def install(root):
    root.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        p = root / name
        if p.is_file() and blob_hash(p.read_bytes()) == expected:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(ROOT_URL + name, timeout=35) as response:
            data = response.read(1_000_001)
        if len(data) > 1_000_000 or blob_hash(data) != expected:
            raise RuntimeError('Upstream source integrity mismatch: ' + name)
        tmp = p.with_suffix(p.suffix + '.tmp')
        tmp.write_bytes(data)
        tmp.replace(p)
        log('PASS: Verified source ' + name)
    log('PASS: Pinned Rivals-Swapper source and MIT licence available')

def generate(args):
    global SECRET
    SECRET = args['key'].upper().removeprefix('0X')
    if len(SECRET) != 64 or any(c not in '0123456789ABCDEF' for c in SECRET):
        raise RuntimeError('Enter your own authorized 256-bit archive key in Setup')
    engine = Path(args['engine']).resolve()
    install(engine)
    sys.path.insert(0, str(engine))
    from src import retoc_wrapper as rw
    from src import uassettool_wrapper as uw
    from src.swap_engine import SwapEngine
    from src.skin_database import CharacterInfo, SkinInfo
    job = Path(args['job']).resolve()
    paks = Path(args['paks']).resolve()
    work = job / 'work'
    work.mkdir()
    output = job / 'output'
    output.mkdir()
    # Scope all upstream extraction and staging directories to this job.
    rw.PROJECT_ROOT = work
    rw.RETOC_EXE = Path(args['retoc']).resolve()
    rw.AES_KEY = SECRET
    class LocalExtractor(rw.RetocWrapper):
        def _run_extract(self, filter_pattern, output_dir):
            # Preserve upstream staging/patch behavior, supervise only its external extraction.
            output_dir.mkdir(parents=True, exist_ok=False)
            filters = [filter_pattern] if isinstance(filter_pattern, str) else filter_pattern
            command = [str(rw.RETOC_EXE), '--aes-key', SECRET, 'to-legacy', str(paks), str(output_dir)]
            for value in filters:
                command.extend(['--filter', value])
            command.extend(['--no-shaders', '-v'])
            guarded_run(command, str(job), job, log, timeout=300,
                        cancel_path=args.get('cancelFile'), secrets=[SECRET],
                        prefix='extract-' + output_dir.name)
            count = sum(1 for p in output_dir.rglob('*') if p.is_file() and p.name != 'scriptobjects.bin')
            if not count:
                return rw.ExtractResult(False, output_dir=output_dir, error='Extraction produced no assets')
            return rw.ExtractResult(True, output_dir=output_dir, files_extracted=count)
    extractor = LocalExtractor(work, paks)
    problems = extractor.validate()
    if problems:
        raise RuntimeError('; '.join(problems))
    log('PASS: Extraction tool and archive directory validated')
    packer = Path(args['tool']).resolve()
    mapping = Path(args['mapping']).resolve()
    effects = {'sfx': {'status': 'not_requested'}, 'vfx': {'status': 'not_attached'}}
    class LocalPacker:
        def pack_to_iostore(self, staging_dir, mod_name):
            assets = staging_dir / 'Marvel' / 'Content'
            if not assets.is_dir() or not any(assets.rglob('*.uasset')):
                raise RuntimeError('No staged cooked assets; packing stopped')
            stem = args['stem']
            out = output / stem
            log('START: UAssetTool packaging staged assets')
            guarded_run([str(packer), 'create_mod_iostore', str(out), str(assets), '--usmap', str(mapping)],
                        str(packer.parent), job, log, cancel_path=args.get('cancelFile'), secrets=[SECRET])
            paths = [Path(str(out)+'.'+ext) for ext in ('pak','utoc','ucas')]
            if not all(p.is_file() and p.stat().st_size > 0 for p in paths):
                raise RuntimeError('Packer output incomplete. See diagnostics.')
            return uw.PackResult(True, pak_path=paths[0], utoc_path=paths[1], ucas_path=paths[2])
    # Keep the workspace after failure. The Node controller removes it only after successful registration.
    class RetainingEngine(SwapEngine):
        @staticmethod
        def _cleanup(*dirs):
            pass
    char = CharacterInfo(name=args['hero'], char_id=args['heroId'], default_skin_id=args['defaultId'])
    skin = SkinInfo(skin_id=args['sourceId'], skin_name=args['label'])
    result = RetainingEngine(extractor, LocalPacker()).create_skin_swap(char, skin, log)
    if not result.success:
        raise RuntimeError(result.error or 'Asset processing failed')
    if result.files_created < 1:
        raise RuntimeError('No assets were staged')
    log(f'PASS: Engine staged {result.files_created} files; package output exists')
    from costume_effects import generate_effects
    effects.update(generate_effects(args, job, output, log))
    event('result', files=result.files_created, revision=REV, effects=effects)

if __name__ == '__main__':
    try:
        if sys.version_info < (3,10):
            raise RuntimeError('Python 3.10 or newer is required')
        args = json.load(sys.stdin)
        if args['mode'] == 'install':
            install(Path(args['engine']))
            event('result', revision=REV)
        elif args['mode'] == 'generate':
            generate(args)
        elif args['mode'] == 'inspect':
            from dependency_inspector import inspect
            event('result', **inspect(args, log))
        else:
            raise RuntimeError('Unknown operation')
    except Exception as exc:
        event('error', message=redact(exc))
        sys.exit(1)
