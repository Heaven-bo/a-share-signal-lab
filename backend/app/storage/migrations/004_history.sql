-- Side tables keep the original queue, control row and bars intact on upgrade.
CREATE TABLE IF NOT EXISTS history_detail(
 code TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0, ready INTEGER NOT NULL DEFAULT 0,
 source TEXT, reason TEXT, checked INTEGER, expected INTEGER, first_gap TEXT, asof TEXT);
CREATE TABLE IF NOT EXISTS history_source(
 name TEXT PRIMARY KEY, streak INTEGER DEFAULT 0, cooldown INTEGER DEFAULT 0,
 delay REAL DEFAULT 2, last_error TEXT, changed INTEGER);
CREATE TABLE IF NOT EXISTS history_run(
 id INTEGER PRIMARY KEY, started INTEGER, current TEXT, source TEXT, next_at INTEGER DEFAULT 0,
 metadata_day TEXT, metadata_note TEXT);
CREATE TABLE IF NOT EXISTS history_ipo(code TEXT PRIMARY KEY, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS history_halt(code TEXT, day TEXT, PRIMARY KEY(code,day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS history_events(
 id INTEGER PRIMARY KEY, stamp INTEGER, code TEXT, source TEXT, attempt INTEGER, reason TEXT);
CREATE INDEX IF NOT EXISTS history_pending ON history_queue(state,code);
INSERT OR IGNORE INTO history_run(id) VALUES(1);
INSERT OR IGNORE INTO history_source(name) VALUES('eastmoney'),('baostock');
-- Previously 'done' meant at least one bar. Require a coverage check before certifying it.
INSERT OR IGNORE INTO history_detail(code,reason)
 SELECT code,'旧版记录，待核验' FROM history_queue WHERE state='done';
UPDATE history_queue SET state='partial' WHERE state='done' AND code IN
 (SELECT code FROM history_detail WHERE checked IS NULL AND reason='旧版记录，待核验');
