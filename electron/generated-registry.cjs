// Additive registry fields; enabled/disabled state always comes from disk inventory.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {validateOutput}=require('./package-integrity.cjs');
const norm=name=>String(name).replace(/\\/g,'/').toLowerCase();
function validName(name){return typeof name==='string'&&name.length>0&&!/^(?:[A-Za-z]:|[\\/])/.test(name)&&!name.split(/[\\/]/).some(x=>!x||x==='.'||x==='..'||/[:*?"<>|]/.test(x));}
function records(dir){try{const rows=JSON.parse(fs.readFileSync(path.join(dir,'studio-generated.json'),'utf8'));if(!Array.isArray(rows))throw Error('Invalid package registry');const seen=new Set();for(const row of rows){if(!row||!validName(row.package)||seen.has(norm(row.package)))throw Error('Invalid or duplicate package registry entry; original registry retained');seen.add(norm(row.package));}return rows;}catch(e){if(e.code==='ENOENT')return [];throw e;}}
function save(dir,rows){const file=path.join(dir,'studio-generated.json'),tmp=file+'.'+crypto.randomUUID()+'.tmp';fs.writeFileSync(tmp,JSON.stringify(rows,null,2),{flag:'wx'});try{fs.renameSync(tmp,file)}catch(e){fs.rmSync(tmp,{force:true});throw e;}}
function duplicate(rows,integrity,roots){for(const row of rows){for(const root of roots){const stem=path.join(root,...row.package.split(/[\\/]/));try{const actual=validateOutput(stem,{headers:false});if(actual.fingerprint===integrity.fingerprint)return row;}catch(e){if(!/Missing package output/.test(e.message))throw e;}}}return null;}
function append(dir,row){const rows=records(dir);if(rows.some(r=>norm(r.package)===norm(row.package)||r.id===row.id))throw Error('Duplicate generated registry entry');save(dir,[...rows,row]);}
function reconcile(rows,groups){const locations=new Map();for(const group of groups){const key=norm(group.name);const states=locations.get(key)||[];states.push(group.enabled?'enabled':'disabled');locations.set(key,states);}return rows.map(row=>({...row,presence:(locations.get(norm(row.package))||['missing']).join(' + ')}));}
module.exports={records,save,duplicate,append,reconcile,norm};
