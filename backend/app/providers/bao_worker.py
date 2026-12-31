"""BaoStock owns a global socket. Run this line protocol in a separate child process."""

import contextlib
import json
import socket
import sys


def rows(result):
    while result.error_code == "0" and result.next():
        yield dict(zip(result.fields, result.get_row_data(), strict=True))
    if result.error_code != "0":
        raise ConnectionError("BaoStock query failed")


def query(bs, request):
    code, start, end = request
    if not code:
        calendar = list(rows(bs.query_trade_dates(start, end)))
        if not calendar or calendar[-1]["calendar_date"] != end:
            raise ValueError("incomplete calendar")
        days = [r["calendar_date"] for r in calendar if r["is_trading_day"] == "1"]
        stocks = {
            r["code"]: r["ipoDate"] for r in rows(bs.query_stock_basic()) if r["type"] == "1" and r["ipoDate"]
        }
        return days, stocks
    fields = "code,date,open,high,low,close,pctChg,volume,amount,tradestatus,adjustflag"
    return list(
        rows(
            bs.query_history_k_data_plus(
                code, fields, start_date=start, end_date=end, frequency="d", adjustflag="3"
            )
        )
    )


def main():
    socket.setdefaulttimeout(12)
    out = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        import baostock as bs

        if bs.login().error_code != "0":
            return
        try:
            for line in sys.stdin:
                try:
                    data = query(bs, json.loads(line))
                except (KeyError, TypeError, ValueError):
                    data = {"error": "format"}
                print(json.dumps(data, separators=(",", ":")), file=out, flush=True)
        finally:
            bs.logout()


if __name__ == "__main__":
    main()
