import {useEffect,useState} from 'react'
import './evidence.css'

type Hit={name:string;code:string;industry:string;m:number;last:number;price:number;up:boolean;move:number;multiple:number;n:number;net:number|null;pos:number|null;pct:number|null;current:number|null;watch:boolean;active:boolean;high:boolean;hits:number}
type Briefing={day:string|null;m:number;source:string;total:number;eligible:number;breadth:number;delta:number|null;regime:string;counts:number[];unknown:number;low:Hit[];early:Hit[];risk:Hit[];covered:number;comparable:number
 sectors:{industry:string;up:number;down:number}[]
 flow:{industry:string;net:number;covered:number;total:number;positive:number}[]}
type Stats={n:number;days:number;mean:number|null;prior:number|null;recent:number|null}
type StudyData={sampleDays:number;noCalendar:number;benchmark:string|null
 results:{h:number;pending:number;limit:number;missing:number;raw:Stats;positive:Stats;adverse:Stats;index:Stats;sector:Stats}[]
 examples:{day:string;m:number;code:string;name:string;entry:string;target:string;open:number;close:number;ret:number}[]}
const time=(m:number)=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
const pct=(v:number|null,unit='%')=>v==null?'—':(v>0?'+':'')+v.toFixed(2)+unit
const money=(v:number|null)=>v==null?'缺数据':Math.abs(v)>=1e8?pct(v/1e8,' 亿'):pct(v/1e4,' 万')
function useData<T>(url:string,refresh:number){
 const [data,set]=useState<T|null>(null),[failed,fail]=useState(false),[rev,retry]=useState(0)
 useEffect(()=>{
  const ctrl=new AbortController()
  set(null);fail(false)
  let timer:number
  async function load(){
   try{
    const res=await fetch(url,{signal:ctrl.signal})
    if(!res.ok)throw Error()
    const result=await res.json()
    if(!ctrl.signal.aborted){set(result);fail(false)}
   }catch{if(!ctrl.signal.aborted)fail(true)}
   if(refresh&&!ctrl.signal.aborted)timer=window.setTimeout(load,refresh)
  }
  void load()
  return ()=>{ctrl.abort();clearTimeout(timer)}
 },[url,refresh,rev])
 return {data,error:failed?<p role="alert">读取失败，已有快照可能过期。 <button onClick={()=>retry(x=>x+1)}>重试</button></p>:null}
}

const lists=['low','early','risk'] as const
const labels=['低位上冲','其他早期上冲','下挫风险']
export function Brief(){
 const {data:d,error}=useData<Briefing>('/api/v1/brief',30000)
 const [selected,choose]=useState<number|null>(null)
 if(!d?.day)return <section className="panel lab"><h2>盘中简报</h2>{error||<p>{d?'等待连续分钟行情。日线可以补齐价格区间，无法还原盘中异动。':'读取最近采样…'}</p>}<a href="#quality">查看数据质量</a></section>
 const first=d.counts.findIndex(n=>n>0)
 const i=selected??Math.max(first,0)
 const rows=d[lists[i]]
 const stamp=d.day+' '+time(d.m)
 const stale=Date.now()-Date.parse(d.day+'T'+time(d.m)+':00+08:00')>180000
 return <section className="panel lab brief">
 {error}
 <div className="labrow"><p className="eyebrow">{stale?'历史快照':'最近采样'} · {stamp} 北京时间 · {d.source==='sina'?'新浪':'东财'}</p><a href="#quality">采集质量 ↗</a></div>
 <h2>主板{d.regime} · {d.breadth}% 的股票上涨</h2>
 <p>{d.delta==null?'缺少同源 15 分钟对照':'较 15 分钟前 '+pct(d.delta,' 个百分点')} · {d.total} 家采样，{d.eligible} 家可判断 5 分钟异动</p>
 <div className="briefGrid"><div>
 <nav className="focusTabs" aria-label="异动分组">{labels.map((label,j)=><button key={label} aria-pressed={i===j} className={i===j?'chosen':''} onClick={()=>choose(j)}>{label}<b>{d.counts[j]}</b></button>)}</nav>
 <p>{i===2?'最近 15 分钟下挫，或自选股、高位股当日发生过下挫。':'首次向上触发时日涨跌幅在 −2% 至 4% 之间，不含 4%。'}{i===0?' 触发价处于过去 20 日收盘区间的 35% 及以下。':i===1?' 其中 '+d.unknown+' 家位置未知。':''}</p>
 {rows.map(x=><article className="briefHit" key={x.code}>
 <div className="labrow"><a href={'#research/'+x.code}>{x.watch?'★ ':''}{x.name} <small>{x.code}</small></a>
 <strong className={x.up?'rise':'fall'}>{pct(x.move,' pp')} · {x.multiple}×</strong></div>
 <div>{x.industry||'行业未知'} · {time(x.m)} 首动 {x.price} 元（{pct(x.pct)}） · 最新 {pct(x.current)}</div>
 <div>{x.high?'高位 · ':''}区间位置 {x.pos==null?'未知':x.pos+'%'} · {x.active?'近 15 分钟活跃':'已降温'} · 最近 {time(x.last)}</div>
 <details><summary>查看触发依据与资金变化</summary>
 <p>首次 5 分钟成交速度为{x.n>=5?'此前 '+x.n+' 日同期':'此前日内'}中位数的 {x.multiple} 倍，涨跌幅变化 {pct(x.move,' 个百分点')}。同向共 {x.hits} 个触发分钟，窗口可能重叠。首次窗口主力净额变化 {money(x.net)}。</p>
 <a href={'#chart/'+x.code}>查看日 K ↗</a></details>
 </article>)}
 {!rows.length&&<p>{d.eligible?'此组暂无符合条件的记录。':'可比分钟样本不足，等待连续采集。'}</p>}
 <div className="labrow"><small>最多 5 家 · 自选优先，再按最近触发排序</small><a href={'#study/'+['low','early','down'][i]}>验证{['低位上冲','全部早期上冲','全部下挫'][i]} →</a></div>
 </div><aside>
 <h3>行业异动 <small>近 15 分钟</small></h3>
 {d.sectors.map(s=><div className="labrow" key={s.industry}><strong>{s.industry}</strong><span>上冲 {s.up} 家 · 下挫 {s.down} 家</span></div>)}
 {!d.sectors.length&&<p>尚无两股同向触发的行业。</p>}
 <h3>主力净额变化 <small>近 5 分钟</small></h3>
 <p>同源连续报价中净额覆盖 {d.covered} / {d.comparable} 家</p>
 {d.flow.map(s=><div className="flowItem" key={s.industry}><div className="labrow"><strong>{s.industry}</strong><b className={s.net>0?'rise':s.net<0?'fall':''}>{money(s.net)}</b></div>
 <small>覆盖 {s.covered} / {s.total} 家，其中 {s.positive} 家为正</small></div>)}
 {!d.flow.length&&<p>{d.covered?'暂无覆盖达标的行业。':'当前窗口没有可用的主力净额数据。'}</p>}
 <details><summary>口径与局限</summary><p>上涨占比 ≥60% 为偏强，≤40% 为偏弱。5 分钟成交速度至少翻倍且涨跌幅变化达到 0.2 个百分点才记录。区间位置要求前 20 个交易日至少 15 个有效收盘，可超出 0–100%。高位从 80% 起。行业同向异动按股票去重，双向触发分列。净额取行情源累计值之差，行业覆盖至少 3 家且不少于一半，按变化绝对值列前 4。净额无法确认具体机构或持仓变化。</p></details>
 </aside></div></section>
}

const kinds={early:'早期上冲',low:'低位上冲',up:'全部上冲',down:'全部下挫',high:'高位下挫'}
export function Study({w,code,initial}:{w:number;code:string;initial:string}){
 const [kind,select]=useState(initial||'early'),[phase,set]=useState('')
 const {data,error}=useData<StudyData>('/api/v1/study?'+new URLSearchParams({w:String(w),code,kind,phase}),0)
 return <div className="study"><h3>信号验证 · {code||'全市场'} · {w} 分钟</h3>
 <nav>{Object.entries(kinds).map(([k,title])=><button key={k} className={k===kind?'chosen':''} onClick={()=>select(k)}>{title}</button>)}</nav>
 <div className="labrow"><label>触发时的市场 <select value={phase} onChange={e=>set(e.target.value)}><option value="">全部</option>{['偏强','分化','偏弱','未知'].map(x=><option key={x}>{x}</option>)}</select></label></div>
 <p>按股票、交易日、周期和方向只计首次。统一从次日开盘观察到指定日收盘。先在每天内取平均，再按信号日等权汇总。T+1 仅作日内观察。</p>
 {error||(!data?<p>正在核对交易日、开收盘价和对照组…</p>:<>
 <p>最近 {data.sampleDays} 个采样日 · {data.noCalendar} 日缺日历 · 上证指数截至 {data.benchmark||'待同步'}</p>
 <div className="studyCards">{data.results.map(r=><article key={r.h}>
 <strong>T+{r.h} · {r.raw.days} 日 / {r.raw.n} 条</strong>
 <b>{pct(r.raw.mean)}</b>
 <div>上涨占比 {r.positive.mean==null?'—':r.positive.mean+'%'}</div>
 <div>平均最大浮亏 {pct(r.adverse.mean)}（{r.adverse.n} 条）</div>
 <div>较上证 {pct(r.index.mean,' pp')}（{r.index.n} 条）</div>
 <div>较同行 {pct(r.sector.mean,' pp')}（{r.sector.n} 条）</div>
 <p>{r.index.days<20?'指数匹配不足 20 日，暂不比较趋势':'较上证前 10 日 → 近 10 日 '+pct(r.index.prior,' pp')+' → '+pct(r.index.recent,' pp')}</p>
 <small>待到期 {r.pending} · 缺价 {r.missing} · 极端开盘 {r.limit}</small>
 </article>)}</div>
 <details><summary>核对 T+3 样本和计算规则</summary>
 <p>早期上冲要求首动日涨跌幅在 [−2%, 4%)，其中区间位置 ≤35% 为低位。下挫位置 ≥80% 为高位。上涨占比 ≥60% 为偏强，≤40% 为偏弱。上证和同行均使用相同起止时间，同行按当日保存的行业排除自身，至少 3 家。没有同期成分就留空。最大浮亏按区间内最低收盘相对次日开盘计算，最低为盈利时记 0，缺中间收盘则该项跳过。pp 为百分点。</p>
 <p>仅使用有成交的未复权日线或收盘快照，次日开盘相对信号日收盘绝对变化 ≥9.97%（ST ≥4.97%）剔除。停牌不顺延。未扣费用，除权、缺失和成交限制会影响结果。</p>
 {data.examples.map(x=><p key={x.day+x.code}><a href={'#chart/'+x.code}>{x.name}</a> · {x.day} {time(x.m)} · {x.entry} 开 {x.open} → {x.target} 收 {x.close} · {pct(x.ret)}</p>)}
 {!data.examples.length&&<p>暂无完整样本。</p>}</details>
 </>)}</div>
}

type Profile={days:number;records:{day:string;m:number;industry:string;multiple:number;before:number;same:number;after:number}[]}
export function StockProfile({code,w}:{code:string;w:number}){
 const {data,error}=useData<Profile>('/api/v1/profile?code='+code+'&w='+w,0)
 if(!data)return error||<p>读取历史首动…</p>
 const rows=data.records
 const first=rows.filter(r=>!r.before&&!r.same)
 return <div className="study">
 <h3>这只股票通常先动吗？</h3>
 <p>最近采样日之前的 {data.days} 个采样日中，有 {rows.length} 天可比较。{rows.length>0&&'其中 '+first.length+' 天独自率先上冲，随后 10 分钟内有同行首次上冲的为 '+first.filter(r=>r.after>0).length+' 天。'}仅描述先后顺序。</p>
 <details><summary>按日查看同行先后</summary>
 <p>按同一行业、同一周期的每日首次向上异动统计。要求首动后连续采样 10 分钟，不跨午休。缺行业或采集不完整时跳过。</p>
 {rows.map(r=><p key={r.day}>{r.day} {time(r.m)} · {r.multiple}× · {r.industry} · 此前 {r.before} 家 / 同时 {r.same} 家 / 随后 10 分钟 {r.after} 家</p>)}</details>
 </div>
}
