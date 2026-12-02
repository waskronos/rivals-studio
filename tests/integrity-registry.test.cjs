const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const registry=require('../electron/generated-registry.cjs'),{validateOutput}=require('../electron/package-integrity.cjs'),bundle=require('./bundle-fixture.cjs');
test('structural validation catches invalid headers and missing companions',t=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'studio-integrity-'));t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));const stem=path.join(dir,'one');
 bundle(stem);const valid=validateOutput(stem);assert.equal(valid.rendering,'unverified');assert.equal(valid.files.utoc.sha256.length,64);
 fs.writeFileSync(stem+'.utoc','wrong');assert.throws(()=>validateOutput(stem),/signature/);bundle(stem);fs.unlinkSync(stem+'.ucas');assert.throws(()=>validateOutput(stem),/Missing package output/);
});
test('legacy registry stays intact; actual bytes identify duplicate output and inventory supplies state',t=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'studio-registry-'));t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const rows=[{id:'old',heroId:'1033',package:'one',label:'Legacy',unknownField:123}];registry.save(dir,rows);const before=fs.readFileSync(path.join(dir,'studio-generated.json'),'utf8');
 bundle(path.join(dir,'one'),'identical');bundle(path.join(dir,'two'),'identical');
 assert.equal(registry.duplicate(registry.records(dir),validateOutput(path.join(dir,'two')),[dir]).id,'old');
 assert.equal(registry.reconcile(rows,[{name:'ONE',enabled:true}])[0].presence,'enabled');
 assert.equal(registry.reconcile(rows,[])[0].presence,'missing');assert.equal(fs.readFileSync(path.join(dir,'studio-generated.json'),'utf8'),before);
 fs.writeFileSync(path.join(dir,'studio-generated.json'),JSON.stringify([...rows,{package:'ONE'}]));assert.throws(()=>registry.records(dir),/duplicate/);
});
