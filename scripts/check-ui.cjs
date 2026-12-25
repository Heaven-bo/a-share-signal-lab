const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME,headless:true})
 const page=await browser.newPage({hasTouch:true})
 try{
  page.setDefaultTimeout(20000)
  const errors=[]
  page.on('pageerror',e=>{console.error(page.url(),e.message);errors.push(e.message)})
  const ready=await page.request.get('http://127.0.0.1:8080/readyz')
  assert.equal(ready.status(),200)
  assert.equal((await ready.json()).status,'ready')
  await page.route('**/api/v1/symbols',route=>route.fulfill({json:[
   {code:'600183',name:'生益科技',industry:'电子'},
   {code:'600999',name:'生益样本',industry:'测试'}]}))
  await page.route('https://fonts.googleapis.com/**',route=>route.abort())
  await page.goto('http://127.0.0.1:8080/#research',{waitUntil:'domcontentloaded'})
  const box=page.getByRole('combobox',{name:'股票名称或代码'})
  await box.fill('生益')
  await page.getByRole('option',{name:/生益科技/}).waitFor()
  assert.equal(await page.getByRole('option').count(),2)
  await box.press('ArrowDown')
  await box.press('Enter')
  await page.getByText(/当前个股 · 600999/).waitFor()
  await box.fill('科技')
  await page.getByRole('option',{name:/生益科技/}).click()
  await page.getByText(/当前个股 · 600183/).waitFor()
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('button',{name:'更多'}).tap()
  await page.getByRole('link',{name:'策略回测'}).click()
  await page.getByRole('heading',{name:'单股策略回测'}).waitFor()
  await box.fill('60018')
  await page.getByRole('option',{name:/生益科技/}).click()
  const next=page.waitForRequest(r=>r.url().includes('/api/v1/backtest?'))
  await page.getByRole('button',{name:'运行回测'}).click()
  assert.equal(new URL((await next).url()).searchParams.get('code'),'600183')
  await page.getByRole('button',{name:'更多'}).tap()
  await page.getByRole('link',{name:'情绪与龙头'}).click()
  await page.getByRole('heading',{name:'市场情绪周期'}).waitFor()
  const more=page.getByRole('button',{name:'更多'})
  const navigate=async(name,heading)=>{
    await more.tap()
    await page.getByRole('dialog').getByRole('link',{name}).tap()
    await page.getByRole('heading',{name:heading}).first().waitFor()
  }
  const fits=async()=>{const dims=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);assert.ok(dims[0]<=dims[1]+1,page.url()+JSON.stringify(dims))}
  await page.route('**/api/v1/desk/heat*',r=>r.fulfill({json:{day:'2026-10-21',sampled:[0],
    items:[{name:'电子',cells:[{m:575,score:2,hits:4,covered:2,net:1000},...Array(15).fill(null)]}]}}))
  await page.route('**/api/v1/desk/chart*',r=>r.fulfill({json:Array.from({length:20},(_,i)=>({
    day:'2026-10-'+String(i+1).padStart(2,'0'),open:10,close:10.5,low:9,high:11,volume:100,hits:2,peak:3}))}))
  const hit={code:'600183',name:'生益科技',industry:'电子',price:10.2,pct:2,current:2.4,watch:true,
    m:600,last:601,active:true,up:true,move:0.6,multiple:3.5,n:8,hits:2,pos:25,net:null}
  await page.route('**/api/v1/brief',r=>r.fulfill({json:{
    day:'2026-10-21',m:602,source:'sina',total:3000,eligible:2000,breadth:66,regime:'偏强',
    counts:[1,0,1],low:[hit],early:[],risk:[{...hit,up:false,move:-1}],unknown:0,flow:[],sectors:[],
    covered:0,comparable:2000,delta:2
  }}))
  for(const width of [320,390,430]){
    await page.setViewportSize({width,height:780})
    await page.getByRole('link',{name:'市场总览'}).tap()
    await page.getByRole('button',{name:/下挫风险/}).tap()
    await page.getByText(/-1.00 pp/).waitFor()
    await page.getByRole('button',{name:/低位上冲/}).tap()
    await page.getByText('查看触发依据与资金变化').tap()
    await page.getByText('首次窗口主力净额变化 缺数据').waitFor()
    await fits()
    await page.getByRole('link',{name:/验证低位上冲/}).tap()
    await page.getByRole('heading',{name:/信号验证.*5 分钟/}).waitFor()
    await page.getByText(/指数匹配不足/).first().waitFor()
    await fits()
    await page.getByRole('link',{name:'板块热力'}).tap()
    await page.getByRole('button',{name:'电子 09:30'}).tap()
    await page.getByText(/4 家异动/).waitFor()
    await fits()
    await page.getByRole('link',{name:'条件选股'}).tap()
    await page.getByRole('button',{name:'自定义'}).tap()
    await fits()
    await navigate('个股日 K',/个股日 K/)
    await box.fill('生益科技')
    await page.getByRole('option',{name:/生益科技/}).tap()
    await page.locator('.desk canvas').first().waitFor()
    await page.getByRole('button',{name:'20 日',exact:true}).tap()
    await fits()
    await navigate('模拟账户','模拟账户')
    await page.getByText('100,000').first().waitFor()
    await fits()
    await navigate('模型研究','模型研究')
    await page.getByRole('heading',{name:'尚无研究批次'}).waitFor()
    await page.getByText('81 个因子',{exact:true}).tap()
    await page.getByRole('button',{name:'下跌风险'}).tap()
    await page.getByText(/任一收盘价/).waitFor()
    await fits()
    await navigate('数据质量','数据质量')
    await fits()
  }
  const run={id:1,day:'2025-10-08',version:'eod-1.0',mode:'replay',created:'2025-11-01T16:00',revision:'test'}
  const item={name:'生益科技',code:'600183',rank:92.8,linear:61.2,effects:[{name:'日涨跌幅',value:2.1,impact:.12}],values:[2.1],ret:null}
  await page.route('**/api/v1/lab?*',route=>route.fulfill({json:{current:run,runs:[run],busy:false,
    version:'eod-1.0',factors:['日涨跌幅'],coverage:[{name:'日涨跌幅',train:100,current:100}],
    report:{days:60,samples:600,status:'research',folds:[],auc:.55,lr:.52,positive:30},
    tracking:{days:0,matched:0,missing:0,recent:[]},items:[item]}}))
  await page.setViewportSize({width:320,height:760})
  await navigate('模型研究','模型研究')
  await box.fill('生益科技')
  await page.getByRole('option',{name:/生益科技/}).tap()
  await page.getByRole('heading',{name:'个股留档'}).waitFor()
  await page.getByText('92.8 分位').tap()
  await page.getByText('日涨跌幅 · 2.1',{exact:true}).first().waitFor()
  await fits()
  await navigate('开盘竞价','开盘竞价结果')
  await navigate('涨停梯队','涨停梯队')
  await navigate('深度分析',/模型验证/)
  await navigate('版本管理','版本管理')
  await page.getByText(/后端版本 [0-9]/).waitFor()
  await fits()
  assert.equal(await page.getByText(/页面加载失败/).count(),0)
  assert.deepEqual(errors,[])
 }catch(error){
  console.error('UI failure',page.url(),page.viewportSize(),(await page.locator('body').innerText()).slice(0,1200))
  throw error
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
