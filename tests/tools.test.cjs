const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const tools=require('../electron/tools.cjs');
const json=o=>({ok:true,status:200,body:[Buffer.from(JSON.stringify(o))]});
const bytes=(b,url)=>({ok:true,status:200,url,body:[b]});
const tmp=t=>{const d=fs.mkdtempSync(path.join(os.tmpdir(),'rs-tools-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));return d;};

test('only https downloads from the GitHub hosts are allowed',()=>{
  assert.equal(tools.safeUrl('https://github.com/a/b').hostname,'github.com');
  for(const bad of ['http://github.com/a','https://evil.example/a','https://user:pw@github.com/a','https://github.com:8443/a','https://github.com.evil.example/a'])
    assert.throws(()=>tools.safeUrl(bad),/Blocked download host/);
});

test('a tool is planned only when GitHub publishes a checksum',async()=>{
  const sha='a'.repeat(64);
  const release=digest=>({tag_name:'v1',assets:[{name:'retoc_cli-x86_64-pc-windows-msvc.zip',size:10,digest,browser_download_url:'https://github.com/trumank/retoc/releases/download/v1/retoc.zip'}]});
  const ok=await tools.plan('retoc',async()=>json(release('sha256:'+sha)));
  assert.equal(ok.sha256,sha);assert.equal(ok.tag,'v1');
  await assert.rejects(tools.plan('retoc',async()=>json(release(null))),/no published checksum/);
  await assert.rejects(tools.plan('retoc',async()=>json({tag_name:'v1',assets:[{name:'other.zip'}]})),/No Windows download/);
  await assert.rejects(tools.plan('nope',async()=>json({})),/Unknown tool/);
});

test('download keeps the file only when the checksum matches',async t=>{
  const dir=tmp(t),data=Buffer.from('hello'),good=crypto.createHash('sha256').update(data).digest('hex');
  const url='https://github.com/x/y/releases/download/v1/f.bin';
  const dest=path.join(dir,'f.bin');
  await assert.rejects(tools.install({id:'xzoundwave',tag:'v1',file:'f.bin',url,sha256:'0'.repeat(64),exe:'f.bin'},dir,async()=>bytes(data,url)),/Checksum did not match/);
  assert.equal(fs.readdirSync(dir).some(n=>n.endsWith('.part')||n==='f.bin'),false,'bad download must not be left on disk');
  const done=await tools.install({id:'xzoundwave',tag:'v1',file:'f.bin',url,sha256:good,exe:'f.bin'},dir,async()=>bytes(data,url));
  assert.ok(fs.existsSync(typeof done==='string'?done:done.path));
});

test('a redirect off the allowed hosts is refused',async t=>{
  const dir=tmp(t);
  await assert.rejects(tools.install({id:'xzoundwave',tag:'v1',file:'f.bin',url:'https://github.com/x/y/f.bin',sha256:'0'.repeat(64),exe:'f.bin'},dir,async()=>bytes(Buffer.from('x'),'https://evil.example/f.bin')),/Blocked download host/);
});

test('mapping list: newest entry must be a usmap from the expected repository',async()=>{
  const entry=(o={})=>({fileName:'5.3.2-1+++depot_marvel+S1.0_release-Marvel.usmap',url:'https://raw.githubusercontent.com/SpaceDepot/rivals-depot/main/Mappings/a.usmap',uploaded:'x',...o});
  const m=await tools.latestMapping(async()=>json([entry(),entry({fileName:'old.usmap'})]));
  assert.match(m.file,/\.usmap$/);
  await assert.rejects(tools.latestMapping(async()=>json([entry({fileName:'../x.exe'})])),/file name/);
  await assert.rejects(tools.latestMapping(async()=>json([entry({url:'https://raw.githubusercontent.com/someone/else/main/a.usmap'})])),/expected repository/);
  await assert.rejects(tools.latestMapping(async()=>json({})),/Unexpected mapping list/);
});

test('a downloaded mapping must start with the usmap magic bytes',async t=>{
  const dir=tmp(t),url='https://raw.githubusercontent.com/SpaceDepot/rivals-depot/main/a.usmap';
  await assert.rejects(tools.installMapping({file:'a.usmap',url},dir,async()=>bytes(Buffer.from('not a usmap'),url)),/not a usmap/);
  assert.equal(fs.existsSync(path.join(dir,'mappings','a.usmap')),false);
  const dest=await tools.installMapping({file:'a.usmap',url},dir,async()=>bytes(Buffer.from([0xC4,0x30,1,2,3]),url));
  assert.ok(fs.existsSync(dest));
});
