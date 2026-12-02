"""Launch one command within a Windows job. Arguments and streams pass through unchanged."""
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_job import WindowsJob

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Missing supervised executable")
    try:
        # Assign this supervisor BEFORE creating the child, eliminating the child-assignment race.
        containment = WindowsJob()
    except OSError as exc:
        print("ERROR: Cannot establish Windows child-process containment: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1)
    try:
        process = subprocess.Popen(sys.argv[1:], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr,
                                   shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        code = process.wait()
    except KeyboardInterrupt:
        code = 130
    # Keep the handle alive until process exit; closing it here would also terminate this supervisor.
    sys.stdout.flush()
    sys.stderr.flush()
    raise SystemExit(code)
