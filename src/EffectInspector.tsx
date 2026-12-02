import React,{useMemo,useState} from 'react';

type Node={id:string;classes:string[];categories:string[];resolved:boolean;risk:string;reasons:string[];contexts:string[];coverage?:string;referencesFrom:number};
type Edge={source:string;target:string;evidence:string;kind:string};
type Report={nodes:Node[];edges:Edge[];issues:{asset:string;message:string}[];summary:{assetsInspected:number;nodes:number;edges:number;unresolved:number};reportPath:string;limitations:string[];verification:{inputHashesUnchanged:boolean}};
type Props={settings:{mapping:string;packer?:string;python?:string};disabled:boolean;run:(fn:()=>Promise<void>)=>Promise<void>};
export default function EffectInspector({settings,disabled,run}:Props){
 const api=(window as any).studio;
 const [folder,Folder]=useState(''),[report,Report]=useState<Report|null>(null),[query,Query]=useState(''),[category,Category]=useState('all'),[risk,Risk]=useState('all'),[selected,Selected]=useState('');
 const filtered=useMemo(()=>report?.nodes.filter(n=>(category==='all'||n.categories.includes(category))&&(risk==='all'||n.risk===risk)&&(!query||(n.id+' '+n.classes.join(' ')).toLowerCase().includes(query.toLowerCase())))||[],[report,query,category,risk]);
 const node=report?.nodes.find(n=>n.id===selected);
 const relations=report?.edges.filter(e=>e.source===selected||e.target===selected)||[];
 return <div className="panel effect-inspector">
  <h3>SFX and VFX dependency inspector</h3>
  <p>Inspect a prepared asset folder or exported JSON. This reads dependencies and saves a report; it does not generate or change effects.</p>
  <div className="field"><input aria-label="Asset folder" value={folder} onChange={e=>Folder(e.target.value)} placeholder="Prepared Content folder or UAssetTool or FModel JSON exports"/><button disabled={disabled} onClick={()=>run(async()=>{const p=await api['pick-dir']();if(p)Folder(p)})}>Browse</button><button className="primary" disabled={disabled||!folder.trim()} onClick={()=>run(async()=>{const result=await api['inspect-effects']({input:folder,mapping:settings.mapping,tool:settings.packer,python:settings.python});Report(result);Selected('')})}>Inspect dependencies</button></div>
  <small>Cooked .uasset files use your configured UAssetTool and USMAP. JSON exports need no archive key. MVP assets are excluded from modification scope.</small>
  {report&&<>
   <div className="toolbar"><b>{report.summary.assetsInspected} assets, {report.summary.edges} references, {report.summary.unresolved} unresolved</b><button onClick={()=>run(async()=>{await api['reveal-inspection']()})}>Show report file</button></div>
   <p>Input hashes {report.verification.inputHashesUnchanged?'unchanged':'not verified'}. Cosmetic candidates require review; shared dependencies may carry gameplay information.</p>
   <div className="toolbar"><input aria-label="Search dependencies" placeholder="Search path or class" value={query} onChange={e=>Query(e.target.value)}/><select aria-label="Dependency category" value={category} onChange={e=>Category(e.target.value)}><option value="all">All categories</option>{Array.from(new Set(report.nodes.flatMap(n=>n.categories))).sort().map(c=><option key={c}>{c}</option>)}</select><select aria-label="Review classification" value={risk} onChange={e=>Risk(e.target.value)}><option value="all">All classifications</option>{['cosmetic_candidate','review_required','gameplay_sensitive','excluded_mvp'].map(c=><option key={c}>{c}</option>)}</select></div>
   <div className="dependency-scroll"><table><thead><tr><th>Asset or dependency</th><th>Category</th><th>Review</th><th>Availability</th></tr></thead><tbody>{filtered.slice(0,200).map(n=><tr key={n.id}><td><button className="dependency-link" onClick={()=>Selected(n.id)}>{n.id}</button></td><td>{n.categories.join(', ')}</td><td>{n.risk.replaceAll('_',' ')}</td><td>{n.resolved?'Inspected':'Unresolved'}</td></tr>)}</tbody></table></div>
   <small>Showing {Math.min(filtered.length,200)} of {filtered.length} matches. Full evidence is retained in {report.reportPath}</small>
   {node&&<details open className="dependency-detail"><summary>{node.id}</summary><p>{node.classes.join(', ')||'Class unresolved'}, {node.coverage||'Reference only'}{node.contexts.length?', '+node.contexts.join(', '):''}</p>{node.reasons.map(r=><p key={r}>{r}</p>)}<div className="dependency-scroll"><table><thead><tr><th>From</th><th>To</th><th>Property evidence</th></tr></thead><tbody>{relations.slice(0,100).map((e,i)=><tr key={i}><td>{e.source}</td><td>{e.target}</td><td>{e.evidence}</td></tr>)}</tbody></table></div><small>{relations.length} references involving this asset.</small></details>}
   <details><summary>Coverage and unresolved dependencies ({report.issues.length})</summary>{report.limitations.map(x=><p key={x}>{x}</p>)}{report.issues.slice(0,50).map((x,i)=><p key={i}>{x.asset}: {x.message}</p>)}</details>
  </>}
 </div>;
}

