// Run with Electron, not node. Uses a fresh userData directory and never moves game packages.
const {app,BrowserWindow}=require('electron');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),userdata=path.join(root,'work','electron-smoke-userdata');
fs.mkdirSync(userdata,{recursive:true});
app.setPath('userData',userdata);app.disableHardwareAcceleration();
const failures=[];
const deadline=setTimeout(()=>{console.error('Smoke test timed out');app.exit(1)},45000);
app.on('web-contents-created',(_event,contents)=>{contents.on('console-message',(_e,level,message)=>{if(level>=3)failures.push(message)});contents.on('render-process-gone',(_e,details)=>failures.push('Renderer gone: '+details.reason));});
app.on('browser-window-created',(_event,window)=>{
 window.hide();
 window.webContents.once('did-finish-load',async()=>{
  try{
   await new Promise(resolve=>setTimeout(resolve,1000));
   const initial=await window.webContents.executeJavaScript('({title:document.title,buttons:document.querySelectorAll("button").length,text:document.body.innerText,api:typeof window.studio["inspect-effects"]})');
   if(!initial.text.includes('Characters')||initial.buttons<10||initial.api!=='function')throw Error('Renderer or preload did not initialize');
   await window.webContents.executeJavaScript('Array.from(document.querySelectorAll("button")).find(b=>b.textContent==="Diagnostics").click()');
   await new Promise(resolve=>setTimeout(resolve,100));
   const result=await window.webContents.executeJavaScript('({inspector:document.body.innerText.includes("SFX / VFX dependency inspector"),load:window.studio.load()})');
   if(!result.inspector)throw Error('Dependency inspector did not render');
   const image=await window.webContents.capturePage();fs.writeFileSync(path.join(root,'work','electron-smoke.png'),image.toPNG());
   if(failures.length)throw Error(failures.join('\n'));
   fs.writeFileSync(path.join(root,'work','electron-smoke-results.json'),JSON.stringify({renderer:true,preload:true,diagnostics:true,errors:failures},null,2));
   console.log('Electron renderer, preload and Diagnostics smoke checks passed');clearTimeout(deadline);app.quit();
  }catch(e){console.error(e.stack);clearTimeout(deadline);app.exit(1)}
 });
});
require('../electron/main.cjs');

