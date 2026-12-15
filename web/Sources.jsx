import React,{useState,useEffect,useRef} from 'react'
import {Upload,RefreshCw,Radio} from 'lucide-react'
import {useFeedback} from './Feedback.jsx'
import {ScrollList} from './ScrollList.jsx'
import './sources.css'

async function api(action,data={}){
 const r=await fetch('./sources',{method:'POST',headers:{'Content-Type':'application/json','X-Session':sessionStorage.panel||'','X-Panel':'1'},body:JSON.stringify({action,...data})})
 const result=await r.json()
 if(!r.ok)throw new Error(result.message||(r.status===401?'请重新登录':r.status===413?'文件过大':'无法连接音源服务'))
 return result
}
function encode(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>resolve({name:file.name,content:reader.result.split(',')[1]})
  reader.onerror=()=>reject(new Error('读取文件失败'))
  reader.readAsDataURL(file)
 })
}
export default function Sources(){
 const {ask,notify}=useFeedback()
 const [rows,setRows]=useState([]),[batch,setBatch]=useState({items:[]}),[busy,setBusy]=useState(true),[error,warn]=useState('')
 const input=useRef(null)
 const locked=busy||batch.running
 async function load(action='list',args={}){
  setBusy(true);warn('')
  try{
   const result=await api(action,args)
   if(result.rows)setRows(result.rows)
   setBatch(result.batch)
   if(action==='toggle')notify(args.enabled?'已启用音源':'已停用音源')
   if(action==='import')notify('已接收，正在处理音源')
  }catch(e){warn(e.message);notify(e.message,true)}finally{setBusy(false)}
 }
 useEffect(()=>{load()},[])
 useEffect(()=>{
  if(!batch.running)return
  let open=true,timer
  async function poll(){
   try{
    const result=await api('status')
    if(!open)return
    if(result.batch.running){setBatch(result.batch);timer=setTimeout(poll,1600)}
    else{
     setBatch(result.batch)
     await load()
     if(open)notify('导入完成，已启用 '+result.batch.items.filter(x=>x.ok).length+' 个音源')
    }
   }catch(e){if(open){warn(e.message);timer=setTimeout(poll,5000)}}
  }
  timer=setTimeout(poll,1000)
  return ()=>{open=false;clearTimeout(timer)}
 },[batch.running])
 function choose(e){
  const files=Array.from(e.target.files)
  e.target.value=''
  if(!files.length)return
  if(files.length>32||files.some(f=>!/[.](js|zip)$/i.test(f.name))||files.reduce((n,f)=>n+f.size,0)>8388608)
   return notify('请选择最多 32 个 ZIP 或 JS 文件，合计不超过 8 MB',true)
  ask('导入并启用','已选择 '+files.length+' 个文件。LXServer 会运行其中的 JS 音源脚本，请确认来源可信。同名音源保留原设置。',async()=>{
   setBusy(true)
   try{await load('import',{files:await Promise.all(files.map(encode))})}
   catch(e){setBusy(false);notify(e.message,true)}
  })
 }
 return <div className="sources">
  <section className="card sheet">
   <div className="heading"><h2>导入音源</h2>
    <input type="file" hidden multiple ref={input} accept=".zip,.js" onChange={choose}/>
    <button className="primary" disabled={locked} onClick={()=>input.current.click()}><Upload/>{batch.running?'正在导入…':'选择 ZIP 或 JS'}</button>
   </div>
   <p>支持多选，合计不超过 8 MB。自动解压 ZIP，导入并启用其中的 JS 文件。仅使用可信来源。</p>
   {batch.total>0&&<details key={String(batch.running)} open className="working queue">
    <summary>{batch.running?'导入中':'最近导入'}　{batch.items.length} / {batch.total}　已启用 {batch.items.filter(x=>x.ok).length} 个</summary>
    {batch.items.map((x,i)=><div key={i} className={x.ok?'':'problem'}>{x.name}　{x.message}</div>)}
   </details>}
  </section>
  {error&&<div role="alert">{error}</div>}
  <section className="card listing">
   <div className="heading"><h2>个人音源 <small>已启用 {rows.filter(r=>r.enabled).length} / {rows.length}</small></h2>
    <button disabled={locked} onClick={()=>load()}><RefreshCw/>刷新</button></div>
   {!rows.length&&<div className="empty">{busy?'正在读取…':'暂无个人音源'}</div>}
   <ScrollList rows={rows} render={r=><div key={r.id} className="musicrow">
    <span className="source-icon"><Radio/></span>
    <div className="songname"><b>{r.name||r.id}</b><small>{[r.author,r.version].filter(Boolean).join(' · ')}</small></div>
    <div className="opts"><span className={r.enabled&&r.status!=='failed'?'online':''}>{!r.enabled?'已停用':r.status==='failed'?'加载失败':'已启用'}</span>
    <button disabled={locked} onClick={()=>load('toggle',{id:r.id,enabled:!r.enabled})}>{r.enabled?'停用':'启用'}</button></div>
   </div>}/>
  </section>
 </div>
}
