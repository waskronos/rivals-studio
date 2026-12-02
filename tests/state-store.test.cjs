const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{create}=require('../electron/state-store.cjs');
test('failed state load prevents overwriting the original with empty defaults',t=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-state-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));const file=path.join(root,'studio.json');fs.writeFileSync(file,'{broken');
 const store=create(file);assert.throws(()=>store.load());assert.throws(()=>store.save({rows:[],settings:{}}),/Load saved data/);assert.equal(fs.readFileSync(file,'utf8'),'{broken');
});
test('all cached references, settings and unknown state survive an atomic save and backup',t=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-state-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));const file=path.join(root,'studio.json'),data={rows:[{id:'1033504'}],settings:{mapping:'D:/current.usmap'},costumeArt:{1033504:{url:'studio-image://costume/1033504'}},unknown:'retain'};
 fs.writeFileSync(file,JSON.stringify(data));const store=create(file),loaded=store.load();store.save({...loaded,preferBody:true});
 assert.deepEqual(JSON.parse(fs.readFileSync(file)),{...data,preferBody:true});const backup=fs.readdirSync(root).find(n=>n.endsWith('.bak'));assert.deepEqual(JSON.parse(fs.readFileSync(path.join(root,backup))),data);
});
