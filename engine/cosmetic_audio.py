"""Plan native cosmetic audio references; every gameplay field comes from the default table."""
from copy import deepcopy
import re
from dependency_inspector import canonical, exports_of

PROTECTED_CUES = re.compile(r"foot[_-]?step|impact|hit[_-]|flyby|trajectory|warning|alert|cooldown|ultimate|(?:^|_)ult_|death|respawn|reload|mvp|victory", re.I)

def sound_table(data):
    tables = [item for item in exports_of(data) if item.get("Type") == "DataTable"]
    if len(tables) != 1 or not isinstance(tables[0].get("Rows"), dict):
        raise RuntimeError("Expected exactly one parsed cosmetic sound table")
    table = tables[0]
    row_struct = table.get("Properties", {}).get("RowStruct", "")
    if "MarvelAbilityAudioPack" not in str(row_struct):
        raise RuntimeError("Unsupported audio table row schema; no changes prepared")
    return table

def event_name(value):
    path = canonical(value) if isinstance(value, str) else None
    return path.rsplit("/", 1)[-1] if path else None

def plan_variants(default_data, source_data, hero_id, default_id, source_id):
    if not re.fullmatch(r"\d{4}", hero_id) or not all(re.fullmatch(r"\d{7}", value) and value.startswith(hero_id) for value in [default_id, source_id]) or source_id == default_id:
        raise RuntimeError("Invalid costume pairing")
    default, source = sound_table(default_data), sound_table(source_data)
    original = default["Rows"]
    proposed = deepcopy(original)
    changes, retained, field_differences = [], [], []
    for row_id, row in original.items():
        other = source["Rows"].get(row_id)
        if not isinstance(row, dict) or not isinstance(other, dict):
            retained.append({"row": row_id, "reason": "No corresponding source row"})
            continue
        protected = [key for key in set(row) | set(other) if key not in {"Event", "Description"} and row.get(key) != other.get(key)]
        if protected:
            field_differences.append({"row": row_id, "fields": sorted(protected), "action": "preserve_default"})
        old, new = row.get("Event"), other.get("Event")
        if old == new:
            continue
        old_name, new_name = event_name(old), event_name(new)
        if not old_name or not new_name or PROTECTED_CUES.search(old_name + " " + new_name):
            retained.append({"row": row_id, "reason": "Protected or unresolved audio cue"})
            continue
        default_root = "/Characters/" + hero_id + "/" + default_id + "/"
        source_root = "/Characters/" + hero_id + "/" + source_id + "/"
        if default_root not in str(old) or source_root not in str(new) or new_name.replace(source_id, default_id) != old_name:
            retained.append({"row": row_id, "reason": "Does not identify the same cue's native costume variant"})
            continue
        if protected:
            retained.append({"row": row_id, "reason": "Source row also changes gameplay fields; retain the complete default row"})
            continue
        proposed[row_id]["Event"] = new
        changes.append({"row": row_id, "from": old, "to": new})
    # A shared object import cannot be redirected differently for two rows.
    targets = {}
    for row_id, row in original.items():
        reference = row.get("Event") if isinstance(row, dict) else None
        if reference:
            desired = proposed[row_id].get("Event")
            if reference in targets and targets[reference] != desired:
                raise RuntimeError("Shared audio import has conflicting row targets; no changes prepared")
            targets[reference] = desired
    for row_id, row in original.items():
        if {key:value for key,value in row.items() if key != "Event"} != {key:value for key,value in proposed[row_id].items() if key != "Event"}:
            raise RuntimeError("Audio plan attempted a gameplay field change")
    return {"schemaVersion": 1, "heroId": hero_id, "defaultId": default_id, "sourceId": source_id,
            "mode": "reference_plan_only", "changes": changes, "retained": retained,
            "protectedFieldDifferences": field_differences,
            "sourceOnlyRowsExcluded": sorted(set(source["Rows"]) - set(original)),
            "defaultRows": len(original), "sourceRows": len(source["Rows"]),
            "proposedRows": proposed,
            "verification": {"gameplayFieldsUnchanged": True, "triggersUnchanged": True,
                             "playbackVerified": False, "cosmeticReviewRequired": True}}

def reference_replacements(plan):
    """Exact FName replacements; never replace a whole costume ID globally."""
    replacements = {}
    for change in plan["changes"]:
        old_path, new_path = canonical(change["from"]), canonical(change["to"])
        for old, new in [(old_path, new_path), (event_name(change["from"]), event_name(change["to"]))]:
            if not old or not new or len(old.encode("utf-8")) != len(new.encode("utf-8")):
                raise RuntimeError("Audio reference length differs; a structured asset editor is required")
            if old in replacements and replacements[old] != new:
                raise RuntimeError("Conflicting audio reference replacements")
            replacements[old] = new
    return replacements

def patch_references(asset, plan, patcher):
    """Reuse the pinned MIT engine's name-map parser on a staged default asset only."""
    import struct
    names = patcher.read_name_map(asset)
    replacements = reference_replacements(plan)
    for name in names:
        matches = [key for key in replacements if key in name]
        if matches and name not in replacements:
            raise RuntimeError("Audio reference also occurs in an unrelated FName; no patch applied")
    missing = set(replacements) - set(names)
    if missing:
        raise RuntimeError("Expected audio import names missing; no patch applied")
    original = asset.read_bytes()
    count, offset = patcher._find_name_map_header(original)
    entries = patcher._parse_name_map(original, count, offset)
    allowed = set()
    for name, start, text_start, end in entries:
        if name in replacements:
            if struct.unpack_from("<I", original, end-4)[0] != 0:
                raise RuntimeError("Nonzero name-map hashes require a structured asset editor")
            allowed.update(range(text_start, end-4))
    changed = patcher.patch_name_map(asset, replacements)
    patched = asset.read_bytes()
    if len(original) != len(patched) or any(index not in allowed for index, pair in enumerate(zip(original, patched)) if pair[0] != pair[1]):
        asset.write_bytes(original)
        raise RuntimeError("Audio patch changed bytes outside approved import names")
    if not changed and replacements:
        raise RuntimeError("Audio patch did not change the expected imports")
    return len(changed)

