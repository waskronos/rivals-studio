"""Read-only comparison of two installed Wwise SFX banks."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path

ROW = re.compile(r"^\s*(\d+)\s+\w+\s+(?:(?:\d+(?:\.\d+)?s)\s+)?(sfx_\d{7}_\S+)")


def invoke(*args):
    result = subprocess.run([str(x) for x in args], capture_output=True, text=True,
                            errors="replace", timeout=120)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout)[-600:])
    return result.stdout


def extract(paks, tool, bank, dest, key):
    archives = sorted(paks.glob("Patch_*-Windows*_P.pak"), reverse=True)
    archives.append(paks / "pakchunkWwise-Windows.pak")
    for i, archive in enumerate(archives):
        if not archive.is_file():
            continue
        folder = dest / str(i)
        cmd = [tool, "extract_pak", archive, folder, "--filter", bank]
        if key:
            cmd += ["--aes", key]
        try:
            invoke(*cmd)
        except (RuntimeError, subprocess.TimeoutExpired):
            continue
        found = folder / bank
        if found.is_file():
            return found, archive.name
    return None, None


def media_hashes(bank):
    data = bank.read_bytes()
    chunks = {}
    p = 0
    while p + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, p)
        p += 8
        if p + size > len(data):
            raise ValueError("Truncated soundbank")
        chunks[tag] = data[p:p + size]
        p += size
    if p != len(data) or b"DIDX" not in chunks or b"DATA" not in chunks:
        raise ValueError("Soundbank has no readable media index")
    didx, blob = chunks[b"DIDX"], chunks[b"DATA"]
    if len(didx) % 12:
        raise ValueError("Invalid media index")
    values = {}
    for pos in range(0, len(didx), 12):
        mid, start, size = struct.unpack_from("<III", didx, pos)
        if start + size > len(blob):
            raise ValueError("Media outside bank")
        values[mid] = hashlib.sha256(blob[start:start + size]).hexdigest()
    return values


def rows(xzw, bank, skin):
    found = {}
    output = invoke(xzw, "--openbank", bank, "20000")
    for line in output.splitlines():
        m = ROW.match(line)
        if m:
            event = m.group(2).removeprefix("sfx_" + skin + "_")
            found.setdefault(event, []).append(int(m.group(1)))
    # Some events have no uniquely named playable media. Keep them visible
    # rather than treating their absence from --openbank as absence in game.
    listing = invoke(xzw, "--wwiseprobe", skin, "?")
    for name in re.findall(r"^\s+(sfx_\d{7}_\w+_play)\s*$", listing, re.M):
        found.setdefault(name.removeprefix("sfx_" + skin + "_"), [])
    return found


def compare(paks, tool, xzw, a, b, work, key=""):
    if not re.fullmatch(r"\d{7}", a) or not re.fullmatch(r"\d{7}", b) or a[:4] != b[:4]:
        raise ValueError("Choose two appearances of the same hero")
    if not paks.is_dir() or not tool.is_file() or not xzw.is_file():
        raise ValueError("Configure the game folder, UAssetTool, and XzoundWave")
    if key and not re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}", key):
        raise ValueError("Invalid archive key")
    work.mkdir(parents=True, exist_ok=True)
    banks = []
    for skin in (a, b):
        bank, archive = extract(paks, tool, f"bnk_sfx_{skin}.bnk", work / skin, key)
        banks.append((bank, archive))
    if not all(bank for bank, _ in banks):
        return {"from": a, "to": b, "status": "bank_missing",
                "missing": [skin for skin, (bank, _) in zip((a, b), banks) if not bank],
                "events": [], "summary": {}}
    left, right = (rows(xzw, banks[i][0], skin) for i, skin in enumerate((a, b)))
    hashes = [media_hashes(bank) for bank, _ in banks]
    events = []
    for event in sorted(left.keys() | right.keys()):
        old, new = left.get(event, []), right.get(event, [])
        if event not in left:
            status = "added_event"
        elif event not in right:
            status = "removed_event"
        elif not old or not new:
            status = "unresolved_media"
        elif any(mid not in hashes[0] for mid in old) or any(mid not in hashes[1] for mid in new):
            status = "unresolved_media"
        elif len(old) != len(new):
            status = "added_media_candidate" if len(new) > len(old) and set(old).issubset(new) else "ambiguous_variants"
        elif len(old) != len(set(old)) or len(new) != len(set(new)):
            status = "ambiguous_variants"
        else:
            same = sorted(hashes[0][mid] for mid in old) == sorted(hashes[1][mid] for mid in new)
            status = ("same_media_ids" if old == new else "same_embedded_audio") if same else "different_audio_candidate"
        events.append({"event": event, "status": status, "fromMedia": old, "toMedia": new})
    counts = {status: sum(row["status"] == status for row in events) for status in sorted({r["status"] for r in events})}
    return {"from": a, "to": b, "status": "scanned", "archives": [x[1] for x in banks],
            "events": events, "summary": counts,
            "limitations": "Named bank media only. Added event names and changed embedded bytes are candidates; playback, loose streaming tails, and additional sounds inside event actions require review."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("paks", "tool", "xzound", "from_id", "to_id", "work"):
        parser.add_argument(arg)
    parser.add_argument("--key", default="")
    args = parser.parse_args()
    report = compare(Path(args.paks), Path(args.tool), Path(args.xzound),
                     args.from_id, args.to_id, Path(args.work), args.key)
    print(json.dumps(report))
