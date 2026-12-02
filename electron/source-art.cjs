const {boundedResponse}=require('./artwork.cjs');
const pages=['https://rivals.gs/costumes/','https://rivals.gs/cosmetics/skin-color/','https://rivals.gs/heroes/'];
// Direct public image links verified individually from the source's costume and hero pages.
const verified={1060501:'https://cdn.source.gs/marvel-rivals/img/img-skin-1060501-6d4a1f.webp',1060002:'https://cdn.source.gs/marvel-rivals/img/img-skin-1060002-59e3c6.webp',1060003:'https://cdn.source.gs/marvel-rivals/img/item-skin-1060003-cf6b42.webp',1060300:'https://cdn.source.gs/marvel-rivals/img/item-skin-1060300-c0183b.webp',1060001:'https://cdn.source.gs/marvel-rivals/img/img-squarehead-10600010-avatar-0dcb08.webp'};
function candidates(html){const out={};const urls=String(html).replace(/\\\//g,'/').match(/https:\/\/cdn\.source\.gs\/marvel-rivals\/img\/[a-zA-Z0-9_.-]+\.(?:webp|png|jpe?g)/g)||[];for(const url of new Set(urls)){const f=new URL(url).pathname.split('/').pop();let m=f.match(/^(img-skin|item-skin)-(\d{7})-[a-f0-9]+\.(?:webp|png|jpe?g)$/i),priority;if(m){priority=m[1]==='img-skin'?3:2;}else{m=f.match(/^(img-squarehead)-(\d{7})0-avatar-[a-f0-9]+\.(?:webp|png|jpe?g)$/i);if(!m)continue;priority=1;}const id=m[2];if(!out[id]||out[id].priority<priority)out[id]={url,priority};}return out;}
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function readPage(url,fetcher=fetch){const r=await fetcher(url,{redirect:'follow',signal:AbortSignal.timeout(20000),headers:{accept:'text/html','user-agent':'RivalsStudio/1.0 (educational local tool; github.com/waskronos)'}});if(!r.ok)throw Error(`HTTP ${r.status}`);if(!/text\/html/i.test(r.headers.get('content-type')||''))throw Error('Expected HTML');return (await boundedResponse(r,24*1024*1024)).toString('utf8');}
async function buildIndex(fetcher=fetch,wait=delay){const entries={},errors=[];for(const url of pages){try{for(const [id,v] of Object.entries(candidates(await readPage(url,fetcher))))if(!entries[id]||v.priority>entries[id].priority)entries[id]=v;}catch(e){errors.push(`${url}: ${e.message}`);if(/HTTP (403|429)/.test(e.message))break;}await wait(1000);}for(const [id,url] of Object.entries(verified))if(!entries[id])entries[id]={url,priority:0};return {entries,errors};}
function select(index,id,kind){if(!/^\d{7}$/.test(id)||!['Default','Costume','Chroma'].includes(kind))return null;const item=index[id];if(!item)return null;const f=new URL(item.url).pathname.split('/').pop();if(f.startsWith('img-squarehead-')&&kind!=='Default')return null;return item.url;}
// Only the skin illustration is a candidate for the separate body cache.
// Square head icons and store item thumbnails never qualify.
function selectBody(index,id){if(!/^\d{7}$/.test(id))return null;const url=index[id]?.url;if(!url)return null;return /^img-skin-\d{7}-/i.test(new URL(url).pathname.split('/').pop())?url:null;}
function heroPage(hero){const aliases={'Hulk':'Bruce Banner','Devil Dino':'Devil Dinosaur','Cloak and Dagger':'Cloak & Dagger','Jeff the Landshark':'Jeff the Land Shark'};const slug=(aliases[hero]||hero).normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');if(!slug||slug.length>100)throw Error('Invalid hero');return 'https://rivals.gs/heroes/'+slug+'/';}
// Costume detail pages are public references, not guaranteed full-body art.
function costumePage(hero,name){const h=heroPage(hero).split('/').filter(Boolean).pop();const slug=String(name).normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');if(!slug||slug.length>150)throw Error('Invalid costume name');return `https://rivals.gs/costumes/${h}-${slug}-costume/`;}
function detailCandidate(html,id){const item=candidates(html)[id];if(!item||!item.url.includes('/img-skin-'))return null;return item.url;}
function isLargerPortrait(width,height){return Number.isFinite(width)&&Number.isFinite(height)&&width>0&&height>=width*1.2;}
module.exports={candidates,buildIndex,select,selectBody,readPage,verified,heroPage,costumePage,detailCandidate,isLargerPortrait};

function pageImages(html,id,kind){const text=String(html).replace(/\\\//g,'/').replaceAll('&amp;','&');const urls=[...new Set(text.match(/https:\/\/cdn\.source\.gs\/marvel-rivals\/img\/[^\s"'<>\\]+?\.(?:webp|png|jpe?g)/gi)||[])];return urls.filter(u=>kind==='Default'?u.includes(id.slice(0,4))&&/img-(?:skin|prestige)/i.test(u):u.includes(id)&&/(?:img-skin|item-skin)/i.test(u)).sort((a,b)=>Number(b.includes('img-skin'))-Number(a.includes('img-skin')));}
module.exports.pageImages=pageImages;

// Reads the "data-row" tiles on a hero page or the costume colours page. Each tile has the outfit name, rarity, link and an image whose file name holds the seven-digit outfit ID, so outfits match by ID and never by spelling.
const decodeText=t=>String(t).replace(/&#x27;|&#0*39;|&apos;|&rsquo;/g,"'").replace(/&quot;/g,'"').replace(/&amp;/g,'&');
function parseRows(html){const out={};for(const m of String(html).matchAll(/<a data-row=""([^>]*)>([\s\S]*?)<\/a>/g)){const attrs=m[1],inner=m[2];const img=inner.match(/https:\/\/cdn\.source\.gs\/marvel-rivals\/img\/(?:item|img)-skin-(\d{7})-[a-f0-9]+\.(?:webp|png|jpe?g)/i);if(!img)continue;const rarity=(attrs.match(/data-f="([^"]*)"/)||[])[1]||'';const href=(attrs.match(/href="([^"]*)"/)||[])[1]||'';const shown=(inner.match(/uppercase text-fg truncate">([^<]*)</)||[])[1]||(attrs.match(/data-n="([^"]*)"/)||[])[1]||'';out[img[1]]={name:decodeText(shown).trim(),rarity:['Rare','Epic','Legendary'].includes(rarity)?rarity:'',href:href.startsWith('/costumes/')?'https://rivals.gs'+href:'',thumb:img[0]};}return out;}
module.exports.parseRows=parseRows;

// Second source (rivalskins.com): used only when rivals.gs does not list an outfit. Outfits match by name with punctuation removed, so "Lion's Heartbeat" and "Lions Heartbeat" are the same.
function nameKey(name,hero){let k=String(name).normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g,'');const h=String(hero||'').toLowerCase().replace(/[^a-z0-9]+/g,'');if(h&&k.length>h.length&&k.endsWith(h))k=k.slice(0,-h.length);return k;}
function skinsPage(hero){return 'https://rivalskins.com/hero/'+heroPage(hero).split('/').filter(Boolean).pop()+'/';}
function parseSkins(html){const out={};for(const m of String(html).matchAll(/data-type="costume"[^>]*>[\s\S]*?<img src="(https:\/\/rivalskins\.com\/wp-content\/uploads\/marvel-assets\/items\/costume\/[^"]+\.png)" alt="([^"]*)"/g)){const name=decodeText(m[2]).trim();const key=nameKey(name,'');if(key&&!out[key])out[key]={name,icon:m[1]};}return out;}
module.exports.nameKey=nameKey;module.exports.skinsPage=skinsPage;module.exports.parseSkins=parseSkins;

// Default outfit art is the first hero image at the top of the hero page: either the prestige render or the full-body hero portrait.
function heroBanner(html,hero4){if(!/^\d{4}$/.test(hero4))return null;const text=String(html).replace(/\\\//g,'/').replaceAll('&amp;','&');const re=new RegExp('https://cdn\\.source\\.gs/marvel-rivals/img/(?:img-prestige-'+hero4+'\\d*-hero|img-heroportrait-'+hero4+'-fullbody)-[a-f0-9]+\\.(?:webp|png|jpe?g)','i');const m=text.match(re);return m?m[0]:null;}
// The header of every hero page lists the square avatar of every hero.
function squareHeads(html){const out={};for(const m of String(html).replace(/\\\//g,'/').matchAll(/https:\/\/cdn\.source\.gs\/marvel-rivals\/img\/img-squarehead-(\d{4})0010-avatar-[a-f0-9]+\.(?:webp|png|jpe?g)/gi)){if(!out[m[1]])out[m[1]]=m[0];}return out;}
module.exports.heroBanner=heroBanner;module.exports.squareHeads=squareHeads;
