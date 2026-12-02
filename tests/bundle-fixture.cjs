// Signature fixtures exercise structural checks; these are deliberately not renderable packages.
const fs=require('node:fs');
function bundle(stem,payload=stem){for(const ext of ['pak','utoc','ucas']){const data=Buffer.from(payload);fs.writeFileSync(stem+'.'+ext,ext==='utoc'?Buffer.concat([Buffer.from('-==--==--==--==-'),data]):ext==='pak'?Buffer.concat([data,Buffer.from([0xe1,0x12,0x6f,0x5a]),Buffer.alloc(64)]):data)}}
module.exports=bundle;
