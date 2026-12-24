import {useEffect,useId,useState} from 'react'
type Stock={code:string;name:string;industry:string|null}
const normalize=(s:string)=>s.normalize('NFKC').toUpperCase().replace(/\s/g,'')
export function StockPicker({initial='',onPick,onEdit}:{initial?:string;onPick?:(code:string)=>void;onEdit?:()=>void}){
 const id=useId()
 const [list,set]=useState<Stock[]>([]),[value,write]=useState(initial)
 const [open,toggle]=useState(false),[index,highlight]=useState(0),[status,message]=useState('读取股票池…')
 useEffect(()=>{
  const ctrl=new AbortController()
  async function load(){
   try{
    const r=await fetch('/api/v1/symbols',{signal:ctrl.signal})
    if(!r.ok)throw Error()
    const items:Stock[]=await r.json()
    set(items);message(items.length?'未找到匹配股票':'等待首次行情采集')
   }catch{if(!ctrl.signal.aborted)message('读取失败，可输入六位代码')}
  }
  void load()
  const timer=setInterval(load,120000)
  return ()=>{clearInterval(timer);ctrl.abort()}
 },[])
 useEffect(()=>{write(initial);highlight(0)},[initial])
 const q=normalize(value)
 const rank=(s:Stock)=>s.code===q||normalize(s.name)===q?0:normalize(s.name).startsWith(q)?1:2
 const options=q?list.filter(s=>s.code.startsWith(q)||normalize(s.name).includes(q)).sort((a,b)=>rank(a)-rank(b)).slice(0,10):[]
 const active=options[index]||options[0]
 const selected=/^[0-9]{6}$/.test(q)?q:active?.code||''
 const visible=open&&!!q
 function choose(code:string){
  if(!code)return
  write(code);toggle(false);highlight(0);onEdit?.();onPick?.(code)
 }
 return <div className="picker" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))toggle(false)}}>
 <input type="hidden" name="code" value={selected}/>
 <input role="combobox" aria-label="股票名称或代码" aria-autocomplete="list" aria-controls={id} aria-expanded={visible}
 aria-activedescendant={visible&&active?id+active.code:undefined} autoComplete="off"
 placeholder="名称或代码，如 生益" value={value} maxLength={24} required
 onFocus={()=>toggle(true)} onChange={e=>{write(e.target.value);toggle(true);highlight(0);onEdit?.()}}
 onKeyDown={e=>{
  if(e.nativeEvent.isComposing)return
  if(e.key==='Escape'){toggle(false);return}
  if((e.key==='ArrowUp'||e.key==='ArrowDown')&&options.length){
   e.preventDefault();toggle(true)
   const n=(index+(e.key==='ArrowDown'?1:-1)+options.length)%options.length
   highlight(n);document.getElementById(id+options[n].code)?.scrollIntoView({block:'nearest'})
  }
  if(e.key==='Enter'&&(visible||onPick)){e.preventDefault();choose(selected)}
 }}/>
 {onPick&&<button type="button" disabled={!selected} onClick={()=>choose(selected)}>查档案</button>}
 {visible&&<div className="choices" id={id} role="listbox">
 {options.map(s=><button type="button" role="option" key={s.code} id={id+s.code} aria-selected={s===active}
 onMouseDown={e=>e.preventDefault()} onClick={()=>choose(s.code)}><span><strong>{s.name}</strong> {s.code}</span><small>{s.industry}</small></button>)}
 {!options.length&&<span role="status">{status}</span>}</div>}
 {!onPick&&selected&&<small>{active?.code===selected?active.name:''} {selected}</small>}
 </div>
}
