"""Costume-driven particle and bank overrides. No hero/skin whitelist or bundled mod."""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import re
import shutil
import struct
from packer_guard import guarded_run


def sha(data):
    return hashlib.sha256(data).hexdigest()


def component_stem(stem,component):
    return stem.removesuffix('_9999999_P')+'_'+component+'_9999999_P'


def invoke(args, command, work, log, name, strict=True):
    guarded_run(list(map(str, command)), str(work), work, log, timeout=600,
                cancel_path=args.get('cancelFile'), secrets=[args['key']],
                prefix=name, strict=strict, output_limit=128*1024*1024)
    return (work / (name+'.stdout.log')).read_text(encoding='utf-8', errors='replace')


def particle_pairs(root, hero, default, source):
    base=Path(root)/'Marvel/Content/Marvel/VFX/Particles/Characters'/hero
    matches=[]; skipped=[]
    for asset in sorted(base.rglob('*.uasset')):
        rel=asset.relative_to(base)
        if not any(source in part for part in rel.parts):continue
        # Only ability presentation: no lobby, emotes, MVPs, or environment impacts.
        if any(re.search(r'lobby|mvp|emot|environment|wall',part,re.I) for part in rel.parts):
            skipped.append({'asset':str(rel),'reason':'outside_ability_scope'});continue
        if not asset.stem.startswith(('NS_', 'P_')):
            continue
        target_rel=Path(*(part.replace(source,default) for part in rel.parts))
        target=base/target_rel
        if not target.is_file():
            skipped.append({'asset':str(rel),'reason':'no_default_counterpart'});continue
        matches.append((asset,target))
    return matches,skipped


def slot_assets(root, hero, costume):
    """Particle systems that a costume's upgrade slots attach, keyed by their path below the slot ID."""
    base=Path(root)/'Marvel/Content/Marvel/Characters'/hero/costume/'Slots'/'UpgradedSkinFX'
    found={}
    if not base.is_dir():return found
    for asset in sorted(base.rglob('*.uasset')):
        if not asset.stem.startswith(('NS_', 'P_')):continue
        rel=asset.relative_to(base)
        if len(rel.parts)<2:continue
        found.setdefault(Path(*rel.parts[1:]).as_posix(),[]).append(asset)
    return found


def slot_pairs(root, hero, default, source):
    """Pair each upgrade-slot effect of the chosen costume with the default costume's slot effect of the same name.
    Cue blueprints are never copied: they carry gameplay logic, the particle systems they spawn do not."""
    matches=[]; skipped=[]
    mine=slot_assets(root,hero,source); theirs=slot_assets(root,hero,default)
    for tail,assets in sorted(mine.items()):
        options=theirs.get(tail,[])
        for asset in assets:
            shown=str(asset.relative_to(root))
            if len(assets)>1:skipped.append({'asset':shown,'reason':'ambiguous_costume_slot'})
            elif not options:skipped.append({'asset':shown,'reason':'no_default_counterpart'})
            elif len(options)>1:skipped.append({'asset':shown,'reason':'ambiguous_default_slot'})
            else:matches.append((asset,options[0]))
    return matches,skipped


def remap_identity(data, old, new):
    """Replace self-package FStrings only; leave all mesh/material imports unchanged."""
    if len(old.encode())!=len(new.encode()):
        raise ValueError('Package identity lengths differ')
    # UE FNames store a trailing numeric instance separately (e.g. End_2).
    pairs={(old,new),(re.sub(r'_\d+$','',old),re.sub(r'_\d+$','',new))}
    output=bytearray(data); edits=[]
    for left,right in sorted(pairs,key=lambda p:-len(p[0])):
        for encoding in ['utf-8','utf-16-le']:
            a,b=left.encode(encoding),right.encode(encoding);nul=b'\0' if encoding=='utf-8' else b'\0\0'
            start=0
            while True:
                at=data.find(a+nul,start)
                if at<0:break
                start=at+len(a)+len(nul)
                expected=len(left)+1 if encoding=='utf-8' else -(len(left)+1)
                if at>=4 and struct.unpack_from('<i',data,at-4)[0]==expected:
                    output[at:at+len(a)]=b;edits.append(at)
    if not edits:
        raise ValueError('Own package identity not located as an exact FString')
    return bytes(output),edits


def generate_vfx(args, work, output, log):
    extracted=work/'extracted';extracted.mkdir(exist_ok=True)
    hero,default,source=(args[k] for k in ['heroId','defaultId','sourceId'])
    scope=f'Marvel/VFX/Particles/Characters/{hero}/'
    invoke(args,[args['retoc'],'--aes-key',args['key'],'to-legacy',args['paks'],extracted,
                 '--filter',scope,'--no-shaders'],work,log,'vfx-extract')
    costumes=list(dict.fromkeys([source,*args.get('effectSourceIds',[])]))
    # Upgrade-slot effects live under Characters/<hero>/<costume>/Slots, outside the particle folder above.
    for who in dict.fromkeys([default,*costumes]):
        invoke(args,[args['retoc'],'--aes-key',args['key'],'to-legacy',args['paks'],extracted,
                     '--filter',f'Characters/{hero}/{who}/Slots/','--no-shaders'],work,log,'vfx-slots-'+who)
    pairs=[];skipped=[];targets=set()
    for who in costumes:
        for found,gaps in (particle_pairs(extracted,hero,default,who),slot_pairs(extracted,hero,default,who)):
            skipped+=gaps
            for pair in found:
                if str(pair[1]) not in targets:pairs.append(pair);targets.add(str(pair[1]))
    stage=work/'stage';changes=[]
    for source_file,target_file in pairs:
        old='/Game/'+source_file.relative_to(extracted/'Marvel/Content').with_suffix('').as_posix()
        new='/Game/'+target_file.relative_to(extracted/'Marvel/Content').with_suffix('').as_posix()
        if source_file.read_bytes()==target_file.read_bytes():continue
        try:patched,edits=remap_identity(source_file.read_bytes(),old,new)
        except ValueError as exc:
            skipped.append({'asset':old,'reason':'identity_needs_review','detail':str(exc)});continue
        dest=stage/target_file.relative_to(extracted);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(patched)
        for ext in ['.uexp','.ubulk','.uptnl']:
            companion=source_file.with_suffix(ext)
            if companion.is_file():shutil.copy2(companion,dest.with_suffix(ext))
        changes.append({'source':old,'target':new,'identityOffsets':edits,'sha256':sha(patched)})
    report={'status':'no_matching_assets' if not changes else 'built_readback_pending_game',
            'assets':changes,'skipped':skipped,'component':'vfx'}
    if changes:
        stem=output/component_stem(args['stem'],'VFX')
        invoke(args,[args['tool'],'create_mod_iostore',stem,stage/'Marvel/Content','--usmap',args['mapping']],work,log,'vfx-pack')
        readback=work/'readback'
        invoke(args,[args['tool'],'extract_iostore_legacy',args['paks'],readback,'--mod',str(stem)+'.utoc','--aes',args['key']],work,log,'vfx-readback')
        for change in changes:
            rel=Path('Marvel/Content')/(change['target'].removeprefix('/Game/')+'.uasset')
            asset=readback/rel
            if not asset.is_file():raise RuntimeError('VFX override missing from package readback: '+change['target'])
            if change['target'].encode() not in asset.read_bytes():raise RuntimeError('VFX identity failed readback')
        report['stem']=str(stem);report['readbackAssets']=len(changes)
    (work/'report.json').write_text(json.dumps(report,indent=2));return report


def chunks(data):
    result=[];offset=0
    while offset+8<=len(data):
        tag,size=struct.unpack_from('<4sI',data,offset);end=offset+8+size
        if end>len(data):raise ValueError('Truncated bank')
        result.append((tag,data[offset+8:end]));offset=end
    if offset!=len(data):raise ValueError('Trailing bank bytes')
    return result


def embedded(data):
    parts=dict(chunks(data));index=parts.get(b'DIDX',b'');payload=parts.get(b'DATA',b'')
    if len(index)%12:raise ValueError('Invalid bank index')
    result={}
    for at in range(0,len(index),12):
        mid,start,size=struct.unpack_from('<III',index,at)
        if start+size>len(payload) or mid in result:raise ValueError('Invalid bank media')
        result[mid]=payload[start:start+size]
    return result


def replace_media(data,replacements):
    media=embedded(data);unknown=set(replacements)-media.keys()
    if unknown:raise ValueError('Unknown default media IDs')
    index=bytearray();payload=bytearray()
    for mid,original in media.items():
        blob=replacements.get(mid,original)
        if mid in replacements and not blob.startswith(b'RIFF'):raise ValueError('Replacement is not WEM media')
        payload.extend(b'\0'*((-len(payload))%16));index.extend(struct.pack('<III',mid,len(payload),len(blob)));payload.extend(blob)
    rebuilt=[]
    for tag,blob in chunks(data):
        if tag==b'DIDX':blob=bytes(index)
        elif tag==b'DATA':blob=bytes(payload)
        rebuilt.append(tag+struct.pack('<I',len(blob))+blob)
    result=b''.join(rebuilt)
    # Default HIRC graph and every unrelated chunk remain byte-identical.
    assert [(t,b) for t,b in chunks(data) if t not in (b'DIDX',b'DATA')]==[(t,b) for t,b in chunks(result) if t not in (b'DIDX',b'DATA')]
    actual=embedded(result)
    assert all(actual[mid]==replacements.get(mid,blob) for mid,blob in media.items())
    return result


def hirc_objects(data):
    blob=dict(chunks(data))[b'HIRC'];count=struct.unpack_from('<I',blob)[0];at=4;result={}
    for _ in range(count):
        kind,size=struct.unpack_from('<BI',blob,at);payload=blob[at+5:at+5+size]
        if len(payload)!=size or size<4:raise ValueError('Invalid HIRC object')
        ident=struct.unpack_from('<I',payload)[0]
        if ident in result:raise ValueError('Duplicate HIRC object')
        result[ident]=(kind,payload);at+=5+size
    if at!=len(blob):raise ValueError('Trailing HIRC bytes')
    return result


def merge_layers(original,layers):
    """Merge independently built XzoundWave layers; reject conflicting IDs/edits."""
    objects=hirc_objects(original);baseline=dict(objects);media=embedded(original);base_media=dict(media);changed={}
    for layer in layers:
        for tag,blob in chunks(layer):
            if tag not in (b'HIRC',b'DIDX',b'DATA',b'XZWV') and dict(chunks(original)).get(tag)!=blob:
                raise ValueError('Layer changes an unsupported bank chunk')
        for ident,obj in hirc_objects(layer).items():
            if baseline.get(ident)==obj:continue
            if ident in baseline and baseline[ident][0]==7 and obj[0]==7:
                # XzoundWave attaches each new Sound under an ActorMixer. Its
                # terminal uint32 child array may be appended, never rewritten.
                old=baseline[ident][1];new=obj[1];current=objects[ident][1]
                candidates=[]
                for at in range(4,len(old)-3):
                    count=struct.unpack_from('<I',old,at)[0]
                    if at+4+count*4!=len(old):continue
                    if len(new)<len(old) or (len(new)-len(old))%4:continue
                    new_count=struct.unpack_from('<I',new,at)[0]
                    if at+4+new_count*4!=len(new) or new_count<count:continue
                    if new[:at]!=old[:at] or new[at+4:len(old)]!=old[at+4:]:continue
                    candidates.append((at,count))
                if len(candidates)!=1:raise ValueError('Mixer edit is not an unambiguous child append')
                at,count=candidates[0]
                children=list(struct.unpack_from('<'+'I'*((len(current)-at-4)//4),current,at+4))
                for child in struct.unpack_from('<'+'I'*((len(new)-len(old))//4),new,len(old)):
                    if child not in children:children.append(child)
                objects[ident]=(7,old[:at]+struct.pack('<I',len(children))+struct.pack('<'+'I'*len(children),*children))
                continue
            if ident in baseline and (baseline[ident][0]!=4 or obj[0]!=4):raise ValueError('Layer changes an unsupported existing graph object')
            if ident in changed and changed[ident]!=obj:raise ValueError('Layer HIRC ID collision')
            changed[ident]=obj;objects[ident]=obj
        for ident,blob in embedded(layer).items():
            if ident in base_media and base_media[ident]!=blob:raise ValueError('Layer changes existing media')
            if ident in media and media[ident]!=blob:raise ValueError('Layer media ID collision')
            media[ident]=blob
    hirc=struct.pack('<I',len(objects))+b''.join(struct.pack('<BI',kind,len(blob))+blob for kind,blob in objects.values())
    index=bytearray();payload=bytearray()
    for ident,blob in media.items():
        payload.extend(b'\0'*((-len(payload))%16));index.extend(struct.pack('<III',ident,len(payload),len(blob)));payload.extend(blob)
    out=[]
    for tag,blob in chunks(original):
        blob={b'HIRC':hirc,b'DIDX':bytes(index),b'DATA':bytes(payload)}.get(tag,blob)
        out.append(tag+struct.pack('<I',len(blob))+blob)
    result=b''.join(out);assert hirc_objects(result)==objects;assert embedded(result)==media
    return result


def canonical_event(name):
    return re.sub(r'(^|_)star(?=_|$)',r'\1start',name.replace('_lvup_','_'))


def play_actions(text):
    event=re.search(r'^EVENT\s+\S+.*$',text,re.M)
    if not event:return []
    sections=re.split(r'(?=^  ACTION )',text[event.end():],flags=re.M)
    return [sorted(set(map(int,re.findall(r'\bSOUND\s+media\s+(\d+)',part)))) for part in sections if part.startswith('  ACTION Play ')]


def named_media(text,skin):
    events=defaultdict(set)
    for line in text.splitlines():
        m=re.match(r'^\s*(\d+)\s+\w+\s+(?:\d+(?:\.\d+)?s\s+)?sfx_'+skin+r'_(\S+)',line)
        if m:events[m[2]].add(int(m[1]))
    return {event:sorted(ids) for event,ids in events.items()}


def extract_bank(args,bank,work,log):
    paks=Path(args['paks'])
    archives=sorted(paks.glob('Patch_*-Windows*_P.pak'),reverse=True)+[paks/'pakchunkWwise-Windows.pak']
    for i,archive in enumerate(archives):
        if not archive.is_file():continue
        dest=work/f'archive-{i}'
        invoke(args,[args['tool'],'extract_pak',archive,dest,'--aes',args['key'],'--filter',bank],work,log,f'extract-{i}',strict=False)
        found=list(dest.rglob(bank))
        if len(found)==1:return found[0]
    return None


def generate_sfx(args,work,output,log):
    default,source=args['defaultId'],args['sourceId'];xzw=args.get('xzoundwave')
    if not xzw or not Path(xzw).is_file():raise ValueError('Choose XzoundWave.exe in Setup for SFX generation')
    banks=[];rows=[]
    for role,skin in [('default',default),('costume',source)]:
        folder=work/role;folder.mkdir(exist_ok=True);bank=extract_bank(args,f'bnk_sfx_{skin}.bnk',folder,log)
        if role=='costume' and bank is None:
            for inherited in args.get('effectSourceIds',[]):
                if inherited==skin:continue
                nested=folder/inherited;nested.mkdir(exist_ok=True)
                bank=extract_bank(args,f'bnk_sfx_{inherited}.bnk',nested,log)
                if bank is not None:skin=inherited;source=inherited;break
        if bank is None:return {'component':'sfx','status':'no_costume_bank','missingSkin':skin}
        banks.append(bank);text=invoke(args,[xzw,'--openbank',bank,'20000'],work,log,role+'-index',strict=False);rows.append(named_media(text,skin))
    media=[embedded(p.read_bytes()) for p in banks];assign={};mismatches=[];unresolved=[];layers=[]
    pairs={event:event for event in rows[0].keys()&rows[1].keys()}
    for event in rows[0].keys()-pairs.keys():
        candidates=[name for name in rows[1] if canonical_event(name)==canonical_event(event)]
        if len(candidates)==1:pairs[event]=candidates[0]
    for number,(event,source_event) in enumerate(sorted(pairs.items())):
        targets,sources=rows[0][event],rows[1][source_event]
        # Inspect actual Play actions before adding a layer; variation counts alone
        # do not establish whether the costume adds an additional simultaneous cue.
        if source_event!=event or len(sources)>len(targets):
            left=play_actions(invoke(args,[xzw,'--wwiseprobe',default,'sfx_'+default+'_'+event],work,log,f'event-default-{number}',strict=False))
            right=play_actions(invoke(args,[xzw,'--wwiseprobe',source,'sfx_'+source+'_'+source_event],work,log,f'event-costume-{number}',strict=False))
            if left and len(right)>len(left):
                for action in right[len(left):]:
                    if len(action)==1 and action[0] in media[1]:layers.append({'event':event,'sourceEvent':source_event,'media':action[0]})
                    else:unresolved.append({'event':event,'reason':'extra_action_requires_routing_review','media':action})
                extras={mid for action in right[len(left):] for mid in action};sources=[mid for mid in sources if mid not in extras]
            if source_event!=event and left and right:
                for old_action,new_action in zip(left,right):
                    for pos,target in enumerate(old_action):
                        if not new_action:continue
                        new=new_action[min(len(new_action)-1,pos*len(new_action)//len(old_action))]
                        if target in media[0] and new in media[1]:
                            if target in assign and assign[target]!=new:raise ValueError('Conflicting action media map')
                            assign[target]=new
                continue
        if not sources:continue
        if len(targets)!=len(sources):mismatches.append({'event':event,'default':len(targets),'costume':len(sources)})
        for pos,target in enumerate(targets):
            source_id=sources[min(len(sources)-1,pos*len(sources)//len(targets))]
            if target not in media[0] or source_id not in media[1]:
                unresolved.append({'event':event,'default':target,'costume':source_id,'reason':'streamed_media_not_resolved'});continue
            if target in assign and assign[target]!=source_id:raise ValueError('Conflicting media mapping for '+str(target))
            assign[target]=source_id
    replacements={old:media[1][new] for old,new in assign.items() if media[0][old]!=media[1][new]}
    report={'component':'sfx','resolvedSourceId':source,'status':'no_audio_differences' if not replacements else 'built_readback_pending_game',
            'matchedEvents':len(pairs),'replacements':[{ 'default':old,'costume':assign[old]} for old in replacements],
            'variantDifferences':mismatches,'unresolved':unresolved,'sourceOnlyEvents':sorted(rows[1].keys()-set(pairs.values())),
            'layers':layers,'limitations':'Only mapped media and verified extra Play actions are imported; unmatched events remain in this report.'}
    if replacements or layers:
        baseline=banks[0].read_bytes();layer_banks=[]
        for number,layer in enumerate(layers):
            wem=work/f'layer-{number}.wem';wem.write_bytes(media[1][layer['media']]);layer_out=work/f'layer-output-{number}'
            invoke(args,[xzw,'--addlayer',f'bnk_sfx_{default}','sfx_'+default+'_'+layer['event'],wem,layer_out,'--name','Layer_9999999_P'],work,log,f'layer-build-{number}',strict=False)
            dest=work/f'layer-readback-{number}'
            invoke(args,[args['tool'],'extract_pak',layer_out/'Layer_9999999_P.pak',dest],work,log,f'layer-extract-{number}')
            found=list(dest.rglob(banks[0].name))
            if len(found)!=1:raise RuntimeError('Added layer changed an unexpected bank')
            layer_banks.append(found[0].read_bytes())
        if layer_banks:baseline=merge_layers(baseline,layer_banks)
        stage=work/'stage/Marvel/Content/WwiseAudio';stage.mkdir(parents=True,exist_ok=True)
        bank=stage/banks[0].name;bank.write_bytes(replace_media(baseline,replacements))
        stem=output/component_stem(args['stem'],'SFX')
        invoke(args,[args['tool'],'create_pak',str(stem)+'.pak',work/'stage'],work,log,'sfx-pack')
        readback=work/'readback'
        invoke(args,[args['tool'],'extract_pak',str(stem)+'.pak',readback],work,log,'sfx-readback')
        actual=list(readback.rglob(banks[0].name))
        if len(actual)!=1 or actual[0].read_bytes()!=bank.read_bytes():raise RuntimeError('SFX bank failed package readback')
        report['stem']=str(stem);report['readbackMedia']=len(replacements);report['status']='built_readback_pending_game'
    (work/'report.json').write_text(json.dumps(report,indent=2));return report


def generate_effects(args,job,output,log):
    for skin in args.get('effectSourceIds',[]):
        if not re.fullmatch(r'\d{7}',skin) or not skin.startswith(args['heroId']):raise ValueError('Invalid inherited costume ID')
    reports={}
    for component,flag,fn in [('sfx','includeSfx',generate_sfx),('vfx','includeVfx',generate_vfx)]:
        if args.get(flag):
            work=job/('costume-'+component);work.mkdir();log('START: Scanning selected costume '+component.upper())
            reports[component]=fn(args,work,output,log)
            log('PASS: '+component.upper()+' '+reports[component]['status'])
    return reports
