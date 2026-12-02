"""Read-only dependency graph for prepared Unreal assets or UAssetTool/FModel JSON.
No archive extraction, asset editing, audio replacement or entitlement operations.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import sys
from collections import Counter
from effect_rules import categories, assess, contexts
from packer_guard import guarded_run

MAX_FILES = 1000
MAX_ASSETS = 250
MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_NODES = 30000
MAX_EDGES = 60000
SUPPORTED = {".uasset", ".json", ".bnk", ".wem"}
COMPANIONS = {".uexp", ".ubulk", ".uptnl"}

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def snapshot(root):
    result = {}
    def walk(folder):
        for path in sorted(folder.iterdir()):
            if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
                raise RuntimeError("Linked input paths are not supported: " + str(path))
            if path.is_dir():
                walk(path)
            elif path.is_file() and path.suffix.lower() in SUPPORTED | COMPANIONS:
                result[str(path.relative_to(root))] = {"bytes": path.stat().st_size, "sha256": digest(path)}
                if len(result) > MAX_FILES:
                    raise RuntimeError("Inspection input exceeds 1000 supported files; select a smaller folder")
    walk(root)
    return result

def canonical(value):
    # Unreal object references have Package.Object[:Subobject]; nodes represent packages.
    match = re.search(r"/[A-Za-z][A-Za-z0-9_]*/[A-Za-z0-9_./:-]+", value)
    if not match or match.group(0).startswith("/Script/"):
        return None
    return match.group(0).split(".")[0].split(":")[0].rstrip("/")

def package_name(path, root):
    parts = list(path.with_suffix("").parts)
    indexes = [i for i, part in enumerate(parts) if part.lower() == "content"]
    if indexes:
        content = indexes[-1]
        mount = parts[content-1] if content >= 2 and parts[content-2].lower() == 'plugins' else 'Engine' if content and parts[content-1].lower() == 'engine' else 'Game'
        return "/" + mount + "/" + "/".join(parts[content+1:])
    return "local://" + path.relative_to(root).with_suffix("").as_posix()

def walk_values(value, evidence="$", depth=0):
    if depth > 80:
        raise RuntimeError("JSON nesting exceeds inspection limit")
    if isinstance(value, dict):
        for key, item in value.items():
            yield from walk_values(item, evidence + "." + str(key), depth + 1)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_values(item, evidence + "[" + str(index) + "]", depth + 1)
    else:
        yield evidence, value

def exports_of(data):
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        values = data.get("Exports", data.get("exports"))
        return values if isinstance(values, list) else [data]
    raise RuntimeError("Expected a JSON object or export array")

def class_of(export):
    result = export.get("Type") or export.get("ClassName") or export.get("Class") or export.get("$type") or ""
    if not isinstance(result, str):
        return ""
    return result.rstrip("'").split(".")[-1].split(",")[0]

def inspect(args, log):
    source = Path(args["input"])
    if source.is_symlink() or getattr(source, 'is_junction', lambda: False)():
        raise RuntimeError("Linked input directories are not supported")
    root = source.resolve(strict=True)
    if not root.is_dir():
        raise RuntimeError("Choose a prepared asset or exported JSON folder")
    job = Path(args["job"]).resolve()
    if root == job or root in job.parents or job in root.parents:
        raise RuntimeError("Inspection output must be separate from the input folder")
    job.mkdir(parents=True, exist_ok=True)
    before = snapshot(root)
    paths = [root / relative for relative in before if Path(relative).suffix.lower() in SUPPORTED]
    # A cooked source takes priority over a matching exported JSON, preventing accidental duplicate nodes.
    cooked = {p.with_suffix("") for p in paths if p.suffix.lower() == ".uasset"}
    paths = [p for p in paths if p.suffix.lower() != ".json" or p.with_suffix("") not in cooked]
    if not paths:
        raise RuntimeError("No .uasset, exported .json, .bnk or .wem files found")
    if len(paths) > MAX_ASSETS:
        raise RuntimeError("Inspection exceeds 250 assets; choose a smaller costume/effects folder")
    nodes, edges, edge_keys, issues, sources = {}, [], set(), [], []
    cancelled = lambda: args.get("cancelFile") and Path(args["cancelFile"]).exists()
    def node(name, classes=(), resolved=False, file=None):
        if name not in nodes:
            risk, reasons = assess(name, classes)
            nodes[name] = {"id": name, "classes": [], "categories": ["unknown"], "resolved": False,
                           "risk": risk, "reasons": reasons, "contexts": contexts(name), "referencesFrom": 0}
            if len(nodes) > MAX_NODES:
                raise RuntimeError("Dependency graph exceeds node limit")
        item = nodes[name]
        item["classes"] = sorted(set(item["classes"]) | set(classes))
        item["categories"] = categories(item["classes"])
        item["resolved"] |= resolved
        if file:
            item["file"] = file
        risk, reasons = assess(name, item["classes"])
        item["risk"], item["reasons"] = risk, reasons
        return item
    def edge(source_id, target_id, evidence, kind="property_reference"):
        key = (source_id, target_id, evidence, kind)
        if key in edge_keys or source_id == target_id:
            return
        edge_keys.add(key)
        edges.append({"source": source_id, "target": target_id, "evidence": evidence[:500], "kind": kind})
        if len(edges) > MAX_EDGES:
            raise RuntimeError("Dependency graph exceeds edge limit")
        node(target_id)["referencesFrom"] += 1
    for index, path in enumerate(paths):
        if cancelled():
            raise RuntimeError("Inspection cancelled; workspace retained")
        relative = str(path.relative_to(root))
        log("INSPECT: " + str(index+1) + "/" + str(len(paths)) + " " + relative)
        identity = package_name(path, root)
        if path.suffix.lower() in {".bnk", ".wem"}:
            with path.open("rb") as stream:
                magic = stream.read(12)
            cls = "AkAudioBank" if path.suffix.lower() == ".bnk" else "AkMediaAsset"
            item = node(identity, [cls], True, relative)
            item["containerSignature"] = magic[:4].decode("ascii", errors="replace")
            item["coverage"] = "container_header_only"
            issues.append({"asset": identity, "message": "Wwise container header only; event/media relationships require exported metadata. Banks may be shared."})
            sources.append(identity)
            continue
        json_path = path
        warning = False
        native_imports = []
        if path.suffix.lower() == ".uasset":
            tool, mapping = Path(args.get("tool", "")), Path(args.get("mapping", ""))
            if not tool.is_file() or tool.name.lower() != "uassettool.exe":
                raise RuntimeError("Select the configured UAssetTool.exe to inspect cooked files")
            if not mapping.is_file() or mapping.suffix.lower() != ".usmap":
                raise RuntimeError("Select a valid .usmap to inspect cooked files")
            folder = job / "exports" / hashlib.sha256(relative.encode()).hexdigest()[:16]
            folder.mkdir(parents=True)
            prefix = "inspect-" + str(index)
            guarded_run([str(tool.resolve()), "to_json", str(path), str(mapping.resolve()), str(folder), "--compact"],
                        str(tool.parent.resolve()), job, log, timeout=120, prefix=prefix, cancel_path=args.get("cancelFile"))
            json_path = folder / (path.stem + ".json")
            diag = json.loads((job / (prefix+".diagnostics.json")).read_text())
            warning = diag["mappingFallbacks"] > 0
            if not json_path.is_file():
                raise RuntimeError("Converter did not produce the expected JSON; workspace retained")
            imports_prefix = prefix + '-imports'
            request = json.dumps({"action": "get_imports", "file_path": str(path)}) + "\n"
            guarded_run([str(tool.resolve())], str(tool.parent.resolve()), job, log,
                        timeout=60, prefix=imports_prefix, cancel_path=args.get("cancelFile"), stdin_data=request)
            responses = []
            for line in (job/(imports_prefix+".stdout.log")).read_text(encoding="utf-8").splitlines():
                try:
                    response = json.loads(line)
                except ValueError:
                    continue
                if isinstance(response, dict) and "success" in response:
                    responses.append(response)
            if not responses or not responses[-1].get("success") or not isinstance(responses[-1].get("data"), list):
                raise RuntimeError("Cannot read asset imports; incomplete report retained for diagnosis")
            native_imports = responses[-1]["data"]
        if json_path.stat().st_size > MAX_JSON_BYTES:
            raise RuntimeError("Exported JSON exceeds 16 MB")
        try:
            data = json.loads(json_path.read_text(encoding="utf-8-sig"))
        except (ValueError, UnicodeError) as exc:
            raise RuntimeError("Malformed exported JSON: " + relative) from exc
        exports = exports_of(data)
        classes = {class_of(x) for x in exports} - {""}
        # Full UAssetAPI JSON uses import indexes for an export's ClassIndex.
        imports = data.get("Imports", []) if isinstance(data, dict) else []
        for export in exports:
            ci = export.get("ClassIndex")
            if isinstance(ci, int) and ci < 0 and -ci <= len(imports):
                name = imports[-ci-1].get("ObjectName", "")
                if isinstance(name, str):
                    classes.add(name)
        if isinstance(data, dict):
            declared = data.get("PackageName") or data.get("ObjectPath")
            if isinstance(declared, str) and canonical(declared):
                identity = canonical(declared)
        item = node(identity, classes, True, relative)
        raw = warning or any("rawexport" in c.lower() for c in classes)
        item["coverage"] = "partial_raw_exports" if raw else "exported_properties_only"
        if raw:
            issues.append({"asset": identity, "message": "RawExport fallback: dependency coverage is incomplete"})
        # Native fields (e.g. skeletal mesh material slots) may be omitted by compact JSON.
        # Import-table package paths retain those declared dependencies without reading names as proof.
        if not native_imports and isinstance(data, dict):
            native_imports = data.get("Imports", [])
        for imported_index, imported in enumerate(native_imports):
            current, seen = imported, set()
            for _ in range(64):
                name = current.get("object_name", current.get("ObjectName", ""))
                target = canonical(name) if isinstance(name, str) else None
                if target:
                    class_name = imported.get("class_name", imported.get("ClassName", ""))
                    node(target, [class_name] if class_name and class_name != "Package" else [])
                    edge(identity, target, "Imports["+str(imported_index)+"]", "import_reference")
                    break
                outer = current.get("outer_index", current.get("OuterIndex", 0))
                if not isinstance(outer, int) or outer >= 0 or -outer > len(native_imports) or outer in seen:
                    break
                seen.add(outer)
                current = native_imports[-outer-1]
        # Do not treat a name map as references. Only actual property/import values form edges.
        for field, value in walk_values(data):
            if ".NameMap" in field or ".NameMapIndexList" in field:
                continue
            if isinstance(value, str):
                target = canonical(value)
                if target and not field.endswith(".Class"):
                    edge(identity, target, field)
            elif isinstance(value, int) and not isinstance(value, bool):
                key = field.split(".")[-1].lower()
                kind = "event" if key in {"eventid", "akshortid"} else "media" if key in {"mediaid", "streamingmediaid"} else "bank" if key in {"bankid", "soundbankid"} else None
                if kind:
                    target = "wwise:" + kind + ":" + str(value)
                    node(target, [{"event":"AkAudioEvent", "media":"AkMediaAsset", "bank":"AkAudioBank"}[kind]])
                    edge(identity, target, field, "unresolved_wwise_id")
        sources.append(identity)
    consumers = {}
    for relation in edges:
        consumers.setdefault(relation['target'], set()).add(relation['source'])
        risk, reasons = assess(relation['evidence'])
        if risk == 'gameplay_sensitive' and nodes[relation['target']]['risk'] != 'excluded_mvp':
            nodes[relation['target']]['risk'] = risk
            nodes[relation['target']]['reasons'] = reasons + ['Sensitive reference property: ' + relation['evidence']]
    for item in nodes.values():
        item['consumerCount'] = len(consumers.get(item['id'], set()))
    # Propagate potentially competitive/excluded consumers through their dependency graph.
    changed = True
    adjacency = {}
    for relation in edges:
        adjacency.setdefault(relation["source"], []).append(relation["target"])
    while changed:
        changed = False
        for source_id, targets in adjacency.items():
            parent = nodes[source_id]
            if parent["risk"] not in {"gameplay_sensitive", "excluded_mvp"}:
                continue
            for target in targets:
                child = nodes[target]
                if child["risk"] in {"gameplay_sensitive", "excluded_mvp"}:
                    continue
                child["risk"] = "gameplay_sensitive"
                child["reasons"] = ["Referenced by a potentially gameplay-sensitive or excluded asset: " + source_id]
                changed = True
    if cancelled():
        raise RuntimeError("Inspection cancelled; workspace retained")
    after = snapshot(root)
    if before != after:
        raise RuntimeError("Input files changed during inspection; report discarded, workspace retained")
    result = {"schemaVersion": 1, "mode": "read_only", "input": str(root), "sourceAssets": sources,
              "nodes": list(nodes.values()), "edges": edges, "issues": issues,
              "summary": {"assetsInspected": len(paths), "nodes": len(nodes), "edges": len(edges),
                          "unresolved": sum(not n["resolved"] for n in nodes.values()),
                          "categories": dict(Counter(c for n in nodes.values() for c in n["categories"])),
                          "risk": dict(Counter(n["risk"] for n in nodes.values()))},
              "verification": {"inputHashesUnchanged": True, "inputFiles": len(before),
                               "ownershipVerified": False, "transitiveClosureComplete": False,
                               "modificationsAllowed": False},
              "limitations": ["References outside the selected folder remain unresolved; no archive scan is performed.",
                             "Exported properties may omit native/bulk data or dynamic runtime references.",
                             "Naming hints cannot establish that an effect is purely cosmetic.",
                             "Wwise numeric IDs need authorized bank/event metadata; no audio is decoded or changed."]}
    destination = job / "dependencies.json"
    encoded = json.dumps(result, indent=2, ensure_ascii=True)
    if len(encoded.encode()) > MAX_JSON_BYTES:
        raise RuntimeError("Dependency report exceeds 16 MB")
    destination.write_text(encoded, encoding="utf-8")
    log("PASS: Read-only inspection complete; input hashes unchanged")
    return {"reportPath": str(destination), "summary": result["summary"]}
