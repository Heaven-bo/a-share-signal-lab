import {useEffect,useState,useRef,type FormEvent} from 'react'
import {EChart,axisText,splitLine,legendText} from './echart'
import {StockPicker} from './StockPicker'

type Day={day:string;m:number;score:number;delta:number|null;phase:string;breadth:number;total:number}
type Stock={name:string;code:string;industry:string;score:number;first:number;last:number;periods:number[];times:number;peak:number;following:number;parts:number[]}
type Replay={
 curve:{day:string;equity:number;ret:number;benchmark:number}[]
 trades:{day:string;signal:string;side:string;qty:number;price:number;fee:number;pnl:number|null}[]
 rounds:number;skipped:number;win:number|null;holding:number;drawdown:number
}
const routes={overview:'市场总览',research:'异动研究',heat:'板块热力',screen:'条件选股',chart:'个股日 K',opening:'开盘竞价',ladder:'涨停梯队',cycle:'情绪与龙头',lab:'模型研究',analysis:'深度分析',test:'策略回测',paper:'模拟账户',quality:'数据质量',system:'版本管理'}
const current=()=>/^#(?:(?:chart|research)\/[0-9]{6}|study\/(?:low|early|down))$/.test(location.hash)?location.hash.slice(1):Object.keys(routes).find(x=>x===location.hash.slice(1))||'overview'
export function usePage(){
 const [page,set]=useState(current)
 useEffect(()=>{
  const change=()=>{set(current());window.scrollTo(0,0)}
  window.addEventListener('hashchange',change)
  return ()=>window.removeEventListener('hashchange',change)
 },[])
 return page
}
export function Navigation({page}:{page:string}){
 const dialog=useRef<HTMLDialogElement>(null)
 const links=Object.entries(routes).map(([id,label])=>
 <a key={id} onClick={()=>dialog.current?.close()} aria-current={id===(page.startsWith('study/')?'research':page.split('/')[0])?'page':undefined} href={'#'+id}>{label}</a>)
 useEffect(()=>{dialog.current?.close()},[page])
 return <>
 <nav className="routebar">{links}</nav>
 <nav className="mobilebar" aria-label="快捷导航">{links.slice(0,4)}<button onClick={()=>dialog.current?.showModal()}>更多</button></nav>
 <dialog ref={dialog} className="moreMenu" aria-label="所有页面" onClick={e=>{if(e.target===dialog.current)dialog.current?.close()}}>
 <div><header><strong>全部功能</strong><button onClick={()=>dialog.current?.close()}>关闭</button></header><nav>{links}</nav></div>
 </dialog></>
}
const time=(m:number)=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
const sign=(x:number)=>(x>0?'+':'')+x.toFixed(2)
function Lines({dates,lines}:{dates:string[];lines:[string,number[]][]}){
 return <EChart label={lines.map(x=>x[0]).join(' / ')} height={265} option={{
  color:['#62e5c1','#f6b651'],tooltip:{trigger:'axis',confine:true},legend:{textStyle:legendText},
  grid:{top:36,left:50,right:28,bottom:36},
  xAxis:{type:'category',boundaryGap:false,data:dates,axisLabel:axisText},
  yAxis:{type:'value',scale:true,axisLabel:axisText,splitLine},
  series:lines.map(([name,data])=>({name,data,type:'line',showSymbol:dates.length<35}))
 }}/>
}
export function Cycle(){
 const [data,set]=useState<{trend:Day[];leaders:Stock[]}|null>(null),[failed,error]=useState(false)
 useEffect(()=>{
  const ctrl=new AbortController()
  const load=async()=>{
   try{
    const r=await fetch('/api/v1/cycle',{signal:ctrl.signal})
    if(!r.ok)throw Error()
    set(await r.json());error(false)
   }catch{if(!ctrl.signal.aborted)error(true)}
  }
  void load()
  const timer=setInterval(load,60000)
  return ()=>{clearInterval(timer);ctrl.abort()}
 },[])
 const last=data?.trend[data.trend.length-1]
 return <section className="lab panel"><p className="eyebrow">MARKET CYCLE / 近 30 个采样日</p>
 <h2>市场情绪周期</h2>
 {failed&&<p role="alert">读取失败，已有数据可能过期</p>}
 {!last||!data?<p>{data?'尚无盘中采样，旧日线不参与情绪推断。':'正在读取…'}</p>:<>
 <p>{last.day} {time(last.m)} 北京时间 · {last.total} 家 · 每日取最后一次采样，盘中会变化</p>
 <div className="labstats"><div>阶段<b>{last.phase}</b></div><div>情绪分<b>{last.score}</b></div><div>较近期均分<b>{last.delta==null?'—':sign(last.delta)}</b></div><div>上涨占比<b>{last.breadth}%</b></div></div>
 <Lines dates={data.trend.map(p=>p.day)} lines={[['情绪分',data.trend.map(p=>p.score)],['上涨占比 %',data.trend.map(p=>p.breadth)]]}/>
 <details><summary>每日阶段及判定规则</summary><p>以此前 3–5 个采样日均值为基准。依次判定低于 25 为低迷，下降至少 8 分为退潮，75 分以上为高热，提升至少 8 分为回暖，55 分以上为偏强，其余为分歧。</p>
 <div className="profiles">{[...data.trend].reverse().map(p=><div key={p.day}>{p.day} · {p.phase} · {p.score}</div>)}</div></details>
 <h2>板块领涨候选</h2><p>仅统计当日向上异动，同行业至少两股触发。跟随数为首次触发后同一时段 10 分钟内首次异动的同行业股票数，仅表示先后关系。</p>
 <div className="table-scroll"><table><thead><tr>{['候选股','行业','得分','首动 / 最近','跟随数','周期（分）','活跃分钟数','峰值','分项得分'].map(s=><th key={s}>{s}</th>)}</tr></thead>
 <tbody>{data.leaders.map(s=><tr key={s.code}><td>{s.name}<small>{s.code}</small></td><td>{s.industry}</td><td className="rise">{s.score}</td><td>{time(s.first)} / {time(s.last)}</td><td>{s.following}</td><td>{s.periods.join(' · ')}</td><td>{s.times}</td><td>{s.peak}×</td><td>{s.parts.join(' + ')}</td></tr>)}</tbody></table></div>
 {!data.leaders.length&&<p>该日尚无符合条件的行业。</p>}
 <p>分项依次为启动顺序（25）、跟随数（30）、覆盖周期（20）、活跃分钟数（15）、峰值倍数（10）。分数不代表上涨概率。</p></>}
 </section>
}

export function Backtest(){
 const [result,set]=useState<Replay|null>(null),[error,fail]=useState(''),[busy,lock]=useState(false)
 async function run(e:FormEvent<HTMLFormElement>){
  e.preventDefault()
  const params=new URLSearchParams()
  new FormData(e.currentTarget).forEach((v,k)=>{if(v)params.set(k,String(v))})
  if(!params.has('code')){fail('请选择候选股或输入六位代码');return}
  lock(true);fail('');set(null)
  try{
   const res=await fetch('/api/v1/backtest?'+params)
   const body=await res.json()
   if(!res.ok)throw Error(typeof body.detail==='string'?body.detail:'请检查输入范围')
   set(body)
  }catch(e){fail(e instanceof Error?e.message:'回测失败')}finally{lock(false)}
 }
 const last=result?.curve[result.curve.length-1]
 return <section className="panel lab"><p className="eyebrow">STRATEGY LAB / 日线模拟</p><h2>单股策略回测</h2>
 <p>双均线在快线高于慢线时持仓。突破策略在收盘价超过此前慢周期最高收盘价时开仓，跌破快均线时退出。最早在下一有效开盘执行。</p>
 <form onSubmit={run} onChange={()=>{set(null);fail('')}}><fieldset disabled={busy} className="params">
 <div>股票名称或代码<StockPicker onEdit={()=>set(null)}/></div>
 <label>策略<select name="strategy"><option value="ma">双均线</option><option value="breakout">区间突破</option></select></label>
 <label>起始日（可选）<input name="start" type="date"/></label><label>结束日（可选）<input name="end" type="date"/></label>
 {([['fast','快周期',5,2,60],['slow','慢周期',20,3,250],['capital','初始资金（元）',100000,1000,100000000],['cost','单边费用（基点）',5,0,200],['slip','单边滑点（基点）',3,0,200]] as const).map(([name,label,value,min,max])=>
 <label key={name}>{label}<input name={name} type="number" min={min} max={max} required defaultValue={value}/></label>)}
 <button className="chosen">{busy?'计算中…':'运行回测'}</button></fieldset></form>
 {error&&<p role="alert">{error} · <a href="#research">进入异动研究</a></p>}
 {result&&last&&<>
 <p>{result.curve[0].day} 至 {last.day} · {result.curve.length} 条有效日线 · 期末权益 {last.equity.toLocaleString()} 元 · 未平仓 {result.holding} 股</p>
 <div className="labstats"><div>策略收益<b>{sign(last.ret)}%</b></div><div>同期持有<b>{sign(last.benchmark)}%</b></div><div>最大回撤<b>{result.drawdown}%</b></div><div>已平仓 {result.rounds} 笔 · 胜率<b>{result.win==null?'—':result.win+'%'}</b></div></div>
 <Lines dates={result.curve.map(p=>p.day)} lines={[['策略 %',result.curve.map(p=>p.ret)],['持有 %',result.curve.map(p=>p.benchmark)]]}/>
 <h3>模拟成交流水 · 跳过 {result.skipped} 次</h3>
 <div className="table-scroll"><table><thead><tr>{['信号日','成交日','方向','成交价','股数','费用','平仓盈亏'].map(s=><th key={s}>{s}</th>)}</tr></thead><tbody>
 {result.trades.map(t=><tr key={t.day}><td>{t.signal}</td><td>{t.day}</td><td>{t.side}</td><td>{t.price}</td><td>{t.qty}</td><td>{t.fee}</td><td>{t.pnl??'—'}</td></tr>)}</tbody></table></div></>}
 <p>使用未复权日线，跳过缺价及无量日。按 100 股整手、全仓、单边费率和滑点估算，1 基点为 0.01%。一字上涨跳过买入，一字下跌跳过卖出。期末按收盘估值，基准从首个可模拟开盘起算且不扣费。未处理分红送转及完整涨跌停规则。</p>
 </section>
}

export function System(){
 const [info,set]=useState({version:'',revision:''})
 useEffect(()=>{fetch('/api/v1/version').then(r=>r.json()).then(set).catch(()=>set({version:'未知',revision:'不可用'}))},[])
 const repo='https://github.com/Heaven-bo/a-share-signal-lab'
 return <section className="panel lab"><p className="eyebrow">RELEASES / NAS</p><h2>版本管理</h2>
 <p>后端版本 {info.version} · 构建提交 {info.revision.slice(0,12)}</p>
 <p><a href={repo+'/releases'}>正式版本与固定配置</a> · <a href={repo+'/actions'}>构建状态与离线包</a> · <a href={repo+'/blob/main/CHANGELOG.md'}>更新记录</a></p>
 <h3>绿联 Docker 更新与回滚</h3>
 <p>先停止项目并备份数据目录。选择目标版本，同时更换 api 和 web 的镜像标签，保留原端口、环境变量和数据挂载，再重新部署。</p>
 <p>latest 跟随正式版。旧版如果不兼容新版数据库，需恢复相应备份。</p></section>
}
