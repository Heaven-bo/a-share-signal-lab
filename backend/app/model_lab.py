"""Single-worker nightly experiments and append-only forecast ledger."""
import asyncio
import json
import logging
import os
import threading
import zlib
from datetime import datetime
from statistics import mean

import numpy as np
from fastapi import APIRouter, Header, HTTPException, Query
from .database import connection
from .factors import HORIZON, LOOKBACK, MIN_UNIVERSE, NAMES, outcome, panel
from .learning import TASKS, VERSION, clean_number, samples, train
from .providers.eastmoney import CN_TZ

router = APIRouter(prefix='/api/v1/lab')
log = logging.getLogger(__name__)
lock = threading.Lock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS lab_runs(
 id INTEGER PRIMARY KEY,day TEXT,version TEXT,mode TEXT,created TEXT,revision TEXT,
 report TEXT,coverage TEXT,artifact BLOB,target TEXT,settled TEXT,UNIQUE(day,version));
CREATE TABLE IF NOT EXISTS lab_rows(
 run INTEGER,code TEXT,name TEXT,factors BLOB,ret REAL,excess REAL,worst REAL,
 PRIMARY KEY(run,code)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lab_scores(
 run INTEGER,task TEXT,code TEXT,rank REAL,linear REAL,effects TEXT,
 PRIMARY KEY(run,task,code)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS lab_rank ON lab_scores(run,task,rank DESC);
CREATE TABLE IF NOT EXISTS lab_daily(
 run INTEGER,task TEXT,total INTEGER,matched INTEGER,base REAL,top REAL,high INTEGER,
 PRIMARY KEY(run,task)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lab_status(id INTEGER PRIMARY KEY,stamp TEXT,message TEXT);
"""


def dump(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def notice(message):
    with connection() as c:
        c.execute("INSERT OR REPLACE INTO lab_status VALUES(1,?,?)",
                  (datetime.now(CN_TZ).isoformat(timespec='seconds'),message))
    return message


def save(c,p,s,reports,models,estimates,now):
    import lightgbm
    import sklearn
    day = p.days[-1]
    mode = 'live' if now.date().isoformat()==day and now.hour>=15 else 'replay'
    coverage = [dict(name=k,train=round(float(np.isfinite(s.x[:,i]).mean())*100,1),
                     current=round(float(np.isfinite(s.today[:,i]).mean())*100,1))
                for i,k in enumerate(NAMES)]
    payload = dict(features=NAMES,models=models,sklearn=sklearn.__version__,lightgbm=lightgbm.__version__,
                   start=p.days[int(s.dates.min())],lastLabel=p.days[int(s.dates.max())+HORIZON])
    artifact = zlib.compress(dump(payload).encode(),3)
    cursor = c.execute("""INSERT OR IGNORE INTO lab_runs(day,version,mode,created,revision,report,coverage,artifact)
        VALUES(?,?,?,?,?,?,?,?)""",(day,VERSION,mode,now.isoformat(timespec='seconds'),
        os.getenv('BUILD_REVISION','local'),dump(reports),dump(coverage),artifact))
    if not cursor.rowcount:
        return None
    run = cursor.lastrowid
    codes = [p.codes[j] for j in s.stocks]
    c.executemany("INSERT INTO lab_rows(run,code,name,factors) VALUES(?,?,?,?)",
                  ((run,code,p.names.get(code) or code,s.today[j].astype('<f4').tobytes())
                   for j,code in enumerate(codes)))
    for task,(ids,ranks,lr,effects) in estimates.items():
        batch = []
        for n,j in enumerate(ids):
            items = []
            if effects is not None:
                for k in np.argsort(-np.abs(effects[n]))[:3]:
                    if abs(effects[n,k])>1e-6:
                        items.append(dict(name=NAMES[k],value=clean_number(s.today[j,k]),
                                          impact=clean_number(effects[n,k])))
            batch.append((run,task,codes[j],float(ranks[n]),float(lr[n]) if lr is not None else None,dump(items)))
        c.executemany('INSERT INTO lab_scores VALUES(?,?,?,?,?,?)',batch)
    return run


def settle(days):
    """Resolve the original session, never the next available quote."""
    pos = {d:i for i,d in enumerate(days)}
    with connection() as c:
        pending = c.execute("""SELECT id,day FROM lab_runs WHERE settled IS NULL
                             AND version=? ORDER BY day""",(VERSION,)).fetchall()
    for run,day in pending:
        i = pos.get(day)
        if i is None or i+HORIZON>=len(days):
            continue
        with connection() as c:
            p = panel(c,days[i:i+HORIZON+1])
            y = outcome(p,0)
            if y is None:
                continue
            data = [(float(y[0][j]),float(y[1][j]),float(y[2][j]),run,code)
                    for j,code in enumerate(p.codes) if np.isfinite(y[0][j])]
            c.executemany("""UPDATE lab_rows SET ret=?,excess=?,worst=?
                             WHERE run=? AND code=? AND ret IS NULL""",data)
            matched,total = c.execute('SELECT count(ret),count(*) FROM lab_rows WHERE run=?',(run,)).fetchone()
            # Do not finalize a partially downloaded market.
            if total and matched>=.8*total:
                c.execute("""INSERT INTO lab_daily
                    SELECT s.run,s.task,count(*),count(b.ret),
                    avg(CASE WHEN b.ret IS NULL THEN NULL WHEN s.task='risk' THEN b.worst<=-5 ELSE b.excess>=3 END),
                    avg(CASE WHEN b.ret IS NULL OR s.rank<80 THEN NULL
                        WHEN s.task='risk' THEN b.worst<=-5 ELSE b.excess>=3 END),
                    sum(s.rank>=80 AND b.ret IS NOT NULL)
                    FROM lab_scores s JOIN lab_rows b ON b.run=s.run AND b.code=s.code
                    WHERE s.run=? AND s.task<>'odd' GROUP BY s.run,s.task""",(run,))
                c.execute("UPDATE lab_runs SET target=?,settled=? WHERE id=?",
                          (p.days[-1],datetime.now(CN_TZ).isoformat(timespec='seconds'),run))
            else:
                c.rollback()


def run_lab(now):
    today = now.date().isoformat()
    after = (now.hour,now.minute)>=(15,10)
    with connection() as c:
        days = [d for d, in c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day",(today,))
                if after or d<today]
    if not days:
        return notice('等待同步交易日历。')
    settle(days)
    with connection() as c:
        c.execute('BEGIN')
        day = c.execute("""SELECT d FROM (
             SELECT trade_date d FROM market_observations WHERE trade_date<=? AND price>0 AND volume>0
             AND substr(captured_at,12,5)>='15:00' GROUP BY trade_date HAVING count(*)>=?
             UNION ALL SELECT day d FROM bars WHERE day<=? AND close>0 AND volume>0
             GROUP BY day HAVING count(*)>=?) JOIN sessions ON sessions.day=d
             ORDER BY d DESC LIMIT 1""",(days[-1],MIN_UNIVERSE,days[-1],MIN_UNIVERSE)).fetchone()
        if not day:
            return notice('至少需要 30 只有成交的收盘行情。可在异动研究的数据管理中补齐日线。')
        day = day[0]
        if c.execute("SELECT 1 FROM lab_runs WHERE version=? AND day=?",(VERSION,day)).fetchone():
            return notice(f'{day} 已留档，本次只核对到期结果。')
        history = [d for d in days if d<=day][-(LOOKBACK+61):]
        p = panel(c,history)
        s = samples(c,p)
    if len(s.today)<MIN_UNIVERSE or len(s.x)<200 or len(np.unique(s.dates))<20:
        return notice(f'{day} 可用股票 {len(s.today)} 家，训练样本 {len(s.x)} 条，'
                      f'有效信号日 {len(np.unique(s.dates))} 天。请补齐连续日线及交易日历。')
    reports,models,estimates = train(s,p.days)
    with connection() as c:
        run = save(c,p,s,reports,models,estimates,now)
    return notice(f'{day} 研究完成，已保存 {len(s.today)} 家的因子快照。' if run else '这一天已留档。')


def worker():
    try:
        run_lab(datetime.now(CN_TZ))
    except Exception:
        log.exception('收盘模型任务失败')
        notice('运行失败，请检查 API 日志、LightGBM 依赖和磁盘空间。')
    finally:
        lock.release()


def start():
    if not lock.acquire(blocking=False):
        return False
    try:
        threading.Thread(target=worker,name='eod-research',daemon=True).start()
        return True
    except Exception:
        lock.release()
        raise


async def schedule():
    """Retry the hourly slot until the calendar and today's close are available."""
    last = None
    while True:
        try:
            now = datetime.now(CN_TZ)
            today = now.date().isoformat()
            slot = (today,now.hour)
            if now.hour>=16 and slot!=last:
                with connection() as c:
                    ready = c.execute('SELECT 1 FROM sessions WHERE day=?',(today,)).fetchone()
                    saved = c.execute('SELECT 1 FROM lab_runs WHERE day=? AND version=?',(today,VERSION)).fetchone()
                if ready and not saved and start():
                    last = slot
        except Exception:
            log.exception('模型调度异常')
        await asyncio.sleep(60)


@router.post('/run')
def trigger(x_radar:str=Header('')):
    if x_radar!='1':
        raise HTTPException(403,'缺少操作标识')
    if not start():
        raise HTTPException(409,'已有研究任务运行中')
    return {'started':True}


def tracking(c,task,version):
    """Day-balanced matched comparisons of genuinely forward observations only."""
    rows = c.execute("""SELECT r.day,d.total,d.matched,d.base,d.top,d.high
        FROM lab_runs r JOIN lab_daily d ON d.run=r.id
        WHERE r.mode='live' AND r.settled IS NOT NULL AND r.version=? AND d.task=?
        ORDER BY r.day DESC LIMIT 60""",(version,task)).fetchall()
    comparable = [r for r in rows if r[4] is not None and r[2]>=10]
    n = len(comparable)
    base = mean(r[3] for r in comparable) if n else None
    top = mean(r[4] for r in comparable) if n else None
    return dict(days=n,matched=sum(r[2] for r in comparable),high=sum(r[5] for r in comparable),
                missing=sum(r[1]-r[2] for r in rows),base=round(100*base,2) if n else None,
                top=round(100*top,2) if n else None,lift=round(100*(top-base),2) if n else None,
                recent=[dict(day=r[0],n=r[2],lift=round(100*(r[4]-r[3]),2)) for r in comparable[:10]])


@router.get('')
def dashboard(task:str=Query('early',pattern='^(early|trend|risk|odd)$'),
              run:int=Query(0,ge=0),code:str=Query('',pattern='^([0-9]{6})?$')):
    with connection() as c:
        c.execute('BEGIN')
        status = c.execute('SELECT stamp,message FROM lab_status WHERE id=1').fetchone()
        runs = [dict(r) for r in c.execute("""SELECT id,day,version,mode,target,created,revision
                     FROM lab_runs ORDER BY day DESC,id DESC LIMIT 120""")]
        result = dict(busy=lock.locked(),status=dict(status) if status else None,
                      version=VERSION,runs=runs,factors=NAMES,current=None)
        if not runs:
            return result
        cur = next((r for r in runs if r['id']==run),None) if run else runs[0]
        if cur is None:
            raise HTTPException(404,'查不到此批次')
        report,coverage = c.execute('SELECT report,coverage FROM lab_runs WHERE id=?',(cur['id'],)).fetchone()
        items = []
        sql = """SELECT s.code,b.name,s.rank,s.linear,s.effects,b.ret,b.excess,b.worst,b.factors
                FROM lab_scores s JOIN lab_rows b ON b.run=s.run AND b.code=s.code
                WHERE s.run=? AND s.task=?"""
        args = [cur['id'],task]
        if code:
            sql += ' AND s.code=?'
            args.append(code)
        for row in c.execute(sql+' ORDER BY s.rank DESC,s.code LIMIT 10',args):
            item = dict(row)
            item['effects'] = json.loads(item['effects'])
            item['values'] = [clean_number(v) for v in np.frombuffer(item.pop('factors'),dtype='<f4')]
            items.append(item)
        result.update(current=cur,report=json.loads(report)[task],coverage=json.loads(coverage),
                      items=items,tracking=tracking(c,task,cur['version']) if task in TASKS else None)
        return result


@router.get('/verified')
def verified():
    """Only show aggregate forward evidence with the corresponding validation result."""
    with connection() as c:
        c.execute('BEGIN')
        last = c.execute("""SELECT day,report FROM lab_runs WHERE version=? AND mode='live'
                          ORDER BY day DESC LIMIT 1""",(VERSION,)).fetchone()
        if not last:
            return []
        reports = json.loads(last['report'])
        visible = []
        for task in TASKS:
            info = reports[task]
            if info.get('auc',0)<=max(.5,info.get('lr',0)):
                continue
            stats = tracking(c,task,VERSION)
            if stats['days']>=20 and stats['high']>=200 and stats['lift']>0:
                visible.append(dict(task=task,day=last['day'],days=stats['days'],lift=stats['lift']))
        return visible
