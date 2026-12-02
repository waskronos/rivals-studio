const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const gen=require('../electron/generator.cjs'),engine=require('../electron/appearance-engine.cjs'),manager=require('../electron/mods.cjs'),ops=require('../electron/operation-control.cjs'),bundle=require('./bundle-fixture.cjs');
function fixture(t){const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-gen-regress-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));const game=path.join(root,'game'),mods=path.join(game,'Marvel','Content','Paks','~mods'),base=path.join(root,'library'),input=path.join(root,'input'),tool=path.join(root,'UAssetTool.exe'),mapping=path.join(root,'map.usmap');fs.mkdirSync(mods,{recursive:true});fs.mkdirSync(input);for(const f of [tool,mapping,path.join(input,'a.uasset')])fs.writeFileSync(f,'fixture');return {base,args:{game,mods,input,tool,mapping,heroId:'1033',label:'one'}}}
test('byte-identical packages are rejected without replacing existing disabled files',async t=>{
 const {base,args}=fixture(t),runner=async(_exe,a)=>bundle(a[1],'same');const first=await gen.generate(args,base,()=>{},runner);
 await assert.rejects(gen.generate({...args,label:'two'},base,()=>{},runner),/Duplicate generated package/);
 const r=manager.list(args.game,args.mods,base);assert.equal(r.groups.length,1);assert.equal(gen.records(r.library)[0].id,first.id);assert.equal(r.groups[0].enabled,false);
});
test('manual and automatic operations share a backend lease, and cancellation prevents registration',async t=>{
 const {base,args}=fixture(t);let finish;const gate=new Promise(resolve=>finish=resolve),runner=async(_exe,a)=>{await gate;bundle(a[1])};
 const first=gen.generate(args,base,()=>{},runner);
 await assert.rejects(engine.generateAppearance({},base),/already running/);
 ops.cancel();finish();await assert.rejects(first,/cancelled/);assert.equal(manager.list(args.game,args.mods,base).groups.length,0);
});
test('same-hero conflicts normalize slash and case without requiring registry migrations',async t=>{
 const {base,args}=fixture(t),runner=async(_e,a)=>bundle(a[1]);const first=await gen.generate(args,base,()=>{},runner),second=await gen.generate(args,base,()=>{},runner);
 manager.toggle(args.game,args.mods,base,first.package,true);
 assert.equal(gen.conflict(args.game,args.mods,base,second.package.replace(/\\/g,'/').toUpperCase()).id,first.id);
});
