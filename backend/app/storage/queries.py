def query(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]
