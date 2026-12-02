"""Build a Wwise media replacement using XzoundWave's bank builder.

The input manifest is deliberately explicit. A media ID can occur in several
banks, so the builder refuses collateral bank edits unless listed in scope.
This module never claims that a game event was observed in a live match.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

EVENT = re.compile(r"^EVENT\s+(\S+)\s+\((\d+) action\(s\)\)", re.M)
MEDIA = re.compile(r"\bSOUND\s+media\s+(\d+)")
ABILITY = re.compile(r"(?:^|_)(?:q|e|f|shift|left|right|trans\d+|trace\d+)(?:_|$)", re.I)


def run(exe: Path, *args: str) -> str:
    result = subprocess.run([str(exe), *map(str, args)], capture_output=True,
                            text=True, errors="replace", timeout=600)
    output = result.stdout + "\n" + result.stderr
    if result.returncode or "could not " in output.lower():
        raise RuntimeError(f"XzoundWave failed ({result.returncode}): {output[-2500:]}")
    return output


def probe(exe: Path, skin: str, event: str) -> list[int]:
    output = run(exe, "--wwiseprobe", skin, event)
    found = EVENT.search(output)
    if not found or found.group(1).lower() != event.lower():
        raise RuntimeError(f"Event absent from game bank: {event}")
    # A reset action's ancestry can contain sounds not played by this event.
    # Only accept media after a Play action and before the next action.
    ids: list[int] = []
    for section in re.split(r"(?=^  ACTION )", output[found.end():], flags=re.M)[1:]:
        if not section.startswith("  ACTION Play "):
            continue
        ids.extend(map(int, MEDIA.findall(section)))
    return list(dict.fromkeys(ids))


def event_names(exe: Path, skin: str) -> list[str]:
    listing = run(exe, "--wwiseprobe", skin, "?")
    return sorted(set(re.findall(r"^\s+(sfx_\d{7}_[a-z0-9_]+_play)\s*$", listing, re.M)))


def sound_map(exe: Path, default_skins: list[str], source_skin: str) -> dict:
    """Inventory ability event names, with exact suffix matches and review gaps."""
    source_events = event_names(exe, source_skin)
    source_by_suffix = {name.removeprefix(f"sfx_{source_skin}_"): name
                        for name in source_events}
    entries = []
    for skin in default_skins:
        for name in event_names(exe, skin):
            suffix = name.removeprefix(f"sfx_{skin}_")
            if ABILITY.search(suffix):
                entries.append({"defaultBankSkin": skin, "defaultEvent": name,
                                "sourceEvent": source_by_suffix.get(suffix),
                                "status": "candidate_needs_media_review" if suffix in source_by_suffix
                                          else "unmatched_default"})
    matched = {row["sourceEvent"] for row in entries if row["sourceEvent"]}
    return {"defaultSkins": default_skins, "sourceSkin": source_skin,
            "events": entries,
            "sourceOnly": [name for name in source_events
                           if name not in matched and ABILITY.search(
                               name.removeprefix(f"sfx_{source_skin}_"))]}


def bank_media(bank: Path, media_id: int) -> bytes:
    """Read embedded WEM bytes from a Wwise DIDX/DATA pair, without rewriting it."""
    content = bank.read_bytes()
    chunks = {}
    offset = 0
    while offset + 8 <= len(content):
        tag, size = struct.unpack_from("<4sI", content, offset)
        start = offset + 8
        if start + size > len(content):
            raise RuntimeError(f"Truncated bank chunk in {bank.name}")
        chunks[tag] = (start, size)
        offset = start + size
    if b"DIDX" not in chunks or b"DATA" not in chunks:
        raise RuntimeError(f"Missing embedded media index in {bank.name}")
    index, length = chunks[b"DIDX"]
    data, data_size = chunks[b"DATA"]
    for pos in range(index, index + length, 12):
        entry_id, relative, size = struct.unpack_from("<III", content, pos)
        if entry_id == media_id:
            if relative + size > data_size:
                raise RuntimeError("Media outside DATA chunk")
            wem = content[data + relative:data + relative + size]
            if wem[:4] != b"RIFF":
                raise RuntimeError("Embedded media is not a WEM RIFF")
            return wem
    raise RuntimeError(f"Media {media_id} is not embedded in {bank.name}")


def source_bank(config: dict, bank_name: str, work: Path, media_id: int) -> Path:
    """Find the current bank in the user's archives, newest patch first."""
    paks = Path(config["paksDir"])
    tool = Path(config["uassettool"])
    key = str(config["aesKey"])
    if not paks.is_dir() or not tool.is_file() or not re.fullmatch(r"(?:0x)?[a-fA-F0-9]{64}", key):
        raise ValueError("Valid game PAKs, UAssetTool and archive key are required")
    candidates = sorted(paks.glob("Patch_*-Windows*_P.pak"), reverse=True)
    candidates += [paks / "pakchunkWwise-Windows.pak"]
    for index, pak in enumerate(candidates):
        if not pak.is_file():
            continue
        dest = work / f"archive-{index}"
        dest.mkdir(parents=True, exist_ok=True)
        result = subprocess.run([str(tool), "extract_pak", str(pak), str(dest),
                                 "--aes", key, "--filter", bank_name],
                                capture_output=True, text=True, errors="replace", timeout=180)
        if result.returncode:
            # A patch archive need not contain this bank. Keep searching.
            continue
        for found in dest.rglob(bank_name):
            if found.is_file():
                try:
                    bank_media(found, media_id)
                    return found
                except RuntimeError:
                    continue
    raise RuntimeError(f"Could not extract media {media_id} from {bank_name} in installed archives")


def build(config: dict) -> dict:
    exe = Path(config["xzoundwave"]).resolve()
    target = str(config["defaultId"])
    source = str(config["sourceId"])
    output = Path(config["output"]).resolve()
    stage = output / "staged-wems"
    stage.mkdir(parents=True, exist_ok=True)
    if not exe.is_file() or not re.fullmatch(r"\d{7}", target) or not re.fullmatch(r"\d{7}", source):
        raise ValueError("Select XzoundWave and two seven-digit appearance IDs")
    if not target.startswith(source[:4]) or target == source:
        raise ValueError("The appearance IDs must belong to one hero")
    replacements = []
    allowed = set(config.get("allowedBanks", []))
    if not allowed:
        raise ValueError("Specify allowedBanks so shared media cannot silently change other banks")
    if config.get("layer"):
        layer = config["layer"]
        bank = str(layer["defaultBank"])
        event = str(layer["defaultEvent"])
        source_event = str(layer["sourceEvent"])
        source_id = int(layer["sourceMedia"])
        if bank not in allowed or len(allowed) != 1:
            raise ValueError("A layer must have exactly one explicitly allowed bank")
        if not probe(exe, str(layer.get("defaultBankSkin", target)), event):
            raise ValueError("Default event has no playable media to copy")
        if source_id not in probe(exe, str(layer.get("sourceBankSkin", source)), source_event):
            raise ValueError("Source media is absent from the specified costume event")
        source_wem = Path(layer.get("sourceWem") or "")
        if source_wem.is_file():
            audio = source_wem.read_bytes()
        else:
            bank_path = Path(layer.get("sourceBank") or "")
            if not bank_path.is_file():
                bank_path = source_bank(config, str(layer["sourceBankName"]),
                                        output / "source-bank", source_id)
            audio = bank_media(bank_path, source_id)
        if audio[:4] != b"RIFF":
            raise ValueError("Source media is not a WEM RIFF")
        staged = stage / f"{source_id}-added.wem"
        staged.write_bytes(audio)
        name = "RivalsStudio_Audio_" + target + "_9999999_P"
        result = run(exe, "--addlayer", bank.removesuffix(".bnk"), event,
                     staged, output / "built", "--name", name)
        pak = output / "built" / (name + ".pak")
        if not pak.is_file() or "read back:" not in result:
            raise RuntimeError("Layer package was not read back by XzoundWave")
        inspection = run(exe, "--openbank", pak, "1")
        if not inspection.startswith("1 bank(s)") or bank not in inspection:
            raise RuntimeError("Layer package contains an unexpected bank")
        summary = {"status": "built_readback_pending_game", "package": str(pak),
                   "banks": [bank], "layer": {"event": event,
                   "sourceEvent": source_event, "sourceMedia": source_id}}
        (output / "sound-map.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary
    used = set()
    for cue in config["cues"]:
        old_event, new_event = cue["defaultEvent"], cue["sourceEvent"]
        old_ids = probe(exe, str(cue.get("defaultBankSkin", target)), old_event)
        new_ids = probe(exe, str(cue.get("sourceBankSkin", source)), new_event)
        pairs = cue.get("mediaPairs")
        if pairs is None:
            if len(old_ids) != len(new_ids) or not old_ids:
                raise ValueError(f"Ambiguous cue {old_event}: provide explicit mediaPairs")
            pairs = [{"default": a, "source": b} for a, b in zip(old_ids, new_ids)]
        for pair in pairs:
            old, new = int(pair["default"]), int(pair["source"])
            if old not in old_ids or new not in new_ids or old in used:
                raise ValueError(f"Invalid or repeated media mapping {old} -> {new}")
            used.add(old)
            origin = Path(pair.get("sourceWem") or cue.get("sourceWem") or "")
            if origin.is_file():
                wem = origin.read_bytes()
            else:
                bank = Path(pair.get("sourceBank") or cue.get("sourceBank") or "")
                if not bank.is_file():
                    raise ValueError(f"Provide the WEM or extracted source bank for media {new}")
                wem = bank_media(bank, new)
            if wem[:4] != b"RIFF":
                raise ValueError(f"Invalid WEM for media {new}")
            (stage / f"{old}-from-{new}.wem").write_bytes(wem)
            replacements.append({"event": old_event, "defaultMedia": old,
                                 "sourceEvent": new_event, "sourceMedia": new})
    result = run(exe, "--build", target, stage, output / "built")
    banks = set(re.findall(r"^BANK\s+(\S+\.bnk):", result, re.M))
    unexpected = banks - allowed
    if unexpected or not banks:
        shutil.rmtree(output / "built", ignore_errors=True)
        raise RuntimeError(f"Unsafe bank scope: built={sorted(banks)}, unexpected={sorted(unexpected)}")
    pak = output / "built" / "XzoundMod_9999999_P.pak"
    if not pak.is_file() or pak.stat().st_size == 0:
        raise RuntimeError("XzoundWave did not produce a PAK")
    summary = {"status": "built_readback_pending_game", "package": str(pak),
               "banks": sorted(banks), "replacements": replacements}
    (output / "sound-map.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    config = json.loads(args.manifest.read_text(encoding="utf-8"))
    if config.get("mode") == "map":
        result = sound_map(Path(config["xzoundwave"]), config["defaultSkins"],
                           config["sourceId"])
        Path(config["output"]).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps({"map": config["output"], "eventCount": len(result["events"]),
                          "sourceOnly": len(result["sourceOnly"])}))
    else:
        print(json.dumps(build(config), indent=2))
