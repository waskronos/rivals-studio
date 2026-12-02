const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const background=require('../electron/background.cjs');
test('worker inventory and reversible transfer preserve data and return reconciled registry',async t=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-worker-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
 const game=path.join(root,'game'),mods=path.join(game,'Marvel','Content','Paks','~mods'),base=path.join(root,'library');
 fs.mkdirSync(mods,{recursive:true});fs.writeFileSync(path.join(mods,'one.pak'),'original');
 const start=await background.run('inventory',[game,mods,base]);assert.equal(start.groups[0].enabled,true);
 const states=[];await background.run('toggle',[game,mods,base,'one',false],{onState:s=>states.push(s)});
 assert.equal((await background.run('inventory',[game,mods,base])).groups[0].enabled,false);
 await background.run('toggle',[game,mods,base,'one',true]);assert.equal(fs.readFileSync(path.join(mods,'one.pak'),'utf8'),'original');assert.equal(states.at(-1),null);
});
