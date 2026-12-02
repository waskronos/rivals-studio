const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {runFile,classify}=require('../electron/process-runner.cjs');
function job(t){const p=fs.mkdtempSync(path.join(os.tmpdir(),'studio-process-'));t.after(()=>fs.rmSync(p,{recursive:true,force:true}));return p}
const warning='[UAssetAPI] Failed to parse export 24: Unversioned properties cannot be serialized without valid mappings';
test('only exact known fallback is nonfatal; another parse error stays critical',async t=>{
 assert.equal(classify(warning),'mapping_raw_fallback');assert.equal(classify('Failed to parse export 24: bad data'),'critical');
 const dir=job(t),lines=[];
 const result=await runFile(process.execPath,['-e','console.error('+JSON.stringify(warning)+');console.log("SUCCESS")'],{job:dir,classifyCritical:true,onLine:line=>lines.push(line)});
 assert.equal(result.mappingFallbacks,1);assert.ok(lines.includes('SUCCESS'));
 await assert.rejects(runFile(process.execPath,['-e','console.error('+JSON.stringify(warning)+');console.error("ERROR: corrupt export");'],{job:dir,classifyCritical:true}),/serialization errors/);
 assert.match(fs.readFileSync(path.join(dir,'process.stderr.log'),'utf8'),/corrupt export/);
});
test('live output arrives before completion and logs redact case variants of session secrets',async t=>{
 const dir=job(t),secret='ab'.repeat(32);let seen=false,finished=false;
 const promise=runFile(process.execPath,['-e','console.log('+JSON.stringify(secret.toUpperCase())+');setTimeout(()=>console.log("done"),250)'],{job:dir,secrets:[secret],onLine:line=>{if(line==='[redacted]'){seen=true;assert.equal(finished,false)}}});
 const result=await promise;finished=true;assert.ok(seen);assert.ok(!result.stdout.includes(secret.toUpperCase()));
 assert.match(fs.readFileSync(path.join(dir,'process.stdout.log'),'utf8'),/\[redacted\]/);
});
test('cancellation terminates a real child and its ordinary grandchild',async t=>{
 const dir=job(t),controller=new AbortController();let childPid,grandchildPid;
 const code='const {spawn}=require("node:child_process");const p=spawn(process.execPath,["-e","setInterval(()=>{},1000)"],{stdio:"ignore",windowsHide:true});console.log(p.pid);setInterval(()=>{},1000)';
 await assert.rejects(runFile(process.execPath,['-e',code],{job:dir,supervisor:process.env.RIVALS_TEST_PYTHON||'python',timeout:10000,signal:controller.signal,onStart:pid=>childPid=pid,onLine:line=>{grandchildPid=Number(line);controller.abort()}}),/cancelled/);
 assert.ok(childPid&&grandchildPid);for(const pid of [childPid,grandchildPid])assert.throws(()=>process.kill(pid,0));
 assert.equal(JSON.parse(fs.readFileSync(path.join(dir,'process.diagnostics.json'))).processTreeCleanup,'attempted');
});
test('timeout and output bounds fail and retain diagnostic files',async t=>{
 const dir=job(t);
 await assert.rejects(runFile(process.execPath,['-e','setInterval(()=>{},1000)'],{job:dir,timeout:150}),/timed out/);
 await assert.rejects(runFile(process.execPath,['-e','console.log("a".repeat(10000))'],{job:dir,maxOutput:100}),/exceeded limit/);
 assert.ok(fs.existsSync(path.join(dir,'process.diagnostics.json')));
});
