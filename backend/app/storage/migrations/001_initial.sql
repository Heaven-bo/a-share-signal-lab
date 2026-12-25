CREATE TABLE IF NOT EXISTS market_observations (
    trade_date TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    exchange TEXT NOT NULL,
    industry TEXT,
    price REAL,
    pct_change REAL,
    change_amount REAL,
    open_price REAL,
    high_price REAL,
    low_price REAL,
    previous_close REAL,
    volume REAL,
    amount REAL,
    turnover_rate REAL,
    amplitude REAL,
    total_cap REAL,
    circulating_cap REAL,
    captured_at TEXT NOT NULL,
    PRIMARY KEY (trade_date, code)
);

CREATE TABLE IF NOT EXISTS daily_signals (
    trade_date TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    industry TEXT,
    is_gt5 INTEGER NOT NULL,
    is_limit_up INTEGER NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    latest_price REAL,
    latest_pct_change REAL,
    highest_pct_change REAL,
    latest_amount REAL,
    PRIMARY KEY (trade_date, code)
);

CREATE TABLE IF NOT EXISTS refresh_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL,
    stock_count INTEGER DEFAULT 0,
    signal_count INTEGER DEFAULT 0,
    source TEXT NOT NULL,
    message TEXT
);

CREATE TABLE IF NOT EXISTS minutes (
    day TEXT NOT NULL, m INTEGER NOT NULL, code TEXT NOT NULL,
    sec INTEGER NOT NULL, pct REAL NOT NULL, amount REAL NOT NULL,
    net REAL, source TEXT NOT NULL, PRIMARY KEY(day,m,code)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_observations_code_date
    ON market_observations(code,trade_date);
CREATE INDEX IF NOT EXISTS idx_observations_date
    ON market_observations(trade_date);
CREATE INDEX IF NOT EXISTS idx_signals_date
    ON daily_signals(trade_date);
CREATE INDEX IF NOT EXISTS idx_signals_code
    ON daily_signals(code);

CREATE TABLE IF NOT EXISTS benchmark(day TEXT PRIMARY KEY,open REAL,close REAL);
CREATE TABLE IF NOT EXISTS constituents(day TEXT,code TEXT,industry TEXT,prev REAL,
 PRIMARY KEY(day,code)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS archive(day TEXT,m INTEGER,data BLOB,PRIMARY KEY(day,m)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS archive_slot ON archive(m,day);
CREATE TABLE IF NOT EXISTS pulse_log(day TEXT,m INTEGER,w INTEGER,code TEXT,name TEXT,
 industry TEXT,price REAL,move REAL,multiple REAL,score REAL,n INTEGER,net REAL,
 PRIMARY KEY(day,m,w,code)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS pulse_period ON pulse_log(w,day,m,score);
CREATE INDEX IF NOT EXISTS pulse_stock ON pulse_log(code,day,m);
CREATE TABLE IF NOT EXISTS rotations(day TEXT,m INTEGER,w INTEGER,industry TEXT,
 hits INTEGER,eligible INTEGER,score REAL,net REAL,covered INTEGER,
 PRIMARY KEY(day,w,m,industry)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mood(day TEXT,m INTEGER,score REAL,breadth REAL,strong REAL,
 total INTEGER,source TEXT,eligible TEXT,PRIMARY KEY(day,m)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS favorites(code TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS alerts(day TEXT,code TEXT,m INTEGER,state TEXT,PRIMARY KEY(day,code));
CREATE TABLE IF NOT EXISTS bars(code TEXT,day TEXT,open REAL,high REAL,low REAL,close REAL,
 pct REAL,volume REAL,amount REAL,PRIMARY KEY(code,day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS history_queue(code TEXT PRIMARY KEY,years INTEGER,state TEXT,rows INTEGER);
CREATE TABLE IF NOT EXISTS history_state(id INTEGER PRIMARY KEY,active INTEGER);
CREATE TABLE IF NOT EXISTS outcomes(day TEXT,code TEXT,w INTEGER,h INTEGER,ret REAL,
 PRIMARY KEY(day,code,w,h)) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS opening(day TEXT,code TEXT,name TEXT,industry TEXT,
    gap REAL,amount REAL,stamp TEXT,source TEXT,PRIMARY KEY(day,code)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS paper(id INTEGER PRIMARY KEY,day TEXT,code TEXT,
    side TEXT,qty INTEGER,price REAL,fee REAL,profit REAL,state TEXT,stamp TEXT);
CREATE INDEX IF NOT EXISTS paper_pending ON paper(state,day);
CREATE INDEX IF NOT EXISTS opening_code_day ON opening(code,day);
CREATE INDEX IF NOT EXISTS bars_date ON bars(day,code);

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
