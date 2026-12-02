const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const manager=require('../electron/mods.cjs'),{digest}=require('../electron/package-integrity.cjs');
function fixture(t){const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-recover-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));const game=path.join(root,'game'),mods=path.join(game,'Marvel','Content','Paks','~mods'),base=path.join(root,'library');fs.mkdirSync(mods,{recursive:true});const disabled=manager.list(game,mods,base).library,folder=path.join(disabled,'.transfers');fs.mkdirSync(folder);const id=crypto.randomUUID()+'.json';return {mods,base,game,disabled,journal:path.join(folder,id),id}}
test('interrupted transfer recovery restores source bytes before deleting destination copies',t=>{
 const a=fixture(t),file=path.join(a.mods,'one.pak');fs.writeFileSync(file,'original');const hash=digest(file);fs.copyFileSync(file,path.join(a.disabled,'one.pak'));fs.unlinkSync(file);
 fs.writeFileSync(a.journal,JSON.stringify({schemaVersion:1,name:'one',enable:false,files:[{name:'one.pak',digest:hash}]}));
 assert.equal(manager.list(a.game,a.mods,a.base).recoveries.length,1);assert.throws(()=>manager.toggle(a.game,a.mods,a.base,'one',true),/Unfinished transfer/);
 manager.recover(a.game,a.mods,a.base,a.id);assert.equal(fs.readFileSync(file,'utf8'),'original');assert.equal(fs.existsSync(path.join(a.disabled,'one.pak')),false);assert.equal(fs.existsSync(a.journal),false);
});
test('recovery conflicts retain every available copy and the journal',t=>{
 const a=fixture(t),file=path.join(a.mods,'one.pak');fs.writeFileSync(file,'original');const hash=digest(file);fs.copyFileSync(file,path.join(a.disabled,'one.pak'));fs.writeFileSync(file,'external change');
 fs.writeFileSync(a.journal,JSON.stringify({schemaVersion:1,enable:false,files:[{name:'one.pak',digest:hash}]}));
 assert.throws(()=>manager.recover(a.game,a.mods,a.base,a.id),/conflict/);assert.equal(fs.readFileSync(file,'utf8'),'external change');assert.equal(fs.readFileSync(path.join(a.disabled,'one.pak'),'utf8'),'original');assert.ok(fs.existsSync(a.journal));
});
test('case variations in package companions group together; empty members cannot enable',t=>{
 const a=fixture(t);fs.writeFileSync(path.join(a.disabled,'Example.UTOC'),'toc');fs.writeFileSync(path.join(a.disabled,'example.ucas'),'data');assert.equal(manager.list(a.game,a.mods,a.base).groups.length,1);
 manager.toggle(a.game,a.mods,a.base,'EXAMPLE',true);assert.equal(fs.existsSync(path.join(a.mods,'Example.UTOC')),true);
 fs.writeFileSync(path.join(a.disabled,'empty.pak'),'');assert.throws(()=>manager.toggle(a.game,a.mods,a.base,'empty',true),/invalid package/);
});
