// Bounded live process I/O and best-effort tree cleanup. No shell interpolation.
const fs=require('node:fs'),path=require('node:path');
const {spawn,execFile}=require('node:child_process');
const {promisify}=require('node:util');
const exec=promisify(execFile);
const pythonCache=new Map();
async function resolvePython(exe){if(pythonCache.has(exe))return pythonCache.get(exe);const launcher=/^(?:py|py\.exe)$/i.test(path.basename(exe));const out=await exec(exe,[...(launcher?['-3']:[]),'-I','-c','import sys; print(sys.executable)'],{windowsHide:true,timeout:10000,maxBuffer:4096});const resolved=out.stdout.trim();if(!path.isAbsolute(resolved)||!fs.statSync(resolved).isFile())throw Error('Cannot resolve Python executable');pythonCache.set(exe,resolved);return resolved;}
const {StringDecoder}=require('node:string_decoder');
const {isMainThread,parentPort}=require('node:worker_threads');
const processEvent=(child,state)=>{if(!isMainThread&&child?.pid)parentPort?.postMessage({type:'process',pid:child.pid,state})};
const active=new Set();
const rawFallback=/^\s*\[UAssetAPI\] Failed to parse export \d+: Unversioned properties cannot be serialized without valid mappings\s*$/i;
const fatal=/failed to parse export|cannot be serialized without valid mappings|unhandled exception|fatal error|traceback \(most recent call last\)|(?:^|\s)ERROR:|WARNING: Failed to (?:read MaterialTagAssetUserData|inject DefaultHiddenMaterials)/i;
function classify(line){return rawFallback.test(line)?'mapping_raw_fallback':fatal.test(line)?'critical':'output';}
function redactor(secrets=[]){const patterns=secrets.filter(Boolean).flatMap(s=>{const v=String(s).replace(/^0x/i,'');return [String(s),v,'0x'+v]}).map(s=>new RegExp(s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi'));return value=>patterns.reduce((s,p)=>s.replace(p,'[redacted]'),String(value));}
function stopTree(child){if(!child?.pid||child.exitCode!=null||child.signalCode!=null)return;const direct=()=>{try{child.kill?child.kill():process.kill(child.pid)}catch{}};if(process.platform==='win32'){const killer=spawn('taskkill.exe',['/PID',String(child.pid),'/T','/F'],{windowsHide:true,stdio:'ignore',shell:false});killer.on('error',direct);const timer=setTimeout(()=>{killer.kill();direct()},5000);timer.unref();killer.on('close',code=>{clearTimeout(timer);if(code!==0)direct()});}else{try{process.kill(-child.pid,'SIGKILL')}catch{direct()}}}
function stopAll(){for(const child of active)stopTree(child);}
async function runFile(executable,args,options={}){if(process.platform==='win32'&&options.supervisor){const python=await resolvePython(options.supervisor);if(options.signal?.aborted)throw Error('Operation cancelled');args=['-I','-u',path.resolve(__dirname,'../engine/process_supervisor.py'),executable,...args];executable=python;}return new Promise((resolve,reject)=>{
 const clean=redactor(options.secrets),start=Date.now(),limit=options.maxOutput||16*1024*1024;
 const logs={},tails={stdout:'',stderr:''},buffers={stdout:'',stderr:''},decoders={stdout:new StringDecoder('utf8'),stderr:new StringDecoder('utf8')};
 let child,reason=null,total=0,settled=false,timer,cancelTimer,fallbacks=0;
 const fail=error=>{if(!reason)reason=error instanceof Error?error:Error(String(error));if(child)stopTree(child)};
 const finish=(error,result)=>{if(settled)return;settled=true;clearTimeout(timer);clearTimeout(cancelTimer);options.signal?.removeEventListener('abort',onAbort);active.delete(child);for(const fd of Object.values(logs))try{fs.closeSync(fd)}catch{};if(options.job){try{fs.writeFileSync(path.join(options.job,(options.prefix||'process')+'.diagnostics.json'),JSON.stringify({pid:child?.pid,exitCode:result?.code,elapsedMs:Date.now()-start,mappingFallbacks:fallbacks,status:error?'failed':'completed',error:error?clean(error.message):undefined,processTreeCleanup:reason?'attempted':'not_requested'},null,2))}catch(e){if(!error)error=e;}}error?reject(error):resolve(result);};
 const emit=(name,line)=>{line=clean(line.replace(/\r$/,''));if(logs[name]!==undefined)fs.writeSync(logs[name],line+'\n');tails[name]=(tails[name]+line+'\n').slice(-65536);if(classify(line)==='mapping_raw_fallback')fallbacks++;if(options.classifyCritical&&classify(line)==='critical')throw Error('Packer reported asset parsing/serialization errors; see retained logs');options.onLine?.(line,name);};
 const consume=(name,chunk,final=false)=>{if(settled)return;try{total+=chunk?.length||0;if(total>limit)throw Error('External process output exceeded limit');buffers[name]+=final?decoders[name].end():decoders[name].write(chunk);let at;while((at=buffers[name].indexOf('\n'))>=0){const line=buffers[name].slice(0,at);buffers[name]=buffers[name].slice(at+1);emit(name,line);}if(buffers[name].length>1024*1024)throw Error('External process emitted an oversized line');if(final&&buffers[name]){emit(name,buffers[name]);buffers[name]='';}}catch(e){fail(e);}};
 const onAbort=()=>{if(reason)return;reason=Error('Operation cancelled; workspace retained');if(options.cancelFile){try{fs.writeFileSync(options.cancelFile,'cancel\n')}catch{}cancelTimer=setTimeout(()=>stopTree(child),2000);}else stopTree(child);};
 try{if(options.signal?.aborted)throw Error('Operation cancelled');if(options.job){fs.mkdirSync(options.job,{recursive:true});for(const name of ['stdout','stderr'])logs[name]=fs.openSync(path.join(options.job,(options.prefix||'process')+'.'+name+'.log'),'w');}
 child=spawn(executable,args,{cwd:options.cwd,shell:false,windowsHide:true,detached:process.platform!=='win32',stdio:['pipe','pipe','pipe']});active.add(child);
 processEvent(child,'started');options.onStart?.(child.pid);options.signal?.addEventListener('abort',onAbort,{once:true});
 timer=setTimeout(()=>fail(Error('External process timed out; process-tree cleanup attempted')),options.timeout||20*60*1000);
 child.stdout.on('data',chunk=>consume('stdout',chunk));child.stderr.on('data',chunk=>consume('stderr',chunk));
 child.stdin.on('error',e=>{if(e.code!=='EPIPE')fail(e)});
 child.once('error',e=>finish(Error('Cannot launch external process: '+clean(e.message))));
 child.once('close',code=>{processEvent(child,'exited');consume('stdout',null,true);consume('stderr',null,true);const result={...tails,code,pid:child.pid,mappingFallbacks:fallbacks};finish(reason||(code!==0?Error('External process exited with code '+code+'; '+tails.stderr.slice(-1500)):null),result)});
 child.stdin.end(options.input||'');
 }catch(e){if(child)stopTree(child);finish(e);}
});}
module.exports={runFile,stopTree,stopAll,classify,redactor,resolvePython};
