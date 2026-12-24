import {useState,useEffect,type FormEvent} from 'react'
import {StockPicker} from './StockPicker'
import {EChart,axisText,splitLine} from './echart'


const base='/api/v1/desk/'
const clock=(m:number)=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
const amount=(n:number|null)=>n==null?'—':n.toLocaleString('zh-CN',{maximumFractionDigits:2})
const pct=(n:number|null)=>n==null?'—':(n>0?'+':'')+n.toFixed(2)+'%'
const slot=(i:number)=>clock(i<8?570+i*15:780+(i-8)*15)
function useFeed<T>(path:string){
 const [value,set]=useState<T>(),[error,fail]=useState(''),[revision,bump]=useState(0)
 useEffect(()=>{
  set(undefined);fail('')
  if(!path)return
  const ctrl=new AbortController()
  async function refresh(){
   try{
    const res=await fetch(base+path,{signal:ctrl.signal})
    if(!res.ok)throw Error()
    const json=await res.json()
    if(!ctrl.signal.aborted){set(json);fail('')}
   }catch{if(!ctrl.signal.aborted)fail('暂时无法更新，已有数据可能过期')}
  }
  void refresh()
  const id=setInterval(()=>{if(!document.hidden)void refresh()},45000)
  return ()=>{clearInterval(id);ctrl.abort()}
 },[path,revision])
 const refresh=()=>bump(i=>i+1)
 return {data:value,refresh,status:error?<p role="alert">{error} <button onClick={refresh}>重试</button></p>:!value&&path?<p>读取中…</p>:null}
}
type Cell={score:number;hits:number;net:number|null;m:number;covered:number}
type Heat={day:string;sampled:number[];items:{name:string;cells:(Cell|null)[]}[]}
function MapView(){
 const [w,choose]=useState(5),[picked,pick]=useState<[string,number]>()
 const {data,status}=useFeed<Heat>('heat?w='+w)
 const cell=picked&&data?.items.find(s=>s.name===picked[0])?.cells[picked[1]]
 return <>
 <div className="labrow"><h2>板块轮动热力图</h2><nav>{[1,3,5,15,30].map(x=><button key={x} className={x===w?'chosen':''} onClick={()=>{choose(x);pick(undefined)}}>{x} 分</button>)}</nav></div>
 {status}<p>{data?.day} · 每格代表 15 分钟内最高行业异动分。颜色越亮，共振越强。点按查看峰值时刻，横滑查看更多时段。</p>
 <div className="readout" aria-live="polite">{cell&&picked?<><b>{picked[0]} · {clock(cell.m)}</b>　{cell.hits} 家异动 · {cell.score} 分 · 东财净额变化 {cell.net==null?'—':amount(cell.net/10000)+' 万'}（覆盖 {cell.covered} 家）</>:'— 未采样　· 未达共振条件　▰ 有异动'}</div>
 {data&&!!data.items.length&&<div className="heat"><div><strong>行业</strong>{Array.from({length:16},(_,i)=><span key={i}>{slot(i)}</span>)}</div>
 {data.items.map(r=><div key={r.name}><strong title={r.name}>{r.name}</strong>{r.cells.map((v,i)=>
 <button key={i} disabled={!v} aria-label={r.name+' '+slot(i)} aria-pressed={picked?.[0]===r.name&&picked?.[1]===i}
 style={v?{background:'rgba(28,196,164,'+Math.min(.86,.17+Math.log1p(v.score)*.31)+')'}:{}}
 onClick={()=>pick([r.name,i])}>{v?v.score.toFixed(1):data.sampled.includes(i)?'·':'—'}</button>)}</div>)}</div>}
 {data&&!data.items.length&&<p>当前周期暂无行业共振，至少需要同行业两只股票触发。</p>}</>
}

type Stock={code:string;name:string;industry:string;price:number;pct:number|null;turnover:number|null;streak:number;known:boolean;broken:boolean;quiet:boolean;hits:number;peak:number|null;position:number|null}
type Screen={day:string;previous:string;items:Stock[];eligible:number;promotion:number|null}
function Badge({code,name}:{code:string;name:string}){
 return <a className="badgeLink" href={'#chart/'+code}><b>{name}</b> <small>{code} ›</small></a>
}
const defaults={sector:'',low:'',high:'',position:'',turn:'',ratio:'',hits:''}
function Scanner({ladder}:{ladder:boolean}){
 const {data,status}=useFeed<Screen>('screen')
 const [mode,change]=useState(ladder?'全部封板':'低位观察')
 const [f,update]=useState(()=>{try{return {...defaults,...JSON.parse(localStorage.getItem('signal-filters')||'{}')} as typeof defaults}catch{return defaults}})
 const [notice,info]=useState(''),[limit,more]=useState(30)
 const all=data?.items||[]
 const codes=all.filter(s=>s.pct!=null&&(ladder?
 mode==='炸板'?s.broken:mode==='首板'?s.streak===1&&s.known:mode==='连板'?s.streak>=2:s.streak>0:
 (mode!=='低位观察'||s.quiet)&&(!f.sector||s.industry===f.sector)&&(!f.low||s.pct>=+f.low)&&(!f.high||s.pct<=+f.high)&&
 (!f.position||s.position!=null&&s.position<=+f.position)&&(!f.turn||s.turnover!=null&&s.turnover>=+f.turn)&&
 (!f.ratio||s.peak!=null&&s.peak>=+f.ratio)&&(!f.hits||s.hits>=+f.hits)))
 .sort((a,b)=>ladder?b.streak-a.streak||(b.pct||0)-(a.pct||0):b.hits-a.hits||(b.peak||0)-(a.peak||0))
 return <>
 <div className="labrow"><h2>{ladder?'涨停梯队':'条件选股'}</h2><span>{data?.day} · {codes.length} 家</span></div>{status}
 {ladder&&data&&<div className="labstats"><div>当前封板<b>{all.filter(s=>s.streak).length}</b></div><div>触板回落<b>{all.filter(s=>s.broken).length}</b></div><div>最高连续记录<b>{Math.max(0,...all.map(s=>s.streak))}</b></div><div>昨日封板晋级率<b>{pct(data.promotion)}</b>{data.eligible} 家可比</div></div>}
 <nav>{(ladder?['全部封板','首板','连板','炸板']:['低位观察','自定义']).map(t=><button className={t===mode?'chosen':''} key={t} onClick={()=>{change(t);more(30)}}>{t}</button>)}</nav>
 {ladder?<p>按现有涨幅阈值估算，触板回落按日内最高价判定。前一交易日 {data?.previous||'缺少日历'}，加号表示更早记录不完整，未确认为首板。</p>:<>
 <p>{mode==='低位观察'?'近 20 个交易日收盘区间位置 ≤35%，日涨幅 −2% 至 4%，5 分钟向上异动至少 2 次，另叠加下列条件。':'按 5 分钟向上异动次数和速度峰值排序。空白条件不限。'} 位置需至少 15 条收盘记录，异动按触发分钟计，不代表实际吸筹。</p>
 <div className="params"><label>行业<select value={f.sector} onChange={e=>update({...f,sector:e.target.value})}><option value="">全部行业</option>{[...new Set(all.map(s=>s.industry).filter(Boolean))].sort().map(i=><option key={i}>{i}</option>)}</select></label>
 {([['low','涨幅下限 %'],['high','涨幅上限 %'],['position','位置上限 %'],['turn','换手下限 %'],['ratio','峰值下限 ×'],['hits','触发次数下限']] as const).map(([k,label])=>
 <label key={k}>{label}<input type="number" step="any" value={f[k]} onChange={e=>{update({...f,[k]:e.target.value});info('');more(30)}}/></label>)}</div>
 <nav><button onClick={()=>{try{localStorage.setItem('signal-filters',JSON.stringify(f));info('已保存到此浏览器')}catch{info('此浏览器不支持保存')}}}>保存条件</button>
 <button onClick={()=>{update(defaults);info('')}}>清空条件</button>{notice}</nav></>}
 <div className="stockCards">{codes.slice(0,limit).map(s=><article key={s.code}><div><Badge {...s}/><span className={(s.pct||0)>=0?'rise':'fall'}>{pct(s.pct)}</span></div>
 <p>{s.industry||'暂无行业'} · {s.price} 元 · 换手 {pct(s.turnover)}</p>
 <b>{ladder?s.broken?'触板回落':s.streak+(s.known?'':'+')+' 板':'区间 '+pct(s.position)+' · '+s.hits+' 次 · '+(s.peak==null?'—':s.peak+'×')}</b></article>)}</div>
 {data&&!codes.length&&<p>暂无匹配，请检查筛选条件或历史覆盖。</p>}
 {codes.length>limit&&<button onClick={()=>more(limit+30)}>继续显示 30 家</button>}</>
}

function Auction(){
 const {data,status}=useFeed<{day:string;total:number;positive:number;items:{name:string;code:string;amount:number;gap:number;ratio:number|null;stamp:string;source:string}[]}>('opening')
 return <><h2>开盘竞价结果</h2>{status}<p>09:25–09:29 有效开盘价相对昨收的跳空幅度，按绝对跳空与近 10 次竞价成交额倍数（上限 5）排序。无同期基准时只用跳空幅度，不推算未成交委托。</p>
 {data?.day?<><h3>{data.day} · 高开 {data.positive} / {data.total} 家</h3><div className="stockCards">{data.items.map(s=>
 <article key={s.code}><div><Badge {...s}/><b className={s.gap>=0?'rise':'fall'}>{pct(s.gap)}</b></div>
 <p>成交 {amount(s.amount/10000)} 万 · {s.ratio==null?'缺少基准':s.ratio+'×'}</p>
 <small>{s.stamp.slice(11,19)} · {s.source}</small></article>)}</div></>:<p>暂无有效竞价结果。数据源未提供开盘价或成交量时不补造记录。</p>}</>
}
type Candle={day:string;open:number;close:number;high:number;low:number;volume:number;hits:number;peak:number|null}
function Chart({code}:{code:string}){
 const [days,range]=useState(60)
 const {data,status}=useFeed<Candle[]>(code?'chart?code='+code:'')
 const rows=data?.slice(-days)||[]
 return <><div className="labrow"><h2>个股日 K · {code}</h2><StockPicker initial={code} onPick={c=>{location.hash='chart/'+c}}/></div>
 {status}<nav>{[20,60,120,250].map(n=><button key={n} className={days===n?'chosen':''} onClick={()=>range(n)}>{n} 日</button>)}</nav>
 {rows.length?<><p>{rows[0].day} 至 {rows[rows.length-1].day} · 未复权 · 金点为当日有异动。点按看详情，双指缩放，拖动下方滑块切换区间。</p>
 <EChart key={days+code} label="日线和成交量" height={410} option={{
 animation:false,tooltip:{trigger:'axis',triggerOn:'click|mousemove',confine:true},
 axisPointer:{link:[{xAxisIndex:'all'}]},
 grid:[{left:50,right:14,top:24,height:220},{left:50,right:14,top:266,height:72}],
 xAxis:[0,1].map(i=>({type:'category',gridIndex:i,data:rows.map(r=>r.day),axisLabel:{...axisText,show:i===0}})),
 yAxis:[0,1].map(i=>({type:'value',gridIndex:i,scale:true,axisLabel:{...axisText,show:i===0},splitLine})),
 dataZoom:[{type:'inside',xAxisIndex:[0,1],moveOnMouseMove:false},{type:'slider',xAxisIndex:[0,1],bottom:6,height:32,textStyle:axisText}],
 series:[{name:'价格',type:'candlestick',data:rows.map(r=>[r.open,r.close,r.low,r.high]),itemStyle:{color:'#f46973',color0:'#35c99c',borderColor:'#f46973',borderColor0:'#35c99c'},
 markPoint:{symbol:'circle',symbolSize:8,itemStyle:{color:'#ffc45e'},label:{show:false},data:rows.filter(r=>r.hits).map(r=>({coord:[r.day,r.high],value:r.hits}))}},
 {name:'异动次数',type:'line',showSymbol:false,lineStyle:{opacity:0},yAxisIndex:1,xAxisIndex:1,data:rows.map(r=>r.hits)},
 {name:'成交量',type:'bar',yAxisIndex:1,xAxisIndex:1,data:rows.map(r=>({value:r.volume,itemStyle:{color:r.close>=r.open?'#e76b77':'#31bb98'}}))}]
 }}/>
 <div className="profiles">{rows.filter(r=>r.hits).reverse().slice(0,10).map(r=><div key={r.day}>{r.day} · {r.hits} 次 · 峰值 {r.peak}×</div>)}</div></>:<p>{code?'暂无完整日线，可在异动研究中补齐历史。':'输入名称或股票代码查看日线。'}</p>}</>
}
type Account={cash:number;total:number;items:{code:string;name:string;price:number;qty:number;available:number;pnl:number;day:string}[];orders:{id:number;stamp:string;code:string;side:string;qty:number;state:string;price:number|null;fee:number|null;profit:number|null}[]}
function Paper(){
 const {data,status,refresh}=useFeed<Account>('portfolio')
 const [busy,lock]=useState(false),[msg,say]=useState('')
 async function post(path:string){
  lock(true)
  try{
   const response=await fetch(base+path,{method:'POST',headers:{'X-Radar':'1'}})
   if(!response.ok){const e=await response.json();throw Error(typeof e.detail==='string'?e.detail:'请核对数量及股票代码')}
   say(path.startsWith('order')?'模拟委托已登记':'已撤单');refresh()
  }catch(e){say(String(e))}finally{lock(false)}
 }
 function submit(e:FormEvent<HTMLFormElement>){
  e.preventDefault()
  const f=new FormData(e.currentTarget)
  if(!f.get('code')){say('请选择股票');return}
  const params=new URLSearchParams()
  f.forEach((v,k)=>params.set(k,String(v)))
  if(confirm('确认模拟'+(f.get('side')==='buy'?'买入':'卖出')+' '+f.get('code')+' × '+f.get('qty')+' 股？'))void post('order?'+params)
 }
 return <><div className="labrow"><h2>模拟账户</h2><button onClick={refresh}>刷新账户</button></div>
 {status}{data&&<div className="labstats"><div>总权益<b>{amount(data.total)}</b></div><div>可用现金<b>{amount(data.cash)}</b></div><div>累计盈亏<b>{amount(data.total-100000)}</b></div><div>持仓数<b>{data.items.length}</b></div></div>}
 <p>全 NAS 共享 · 起始 10 万元 · 仅本地模拟。下一次有效报价撮合，买入当日不可卖，单边费率 0.05%、滑点 0.03%。涨停不买、跌停不卖，未成交委托保留至撮合或撤销。未模拟分红、盘口深度或逐笔排队。</p>
 <form onSubmit={submit}><fieldset className="params" disabled={busy}><div>股票名称或代码<StockPicker/></div>
 <label>方向<select name="side"><option value="buy">模拟买入</option><option value="sell">模拟卖出</option></select></label>
 <label>股数<input type="number" name="qty" min="100" max="100000" step="100" defaultValue="100" required/></label>
 <button className="chosen">提交模拟委托</button></fieldset></form>
 <p role="status">{msg}</p><h3>持仓</h3><div className="stockCards">{data?.items.map(s=><article key={s.code}><div><Badge {...s}/><span>{amount(s.pnl)} 元</span></div><p>{s.qty} 股 · 可卖 {s.available} 股 · 估值价 {s.price}</p><small>{s.day}</small></article>)}</div>
 {!data?.items.length&&<p>当前无持仓</p>}<h3>近期委托</h3>
 {data?.orders.map(o=><div className="logrow" key={o.id}><div><b>{o.code} · {o.side==='buy'?'买':'卖'} {o.qty} 股 · {o.state}</b><p>{o.stamp.slice(0,19).replace('T',' ')} · 成交价 {o.price??'—'} · 费 {amount(o.fee)} · 已实现 {amount(o.profit)}</p></div>
 {o.state==='待撮合'&&<button disabled={busy} onClick={()=>post('cancel?id='+o.id)}>撤销</button>}</div>)}</>
}
type Health={day:string;stamp:string|null;total:number;missing:number;unknown:number;baseline:number;size:number;age:number;calendar:string;slots:number;gaps:number[];stale:boolean;runs:{status:string;started_at:string;source:string;stock_count:number}[]}
function Quality(){
 const {data:d,status,refresh}=useFeed<Health>('quality')
 return <><div className="labrow"><h2>数据质量</h2><button onClick={refresh}>重新检查</button></div>{status}{d&&<>
 <p className="readout">{d.stale?'盘中快照已超过三分钟或缺失':d.stamp?'最新快照 '+d.stamp.slice(0,19).replace('T',' '):'尚未采集'} · 北京时间</p>
 <div className="labstats"><div>最近样本数<b>{d.total}</b>近 50 次成功峰值 {d.baseline??'—'}</div><div>无有效价格<b>{d.missing??'—'}</b>行业缺失 {d.unknown??'—'}</div><div>分钟归档<b>{d.slots} 条</b>时段缺口 {d.gaps.length}</div><div>主库占用<b>{d.size} MB</b>不含 WAL</div></div>
 <p>交易日历截至 {d.calendar||'未同步'} · 仅统计开盘至最后一次归档间缺口，午休除外。</p>
 {!!d.gaps.length&&<details><summary>查看缺失分钟</summary><p>{d.gaps.map(clock).join(' · ')}</p></details>}
 <h3>最近采集 · 失败 {d.runs.filter(s=>s.status==='failed').length} 次</h3>
 {d.runs.map((r,i)=><div className="logrow" key={i}><small>{r.started_at.slice(5,19).replace('T',' ')} · {r.source}</small><b className={r.status==='failed'?'rise':''}>{r.status} · {r.stock_count}</b></div>)}</>}</>
}
export default function Desk({page}:{page:string}){
 const [name,code]=page.split('/')
 return <section className="panel lab desk"><p className="eyebrow">SIGNAL LAB / 主板研究</p>
 {name==='chart'?<Chart code={code||''}/>:name==='heat'?<MapView/>:name==='opening'?<Auction/>:name==='paper'?<Paper/>:name==='quality'?<Quality/>:<Scanner key={name} ladder={name==='ladder'}/>}</section>
}
