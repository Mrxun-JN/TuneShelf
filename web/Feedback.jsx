import React,{createContext,useContext,useId,useLayoutEffect,useMemo,useRef,useState} from 'react'
import {CheckCircle2,CircleAlert,X} from 'lucide-react'
import './feedback.css'

const Feedback=createContext(null)
export const useFeedback=()=>useContext(Feedback)

export function Dialog({title,subtitle,onDismiss,children,kind='question'}){
 const ref=useRef(null), heading=useId(),description=useId()
 useLayoutEffect(()=>{
  const el=ref.current
  el.showModal()
  const input=el.querySelector('[data-initial-focus]')
  if(input){input.focus();input.select()}
  return ()=>el.close()
 },[])
 return <dialog className={'panel-modal '+kind} ref={ref} aria-labelledby={heading} aria-describedby={subtitle?description:undefined}
  onCancel={e=>{e.preventDefault();onDismiss()}}
  onClick={e=>{if(e.target===e.currentTarget)onDismiss()}}>
  <div className="modal-surface">
   <div className="modal-top">
    <div><h2 id={heading}>{title}</h2>{subtitle&&<p id={description}>{subtitle}</p>}</div>
    <button type="button" className="modal-close" aria-label="关闭" onClick={onDismiss}><X/></button>
   </div>
   {children}
  </div>
 </dialog>
}

function Message({message,setMessage}){
 const ref=useRef(null)
 useLayoutEffect(()=>{
  const el=ref.current
  // A manual popover stays above the picker without taking focus or intercepting taps.
  el.showPopover?.()
  const timer=setTimeout(()=>setMessage(null),message.error?4300:1700)
  return ()=>{clearTimeout(timer);el.hidePopover?.()}
 },[message,setMessage])
 const Icon=message.error?CircleAlert:CheckCircle2
 return <div ref={ref} popover="manual" className={'feedback'+(message.error?' feedback-error':'')} role={message.error?'alert':'status'}>
  <Icon/>{message.text}
 </div>
}

export function FeedbackProvider({children}){
 const [question,setQuestion]=useState(null),[message,setMessage]=useState(null)
 const controls=useMemo(()=>({
  ask(title,body,run,danger=false){
   setMessage(null)
   setQuestion({title,body,run,danger})
  },
  notify(text,error=false){setMessage({text,error})}
 }),[])
 const dismiss=()=>setQuestion(null)
 return <Feedback.Provider value={controls}>
  {children}
  {question&&<Dialog title={question.title} subtitle={question.body} onDismiss={dismiss}>
   <div className="modal-actions">
    <button onClick={dismiss}>取消</button>
    <button className={question.danger?'destructive':'primary'} onClick={()=>{dismiss();question.run()}}>{question.title}</button>
   </div>
  </Dialog>}
  {message&&<Message message={message} setMessage={setMessage}/>}
 </Feedback.Provider>
}
