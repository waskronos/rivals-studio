// Adapter to the pinned MIT-licensed engine; existing package formats and UI are preserved.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {validate}=require('./core.cjs'),{roots}=require('./mods.cjs');
const registry=require('./generated-registry.cjs'),{validateOutput}=require('./package-integrity.cjs');
const operations=require('./operation-control.cjs'),{runFile,redactor}=require('./process-runner.cjs');
const bridge=path.resolve(__dirname,'../engine/upstream_bridge.py');
const nonempty=p=>{try{const s=fs.lstatSync(p);return s.isFile()&&!s.isSymbolicLink()&&s.size>0}catch{return false}};
const installed=base=>path.join(path.dirname(base),'upstream-engine','c5dc28a278aca13010e8cf50644f93f34fd8c331');
async function runPython(python,args,report=()=>{}){
 const exe=python||'py';
 if(python&&(!nonempty(python)||!/^(python(?:3(?:\.\d+)?)?|py)\.exe$/i.test(path.basename(python))))throw Error('Choose Python 3.10+ executable in Setup');
 const cli=[...(!python||/^py\.exe$/i.test(path.basename(exe))?['-3']:[]),'-I','-u',bridge];
 let result,protocolError;const token=operations.current();
 const clean=redactor([args.key]);
 await runFile(exe,cli,{input:JSON.stringify(args),job:args.job,prefix:'engine',timeout:20*60*1000,
  supervisor:python||'py',signal:token?.controller.signal,cancelFile:args.cancelFile,secrets:[args.key],
  onStart:pid=>report('START: Python PID '+pid),
  onLine:(line,stream)=>{if(stream==='stderr'){if(line.trim())report(clean(line));return;}
   let j;try{j=JSON.parse(line)}catch{if(line.trim())report(clean(line).slice(0,3000));return;}
   if(j.kind==='log')report(clean(j.message));else if(j.kind==='result')result=j;else if(j.kind==='error'){protocolError=clean(j.message);throw Error(protocolError);}
  }});
 if(protocolError||!result)throw Error(protocolError||'Engine completed without a result');
 return result;
}
async function setup(python,base,report,runner=runPython){const token=operations.claim('Processing engine setup');try{return await runner(python,{mode:'install',engine:installed(base)},report)}finally{operations.release(token)}}
function checkSelection(a){if(!a||! /^\d{4}$/.test(a.heroId)||! /^\d{7}$/.test(a.defaultId)||! /^\d{7}$/.test(a.sourceId)||!a.defaultId.startsWith(a.heroId)||!a.sourceId.startsWith(a.heroId)||a.sourceId===a.defaultId||a.activeId!==a.defaultId)throw Error('Select a non-default appearance for this hero and record the default as active');for(const k of ['hero','label'])if(typeof a[k]!=='string'||!a[k].trim()||a[k].length>100)throw Error('Invalid hero or outfit name');}
async function generateAppearance(a,base,report=()=>{},runner=runPython){
 const token=operations.claim('Appearance generation');let job;
 try{
  checkSelection(a);const v=validate(a.game,a.mods,a.mapping);
  if(runner===runPython&&a.includeSfx&&!nonempty(a.xzoundwave))throw Error('Choose XzoundWave.exe in Setup before generating SFX');
  if(!v.gameOk||!v.modOk||!v.match||!v.mappingOk||!v.archives)throw Error('Setup is incomplete: check archive, mod and mapping paths');
  if(!nonempty(a.retoc)||path.basename(a.retoc).toLowerCase()!=='retoc.exe')throw Error('Select retoc.exe in Setup');
  if(!nonempty(a.tool)||path.basename(a.tool).toLowerCase()!=='uassettool.exe')throw Error('Select UAssetTool.exe in Setup');
  if(typeof a.key!=='string'||!/^(?:0x)?[0-9a-f]{64}$/i.test(a.key))throw Error('Enter your authorized AES key in Setup (64 hexadecimal digits)');
  const r=roots(a.game,a.mods,base);report('PASS: Selected appearance and environment checks');
  const id=crypto.randomUUID(),stem='RivalsStudio_'+a.heroId+'_'+id.slice(0,8)+'_9999999_P';
  const work=path.join(path.dirname(r.disabled),'generation-jobs');fs.mkdirSync(work,{recursive:true});job=fs.mkdtempSync(path.join(work,'appearance-'));
  token.cancelFile=path.join(job,'cancel.request');
  fs.writeFileSync(path.join(job,'job-info.json'),JSON.stringify({id,heroId:a.heroId,sourceId:a.sourceId,defaultId:a.defaultId,started:new Date().toISOString(),state:'processing'},null,2));
  report('START: Upstream asset processing');
  const result=await runner(a.python,{mode:'generate',engine:installed(base),job,cancelFile:token.cancelFile,paks:v.paks,retoc:path.resolve(a.retoc),tool:path.resolve(a.tool),mapping:path.resolve(a.mapping),key:a.key,hero:a.hero,heroId:a.heroId,defaultId:a.defaultId,sourceId:a.sourceId,label:a.label,includeSfx:a.includeSfx===true,includeVfx:a.includeVfx===true,xzoundwave:a.xzoundwave,effectSourceIds:a.effectSourceIds,stem},report);
  operations.checkpoint(token);
  const output=path.join(job,'output',stem),integrity=validateOutput(output);
  report('PASS: Package signatures and SHA-256 verified; rendering remains unverified');
  const componentOutputs=[];
  for(const component of ['sfx','vfx']){const effect=result.effects?.[component];if(!effect?.stem)continue;const expected=path.join(job,'output',stem.replace(/_9999999_P$/, '')+'_'+component.toUpperCase()+'_9999999_P');if(path.resolve(effect.stem)!==path.resolve(expected))throw Error('Effect output path mismatch');let check;if(component==='vfx')check=validateOutput(expected);else{const file=expected+'.pak';if(!nonempty(file))throw Error('Missing SFX output');const bytes=fs.readFileSync(file);if(!bytes.subarray(Math.max(0,bytes.length-4096)).includes(Buffer.from([0xe1,0x12,0x6f,0x5a])))throw Error('SFX PAK signature invalid');check={fingerprint:crypto.createHash('sha256').update(bytes).digest('hex'),level:'pak-signature-and-sha256'};}componentOutputs.push({component,stem:expected,name:path.basename(expected),integrity:check});}

  const prior=registry.duplicate(registry.records(r.disabled),integrity,[r.active,r.disabled]);
  if(prior&&componentOutputs.length){
   if(prior.sourceId!==a.sourceId)throw Error('Duplicate appearance belongs to a different costume');
   const existing=registry.records(r.disabled),newRecords=[],folders=[];
   try{for(const item of componentOutputs){if(existing.some(row=>row.sourceId===a.sourceId&&row.component===item.component&&row.contentFingerprint===item.integrity.fingerprint))continue;const folder=path.join(r.disabled,item.name);fs.mkdirSync(folder);folders.push(folder);for(const ext of(item.component==='sfx'?['pak']:['pak','utoc','ucas'])){const from=item.stem+'.'+ext,to=path.join(folder,item.name+'.'+ext);fs.copyFileSync(from,to,fs.constants.COPYFILE_EXCL);if(crypto.createHash('sha256').update(fs.readFileSync(from)).digest('hex')!==crypto.createHash('sha256').update(fs.readFileSync(to)).digest('hex'))throw Error('Effect copy integrity mismatch');}newRecords.push({...prior,id:crypto.randomUUID(),component:item.component,label:a.hero+' - '+a.label+' '+item.component.toUpperCase(),package:path.join(item.name,item.name),created:new Date().toISOString(),effects:result.effects,diagnostics:job,contentFingerprint:item.integrity.fingerprint,integrityLevel:item.integrity.level});}operations.checkpoint(token);registry.save(r.disabled,[...existing.map(row=>row.id===prior.id?{...row,effects:result.effects,diagnostics:job}:row),...newRecords]);}catch(e){for(const folder of folders)fs.rmSync(folder,{recursive:true,force:true});throw e;}
   report('PASS: Reused existing appearance; registered optional effect components disabled');return {...prior,effects:result.effects,diagnostics:job};
  }
  if(prior)throw Error('Duplicate generated package already present: '+prior.label);
  const dest=path.join(r.disabled,stem);fs.mkdirSync(dest);
  try{
   for(const ext of ['pak','utoc','ucas'])fs.copyFileSync(output+'.'+ext,path.join(dest,stem+'.'+ext),fs.constants.COPYFILE_EXCL);
   if(validateOutput(path.join(dest,stem)).fingerprint!==integrity.fingerprint)throw Error('Registered copy integrity mismatch');
   operations.checkpoint(token);
   const record={id,heroId:a.heroId,label:a.hero+' - '+a.label,sourceId:a.sourceId,defaultId:a.defaultId,package:path.join(stem,stem),created:new Date().toISOString(),engineRevision:result.revision,validation:'unverified',effects:result.effects,contentFingerprint:integrity.fingerprint,integrityLevel:integrity.level,diagnostics:job};
   const pendingRecords=[record],effectFolders=[];
   try{
    for(const item of componentOutputs){const folder=path.join(r.disabled,item.name);fs.mkdirSync(folder);effectFolders.push(folder);for(const ext of (item.component==='sfx'?['pak']:['pak','utoc','ucas'])){const from=item.stem+'.'+ext,to=path.join(folder,item.name+'.'+ext);fs.copyFileSync(from,to,fs.constants.COPYFILE_EXCL);if(crypto.createHash('sha256').update(fs.readFileSync(from)).digest('hex')!==crypto.createHash('sha256').update(fs.readFileSync(to)).digest('hex'))throw Error('Effect copy integrity mismatch');}pendingRecords.push({...record,id:crypto.randomUUID(),component:item.component,label:record.label+' '+item.component.toUpperCase(),package:path.join(item.name,item.name),contentFingerprint:item.integrity.fingerprint,integrityLevel:item.integrity.level});}
    operations.checkpoint(token);
    const existing=registry.records(r.disabled);if(pendingRecords.some(p=>existing.some(e=>e.id===p.id||registry.norm(e.package)===registry.norm(p.package))))throw Error('Duplicate package registration');
    registry.save(r.disabled,[...existing,...pendingRecords]);
   }catch(e){for(const folder of effectFolders)fs.rmSync(folder,{recursive:true,force:true});throw e;}
   report('PASS: Package registered disabled in My Mods');
   // Registration is committed. A cleanup failure must never remove its package.
   for(const child of ['work','output'])try{fs.rmSync(path.join(job,child),{recursive:true,force:true})}catch(e){report('WARN: Temporary assets retained: '+e.message);}
   try{fs.writeFileSync(path.join(job,'job-info.json'),JSON.stringify({...record,state:'registered'},null,2))}catch(e){report('WARN: Diagnostic update failed; registered package retained: '+e.message)}
   return {...record,output:dest};
  }catch(e){if(!registry.records(r.disabled).some(row=>row.id===id))fs.rmSync(dest,{recursive:true,force:true});throw e;}
 }catch(e){const message=e.message+(job?' | Workspace retained: '+job:'');report('FAIL: '+message);throw Error(message);}
 finally{operations.release(token)}
}
module.exports={generateAppearance,setup,checkSelection,runPython};

