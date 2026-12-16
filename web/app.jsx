import {ScrollList,BackTop} from './ScrollList.jsx'
import React,{useState,useEffect,useMemo} from 'react'
import {libraryRows} from './libraryOrder.js'
import {createRoot} from 'react-dom/client'
import {ChartNoAxesColumn,LogOut,Pause,Play,RefreshCw,Heart,Layers,Check,TriangleAlert,Search,Plus,Disc3,Trash2,Music2,Pencil,ExternalLink} from 'lucide-react'
import './style.css'
import {FeedbackProvider,Dialog,useFeedback} from './Feedback.jsx'
import {Overview,Find,Local,Blocks,Trip,Preferences} from './manager.jsx'
import Sources from './Sources.jsx'
import {Choice,platforms} from './Choice.jsx'
import './controls.css'

const statusNames={failed:'待重试',added:'已入库',skip:'已跳过'}

const causes={TimeoutError:'音源超时',http500:'音源服务异常',source:'无可信下载地址',lossy:'音质不符',length:'时长不符',untagged:'缺少核验标签',title:'歌名不符',artist:'歌手不符',format:'格式异常',size:'大小异常',partial:'音频不完整',CalledProcessError:'解码失败',incomplete:'歌单不完整',PermissionError:'无权限'}
function explain(s){
 return [...new Set(s.split('-').filter(v=>v!=='failed').map(v=>causes[v]||v))].join('、')
}
function fmt(epoch){return new Date((epoch+28800)*1000).toISOString().slice(0,16).replace('T',' ')}
function short(d,now){return d?d.slice(0,16).replace(fmt(now).slice(0,10),'今天'):'暂无记录'}
function Brand(){return <strong className="brand"><span><ChartNoAxesColumn size={26} strokeWidth={3.5}/></span>TuneShelf</strong>}

async function send(action,args={}){
 const res=await fetch('./api',{method:'POST',headers:{'Content-Type':'application/json','X-Panel':'1','X-Session':sessionStorage.panel||''},body:JSON.stringify({action,...args})})
 if(!res.ok)throw Object.assign(new Error(({400:'请检查所填信息或重新选择歌曲',401:'请检查已配置的 LXServer 账号密码',409:'任务尚未完成、订阅已存在或歌曲状态已变化，请刷新后再试',429:'登录过于频繁，请稍后再试'})[res.status]||'服务暂时无法连接，请稍后重试'),{status:res.status})
 return res.json()
}
function Login({onLogin}){
 const {notify}=useFeedback()
 const [busy,setBusy]=useState(false)
 async function submit(e){
  e.preventDefault()
  if(!e.currentTarget.password.value)return notify('请输入 LXServer 密码',true)
  if(!window.isSecureContext)return notify('请使用 HTTPS 或在本机通过 localhost 登录。',true)
  setBusy(true)
  try{const r=await send('login',{password:e.currentTarget.password.value});sessionStorage.panel=r.token;onLogin()}
  catch(err){notify(err.message,true);setBusy(false)}
 }
 return <main className="center"><form noValidate className="card login" onSubmit={submit}><Brand/><h1>登录管理页</h1><p>使用部署时指定的 LXServer 账号</p><label>密码<input name="password" type="password" autoComplete="current-password" required placeholder="输入 LXServer 密码"/></label><button className="primary" disabled={busy}>{busy?'登录中…':'登录'}</button></form></main>
}
function Stats({db,records,settings}){
 return <div className="stats card">{[[Heart,'网易云喜欢',settings.likesEnabled===false?'–':db.收藏总数??'–'],[Layers,'排队中',db.排队||0],[Check,'已入库',records.filter(t=>t.type==='added').length],[TriangleAlert,'待重试',records.filter(t=>t.type==='failed').length]].map(([Icon,label,n],i)=><div className={'stat c'+i} key={label}><span className="tile"><Icon/></span><div>{label}<b>{n}</b></div></div>)}</div>
}
function Tasks({records,act,db,settings,now,busy}){
 const [type,setType]=useState('all'),[q,setQ]=useState(''),[detail,setDetail]=useState(null)
 const rows=records.filter(r=>(type==='all'||type===r.type)&&r.name.toLowerCase().includes(q.trim().toLowerCase()))
 return <section className="card table">
 <div className="toolbar"><nav>{Object.entries({all:'全部',...statusNames}).map(([k,t])=><button key={k} aria-pressed={type===k} onClick={()=>{setType(k)}}>{t}</button>)}</nav>
 <label className="search"><Search size={19}/><input type="search" placeholder="搜索歌曲或歌手" aria-label="搜索歌曲或歌手" value={q} onChange={e=>{setQ(e.target.value)}}/></label></div>
 <small>下载失败后每 24 小时自动重试一次，也可手动重试。</small>
 <div className="grid columns"><span>歌曲</span><span>来源</span><span>状态</span><span>最近处理</span><span>操作</span></div>
 <ScrollList key={type+":"+q} rows={rows} render={(r,i)=>{
  const idx=r.name.lastIndexOf(' - '), title=idx<0?r.name:r.name.slice(0,idx)
  const pending=settings.retry?.[r.id]!==db.重试请求?.[r.id]||db.正在处理?.id===r.id
  return <div key={r.id} className="row"><div className="grid">
   <button className="track" aria-expanded={detail===r.id} onClick={()=>setDetail(detail===r.id?null:r.id)}><span className={'disc d'+(i%5)}><Disc3/></span><span><b>{title}</b><small>{idx<0?'':r.name.slice(idx+3)}</small></span></button>
   <span className="origin">{r.origin}</span><button className="state" title="查看详情" onClick={()=>setDetail(detail===r.id?null:r.id)}><i className={r.type}/>{statusNames[r.type]}</button>
   <time>{short(r.time,now)}</time>
   {r.type==='failed'?<button className="link" disabled={busy||pending||settings.paused} onClick={()=>act('retry',{id:r.id},'重试已提交')}><RefreshCw/>{pending?'已提交':'重试'}</button>:<span className="dash">—</span>}
   </div>{detail===r.id&&<div className="detail">{r.name} · {r.origin} · {r.time}<br/>{r.type==='failed'?explain(r.status)+(r.retry?' · 计划重试 '+fmt(r.retry):''):r.file}</div>}</div>
 }}/>
 {!rows.length&&<div className="empty">暂无匹配的任务</div>}
 </section>
}
function Subscriptions({db,settings,act,busy,now,likedId}){
 const {ask,notify}=useFeedback()
 const [platform,setPlatform]=useState('wy'),[edit,setEdit]=useState(null)
 const subs={}
 if(likedId)subs[likedId]={name:'我喜欢的音乐'}
 Object.assign(subs,db.订阅)
 for(const [id,name] of Object.entries(settings.subs||{}))subs[id]??={name,managed:true}
 const paused=settings.pausedSubs||{}
 for(const [id,name] of Object.entries(paused))if(id!==likedId)subs[id]={name}
 return <><form noValidate className="card add" onSubmit={async e=>{
  e.preventDefault();const form=e.currentTarget
  const entry={...Object.fromEntries(new FormData(form)),source:platform}
  if(!entry.value.trim())return notify('请填写歌单链接或数字 ID',true)
  if(await act('subscribe',entry,'已添加，等待下一次检查'))form.reset()
 }}>
 <Choice label="平台" options={{wy:platforms.wy,tx:platforms.tx}} value={platform} onChange={setPlatform}/>
 <input name="value" aria-label="歌单链接或 ID" placeholder="完整歌单链接或数字 ID" required maxLength={500}/>
 <input name="title" aria-label="自定义名称" placeholder="自定义名称（可选）" maxLength={64}/>
 <button className="primary" disabled={busy}><Plus/>添加订阅</button>
 </form>
 <section className="card sublist">
 {!Object.keys(subs).length&&<div className="empty">暂无订阅</div>}
 <ScrollList rows={Object.entries(subs)} render={([id,s])=>{
  const [source,pid]=id.split(':'),liked=id===likedId,off=Object.hasOwn(paused,id)
  const name=settings.subNames?.[id]||(s.name&&s.name!==id?s.name:'歌单 '+pid)
  const Icon=liked?Heart:Music2
  const url=source==='wy'?'https://music.163.com/#/playlist?id='+pid:source==='tx'?'https://y.qq.com/n/ryqq/playlist/'+pid:null
  return <div className="sub" key={id}>
   <span className="tile"><Icon/></span><div className="sub-info">
    <div className="sub-name"><b>{name}</b><span className={'provider '+source}>{platforms[source]||source}</span>
     <button className="rename" aria-label={'重命名「'+name+'」'} title="重命名" disabled={busy} onClick={()=>setEdit({id,name,source})}><Pencil/></button>
    </div>
    <small>{url?<a href={url} target="_blank" rel="noreferrer">{pid}<ExternalLink/></a>:pid}　{off?'已停止同步':liked?
      '每小时检查 · '+(db.收藏总数??'–')+' 首 · 上次成功 '+short(db.网易云上次成功,now):
      (s.远端曲目数??'–')+' 首 · '+(s.下次检查?'下次检查 '+short(s.下次检查,now):'等待首次检查')}</small></div>
   <span className="sub-actions">
    {off?<button disabled={busy} onClick={()=>act('resumeSub',{id},'已恢复订阅')}><Play/>恢复订阅</button>:
     <button disabled={busy} onClick={()=>ask('取消订阅','停止同步「'+name+'」？保留订阅链接和已下载歌曲，随时可以恢复订阅。',()=>act('unsubscribe',{id},'已停止同步，订阅链接已保留'))}><Pause/>取消订阅</button>}
    <button className="danger" disabled={busy} onClick={()=>ask('删除订阅','从曲库助手删除「'+name+'」的订阅链接并停止同步？已下载的歌曲和原平台歌单都会保留。以后需重新添加链接或 ID。',()=>act('deleteSub',{id},'已删除订阅链接，歌曲已保留'),true)}><Trash2/>删除订阅</button>
   </span>
  </div>}}/>
 <p>外部歌单每天北京时间 {String(settings.hour??3).padStart(2,'0')}:00 更新。取消订阅会保留链接，删除订阅会移除链接。两种操作均保留已下载歌曲。</p>
 </section>
 {edit&&<Dialog title="重命名歌单" kind="rename-dialog" subtitle={platforms[edit.source]+' · '+edit.id.split(':')[1]} onDismiss={()=>setEdit(null)}>
  <form onSubmit={async e=>{
   e.preventDefault()
   if(!edit.name.trim()||busy)return
   if(await act('renameSub',{id:edit.id,title:edit.name.trim()},'歌单名称已保存'))setEdit(null)
  }}>
   <label>自定义名称<input data-initial-focus value={edit.name} maxLength={64} placeholder="输入歌单名称" onChange={e=>setEdit({...edit,name:e.target.value})}/></label>
   <div className="modal-actions"><button type="button" onClick={()=>setEdit(null)}>取消</button>
   <button className="primary" disabled={busy||!edit.name.trim()}>保存名称</button></div>
  </form>
 </Dialog>}
 </>
}
const jobNames={block:'屏蔽',trash:'删除并拉黑',unblock:'解除屏蔽',restore:'恢复',download:'下载',version:'屏蔽版本',replace:'换版',upgrade:'升级',accept:'确认移除'}
function Queue({jobs,cat}){
 const history=cat.history||[]
 if(!jobs.length&&!history.length)return cat.result?<p className="working">上次操作　{cat.result}</p>:null
 const last=history[0]
 return <details className="working queue">
  <summary>{jobs.length?<><b>后台任务 · {jobs.length} 项</b>　可继续操作其他歌曲</>:<>最近操作　{jobNames[last.op]} · {last.result}</>}</summary>
  {jobs.map(j=><div key={j.nonce}><b>{j.state}</b> {jobNames[j.op]} · {j.label}</div>)}
  {history.length>0&&<h3>最近完成</h3>}
  {history.map(j=><div key={j.nonce} className={j.success?'':'problem'}>{new Date(j.at*1000).toLocaleTimeString('zh-CN')}　{jobNames[j.op]} · {j.label}　{j.result}</div>)}
 </details>
}
function App(){
 const {ask,notify}=useFeedback()
 const [signed,sign]=useState(Boolean(sessionStorage.panel)),[data,set]=useState(),[tab,go]=useState(0),[busy,block]=useState(false),[error,warn]=useState('')
 const [target,setTarget]=useState(null)
 useEffect(()=>{window.scrollTo(0,0)},[tab])
 const [outbox,submit]=useState([]),[tick,refresh]=useState(0)
 function clear(){submit([]);setTarget(null);delete sessionStorage.panel;sign(false);set(null);warn('');go(0)}
 async function job(op,{track,label,...args}){
  const ticket={op,name:args.id,track,label:label||args.id||jobNames[op]}
  const session=sessionStorage.panel
  submit(prev=>[...prev,ticket])
  try{
   const {accepted}=await send('job',{op,...args,ack:true})
   if(session!==sessionStorage.panel)return
   submit(prev=>prev.map(j=>j===ticket?accepted:j))
   refresh(n=>n+1)
   if(op==='replace'||op==='upgrade')setTarget(prev=>prev===target?null:prev)
   notify(jobNames[op]+'任务已加入队列')
  }catch(e){
   if(session!==sessionStorage.panel)return
   submit(prev=>prev.filter(j=>j!==ticket))
   if(e.status===401)clear()
   else notify(jobNames[op]+' · '+ticket.label+'　'+(e.status===409?'已有相同任务或歌曲状态已变化，请核对':e.message),true)
  }
 }
 async function act(action,args,text){
  block(true)
  try{
   const result=await send(action,args)
   if(action==='logout'){clear();return}
   set(result);warn('');notify(text);return true
  }catch(e){if(e.status===401)clear();else notify(e.message,true)}
  finally{block(false)}
 }
 useEffect(()=>{
  if(!signed||busy)return
  let open=true,revision='',timer,delay=6000
  async function poll(){
   try{
    const result=await send('state',{revision})
    if(!open)return
    if(!result.same){
     revision=result.revision
     set(result)
     submit(prev=>prev.filter(j=>!j.nonce))
    }else set(prev=>({...prev,now:result.now}))
    if(!result.same)delay=result.pending?1800:6000
    warn('')
   }catch(e){if(open){if(e.status===401)clear();else warn('连接中断，正在重新连接')}}
   finally{if(open)timer=setTimeout(poll,delay)}
  }
  timer=setTimeout(poll,tick?120:0)
  return ()=>{open=false;clearTimeout(timer)}
 },[signed,busy,tick])
 const files=useMemo(()=>libraryRows(data?.cat?.files),[data?.cat?.files])
 if(!signed)return <Login onLogin={()=>sign(true)}/>
 if(!data)return <main className="center"><div className="login card"><Brand/><p>{error||'正在读取任务…'}</p><button onClick={clear}>返回登录</button></div></main>
 const {db,settings,now}=data
 const names=['首页概览','搜索下载','下载任务','歌单订阅','本地曲库','黑名单','通勤歌单','音源管理','系统设置']
 const cat=data.cat||{}
 const jobs=[...(data.jobs||[]),...outbox.filter(j=>!j.nonce||!data.jobs?.some(a=>a.nonce===j.nonce))]
  .map(j=>({...j,state:!j.nonce?'提交中':j.nonce===cat.active?'处理中':settings.paused&&['download','upgrade','replace'].includes(j.op)?'已暂停':'排队中'}))
 const waiting=new Map()
 for(const j of jobs){
  const text=jobNames[j.op]+' · '+j.state
  if(j.name)waiting.set(j.name,text)
  if(j.track)waiting.set('id:'+j.track,text)
 }
 const disabled=!!cat.alert
 const select=(file,op)=>setTarget({file,op})
 const props={db,cat,files,go,job,act,settings,busy,now,disabled,waiting}

 const stale=now-(db.心跳||0)>600,paused=Boolean(settings.paused),transition=paused!==Boolean(db.暂停)
 const state=cat.alert?'安全暂停':stale?'心跳超时':transition?(paused?'正在暂停':'正在恢复'):paused?'已暂停':'运行中'
 const records=Object.entries(db.tracks).map(([id,t])=>({...t,id,type:t.status.startsWith('failed')?'failed':t.status==='added'?'added':'skip'})).sort((a,b)=>b.time.localeCompare(a.time))
 const views=[<Overview {...props}/>,<Find {...props} send={send}/>,<Tasks {...{records,db,act,busy,settings,now}}/>,<Subscriptions {...props} likedId={data.likedId}/>,<Local {...props} select={select}/>,<Blocks {...props}/>,<Trip {...props}/>,<Sources/>,<Preferences {...props}/>]
 const pending=settings.refresh!==db.刷新请求
 return <><header><Brand/><nav>{names.map((v,i)=><button key={v} aria-pressed={tab===i} onClick={()=>{setTarget(null);go(i)}}>{v}</button>)}</nav><span className="health"><i className={state==='运行中'?'added':'failed'}/>{state}</span><button className="logout" aria-label="退出登录" title="退出登录" onClick={()=>act('logout')}><LogOut/></button></header>
 <main><div className="heading"><div><h1>{names[tab]}</h1><p>{tab===3?'下次更新 '+short(db.下次每日更新,now):'上次检查 '+short(db.检查时间,now)}</p></div>
 <div className="buttons"><button disabled={busy} onClick={()=>act('pause',{paused:!paused},paused?'正在恢复下载':'当前歌曲处理完后暂停')}>{paused?<Play fill="currentColor"/>:<Pause fill="currentColor"/>}{paused?'恢复':'暂停'}</button>
 <button className="primary" disabled={busy||paused||pending} onClick={()=>act('refresh',{},'同步请求已提交')}><RefreshCw/>{pending?'已提交':'立即同步'}</button></div></div>
 {error&&<div role="alert">{error}</div>}
 {Object.entries(db.异常||{}).map(([id,v])=><div key={id} role="alert">{id} · {explain(v)}</div>)}
 {db.正在处理&&<p className="working">正在处理　{db.正在处理.name}</p>}
 {cat.alert&&<div role="alert">检测到 {cat.alert.count} 个文件同时缺失，已暂停入库。请检查磁盘和挂载。示例　{cat.alert.sample.join('、')}
 {!cat.alert.empty&&<button disabled={jobs.some(j=>j.op==='accept')} onClick={()=>ask('确认这批移除','确认这 '+cat.alert.count+' 个文件是手动移除的？缺失曲目将加入黑名单。',()=>job('accept',{id:cat.alert.signature,confirm:true}),true)}>确认这批移除</button>}</div>}
 <Queue jobs={jobs} cat={cat}/>
 {tab===2&&<Stats {...{db,records,settings}}/>}{views[tab]}
 <BackTop/>
 </main>
 {target&&<Dialog kind="picker" title={target.op==='upgrade'?'升级无损':'更换歌曲版本'} subtitle={'原文件　'+target.file.name} onDismiss={()=>setTarget(null)}>
  <Find {...props} target={target} send={send}/>
 </Dialog>}</>
}
createRoot(document.getElementById('root')).render(<FeedbackProvider><App/></FeedbackProvider>)
