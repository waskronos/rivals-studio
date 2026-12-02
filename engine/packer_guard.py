"""Stream external tool diagnostics; exact mapping RawExport fallback is a warning."""
import codecs
import json
import os
import queue
import re
import signal
import subprocess
import threading
import time
from pathlib import Path
from windows_job import WindowsJob

RAW_FALLBACK = re.compile(r'^\s*\[UAssetAPI\] Failed to parse export \d+: Unversioned properties cannot be serialized without valid mappings\s*$', re.I)
CRITICAL = re.compile(r'failed to parse export|cannot be serialized without valid mappings|unhandled exception|fatal error|traceback \(most recent call last\)|(?:^|\s)ERROR:|WARNING: Failed to (?:read MaterialTagAssetUserData|inject DefaultHiddenMaterials)', re.I)

def classify_line(line):
    if RAW_FALLBACK.fullmatch(line.strip()):
        return 'mapping_raw_fallback'
    return 'critical' if CRITICAL.search(line) else 'output'

def critical_line(line):
    return classify_line(line) == 'critical'

def stop_tree(process):
    """Best effort: detached descendants cannot be guaranteed to be terminated."""
    if process.poll() is not None:
        return
    if os.name == 'nt':
        try:
            subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'],
                           capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if process.poll() is None:
        process.kill()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)

def guarded_run(command, cwd, job, log, timeout=300, *, cancel_path=None,
                prefix='packer', secrets=(), strict=True, stdin_data=None, keep_line=None, output_limit=16*1024*1024):
    job = Path(job)
    job.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', prefix):
        raise ValueError('Invalid diagnostic prefix')
    variants = []
    for value in secrets:
        if value:
            bare = re.sub(r'^0x', '', str(value), flags=re.I)
            variants.extend([str(value), bare, '0x'+bare])
    patterns = [re.compile(re.escape(value), re.I) for value in variants]
    def redact(text):
        for pattern in patterns:
            text = pattern.sub('[redacted]', text)
        return text
    events = queue.Queue(maxsize=128)
    start = time.monotonic()
    process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE if stdin_data is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                               start_new_session=os.name != 'nt')
    if stdin_data is not None:
        process.stdin.write(stdin_data.encode('utf-8'))
        process.stdin.close()
    try:
        containment = WindowsJob(int(process._handle)) if os.name == 'nt' else WindowsJob()
    except OSError:
        stop_tree(process)
        raise RuntimeError('Cannot establish Windows child-process containment')
    def read(stream, name):
        try:
            while True:
                chunk = stream.read1(4096)
                if not chunk:
                    break
                events.put((name, chunk))
        finally:
            events.put((name, None))
    threads = [threading.Thread(target=read, args=(getattr(process, name), name), daemon=True)
               for name in ('stdout', 'stderr')]
    for thread in threads:
        thread.start()
    report = {'pid': process.pid, 'mappingFallbacks': 0, 'criticalLines': 0,
              'status': 'running', 'logPrefix': prefix, 'processTreeCleanup': 'not_requested'}
    decoders = {name: codecs.getincrementaldecoder('utf-8')('replace') for name in ('stdout', 'stderr')}
    pending = {name: '' for name in decoders}
    finished = set()
    total = 0
    next_update = 10
    with (job / f'{prefix}.stdout.log').open('w', encoding='utf-8', buffering=1) as stdout, (job / f'{prefix}.stderr.log').open('w', encoding='utf-8', buffering=1) as stderr:
        sinks = {'stdout': stdout, 'stderr': stderr}
        def emit(name, line):
            line = redact(line.rstrip('\r'))
            category = classify_line(line)
            if category == 'output' and keep_line is not None and not keep_line(name, line):
                return
            sinks[name].write(line + '\n')
            if category == 'mapping_raw_fallback':
                report['mappingFallbacks'] += 1
                if report['mappingFallbacks'] <= 3:
                    log('WARN: Known mapping RawExport fallback: ' + line[:800])
            else:
                if category == 'critical':
                    report['criticalLines'] += 1
                if line.strip():
                    log(f'{prefix} {name}: ' + line[:1500])
                if category == 'critical' and strict:
                    raise RuntimeError('Packer reported asset parsing/serialization errors; output retained, not registered')
        try:
            log(f'{prefix} PID {process.pid}; live stdout/stderr retained')
            while len(finished) < 2:
                elapsed = time.monotonic() - start
                if cancel_path and Path(cancel_path).exists():
                    raise RuntimeError('Operation cancelled; workspace retained')
                if elapsed >= timeout:
                    raise RuntimeError(f'{prefix} timed out after {timeout} seconds')
                if elapsed >= next_update:
                    log(f'{prefix} running: {int(elapsed)} seconds')
                    next_update += 10
                try:
                    name, chunk = events.get(timeout=0.1)
                except queue.Empty:
                    continue
                total += len(chunk or b'')
                if total > output_limit:
                    raise RuntimeError(f'{prefix} output exceeded diagnostic limit')
                pending[name] += decoders[name].decode(chunk or b'', final=chunk is None)
                while '\n' in pending[name]:
                    line, pending[name] = pending[name].split('\n', 1)
                    emit(name, line)
                if len(pending[name]) > 1024 * 1024:
                    raise RuntimeError(f'{prefix} emitted an oversized diagnostic line')
                if chunk is None:
                    if pending[name]:
                        emit(name, pending[name])
                        pending[name] = ''
                    finished.add(name)
            code = process.wait(timeout=max(0.1, timeout - (time.monotonic() - start)))
            report['exitCode'] = code
            if code:
                raise RuntimeError(f'{prefix} exited with code {code}; see full logs')
            report['status'] = 'completed_with_warnings' if report['mappingFallbacks'] else 'completed'
            if report['mappingFallbacks']:
                log(f'WARN: {report["mappingFallbacks"]} exact mapping RawExport fallbacks; structural checks still required; rendering unverified.')
            log('PASS: Tool completed without other known critical diagnostics')
            return code
        except BaseException as exc:
            report['status'] = 'cancelled' if 'cancel' in str(exc).lower() else 'failed'
            report['error'] = redact(str(exc))
            report['processTreeCleanup'] = 'attempted'
            containment.close()
            stop_tree(process)
            deadline = time.monotonic() + 2
            while len(finished) < 2 and time.monotonic() < deadline:
                try:
                    name, chunk = events.get(timeout=0.05)
                    if chunk is None:
                        finished.add(name)
                    elif total < output_limit:
                        total += len(chunk)
                        pending[name] += decoders[name].decode(chunk)
                        while '\n' in pending[name]:
                            line, pending[name] = pending[name].split('\n', 1)
                            sinks[name].write(redact(line) + '\n')
                except queue.Empty:
                    pass
            for name in pending:
                if pending[name]:
                    sinks[name].write(redact(pending[name]) + '\n')
            raise
        finally:
            containment.close()
            report['elapsedSeconds'] = round(time.monotonic() - start, 3)
            report['outputBytes'] = total
            (job / f'{prefix}.diagnostics.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            for stream in (process.stdout, process.stderr):
                stream.close()
            for thread in threads:
                thread.join(timeout=1)

