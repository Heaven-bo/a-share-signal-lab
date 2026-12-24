"""行业信息同步模块。

当实时行情源（如新浪）不返回行业字段时，通过东财或 AKShare 单独补充行业数据。
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .database import connection


INDUSTRY_URLS = (
    "https://push2.eastmoney.com/api/qt/clist/get",
    "https://82.push2.eastmoney.com/api/qt/clist/get",
    "https://81.push2.eastmoney.com/api/qt/clist/get",
)


def _mapping_from_dataframe(df) -> dict[str, str]:
    """从 AKShare DataFrame 中尝试几种常见列名提取 code->industry 映射。"""
    code_col = None
    for candidate in ("股票代码", "A股代码", "代码"):
        if candidate in df.columns:
            code_col = candidate
            break
    industry_col = None
    for candidate in ("行业分类名称", "行业分类", "所属行业", "行业"):
        if candidate in df.columns:
            industry_col = candidate
            break
    if not code_col or not industry_col:
        return {}

    mapping: dict[str, str] = {}
    for _, row in df.iterrows():
        code = str(row[code_col]).strip().zfill(6)
        industry = str(row[industry_col]).strip()
        if code and industry and industry not in {"nan", "None"}:
            mapping[code] = industry
    return mapping


async def fetch_industry_mapping_akshare() -> dict[str, str]:
    """在线程池中调用 AKShare 获取行业映射。"""
    try:
        import akshare as ak

        loop = asyncio.get_running_loop()
        # 优先使用深交所 A 股列表；失败再尝试巨潮资讯行业分类
        for func_name in ("stock_info_sz_name_code", "stock_industry_category_cninfo"):
            try:
                func = getattr(ak, func_name)
                if func_name == "stock_info_sz_name_code":
                    df = await loop.run_in_executor(None, func, "A股列表")
                else:
                    df = await loop.run_in_executor(None, func)
                mapping = _mapping_from_dataframe(df)
                if mapping:
                    return mapping
            except Exception:
                continue
    except Exception:
        pass
    return {}


async def fetch_industry_mapping_baostock() -> dict[str, str]:
    """在线程池中调用 BaoStock 获取行业映射。BaoStock 覆盖沪深全部 A 股。"""
    try:
        import baostock as bs

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _baostock_industry_mapping)
    except Exception:
        return {}


def _baostock_industry_mapping() -> dict[str, str]:
    import baostock as bs

    lg = bs.login()
    if lg.error_code != "0":
        return {}
    try:
        rs = bs.query_stock_industry()
        mapping: dict[str, str] = {}
        while rs.error_code == "0" and rs.next():
            row = rs.get_row_data()
            code_field = str(row[1]).strip().lower()
            # 形如 sh.600000 / sz.000001 -> 600000 / 000001
            code = code_field.split(".")[-1].zfill(6)
            industry = str(row[3]).strip()
            if code and industry:
                mapping[code] = industry
        return mapping
    finally:
        bs.logout()


async def fetch_industry_mapping() -> dict[str, str]:
    """从东财接口获取全市场代码->行业映射。"""
    params = {
        "pn": 1,
        "pz": 50000,
        "po": 1,
        "np": 1,
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": 2,
        "invt": 2,
        "fid": "f12",
        "fs": "m:0+t:6,m:0+t:13,m:0+t:80,m:1+t:2,m:1+t:23",
        "fields": "f12,f14,f100",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; AShareSignalLab/1.0)",
        "Referer": "https://quote.eastmoney.com/",
    }
    timeout = httpx.Timeout(15.0, connect=5.0)

    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        for endpoint in INDUSTRY_URLS:
            try:
                response = await client.get(endpoint, params=params)
                response.raise_for_status()
                payload = response.json()
                items = payload.get("data", {}).get("diff", [])
                if items:
                    return {
                        str(item.get("f12", "")): str(item.get("f100", "")).strip()
                        for item in items
                        if str(item.get("f12", "")) and str(item.get("f100", "")).strip()
                    }
            except Exception:
                continue
    return {}


def update_industries_in_db(mapping: dict[str, str]) -> dict[str, int]:
    """用行业映射更新 market_observations 中缺失行业的记录。"""
    if not mapping:
        return {"updated": 0, "matched": 0}

    with connection() as conn:
        before = conn.execute(
            "SELECT COUNT(*) FROM market_observations WHERE industry IS NOT NULL AND industry != ''"
        ).fetchone()[0]
        conn.executemany(
            "UPDATE market_observations SET industry = ? WHERE code = ? AND (industry IS NULL OR industry = '')",
            [(industry, code) for code, industry in mapping.items()],
        )
        after = conn.execute(
            "SELECT COUNT(*) FROM market_observations WHERE industry IS NOT NULL AND industry != ''"
        ).fetchone()[0]
        return {"updated": after - before, "matched": after}


async def sync_industries() -> dict[str, Any]:
    """对外暴露的同步入口。

    数据源优先级：
    1. BaoStock（证监会行业分类，覆盖沪深全市场，最完整）。
    2. 东财网页接口（速度快，但当被限流时为空）。
    3. AKShare 深交所列表（仅覆盖深市股票）。
    """
    mapping = await fetch_industry_mapping_baostock()
    source = "baostock"
    if not mapping:
        mapping = await fetch_industry_mapping()
        source = "eastmoney"
    if not mapping:
        mapping = await fetch_industry_mapping_akshare()
        source = "akshare"
    if not mapping:
        return {"status": "failed", "message": "无法从 BaoStock、东财或 AKShare 获取行业映射"}
    result = update_industries_in_db(mapping)
    return {
        "status": "success",
        "source": source,
        "mapping_count": len(mapping),
        "updated_rows": result["updated"],
        "matched_rows": result["matched"],
    }
