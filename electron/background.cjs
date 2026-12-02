// Filesystem hashing and tool work stay off Electron's event loop.
const {Worker,isMainThread,parentPort,workerData}=require('node:worker_threads');
const operations=require('./operation-control.cjs');
const workers=new Set();
if(!isMainThread){
 const report=message=>parentPort.postMessage({type:'log',message});
 parentPort.on('message',message=>{if(message==='cancel'){try{operations.cancel()}catch(e){report('WARN: '+e.message)}}});
 (async()=>{
  const a=workerData.args;let result;
  switch(workerData.task){
   case 'inventory':{const m=require('./mods.cjs').list(...a),r=require('./generated-registry.cjs');result={...m,generated:r.reconcile(r.records(m.library),m.groups)};break;}
   case 'toggle':{const [game,mods,base,name,enable,confirmed]=a;if(enable){const gen=require('./generator.cjs');gen.assertEnableAllowed(game,mods,base,name,confirmed);const conflict=gen.conflict(game,mods,base,name);if(conflict)throw Error('Disable existing generated package first: '+conflict.label)}result=require('./mods.cjs').toggle(game,mods,base,name,enable,report);break;}
   case 'recover':result=require('./mods.cjs').recover(...a);break;
   case 'package':result=await require('./generator.cjs').generate(...a,report);break;
   case 'appearance':result=await require('./appearance-engine.cjs').generateAppearance(...a,report);break;
   case 'setup':result=await require('./appearance-engine.cjs').setup(...a,report);break;
   case 'inspect':result=await require('./effect-inspection.cjs').inspect(...a,report);break;
   default:throw Error('Unknown background task');
  }
  parentPort.postMessage({type:'result',result});
 })().catch(error=>parentPort.postMessage({type:'error',message:error.message})).finally(()=>parentPort.close());
}
function run(task,args,{onLog=()=>{},onState=()=>{}}={}){
 const writable=task!=='inventory',cancellable=['package','appearance','setup','inspect'].includes(task);
 const token=writable?operations.claim(task):null;
 return new Promise((resolve,reject)=>{
  let worker,done=false;const children=new Set();
  const cancel=()=>worker?.postMessage('cancel');
  const finish=(error,result)=>{if(done)return;done=true;workers.delete(entry);token?.controller.signal.removeEventListener('abort',cancel);if(token){operations.release(token);onState(null)}if(error)for(const pid of children)require('./process-runner.cjs').stopTree({pid});worker?.terminate();error?reject(error):resolve(result)};
  const entry={cancel,children,finish};workers.add(entry);
  try{
   worker=new Worker(__filename,{workerData:{task,args}});token?.controller.signal.addEventListener('abort',cancel,{once:true});
   if(token)onState({label:task,cancellable});
   worker.on('message',message=>{if(message.type==='log')onLog(message.message);else if(message.type==='process'){message.state==='started'?children.add(message.pid):children.delete(message.pid)}else if(message.type==='result')finish(null,message.result);else if(message.type==='error')finish(Error(message.message))});
   worker.once('error',error=>finish(error));worker.once('exit',code=>{if(!done)finish(Error('Background task exited without a result (code '+code+')'))});
  }catch(e){finish(e)}
 });
}
async function shutdown(){
 try{operations.cancel()}catch{}
 for(const entry of workers)entry.cancel();
 const deadline=Date.now()+8000;
 while(workers.size&&Date.now()<deadline)await new Promise(resolve=>setTimeout(resolve,100));
 // Fallback for a non-cooperating worker; ordinary completion removes exited PIDs.
 for(const entry of [...workers]){for(const pid of entry.children)require('./process-runner.cjs').stopTree({pid});entry.finish(Error('Application closing; workspace retained'))}
}
module.exports={run,shutdown};
