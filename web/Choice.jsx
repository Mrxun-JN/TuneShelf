import React,{useState} from 'react'
import * as Select from '@radix-ui/react-select'
import {setNonce} from 'get-nonce'
import {Check,ChevronDown,ChevronUp} from 'lucide-react'

const nonce=document.querySelector('script[nonce]')?.nonce
if(nonce)setNonce(nonce)

export const platforms={wy:'网易云',tx:'QQ音乐',kg:'酷狗',kw:'酷我',mg:'咪咕'}

export function Choice({label,value,options,onChange,disabled=false,className=''}){
 const [trigger,setTrigger]=useState(null)
 return <Select.Root value={String(value)} onValueChange={onChange} disabled={disabled}>
  <Select.Trigger type="button" className={'choice '+className} aria-label={label} ref={setTrigger}>
   <Select.Value/><Select.Icon asChild><ChevronDown/></Select.Icon>
  </Select.Trigger>
  <Select.Portal container={trigger?.closest('dialog')||undefined}>
   <Select.Content className="choice-menu" position="popper" sideOffset={6} align="start" collisionPadding={10}>
    <Select.ScrollUpButton className="choice-scroll"><ChevronUp/></Select.ScrollUpButton>
    <Select.Viewport nonce={nonce}>
     {Object.entries(options).map(([key,text])=><Select.Item key={key} value={key} className="choice-item">
      <Select.ItemText>{text}</Select.ItemText><Select.ItemIndicator><Check/></Select.ItemIndicator>
     </Select.Item>)}
    </Select.Viewport>
    <Select.ScrollDownButton className="choice-scroll"><ChevronDown/></Select.ScrollDownButton>
   </Select.Content>
  </Select.Portal>
 </Select.Root>
}
