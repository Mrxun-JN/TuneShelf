import {ScrollList,More,BackTop} from './ScrollList.jsx'
import React,{useState} from 'react'
import {Search,Disc3,ChevronRight,Download,Trash2,Ban,RotateCcw,RefreshCw,ArrowUpCircle,ArrowRightLeft,Music2,HardDrive,Car,ShieldBan,Radio} from 'lucide-react'
import './manager.css'
import {Choice,platforms} from './Choice.jsx'
import {useFeedback} from './Feedback.jsx'

const qualities={auto:'优先无损，允许有损',flac:'仅 FLAC', '320k':'请求 320k','128k':'请求 128k'}
function Quality({value,change}){
 return <Choice label="下载音质" className="quality-choice" value={value} options={qualities} onChange={change}/>
}
function Duration({s}){return s?<>{Math.floor(s/60)}:{('0'+Math.floor(s%60)).slice(-2)}</>:'时长未知'}
const size=n=>n>=1073741824?(n/1073741824).toFixed(1)+' GB':(n/1048576).toFixed(1)+' MB'
function List({rows,render,extra,placeholder='搜索歌曲或歌手',empty='没有匹配的歌曲'}){
 const [q,query]=useState('')
 const filtered=rows.filter(x=>x.name.toLowerCase().includes(q.trim().toLowerCase()))
 return <section className="card listing"><div className="filters"><label className="search"><Search/><input placeholder={placeholder} aria-label={placeholder} type="search" value={q} onChange={e=>{query(e.target.value)}}/></label>{extra}<small>共 {filtered.length} 首</small></div>
 <ScrollList key={q} rows={filtered} render={render}/>
 {!filtered.length&&<div className="empty">{empty}</div>}
 </section>
}
function Song({name,meta,children,i=0,waiting}){
 return <div className="musicrow"><span className={'disc d'+i%5}><Disc3/></span><div className="songname"><b>{name}</b><small>{meta}</small></div><div className="opts">{waiting?<span className="queued" role="status">{waiting}</span>:children}</div></div>
}
export function Overview({files,cat,db,go,settings}){
 const stats=[[HardDrive,'本地歌曲',files.length,4],[Radio,'外部订阅',Object.keys(db.订阅||{}).length,3],[ShieldBan,'已屏蔽',Object.keys(cat.blocks||{}).length,5],[Car,'通勤歌曲',cat.batch?.tracks?.length||0,6]]
 const n=files.filter(f=>f.format==='FLAC').length
 return <><div className="stats card">{stats.map(([Icon,title,num,tab],i)=><button key={tab} className={'stat c'+i} onClick={()=>go(tab)}><span className="tile"><Icon/></span><span>{title}<b>{num}</b></span></button>)}</div>
 <div className="overview"><section className="card sheet"><h2>曲库存储</h2><strong className="big">{size(files.reduce((a,x)=>a+x.size,0))}</strong><div className="meter"><progress value={n} max={files.length||1}/></div><p>FLAC {n} 首 · 其他格式 {files.length-n} 首</p><button className="link" onClick={()=>go(4)}>管理本地曲库 <ChevronRight/></button></section>
 <section className="card sheet"><h2>同步概况</h2><p>网易云喜欢　{settings.likesEnabled===false?'未订阅':(db.收藏总数??'—')+' 首'}</p><p>排队中　{db.排队} 首　 ·　待重试　{Object.values(db.tracks).filter(x=>x.status.startsWith('failed')).length} 首</p><p>下次歌单更新　{db.下次每日更新}</p><button className="link" onClick={()=>go(2)}>查看下载任务 <ChevronRight/></button></section></div>
 <div className="card sheet"><h2>最近入库</h2><ScrollList rows={Object.values(db.tracks).filter(t=>t.status==='added').sort((a,b)=>b.time.localeCompare(a.time))} step={12} render={(r,i)=><Song key={i} i={i} name={r.name} meta={r.origin+' · '+r.time}/>}/></div></>
}

export function Local({files,cat,db,job,select,disabled,waiting}){
 const {ask}=useFeedback()
 const [filter,choose]=useState('all')
 const source={}
 for(const rec of Object.values(db.tracks))if(rec.file)source[rec.file]=rec.origin
 const rows=files.filter(f=>{
  if(filter==='same')return f.titleCount>1
  if(filter==='dup')return f.sameAudio||f.sameFileName
  if(filter==='flac')return f.format==='FLAC'
  if(filter==='other')return f.format!=='FLAC'
  return true
 })
 const formats=<Choice value={filter} label="曲库筛选" onChange={choose}
  options={{all:'全部格式',flac:'FLAC',other:'其他格式',same:'同名歌曲',dup:'疑似重复'}}/>
 return <List key={filter} rows={rows} extra={formats} render={(f,i)=><Song waiting={waiting.get(f.name)} key={f.name}
  name={<>{f.name}{f.titleCount>1&&<span className="same-title" title="全库同名歌曲数量，可能包含不同歌手或版本">同名 {f.titleCount} 首</span>}</>} i={i}
  meta={<>{source[f.name]||'本地'} · {f.format} · <Duration s={f.seconds}/> · {size(f.size)} {f.sameAudio?' · 相同音频指纹':f.sameFileName?' · 同名待核对':''}</>}>
 {cat.blocks[f.name]?<button disabled={disabled} onClick={()=>job('unblock',{id:f.name})}>解除屏蔽</button>:<>
 {f.format!=='FLAC'&&<button onClick={()=>select(f,'upgrade')}><ArrowUpCircle/>升级</button>}
 <button onClick={()=>select(f,'replace')}><ArrowRightLeft/>换版</button>
 <button disabled={disabled} onClick={()=>ask('屏蔽歌曲','「'+f.name+'」\n保留文件，停止自动补回并排除后续通勤轮换。',()=>job('block',{id:f.name,stamp:f.stamp}))}><Ban/>屏蔽</button></>}
 <button className="danger" disabled={disabled} onClick={()=>ask('删除并拉黑','「'+f.name+'」\n将原文件移至回收站并加入黑名单。可在黑名单恢复原件。',()=>job('trash',{id:f.name,stamp:f.stamp,confirm:true}),true)}><Trash2/>删除并拉黑</button>
 </Song>}/>
}

export function Blocks({cat,job,disabled,waiting}){
 const {ask}=useFeedback()
 const rows=Object.entries(cat.blocks||{}).map(([id,b])=>({...b,id})).sort((a,b)=>b.at-a.at)
 return <List rows={rows} empty="还没有屏蔽的歌曲" render={(b,i)=><Song waiting={waiting.get(b.id)} i={i} key={b.id} name={b.name} meta={b.why+' · '+new Date(b.at*1000).toLocaleDateString('zh-CN')+(b.why.includes('版本')?' · '+b.ids[0]:'')}>
 <button disabled={disabled} onClick={()=>job('unblock',{id:b.id,label:b.name})}>解除屏蔽</button>
 {(b.backup||b.why==='文件已移除')&&<button disabled={disabled} onClick={()=>ask(b.backup?'恢复原件':'重新下载','「'+b.name+'」\n'+(b.backup?'恢复回收站里的原文件并解除屏蔽？':'解除屏蔽并从仍然有效的订阅中重新下载？'),()=>job('restore',{id:b.id,label:b.name}))}><RotateCcw/>{b.backup?'恢复原件':'重新下载'}</button>}
 </Song>}/>
}

export function Find({target,job,disabled,settings,send,waiting}){
 const {ask,notify}=useFeedback()
 const [q,query]=useState(target?.file.name.replace(/\.[^.]+$/,'').replace(' - ',' ')||''),[src,source]=useState('wy'),[quality,change]=useState(settings.quality||'auto'),[rows,set]=useState([]),[msg,status]=useState(''),[loading,busy]=useState(false)
 const [cursor,more]=useState(null)
 function reset(){set([]);more(null);status('')}
 async function search(after){
  if(loading)return
  if(!after)reset()
  busy(true);status('')
  try{
   const {songs,next}=await send('search',after?{cursor:after}:{query:q,source:src})
   set(prev=>after?[...prev,...songs]:songs)
   more(next)
   if(!after&&!songs.length)status('没有匹配结果')
  }catch(e){const text=e.status===409?'搜索已过期，请重新搜索':e.message;status(text);notify(text,true)}
  finally{busy(false)}
 }
 function pick(s){
  const op=target?.op||'download'
  const enqueue=()=>job(op,{id:target?.file.name,stamp:target?.file.stamp,confirm:!!target,choice:s.id,track:s.track,label:target?.file.name||s.name,quality})
  if(!target)return enqueue()
  ask(op==='upgrade'?'确认升级':'确认换版','用「'+s.name+' - '+s.artist+'」替换「'+target.file.name+'」？\n新音频通过校验后，原件保存在曲库外回收目录。',enqueue)
 }
 return <>
 <form noValidate className="card add find" onSubmit={e=>{e.preventDefault();if(q.trim())search(null)}}>
 <Choice label="搜索平台" options={platforms} disabled={loading} value={src} onChange={v=>{source(v);reset()}}/>
 <input required value={q} onChange={e=>query(e.target.value)} maxLength={100} placeholder="输入歌名或歌手" aria-label="输入歌名或歌手"/>
 {target?.op==='upgrade'?<b>仅 FLAC</b>:<Quality value={quality} change={change}/>}
 <button className="primary" disabled={loading||!q.trim()}><Search/>搜索</button></form>
 <section className="card listing">
 {!rows.length&&<div className="empty">{loading?'搜索中…':msg||'选择平台并搜索歌曲，核对歌手、专辑和时长后下载。'}</div>}
 {rows.map((s,i)=><Song waiting={waiting.get('id:'+s.track)||waiting.get(target?.file.name)} key={s.id} i={i} name={s.name+' - '+s.artist} meta={(s.album||'专辑未知')+' · '+(s.duration||'时长未知')}>
 <button disabled={disabled} onClick={()=>ask('屏蔽该版本','仅屏蔽当前平台的「'+s.name+' - '+s.artist+'」这个版本。',()=>job('version',{choice:s.id,track:s.track,label:s.name}))}>屏蔽该版本</button>
 <button disabled={disabled||settings.paused} className="primary" onClick={()=>pick(s)}><Download/>{target?target.op==='upgrade'?'升级无损':'替换版本':'下载'}</button>
 </Song>)}
 {rows.length>0&&(loading?<div className="listfoot" role="status">正在加载更多歌曲…</div>:
  msg?<div className="listfoot" role="alert">{msg}<button onClick={()=>search(cursor)}>重试</button></div>:
  cursor?<More key={cursor} load={()=>search(cursor)}>已显示 {rows.length} 首</More>:
  <div className="listfoot">已全部显示 · 共 {rows.length} 首</div>)}
 </section>{target&&<BackTop inside/>}</>
}
export function Trip({cat,act,settings,busy}){
 const {ask}=useFeedback()
 const b=cat.batch||{}, rows=(b.tracks||[]).map(name=>({name})),n=Math.round((b.seconds||0)/60)
 const pending=(settings.rotate||'')!==(b.refresh||'')
 if(!cat.batch)return <section className="card sheet"><h2>每日通勤</h2><p>曲库中有可用歌曲后会自动生成第一份名单。</p></section>
 return <><section className="card sheet"><div className="heading"><h2>每日通勤 · {rows.length} 首</h2><button disabled={busy||pending||!!cat.alert} onClick={()=>ask('换一批','立即重新生成通勤名单？',()=>act('rotate',{},'换歌请求已提交'))}><RefreshCw/>{pending?'等待轮换':'换一批'}</button></div>
 <p>{b.slot?.split('_')[0]} · {Math.floor(n/60)} 小时 {n%60} 分钟</p><p>周三 04:00 选约 9 小时 20 分钟，周日 04:00 选约 7 小时。这里只生成名单，写入飞牛音乐需另行配置同步服务。</p>
 {b.error&&<div role="alert">轮换失败，稍后重试。</div>}</section>
 <List rows={rows} render={(r,i)=><Song name={r.name} i={i} key={r.name}/>}/></>
}
const hours=Object.fromEntries(Array.from({length:24},(_,i)=>[i,String(i).padStart(2,'0')+':00']))
export function Preferences({settings,act,busy}){
 const [hour,set]=useState(settings.hour??3),[quality,change]=useState(settings.quality||'auto')
 return <form className="card sheet prefs" onSubmit={e=>{e.preventDefault();act('preferences',{hour,quality},'设置已保存')}}>
 <h2>自动同步</h2><label>每日订阅更新 · 北京时间<Choice label="每日订阅更新" value={hour} onChange={v=>set(+v)} options={hours}/></label>
 <label>默认下载音质<Quality value={quality} change={change}/></label>
 <p>{settings.likesEnabled===false?'网易云红心未订阅。':'网易云红心每小时检查。'}已入库的歌曲不会因更改音质自动替换。</p>
 <h2>删除保护</h2><p>检测到本地文件消失后会自动屏蔽，避免订阅补回。批量缺失时暂停入库，待你核实。网页删除或换版会先保存原件。</p>
 <button className="primary" disabled={busy}>保存设置</button></form>
}
