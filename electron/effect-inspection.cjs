const fs=require('node:fs'),path=require('node:path');
const operations=require('./operation-control.cjs'),{runPython}=require('./appearance-engine.cjs');
async function inspect(args,base,report=()=>{},runner=runPython){
 const token=operations.claim('Read-only effects inspection');let job;
 try{
  if(!args||typeof args.input!=='string')throw Error('Choose a prepared asset or exported JSON folder');
  const input=fs.realpathSync(args.input);if(!fs.statSync(input).isDirectory())throw Error('Choose an asset folder');
  const parent=path.join(base,'inspection-jobs');fs.mkdirSync(parent,{recursive:true});job=fs.mkdtempSync(path.join(parent,'inspect-'));
  token.cancelFile=path.join(job,'cancel.request');
  await runner(args.python,{mode:'inspect',input,job,cancelFile:token.cancelFile,tool:args.tool,mapping:args.mapping},report);
  operations.checkpoint(token);const file=path.join(job,'dependencies.json');
  if(fs.statSync(file).size>16*1024*1024)throw Error('Inspection report too large');
  const result=JSON.parse(fs.readFileSync(file,'utf8'));
  if(result.schemaVersion!==1||result.mode!=='read_only'||!Array.isArray(result.nodes)||!Array.isArray(result.edges))throw Error('Invalid dependency report');
  return {...result,reportPath:file,workspace:job};
 }catch(e){throw Error(e.message+(job?' | Workspace retained: '+job:''))}
 finally{operations.release(token)}
}
module.exports={inspect};
