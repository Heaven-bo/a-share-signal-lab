CREATE INDEX IF NOT EXISTS lab_runs_history ON lab_runs(version,mode,day);
CREATE INDEX IF NOT EXISTS paper_by_day ON paper(day,code);
