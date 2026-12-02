"""Attach verified native cosmetic SFX references to the existing appearance staging tree."""
import hashlib
import json
from pathlib import Path
import shutil
from cosmetic_audio import plan_variants, patch_references, sound_table
from dependency_inspector import canonical
from packer_guard import guarded_run

def attach_audio(args, staging, extractor, job, patcher, log):
    source_id, default_id, hero_id = args["sourceId"], args["defaultId"], args["heroId"]
    audio = job / "cosmetic-audio"
    audio.mkdir()
    tables = {}
    files = {}
    for key, skin in [("source", source_id), ("default", default_id)]:
        output = audio / key
        result = extractor._run_extract("Marvel/Characters/"+hero_id+"/"+skin+"/"+skin+"_SoundTable", output)
        exact = output/"Marvel"/"Content"/"Marvel"/"Characters"/hero_id/skin/(skin+"_SoundTable.uasset")
        if not result.success or not exact.is_file():
            if key == "source":
                log("INFO: No costume-specific sound table; default SFX retained")
                return {"status":"inherited_default", "eventVariants":0}
            raise RuntimeError("Default sound table not found; cannot verify gameplay-rule preservation")
        exports = audio/(key+"-json")
        exports.mkdir()
        guarded_run([args["tool"],"to_json",str(exact),args["mapping"],str(exports),"--compact"],
                    str(Path(args["tool"]).parent),job,log,prefix="audio-"+key,
                    cancel_path=args.get("cancelFile"))
        data = json.loads((exports/(skin+"_SoundTable.json")).read_text(encoding="utf-8-sig"))
        sound_table(data)
        tables[key], files[key] = data, exact
    plan = plan_variants(tables["default"],tables["source"],hero_id,default_id,source_id)
    (audio/"reference-plan.json").write_text(json.dumps(plan,indent=2),encoding="utf-8")
    if not plan["changes"]:
        log("INFO: No eligible native SFX variants; protected/default cues retained")
        return {"status":"no_eligible_variants", "eventVariants":0,
                "protectedDifferences":plan["protectedFieldDifferences"]}
    relative = files["default"].relative_to(audio/"default")
    destination = staging/relative
    if destination.exists():
        raise RuntimeError("SFX staging conflicts with an existing prepared asset")
    destination.parent.mkdir(parents=True,exist_ok=True)
    source_companions = {}
    for ext in [".uasset",".uexp",".ubulk",".uptnl"]:
        source = files["default"].with_suffix(ext)
        if source.is_file():
            target = destination.with_suffix(ext)
            if target.exists():
                raise RuntimeError("SFX companion staging collision")
            shutil.copy2(source,target)
            if ext != ".uasset":
                source_companions[ext] = hashlib.sha256(source.read_bytes()).hexdigest()
    patch_references(destination,plan,patcher)
    for ext,expected in source_companions.items():
        if hashlib.sha256(destination.with_suffix(ext).read_bytes()).hexdigest() != expected:
            raise RuntimeError("SFX patch changed a native export/bulk companion")
    verify = audio/"verified-json";verify.mkdir()
    guarded_run([args["tool"],"to_json",str(destination),args["mapping"],str(verify),"--compact"],
                str(Path(args["tool"]).parent),job,log,prefix="audio-verify",
                cancel_path=args.get("cancelFile"))
    actual = json.loads((verify/(default_id+"_SoundTable.json")).read_text(encoding="utf-8-sig"))
    expected = json.loads(json.dumps(tables["default"]))
    sound_table(expected)["Rows"] = plan["proposedRows"]
    if actual != expected:
        raise RuntimeError("SFX round-trip mismatch: no package will be registered")
    overlay_count = attach_event_overlays(args, staging, extractor, job, plan, log)
    log("PASS: "+str(len(plan["changes"]))+" native SFX variants and "+str(overlay_count)+" event overlays; default audio triggers, hearing and timing fields unchanged")
    return {"status":"references_verified", "eventVariants":len(plan["changes"]),
            "eventOverlays":overlay_count,
            "protectedDifferences":plan["protectedFieldDifferences"],
            "extraRowsExcluded":len(plan["sourceOnlyRowsExcluded"]),
            "playbackVerified":False, "banksModified":False}


def _event_asset(reference):
    path = canonical(reference)
    if not path or not path.startswith('/Game/Marvel/Wwise/Assets/WwiseEvents/Characters/'):
        raise RuntimeError('Unsupported Wwise event reference')
    return path.removeprefix('/Game/')


def _run_json(tool, command, source, target, mapping, job, log, prefix, cancel):
    guarded_run([str(tool), command, str(source), str(mapping) if command == 'to_json' else str(target),
                 str(target) if command == 'to_json' else str(mapping)],
                str(Path(tool).parent), job, log, prefix=prefix, cancel_path=cancel)


def attach_event_overlays(args, staging, extractor, job, plan, log):
    """Keep the default event object path, with its native cosmetic variant's cooked event ID.

    Some calls use the event directly and never consult the costume SoundTable.
    This supplies both lookup paths while preserving the default event's timing fields.
    """
    tool, mapping = Path(args['tool']), args['mapping']
    changes = plan['changes']
    targets = {}
    for change in changes:
        old, new = _event_asset(change['from']), _event_asset(change['to'])
        if old in targets and targets[old] != new:
            raise RuntimeError('Conflicting Wwise event overlay targets')
        targets[old] = new
    audio = job/'cosmetic-audio'/'event-overlays'
    audio.mkdir()
    source_dir, default_dir = audio/'source-events', audio/'default-events'
    for label, filters, folder in [('source', list(targets.values()), source_dir),
                                   ('default', list(targets), default_dir)]:
        result = extractor._run_extract(filters, folder)
        if not result.success:
            raise RuntimeError('Missing '+label+' native Wwise events')
    for index, (old, new) in enumerate(targets.items()):
        for label, asset, folder in [('source', new, source_dir), ('default', old, default_dir)]:
            exact = folder/'Marvel'/'Content'/Path(asset+'.uasset')
            if not exact.is_file():
                raise RuntimeError('Missing '+label+' native Wwise event: '+asset)
        source = source_dir/'Marvel'/'Content'/Path(new+'.uasset')
        original = default_dir/'Marvel'/'Content'/Path(old+'.uasset')
        json_dir = audio/('json-'+str(index)); json_dir.mkdir()
        source_json_dir = json_dir/'source'; source_json_dir.mkdir()
        default_json_dir = json_dir/'default'; default_json_dir.mkdir()
        _run_json(tool, 'to_json', source, source_json_dir, mapping, job, log, 'audio-event-source', args.get('cancelFile'))
        _run_json(tool, 'to_json', original, default_json_dir, mapping, job, log, 'audio-event-default', args.get('cancelFile'))
        native = json.loads((source_json_dir/(source.stem+'.json')).read_text(encoding='utf-8-sig'))
        base = json.loads((default_json_dir/(original.stem+'.json')).read_text(encoding='utf-8-sig'))
        if len(base.get('Exports', [])) != 1 or len(native.get('Exports', [])) != 1:
            raise RuntimeError('Unexpected Wwise event export count')
        base_export, native_export = base['Exports'][0], native['Exports'][0]
        if base_export.get('$type') != native_export.get('$type') or 'AkAudioEventExport' not in str(base_export.get('$type')):
            raise RuntimeError('Wwise event export types differ')
        protected = ('HasDurationFields','MaximumDuration','MinimumDuration','IsInfinite',
                     'MaxAttenuationRadius','HasMarvelFields','MaxAttenuationRadiusP2',
                     'MaxAttenuationRadiusP3','bHasMotionEvent')
        differences = [field for field in protected if base_export.get(field) != native_export.get(field)]
        if differences:
            log('INFO: Preserved default Wwise event fields for '+old+': '+', '.join(differences))
        if not base_export.get('EventCookedData') or not native_export.get('EventCookedData'):
            raise RuntimeError('Missing Wwise cooked event data')
        # Reuse default metadata and object identity. Only the cooked event payload changes.
        base_export['EventCookedData'] = native_export['EventCookedData']
        for name in native['NameMap']:
            if name not in base['NameMap']:
                base['NameMap'].append(name)
        input_json = json_dir/(original.stem+'.json')
        input_json.write_text(json.dumps(base), encoding='utf-8')
        destination = staging/'Marvel'/'Content'/Path(old+'.uasset')
        if destination.exists():
            raise RuntimeError('Wwise event staging collision: '+old)
        destination.parent.mkdir(parents=True,exist_ok=True)
        _run_json(tool, 'from_json', input_json, destination, mapping, job, log, 'audio-event-build', args.get('cancelFile'))
        verified = json_dir/'verified'; verified.mkdir()
        _run_json(tool, 'to_json', destination, verified, mapping, job, log, 'audio-event-verify', args.get('cancelFile'))
        actual = json.loads((verified/(original.stem+'.json')).read_text(encoding='utf-8-sig'))
        if actual['Exports'][0]['ObjectName'] != base_export['ObjectName'] or actual['Exports'][0]['EventCookedData'] != native_export['EventCookedData']:
            raise RuntimeError('Wwise event overlay round-trip mismatch')
    return len(targets)

def verify_packed_audio(args, output_stem, job, summary, log):
    """Read our bundle through the real base-container context; never mount it in game."""
    if summary.get("status") != "references_verified":
        return summary
    folder = job/"audio-package-check"
    folder.mkdir()
    filter_path = "Marvel/Characters/"+args["heroId"]+"/"+args["defaultId"]+"/"+args["defaultId"]+"_SoundTable"
    guarded_run([args["tool"],"extract_iostore_legacy",args["paks"],str(folder/"extracted"),
                 "--mod",str(output_stem)+".utoc","--filter",filter_path,"--aes",args["key"]],
                str(Path(args["tool"]).parent),job,log,prefix="audio-package-extract",timeout=300,
                cancel_path=args.get("cancelFile"),secrets=[args["key"]])
    matches = list((folder/"extracted").rglob(args["defaultId"]+"_SoundTable.uasset"))
    if len(matches) != 1:
        raise RuntimeError("Packaged SFX table is missing or ambiguous")
    destination=folder/"json";destination.mkdir()
    guarded_run([args["tool"],"to_json",str(matches[0]),args["mapping"],str(destination),"--compact"],
                str(Path(args["tool"]).parent),job,log,prefix="audio-package-read",timeout=120,
                cancel_path=args.get("cancelFile"))
    actual = json.loads((destination/(args["defaultId"]+"_SoundTable.json")).read_text(encoding="utf-8-sig"))
    expected = json.loads((job/"cosmetic-audio"/"reference-plan.json").read_text(encoding="utf-8"))
    if sound_table(actual)["Rows"] != expected["proposedRows"]:
        raise RuntimeError("Packaged SFX table differs from the verified plan; registration stopped")
    event_filter = 'Marvel/Wwise/Assets/WwiseEvents/Characters/'+args['heroId']+'/'+args['defaultId']+'/'
    event_folder = job/'audio-event-package-check'
    event_folder.mkdir()
    guarded_run([args['tool'],'extract_iostore_legacy',args['paks'],str(event_folder/'extracted'),
                 '--mod',str(output_stem)+'.utoc','--filter',event_filter,'--aes',args['key']],
                str(Path(args['tool']).parent),job,log,prefix='audio-event-package-extract',timeout=300,
                cancel_path=args.get('cancelFile'),secrets=[args['key']])
    for index, change in enumerate(expected['changes']):
        event_name = Path(_event_asset(change['from'])).name
        matches = list((event_folder/'extracted').rglob(event_name+'.uasset'))
        if len(matches) != 1:
            raise RuntimeError('Packaged Wwise event missing or ambiguous: '+event_name)
        readback = event_folder/('json-'+str(index)); readback.mkdir()
        _run_json(args['tool'],'to_json',matches[0],readback,args['mapping'],job,log,
                  'audio-event-package-read',args.get('cancelFile'))
        packed = json.loads((readback/(event_name+'.json')).read_text(encoding='utf-8-sig'))
        native_path = job/'cosmetic-audio'/'event-overlays'/('json-'+str(index))/'source'/(
            Path(_event_asset(change['to'])).name+'.json')
        native = json.loads(native_path.read_text(encoding='utf-8-sig'))
        if packed['Exports'][0]['ObjectName'] != event_name or packed['Exports'][0]['EventCookedData'] != native['Exports'][0]['EventCookedData']:
            raise RuntimeError('Packaged Wwise event overlay differs from native cosmetic event: '+event_name)
    log("PASS: Packaged SFX table and "+str(len(expected['changes']))+" event overlays read back; default audio rules retained")
    return {**summary,"packageRoundTripVerified":True,
            "eventOverlaysVerified":len(expected['changes']),
            "overridePackage":"/Game/Marvel/Characters/"+args["heroId"]+"/"+args["defaultId"]+"/"+args["defaultId"]+"_SoundTable"}

