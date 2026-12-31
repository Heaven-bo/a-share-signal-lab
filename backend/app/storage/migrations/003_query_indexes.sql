CREATE INDEX IF NOT EXISTS pulse_code_period ON pulse_log(code,w,day,m,score);
CREATE INDEX IF NOT EXISTS outcome_by_code ON outcomes(code,w,h,ret);
CREATE INDEX IF NOT EXISTS outcome_by_period ON outcomes(w,h,ret);
