"""Bounded calls to the isolated BaoStock worker, unadjusted prices only."""

import asyncio
import json
import sys
from pathlib import Path

from .history import HistoricalQuote


def symbol(code):
    return ("sh." if code.startswith("6") else "sz.") + code


def parse_rows(code, name, exchange, industry, rows):
    output = []
    for row in rows:
        if row["code"] != symbol(code) or row["adjustflag"] != "3":
            raise ValueError("stock or adjustment mismatch")
        if row["tradestatus"] == "0":
            output.append(
                HistoricalQuote(
                    row["date"],
                    code,
                    name,
                    exchange,
                    industry,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    0,
                    None,
                    None,
                    None,
                )
            )
            continue
        if row["tradestatus"] != "1":
            raise ValueError("invalid status")
        # Primary stores lots. BaoStock reports shares and CNY.
        output.append(
            HistoricalQuote(
                row["date"],
                code,
                name,
                exchange,
                industry,
                float(row["close"]),
                float(row["pctChg"]) if row["pctChg"] else None,
                None,
                float(row["open"]),
                float(row["high"]),
                float(row["low"]),
                None,
                float(row["volume"]) / 100,
                float(row["amount"]),
                None,
                None,
            )
        )
    return output


class BaoHistory:
    def __init__(self):
        self.proc = None

    async def close(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        if proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 1)
            except TimeoutError:
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()

    async def request(self, code, start, end):
        try:
            async with asyncio.timeout(22):
                if self.proc is None or self.proc.returncode is not None:
                    self.proc = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-u",
                        str(Path(__file__).with_name("bao_worker.py")),
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                        limit=4 * 1024 * 1024,
                    )
                self.proc.stdin.write((json.dumps([code, start, end]) + "\n").encode())
                await self.proc.stdin.drain()
                line = await self.proc.stdout.readline()
                if not line:
                    raise ConnectionError("BaoStock disconnected")
                data = json.loads(line)
                if isinstance(data, dict):
                    raise ValueError("unexpected BaoStock response")
                return data
        except BaseException:
            await self.close()
            raise

    async def fetch_kline(self, code, name, exchange, industry, days, *, start_day, end_day):
        rows = await self.request(symbol(code), start_day, end_day)
        return parse_rows(code, name, exchange, industry, rows)
