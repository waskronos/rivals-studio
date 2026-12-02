// Offline packaging of already-prepared cooked assets. No extraction or game writes.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {validate}=require('./core.cjs'),{roots,list}=require('./mods.cjs');
const registry=require('./generated-registry.cjs'),{validateOutput}=require('./package-integrity.cjs');
const operations=require('./operation-control.cjs'),{runFile}=require('./process-runner.cjs');
const inside=(root,p)=>{const rel=path.relative(root,p);return !rel||(!path.isAbsolute(rel)&&rel!=='..'&&!rel.startsWith('..'+path.sep))};
const isFile=p=>{try{const s=fs.lstatSync(p);return s.isFile()&&!s.isSymbolicLink()&&s.size>0}catch{return false}};
function inspect(input){const root=fs.realpathSync(input);if(!fs.statSync(root).isDirectory())throw Error('Select a cooked asset directory');const files=[];function walk(p){for(const d of fs.readdirSync(p,{withFileTypes:true})){const f=path.join(p,d.name);if(d.isSymbolicLink())throw Error('Symbolic links are not supported');if(d.isDirectory())walk(f);else{if(!d.isFile()||!isFile(f)||!/\.(uasset|uexp|ubulk|uptnl)$/i.test(f))throw Error('Unexpected or empty input: '+path.relative(root,f));files.push(f);if(files.length>5000)throw Error('Too many input files');}}}walk(root);if(!files.some(f=>/\.uasset$/i.test(f)))throw Error('No cooked .uasset files found');return {root,files};}
function requiresReview(record){return !!record?.sourceId;}
function assertEnableAllowed(game,mods,base,name,testConfirmed=false){const r=roots(game,mods,base);const record=registry.records(r.disabled).find(x=>registry.norm(x.package)===registry.norm(name));if(requiresReview(record)&&testConfirmed!==true)throw Error('Automatic appearance package is unverified. Explicit test confirmation is required.');return requiresReview(record);}
function conflict(game,mods,base,name){const r=roots(game,mods,base),all=registry.records(r.disabled),target=all.find(x=>registry.norm(x.package)===registry.norm(name));if(!target)return null;const enabled=new Set(list(game,mods,base).groups.filter(x=>x.enabled).map(x=>registry.norm(x.name)));return all.find(x=>String(x.heroId)===String(target.heroId)&&(x.sourceId!==target.sourceId||(x.component||'appearance')===(target.component||'appearance'))&&registry.norm(x.package)!==registry.norm(name)&&enabled.has(registry.norm(x.package)))||null;}
async function generate({game,mods,mapping,tool,input,heroId,label,python},base,report=()=>{},runner=runFile){
 const token=operations.claim('Prepared asset packaging');let job;
 try{
  const v=validate(game,mods,mapping);if(!v.gameOk||!v.modOk||!v.match)throw Error('Validate game and mods folders in Setup');if(!v.mappingOk)throw Error('Select a nonempty .usmap in Setup');
  if(!/^\d{4}$/.test(heroId)||typeof label!=='string'||!label.trim()||label.length>100)throw Error('Select a hero and enter a custom mod name');
  if(!isFile(tool)||path.basename(tool).toLowerCase()!=='uassettool.exe')throw Error('Select UAssetTool.exe in Setup');
  const r=roots(game,mods,base);report('PASS: Setup and packer path validation');const {root,files}=inspect(input);
  if(inside(fs.realpathSync(v.gameRoot),root)||inside(root,fs.realpathSync(v.gameRoot))||inside(root,fs.realpathSync(base))||inside(fs.realpathSync(base),root))throw Error('Use a separate prepared custom asset folder outside the game and managed library');
  report('PASS: '+files.length+' prepared cooked asset files found');
  const id=crypto.randomUUID(),stem='RivalsStudio_'+heroId+'_'+id.slice(0,8),staging=path.join(path.dirname(r.disabled),'generation-jobs');
  fs.mkdirSync(staging,{recursive:true});job=fs.mkdtempSync(path.join(staging,'job-'));const out=path.join(job,stem);
  fs.writeFileSync(path.join(job,'job-info.json'),JSON.stringify({id,heroId,label,state:'processing',started:new Date().toISOString()},null,2));
  report('START: UAssetTool IoStore packaging');
  await runner(fs.realpathSync(tool),['create_mod_iostore',out,root,'--usmap',path.resolve(mapping)],{cwd:path.dirname(path.resolve(tool)),job,prefix:'packer',supervisor:python||'py',timeout:300000,signal:token.controller.signal,classifyCritical:true,onStart:pid=>report('START: Packer PID '+pid),onLine:(line)=>{if(line.trim())report(line.slice(0,3000))}});
  operations.checkpoint(token);const integrity=validateOutput(out);report('PASS: Package signatures and SHA-256 verified; rendering remains unverified');
  const prior=registry.duplicate(registry.records(r.disabled),integrity,[r.active,r.disabled]);if(prior)throw Error('Duplicate generated package already present: '+prior.label);
  const dest=path.join(r.disabled,stem);fs.mkdirSync(dest);let committed=false;
  try{
   for(const ext of ['pak','utoc','ucas'])fs.copyFileSync(out+'.'+ext,path.join(dest,stem+'.'+ext),fs.constants.COPYFILE_EXCL);
   if(validateOutput(path.join(dest,stem)).fingerprint!==integrity.fingerprint)throw Error('Registered copy integrity mismatch');
   operations.checkpoint(token);
   const record={id,heroId,label:label.trim(),package:path.join(stem,stem),created:new Date().toISOString(),contentFingerprint:integrity.fingerprint,integrityLevel:integrity.level,diagnostics:job};
   registry.append(r.disabled,record);committed=true;report('PASS: Package registered in disabled library');
   try{for(const ext of ['pak','utoc','ucas'])fs.unlinkSync(out+'.'+ext);fs.writeFileSync(path.join(job,'job-info.json'),JSON.stringify({...record,state:'registered'},null,2))}catch(e){report('WARN: Cleanup or diagnostic update failed; registered package retained: '+e.message)}
   return {...record,output:dest};
  }catch(e){if(!committed)fs.rmSync(dest,{recursive:true,force:true});throw e}
 }catch(e){const message=e.message+(job?' | Workspace retained: '+job:'');report('FAIL: '+message);throw Error(message)}
 finally{operations.release(token)}
}
module.exports={generate,records:registry.records,inspect,conflict,requiresReview,assertEnableAllowed};
