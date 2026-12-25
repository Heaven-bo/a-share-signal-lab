import {useState,useEffect} from 'react'
import {StockPicker} from './StockPicker'
import './modelLab.css'

const titles={early:'早期启动',trend:'强势延续',risk:'下跌风险',odd:'异常识别'}
type Task=keyof typeof titles
const goal:Record<Task,string>={
 early:'收盘涨跌幅在 −2% 至 4% 之间（不含 4%）。观察次日开盘至第 5 日收盘能否超过同期样本中位数至少 3 个百分点。',
 trend:'收盘涨幅达到 4%。观察次日开盘至第 5 日收盘能否超过同期样本中位数至少 3 个百分点。',
 risk:'观察次日开盘后的 5 个交易日，是否有任一收盘价低于或等于开盘基准的 95%。分位越高代表模型给出的风险排序越靠前。',
 odd:'孤立森林使用近 20 日及更短窗口的日线因子，识别相对历史罕见的组合。异常程度没有涨跌方向。'
}
type Run={day:string;id:number;mode:string;target:string|null;created:string;version:string;revision:string}
type Stat={days:number;matched:number;high:number;missing:number;top:number|null;base:number|null;lift:number|null;recent:{day:string;n:number;lift:number}[]}
type Result={busy:boolean;current:Run|null;status:{message:string;stamp:string}|null;version:string;runs:Run[];factors:string[]
 report:{samples:number;days:number;status:string;auc?:number;lr?:number;drivers?:string[];positive?:number
 folds:{start:string;end:string;labelEnd:string;n:number;auc:number;lr:number;lift:number|null}[]}
 coverage:{name:string;train:number;current:number}[];tracking:Stat|null
 items:{name:string;code:string;rank:number;linear:number|null;ret:number|null;worst:number|null;excess:number|null
 effects:{name:string;value:number|null;impact:number}[];values:(number|null)[]}[]}
const sign=(x:number|null,unit=' pp')=>x==null?'—':(x>0?'+':'')+x.toFixed(2)+unit
const value=(x:number|null)=>x==null?'缺测':String(+x.toFixed(3))

export function VerifiedModels(){
 const [items,set]=useState<{task:Task;day:string;days:number;lift:number}[]>([])
 useEffect(()=>{
  const ctrl=new AbortController()
  fetch('/api/v1/lab/verified',{signal:ctrl.signal}).then(r=>r.ok?r.json():[]).then(set).catch(()=>{})
  return ()=>ctrl.abort()
 },[])
 if(!items.length)return null
 return <section className="panel lab"><h2>收盘模型 · 已到期的前瞻记录</h2>
 {items.map(s=><p key={s.task}><a href="#lab">{titles[s.task]}</a> · 截至 {s.day}，{s.days} 个信号日中，排名前 20% 的目标发生率比同组整体高 {s.lift} 个百分点。</p>)}
 <small>发生率差异仅描述历史记录。下跌风险的目标是出现浮亏。</small></section>
}

function Tracking({s}:{s:Stat}){
 return <article className="modelBox">
 <h3>实际留档表现 <small>最近 60 个已到期批次</small></h3>
 <p>同一模型版本 · {s.days} 个可比信号日 · {s.matched} 条匹配 · {s.missing} 条缺失</p>
 {s.days?<><div className="modelNums"><span>前 20% 发生率<b>{s.top}%</b></span><span>全组发生率<b>{s.base}%</b></span><span>相差<b>{sign(s.lift)}</b></span></div>
 <details><summary>按日核对</summary>{s.recent.map(r=><p key={r.day}>{r.day} · {r.n} 家 · {sign(r.lift)}</p>)}</details></>:null}
 {s.days<20&&<p>可比日期不足 20 天，继续积累。只统计在信号当天生成、已有后续价格的记录，历史回放单列。</p>}
 </article>
}

export default function ModelLab(){
 const [task,choose]=useState<Task>('early'),[run,select]=useState(0),[code,focus]=useState('')
 const [data,set]=useState<Result|null>(null),[error,fail]=useState(''),[rev,refresh]=useState(0),[starting,lock]=useState(false)
 useEffect(()=>{
  const ctrl=new AbortController()
  let timer:number
  set(null)
  async function load(){
   try{
    const r=await fetch('/api/v1/lab?'+new URLSearchParams({task,run:String(run),code}),{signal:ctrl.signal})
    if(!r.ok)throw Error()
    const result:Result=await r.json()
    if(ctrl.signal.aborted)return
    set(result);fail('')
    if(result.busy)timer=window.setTimeout(load,3000)
   }catch{if(!ctrl.signal.aborted)fail('读取失败，请重试')}
  }
  void load()
  return ()=>{clearTimeout(timer);ctrl.abort()}
 },[task,run,rev,code])
 async function start(){
  lock(true)
  try{
   const res=await fetch('/api/v1/lab/run',{method:'POST',headers:{'X-Radar':'1'}})
   if(!res.ok&&res.status!==409)throw Error()
   select(0);refresh(x=>x+1)
  }catch{fail('启动失败，请检查服务状态')}finally{lock(false)}
 }
 const cur=data?.current, report=data?.report
 return <section className="panel lab modelLab">
 <div className="labrow"><div><p className="eyebrow">收盘研究 / {data?.version||'…'}</p><h2>模型研究</h2></div>
 <button className="chosen" disabled={!data||data.busy||starting} onClick={start}>{data?.busy||starting?'计算中…':'运行收盘研究'}</button></div>
 {error&&<p role="alert">{error} <button onClick={()=>refresh(x=>x+1)}>重新读取</button></p>}
 <p role="status">{data?.busy?'正在训练和核对历史记录，可离开此页。':data?.status?data.status.stamp.slice(0,16).replace('T',' ')+' · '+data.status.message:'交易日北京时间 16:00 起自动运行。重复运行会保留当天首次留档。'}</p>
 <nav aria-label="研究任务">{(Object.keys(titles) as Task[]).map(k=><button key={k} className={k===task?'chosen':''} aria-pressed={task===k} onClick={()=>choose(k)}>{titles[k]}</button>)}</nav>
 <p>{goal[task]}</p>
 {data&&!cur&&<article className="modelBox"><h3>尚无研究批次</h3>
 <p>先到 <a href="#research">异动研究 → 数据管理</a> 补齐日线。至少需要 30 家有效股票、200 条训练样本和 20 个信号日，每只股票还需连续 21 日收盘数据。下载完成后可手动运行。</p>
 <details><summary>{data.factors.length} 个因子</summary><p>{data.factors.join(' · ')}</p></details></article>}
 {data&&cur&&report&&<>
 <div className="labrow"><label>查看批次 <select value={run} onChange={e=>select(Number(e.target.value))}><option value={0}>最新批次</option>
 {data.runs.map(r=><option value={r.id} key={r.id}>{r.day} · {r.version} · #{r.id}</option>)}</select></label>
 <span>{cur.day} · {cur.mode==='live'?'当日留档':'历史回放'} · {cur.target?'已复核至 '+cur.target:'待到期或补齐行情'}</span></div>
 <div className="modelGrid"><article className="modelBox">
 <h3>{task==='odd'?'孤立森林':'历史滚动验证'}</h3>
 <p>{report.days} 个信号日 · {report.samples} 条训练样本</p>
 {report.status==='waiting'?<p>样本不足。分类任务需要至少 200 条、20 个信号日、正负样本各 20 条及 3 轮有效验证。</p>:task==='odd'?<p>使用无监督模型，按当日异常程度排序，不计算分类准确率。</p>:<>
 <div className="modelNums"><span>LightGBM AUC<b>{report.auc}</b></span><span>逻辑回归 AUC<b>{report.lr}</b></span><span>目标发生率<b>{report.positive}%</b></span></div>
 <p>分组排序能力以 AUC 衡量，0.5 接近随机。历史分数不代表未来表现。</p>
 <details><summary>{report.folds.length} 轮验证与主要因子</summary>
 <p>按树模型分裂增益排列 · {report.drivers?.join('、')||'无有效分裂'}</p>
 {report.folds.map(f=><p key={f.start}>{f.start} 至 {f.end}，{f.n} 条。训练标签截至 {f.labelEnd}。两模型 AUC 分别为 {f.auc} 和 {f.lr}，前 20% 目标发生率与全组相差 {sign(f.lift)}。</p>)}</details></>}
 </article>{data.tracking&&<Tracking s={data.tracking}/>}</div>
 <div className="labrow"><h3>{code?'个股留档':'分位靠前的样本'}</h3><StockPicker initial={code} onPick={focus}/>{code&&<button onClick={()=>focus('')}>查看全部</button>}</div>
 <p>同组分位只表示排序位置。{task==='odd'?'分位越高，组合越少见。':'展开查看模型依据，箭头表示因子使模型输出升高或降低。'}{!code&&' 默认展示前 10 家。'}</p>
 {!data.items.length&&<p>{code?'本批次该股票没有此类记录。':'暂无符合条件的记录。'}</p>}
 {data.items.map(r=><details key={r.code} className="modelRow">
 <summary><strong>{r.name} {r.code===r.name?'':r.code}</strong><span>{r.rank.toFixed(1)} 分位</span></summary>
 <p>{r.linear!=null?'逻辑回归 '+r.linear.toFixed(1)+' 分位 · ':''}<a href={'#chart/'+r.code}>查看日 K</a></p>
 {r.effects.map(e=><div className="labrow" key={e.name}><span>{e.name} · {value(e.value)}</span><b>{e.impact>0?'↑':'↓'} {Math.abs(e.impact).toFixed(3)}</b></div>)}
 <p>{r.ret==null?'尚未到期或对应价格缺失':'区间涨跌 '+sign(r.ret,'%')+' · 相对中位数 '+sign(r.excess)+' · 最大收盘浮亏 '+sign(r.worst,'%')}</p>
 <details><summary>全部因子值</summary><div className="modelValues">{data.factors.map((k,j)=><span key={k}>{k} · {value(r.values[j])}</span>)}</div></details>
 </details>)}
 <details><summary>因子覆盖率 · {data.coverage.length} 项</summary><p>训练样本 / 本批次有效比例。缺测会单独保留。</p>
 <div className="modelValues">{data.coverage.map(k=><span key={k.name}>{k.name} · {k.train}% / {k.current}%</span>)}</div></details>
 <p>批次 #{cur.id} · {cur.version} · {cur.created.slice(0,16).replace('T',' ')} · {cur.revision.slice(0,8)}</p>
 </>}
 <details><summary>数据和验证口径</summary>
 <p>使用最近最多 250 个交易日的日线样本，每日固定种子随机抽取至多 200 家。分钟和行业因子只用当时留存的记录。缺少长期历史、停牌、未复权和行业覆盖变化都可能影响结果。</p>
 <p>标签从次日开盘到第 5 日收盘，剔除开盘绝对跳空达到 9.97% 或期间缺价的样本。按日期分组滚动验证，训练标签早于验证期。先按日计算前 20% 和同组整体的发生率差，再等权汇总。pp 表示百分点。</p>
 <p>因子贡献为树模型原始输出的变化，缺测也可能影响模型分支。未模拟费用和实际成交。研究结果不会触发交易。</p></details>
 </section>
}
