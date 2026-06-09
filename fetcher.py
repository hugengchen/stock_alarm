"""实时行情数据拉取模块 - 使用新浪财经接口"""

import logging
import re
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

SINA_HQ_API = "https://hq.sinajs.cn/list="

_session: Optional[requests.Session] = None


def _get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"Referer": "https://finance.sina.com.cn"})
        retry = Retry(total=3, backoff_factor=0.3, status_forcelist=[500, 502, 503])
        adapter = HTTPAdapter(max_retries=retry)
        _session.mount("http://", adapter)
        _session.mount("https://", adapter)
    return _session


def _build_sina_code(code: str) -> str:
    """沪市 6 开头用 sh，深市用 sz"""
    if code.startswith("6"):
        return f"sh{code}"
    return f"sz{code}"


def fetch_batch_quotes(codes: list[str]) -> dict[str, Optional[dict]]:
    """
    批量拉取多只股票实时行情。

    返回 dict[code, quote_or_none]，每个 quote 包含:
        - current: 当前价
        - high: 当日最高
        - low: 当日最低
        - prev_close: 昨收
        - name: 股票名称
    """
    sina_codes = [_build_sina_code(c) for c in codes]
    url = SINA_HQ_API + ",".join(sina_codes)

    try:
        session = _get_session()
        resp = session.get(url, timeout=10)
        resp.raise_for_status()
        text = resp.text
    except (requests.RequestException, ValueError) as e:
        logger.warning("批量拉取行情失败: %s", e)
        global _session
        _session = None
        return {c: None for c in codes}

    results: dict[str, Optional[dict]] = {}
    for code, sina_code in zip(codes, sina_codes):
        pattern = f'var hq_str_{sina_code}="(.*)";'
        match = re.search(pattern, text)
        if not match or not match.group(1):
            logger.warning("股票 %s 无数据", code)
            results[code] = None
            continue

        fields = match.group(1).split(",")
        if len(fields) < 32:
            logger.warning("股票 %s 数据字段不足", code)
            results[code] = None
            continue

        try:
            results[code] = {
                "name": fields[0],
                "current": float(fields[3]),
                "high": float(fields[4]),
                "low": float(fields[5]),
                "prev_close": float(fields[2]),
            }
        except (ValueError, IndexError) as e:
            logger.warning("股票 %s 解析失败: %s", code, e)
            results[code] = None

    return results


def fetch_realtime_quote(code: str) -> Optional[dict]:
    """拉取单只股票实时行情（兼容旧接口）"""
    results = fetch_batch_quotes([code])
    return results.get(code)
