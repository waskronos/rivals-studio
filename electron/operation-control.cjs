// One shared mutation/build lease; renderer state is not a concurrency guard.
const fs=require('node:fs');
let active=null;
function claim(label){if(active)throw Error('Another generation job is already running: '+active.label);const token={label,controller:new AbortController(),cancelFile:null};active=token;return token;}
function release(token){if(active===token)active=null;}
function cancel(){if(!active)return false;try{if(active.cancelFile)fs.writeFileSync(active.cancelFile,'cancel\n')}finally{active.controller.abort()}return true;}
function current(){return active;}
function checkpoint(token){if(token?.controller.signal.aborted)throw Error('Operation cancelled; workspace retained');}
module.exports={claim,release,cancel,current,checkpoint};
