import {ArrowUp} from 'lucide-react'
import React,{useEffect,useRef,useState} from 'react'

// Each batch mounts a fresh marker, including when the list is shorter than the viewport.
export function More({load,children}){
 const marker=useRef(null)
 const latest=useRef(load)
 latest.current=load
 useEffect(()=>{
  const el=marker.current
  const root=el.closest('.picker .listing')
  let active=true
  function next(){
   if(!active)return
   active=false
   latest.current()
  }
  if('IntersectionObserver' in window){
   const observer=new IntersectionObserver(entries=>{
    if(entries.some(entry=>entry.isIntersecting))next()
   },{root,rootMargin:'0px 0px 320px'})
   observer.observe(el)
   return ()=>{active=false;observer.disconnect()}
  }
  const area=root||window
  const check=()=>{if(el.getBoundingClientRect().top<=(root?root.getBoundingClientRect().bottom:window.innerHeight)+320)next()}
  area.addEventListener('scroll',check,{passive:true})
  window.addEventListener('resize',check)
  check()
  return ()=>{active=false;area.removeEventListener('scroll',check);window.removeEventListener('resize',check)}
 },[])
 return <div className="listfoot" ref={marker}>{children}</div>
}

export function ScrollList({rows,render,step=24}){
 const [count,setCount]=useState(step)
 return <>
  {rows.slice(0,count).map(render)}
  {rows.length>count?<More key={count} load={()=>setCount(n=>n+step)}>已显示 {count} / {rows.length}</More>:
   rows.length>step&&<div className="listfoot">已全部显示 · 共 {rows.length} 条</div>}
 </>
}


export function BackTop({inside=false}){
 const ref=useRef(null)
 useEffect(()=>{
  const button=ref.current
  const area=inside?button.previousElementSibling:window
  const check=()=>{button.hidden=(inside?area.scrollTop:window.scrollY)<(inside?220:400)}
  check()
  area.addEventListener('scroll',check,{passive:true})
  return ()=>area.removeEventListener('scroll',check)
 },[inside])
 function up(){
  const area=inside?ref.current.previousElementSibling:window
  area.scrollTo({top:0,behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
 }
 return <button className="backtop" ref={ref} aria-label="返回顶部" title="返回顶部" onClick={up}><ArrowUp/></button>
}
