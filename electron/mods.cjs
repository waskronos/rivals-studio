// Reversible management of existing, authorized local packages. No asset patching.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { validate, inventory } = require('./core.cjs');
const same = (a,b) => process.platform === 'win32' ? a.toLowerCase() === b.toLowerCase() : a === b;
function exists(p) { try { fs.lstatSync(p); return true; } catch(e) { if(e.code === 'ENOENT') return false; throw e; } }
function plainDir(p) { const s=fs.lstatSync(p); if(!s.isDirectory() || s.isSymbolicLink()) throw Error('Not a regular directory: '+p); }
function parts(rel) { const a=rel.split(/[\\/]/); if(!rel || path.isAbsolute(rel) || a.some(x=>!x || x==='.' || x==='..' || /[:*?"<>|]/.test(x))) throw Error('Unsafe relative path'); return a; }
function safeFile(root,rel,create=false) {
  const a=parts(rel); let p=root; plainDir(root);
  for(const x of a.slice(0,-1)) { p=path.join(p,x); if(!exists(p)) { if(!create) throw Error('Missing folder: '+p); fs.mkdirSync(p); } plainDir(p); }
  return path.join(p,a.at(-1));
}
function roots(game,mods,base) {
  const v=validate(game,mods);
  if(!v.gameOk) throw Error('Setup: game folder not recognized. Select the MarvelRivals root or its Paks folder.');
  if(!v.modOk || !v.match) throw Error('Setup: select an existing standard mods or ~mods folder directly inside '+v.paks+'. This is a path check, not a file-lock check.');
  const g=fs.realpathSync(v.gameRoot), active=path.join(g,'Marvel','Content','Paks',path.basename(path.resolve(mods)));
  let p=g; for(const part of ['Marvel','Content','Paks',path.basename(active)]) { p=path.join(p,part); plainDir(p); }
  if(!same(fs.realpathSync(mods),active)) throw Error('Linked or unexpected mods directory is not supported.');
  fs.mkdirSync(base,{recursive:true}); plainDir(base);
  const b=fs.realpathSync(base), rel=path.relative(g,b);
  if(rel==='' || (!rel.startsWith('..'+path.sep) && rel!=='..' && !path.isAbsolute(rel))) throw Error('Disabled library must be outside the game installation.');
  const key=crypto.createHash('sha256').update(process.platform==='win32'?g.toLowerCase():g).digest('hex').slice(0,24);
  const disabled=path.join(b,key); if(!exists(disabled))fs.mkdirSync(disabled); plainDir(disabled);
  return {active,disabled};
}
const norm=s=>s.replace(/\\/g,'/').toLowerCase();
function list(game,mods,base) {
  const r=roots(game,mods,base), enabled=inventory(r.active), disabled=inventory(r.disabled);
  const a=new Set(enabled.map(g=>norm(g.name))), b=new Set(disabled.map(g=>norm(g.name)));
  return {library:r.disabled,recoveries:pending(r.disabled),groups:[...enabled.map(g=>({...g,enabled:true,collision:b.has(norm(g.name))})),...disabled.map(g=>({...g,enabled:false,collision:a.has(norm(g.name))}))].sort((x,y)=>x.name.localeCompare(y.name)||Number(y.enabled)-Number(x.enabled))};
}
function hash(p){const h=crypto.createHash('sha256'),fd=fs.openSync(p,'r'),buf=Buffer.alloc(1024*1024);try{let n;while((n=fs.readSync(fd,buf,0,buf.length,null))>0)h.update(buf.subarray(0,n));return h.digest('hex')}finally{fs.closeSync(fd)}}
function toggle(game,mods,base,name,enable,report=()=>{}) {
  if(typeof name!=='string'||typeof enable!=='boolean')throw Error('Invalid operation');
  const r=roots(game,mods,base), from=enable?r.disabled:r.active, to=enable?r.active:r.disabled;
  if(pending(r.disabled).length)throw Error('Unfinished transfer detected; recover it in Diagnostics before moving more packages.');
  report("PASS: Directory validation");
  const group=inventory(from).find(g=>norm(g.name)===norm(name)); if(!group)throw Error('Package not found; refresh the inventory.');
  if(enable && group.status!=='Present')throw Error('Cannot enable an incomplete or invalid package: '+group.status);
  if(inventory(to).some(g=>norm(g.name)===norm(name)))throw Error('Matching package already exists in destination. No files changed.');
  report("PASS: Package inventory and destination collision check");
  const files=group.files.map(f=>{const src=safeFile(from,f.name),dst=safeFile(to,f.name,true);const stat=fs.lstatSync(src);if(!stat.isFile()||stat.isSymbolicLink())throw Error('Not a regular package file: '+src);if(exists(dst))throw Error('Destination already exists: '+dst);return {src,dst,digest:hash(src)};});
  report("PASS: Source file validation and SHA-256 fingerprinting");
  const copied=[],removed=[];
  const folder=path.join(r.disabled,'.transfers');fs.mkdirSync(folder,{recursive:true});
  const journal=path.join(folder,crypto.randomUUID()+'.json');
  fs.writeFileSync(journal,JSON.stringify({schemaVersion:1,name:group.name,enable,files:files.map(f=>({name:path.relative(from,f.src),digest:f.digest}))},null,2),{flag:'wx'});
  try {
    for(const f of files){fs.copyFileSync(f.src,f.dst,fs.constants.COPYFILE_EXCL);copied.push(f);if(hash(f.dst)!==f.digest)throw Error('Copy verification failed: '+f.dst);}
    report("PASS: Destination copies verified by SHA-256");
    // Every destination is complete before touching any source.
    for(const f of files){if(hash(f.src)!==f.digest)throw Error('Source changed during transfer: '+f.src);}
    for(const f of files){fs.unlinkSync(f.src);removed.push(f);}
    report("PASS: Original package files removed from source directory");
    fs.unlinkSync(journal);
  } catch(e) {
    report("FAIL: Transfer stopped: "+e.message);
    // Never discard the only good copy, even if rollback itself fails.
    const recovery=[];
    for(const f of removed){try{fs.copyFileSync(f.dst,f.src,fs.constants.COPYFILE_EXCL);if(hash(f.src)!==f.digest)throw Error('Restore verification failed')}catch(err){recovery.push(f.dst+': '+err.message)}}
    if(!recovery.length){for(const f of copied){try{if(exists(f.src)&&hash(f.src)===f.digest)fs.unlinkSync(f.dst)}catch(err){recovery.push(f.dst+': '+err.message)}}}
    if(!recovery.length)try{fs.unlinkSync(journal)}catch{}
    throw Error(e.message+(recovery.length?' | Recovery copies retained: '+recovery.join('; '):' | Transfer stopped; check inventory before retrying.'));
  }
  return {name,enabled:enable,files:files.length, ...list(game,mods,base)};
}
module.exports={list,toggle,roots,recover,pending};

// Journals contain relative paths and hashes only. Restart recovery restores the source state.
function pending(disabled){const folder=path.join(disabled,'.transfers');try{return fs.readdirSync(folder).filter(n=>/^[0-9a-f-]{36}\.json$/i.test(n)).map(id=>{const item=JSON.parse(fs.readFileSync(path.join(folder,id),'utf8'));return {id,name:item.name,enable:item.enable,files:Array.isArray(item.files)?item.files.length:0}})}catch(e){if(e.code==='ENOENT')return [];throw e}}
function recover(game,mods,base,id){
 if(typeof id!=='string'||!/^[0-9a-f-]{36}\.json$/i.test(id))throw Error('Invalid transfer recovery id');
 const r=roots(game,mods,base),journal=path.join(r.disabled,'.transfers',id),j=JSON.parse(fs.readFileSync(journal,'utf8'));
 if(j.schemaVersion!==1||typeof j.enable!=='boolean'||!Array.isArray(j.files)||!j.files.length||j.files.length>10)throw Error('Invalid transfer journal; files retained');
 const from=j.enable?r.disabled:r.active,to=j.enable?r.active:r.disabled;
 const files=j.files.map(f=>{if(typeof f.digest!=='string'||! /^[a-f0-9]{64}$/.test(f.digest)||! /\.(pak|utoc|ucas)$/i.test(f.name))throw Error('Invalid transfer member');
  const src=safeFile(from,f.name,true),dst=safeFile(to,f.name,true);
  for(const file of [src,dst])if(exists(file)){const stat=fs.lstatSync(file);if(!stat.isFile()||stat.isSymbolicLink()||hash(file)!==f.digest)throw Error('Recovery conflict; a file changed. All copies retained: '+file)}
  if(!exists(src)&&!exists(dst))throw Error('Recovery file missing from both locations: '+f.name);
  return {src,dst,digest:f.digest};});
 for(const f of files)if(!exists(f.src)){fs.copyFileSync(f.dst,f.src,fs.constants.COPYFILE_EXCL);if(hash(f.src)!==f.digest)throw Error('Recovery copy validation failed; all copies retained')}
 for(const f of files)if(hash(f.src)!==f.digest)throw Error('Source changed during recovery; copies retained');
 for(const f of files)if(exists(f.dst)){if(hash(f.dst)!==f.digest)throw Error('Destination changed during recovery; copies retained');fs.unlinkSync(f.dst)}
 fs.unlinkSync(journal);return list(game,mods,base);
}
