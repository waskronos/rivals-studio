const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
function valid(value){return value&&typeof value==='object'&&!Array.isArray(value)&&(!('rows' in value)||Array.isArray(value.rows))&&(!('settings' in value)||(value.settings&&typeof value.settings==='object'&&!Array.isArray(value.settings)))}
function create(file){let loaded=false,backedUp=false;
 return {
  load(){let value;try{value=JSON.parse(fs.readFileSync(file,'utf8'))}catch(e){if(e.code==='ENOENT'){loaded=true;return {}}throw e}if(!valid(value))throw Error('Invalid saved state; original file retained');loaded=true;return value},
  save(value){if(!loaded)throw Error('Load saved data successfully before saving');if(!valid(value)||!Array.isArray(value.rows)||!value.settings)throw Error('Invalid application state; original file retained');
   if(!backedUp&&fs.existsSync(file)){fs.copyFileSync(file,file+'.pre-session-'+crypto.randomUUID()+'.bak',fs.constants.COPYFILE_EXCL);backedUp=true}
   const tmp=file+'.'+crypto.randomUUID()+'.tmp';fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(tmp,JSON.stringify(value),{flag:'wx'});try{fs.renameSync(tmp,file)}catch(e){fs.rmSync(tmp,{force:true});throw e}return true
  }
 };
}
module.exports={create};

