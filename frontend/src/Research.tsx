import {useEffect,useState} from 'react'

type Hit={first:boolean;returns:Record<number,number>;day:string;m:number;code:string;name:string;industry:string;move:number;score:number;multiple:number;n:number;net:number|null;price:number}
type Sector={industry:string;first:number;m:number;score:number;hits:number;eligible:number;net:number|null;covered:number}
type Result={
 mood:null|{day:string;m:number;score:number;breadth:number;strong:number;total:number;eligible:string;source:string}
 events:Hit[];sectors:Sector[];archive_days:number;calendar:string;hook:boolean;active:boolean
 trend:{m:number;score:number}[]
 profile:{day:string;n:number;peak:number;low:number;high:number}[]
 watch:{code:string;name:string;pct_change:number|null;last:number|null;state:string}[]
 history:{state:string;n:number;years:number;records:number}[]
 outcomes:{h:number;n:number;mean:number;win:number}[]
}
const windows=[1,3,5,15,30]
const clock=(m:number)=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
const net=(n:number|null)=>n==null?'—':(n/10000).toFixed(1)
const signed=(n:number)=>(n>0?'+':'')+n.toFixed(2)
const base='/api/v1/research'
function Line({values}:{values:number[]}) {
 if(values.length<2)return <span>等待更多采样</span>
 const lo=Math.min(...values),span=(Math.max(...values)-lo)||1
 return <svg viewBox="0 0 400 58" preserveAspectRatio="none" style={{width:'100%',height:58}}><polyline stroke="#4de1bc" strokeWidth="2" fill="none" vectorEffect="non-scaling-stroke" points={values.map((v,i)=>[i*400/(values.length-1),54-(v-lo)*50].join(',')).join(' ')}/></svg>
}
export default function Research(){
 const [w,period]=useState(1),[code,select]=useState(''),[input,write]=useState('')
 const [page,tab]=useState('异动时间轴'),[data,set]=useState<Result|null>(null)
 const [error,fail]=useState(''),[rev,reload]=useState(0),[busy,lock]=useState(false)
 const [replay,show]=useState<{m:number;pct:number}[]>([])
 const [date,day]=useState('')
 const [prices,bars]=useState<{day:string;close:number}[]>([])
 useEffect(()=>{
  const ctrl=new AbortController()
  async function refresh(){
   try{
    const res=await fetch(base+'?w='+w+'&code='+code,{signal:ctrl.signal})
    if(!res.ok) throw Error('读取研究数据失败')
    const json=await res.json()
    if(!ctrl.signal.aborted){set(json);fail('')}
    if(code){
     const result=await fetch(base+'/bars?code='+code,{signal:ctrl.signal})
     if(result.ok)bars(await result.json())
    }
   }catch{if(!ctrl.signal.aborted) fail('研究数据读取失败，请检查 API 服务')}
  }
  void refresh()
  const id=setInterval(refresh,20000)
  return ()=>{clearInterval(id);ctrl.abort()}
 },[w,code,rev])
 async function post(path:string){
  lock(true)
  try{
   const r=await fetch(base+'/'+path,{method:'POST',headers:{'X-Radar':'1'}})
   if(!r.ok)throw Error((await r.json()).detail||'操作失败')
   reload(i=>i+1)
  }catch(e){fail(String(e))}finally{lock(false)}
 }
 async function playback(d:string){
  day(d);show([])
  try{
   const r=await fetch(base+'/minutes?code='+code+'&day='+d)
   if(!r.ok)throw Error()
   show(await r.json())
  }catch{fail('分钟归档读取失败')}
 }
 function focus(c:string){day('');show([]);select(c);write(c);bars([]);set(null);tab('异动时间轴')}
 const mood=data?.mood
 const watched=(v:string)=>data?.watch.some(s=>s.code===v)
 const star=(v:string)=><button disabled={busy} onClick={()=>post('favorite?code='+v+'&add='+!watched(v))}>{watched(v)?'★ 移除':'☆ 自选'}</button>
 return <section className="panel lab">
  <div className="labrow"><div><p className="eyebrow">SIGNAL LAB / 盘中研究</p><h2>主板异动追踪</h2></div>
  <div className="labrow">{windows.map(x=><button key={x} className={w===x?'chosen':''} onClick={()=>{period(x);set(null)}}>{x} 分</button>)}</div></div>
  {error&&<p role="alert">{error}</p>}
  {mood?<><p>{mood.day} {clock(mood.m)} · 北京时间 · {mood.source==='sina'?'新浪采集':'东财报价'} · {mood.total} 家样本 · {JSON.parse(mood.eligible)[windows.indexOf(w)]} 家可比</p>
  <div className="labstats"><div>情绪分 <b>{mood.score}</b></div><div>上涨占比 <b>{mood.breadth}%</b></div><div>强弱股占比差 <b>{mood.strong} pp</b></div><div>日内情绪走势<Line values={data!.trend.map(i=>i.score)}/></div></div>
  <p>情绪分由上涨占比（60%）及涨超 5% 与跌超 5% 的家数占比差（40%，每个百分点折算 5 分，以 50 为中点）合成。</p></>:<p>{data?'等待盘中连续采样。已有日线不会生成虚构的分钟记录。':'正在读取研究数据…'}</p>}
  <div className="labrow"><nav>{['异动时间轴','板块轮动','信号验证','我的自选','数据管理'].map(x=><button className={page===x?'chosen':''} key={x} onClick={()=>tab(x)}>{x}</button>)}</nav>
  <form onSubmit={e=>{e.preventDefault();focus(input)}}><input aria-label="股票代码" placeholder="六位股票代码" pattern="[0-9]{6}" maxLength={6} required value={input} onChange={e=>write(e.target.value)}/><button>查档案</button></form></div>
  {code&&<div className="labrow"><strong>当前个股 · {code}</strong>{star(code)}<button onClick={()=>focus('')}>返回全市场</button></div>}
  {data&&page==='异动时间轴'&&<>
  {code&&<><p>历史日线 · 未复权 · {prices.length?prices[0].day+' 至 '+prices[prices.length-1].day+' · '+prices.length+' 条':'暂无，请在数据管理中补齐'}</p>
  {prices.length>0&&<Line values={prices.map(p=>p.close)}/>}
  <label>分钟回放 · 选择已归档日期 <input style={{width:165}} type="date" value={date} onChange={e=>e.target.value&&playback(e.target.value)}/></label>
  {date&&<p>{replay.length?clock(replay[0].m)+' 至 '+clock(replay[replay.length-1].m)+' · '+replay.length+' 个涨跌幅采样点':'暂无分钟记录'}</p>}
  {replay.length>0&&<Line values={replay.map(r=>r.pct)}/>}
  <div className="profiles">{data.profile.map(p=><div key={p.day}>{p.day} · {p.n} 次<br/>峰值 {p.peak}× · {signed(p.low)} 至 {signed(p.high)} pp</div>)}</div></>}
  <p>最近 60 条 · {w} 分钟成交速度 ≥ 基准 2 倍，涨跌幅变化 ≥ 0.2 个百分点（绝对值）。优先使用近 20 个采集日同一时刻的中位数，少于 5 天时用前 3–10 个分钟区间。pp 表示百分点。</p>
  <div className="table-scroll"><table><thead><tr>{['触发时间','股票','行业','信号价','变动 pp','速度','基准','异动分','主力净额变化（万）','首动 T+1 / 3 / 5 / 10','关注'].map(k=><th key={k}>{k}</th>)}</tr></thead>
  <tbody>{data.events.map(e=><tr key={e.day+e.m+e.code}><td>{e.day} {clock(e.m)}</td><td><button onClick={()=>focus(e.code)}>{e.name} {e.code}</button></td><td>{e.industry}</td><td>{e.price}</td><td className={e.move>0?'rise':'fall'}>{signed(e.move)}</td><td>{e.multiple}×</td><td>{e.n>=5?e.n+' 日同期':'日内'}</td><td>{e.score}</td><td>{net(e.net)}</td><td>{e.first?[1,3,5,10].map(h=>e.returns[h]==null?'—':signed(e.returns[h])+'%').join(' / '):'重复触发'}</td><td>{star(e.code)}</td></tr>)}</tbody></table></div>
  {!data.events.length&&<p>该范围暂无已记录异动。</p>}</>}
  {data&&page==='板块轮动'&&<>
  <p>全市场 · {w} 分钟 · 至少两股共振。按最近活跃时间和行业分排列，东财净额为有数据样本在该窗口的变化合计。</p>
  <div className="table-scroll"><table><thead><tr><th>行业</th><th>首动</th><th>最近</th><th>状态</th><th>触发 / 可比</th><th>行业分</th><th>净额变化（万）</th><th>净额覆盖</th></tr></thead>
  <tbody>{data.sectors.map(s=><tr key={s.industry}><td>{s.industry}</td><td>{clock(s.first)}</td><td>{clock(s.m)}</td><td>{s.m===mood?.m?s.first===s.m?'新启动':'活跃':'已降温'}</td><td>{s.hits} / {s.eligible}</td><td>{s.score}</td><td>{net(s.net)}</td><td>{s.covered}</td></tr>)}</tbody></table></div>
  {!data.sectors.length&&<p>暂无行业共振记录。</p>}</>}
  {data&&page==='信号验证'&&<>
  <p>{code||'全市场'} · 每只股票每天首次 {w} 分钟异动至后续交易日收盘的价格变动，含上冲与下挫，未复权、未计费用，缺收盘样本不计入。</p>
  <div className="labstats">{[1,3,5,10].map(h=>{const r=data.outcomes.find(o=>o.h===h);return <div key={h}>T+{h} · {r?.n??0} 个样本<b>{r?signed(r.mean)+'%':'—'}</b>{r?'正收益占比 '+r.win+'%':'等待到期数据'}</div>})}</div></>}
  {data&&page==='我的自选'&&<>
  <p>输入代码查档案后点「☆ 自选」。本 NAS 共用名单 · 企业微信推送{data.hook?'已配置，每只股票冷却 15 分钟':'未启用，需设置 ALERT_WEBHOOK'}。</p>
  {data.watch.map(s=><div className="labrow" key={s.code}><button onClick={()=>focus(s.code)}>{s.name} {s.code}</button><span>{s.pct_change??'—'}% · 本周期最近异动 {s.last?clock(s.last):'—'} · {s.state||'未推送'}</span>{star(s.code)}</div>)}</>}
  {data&&page==='数据管理'&&<>
  <p>分钟压缩归档 {data.archive_days} 天 · 交易日历截至 {data.calendar||'待同步'} · 历史日线任务{data.active?'运行中':'空闲或已暂停'}</p>
  <p>按最近股票池逐只下载未复权历史，3 年最多 750 条/股，5 年最多 1250 条/股。需要网络和额外存储，重启后继续。暂停后等待当前股票完成。</p>
  <nav>{[3,5].map(y=><button key={y} disabled={busy||data.active} onClick={()=>post('history?years='+y)}>{y} 年补齐 / 续传</button>)}<button disabled={busy||!data.active} onClick={()=>post('history?action=pause')}>暂停</button><button disabled={busy||data.active} onClick={()=>post('history?action=retry')}>重试失败项</button></nav>
  {data.history.map(x=><p key={x.years+x.state}>{x.years} 年 · {x.state==='done'?'已下载':x.state==='pending'?'排队中':'失败'} {x.n} 股 · {x.records} 条</p>)}</>}
 </section>
}
