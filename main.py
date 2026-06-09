"""A 股实时监控告警系统 - 主入口"""

import logging
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path

import yaml

from alerter import Alerter
from fetcher import fetch_batch_quotes
from monitor import StockMonitor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

MORNING_START = dtime(9, 30)
MORNING_END = dtime(11, 30)
AFTERNOON_START = dtime(13, 0)
AFTERNOON_END = dtime(15, 0)


def is_trading_time() -> bool:
    """判断当前是否在 A 股交易时段"""
    now = datetime.now().time()
    return (MORNING_START <= now <= MORNING_END) or (
        AFTERNOON_START <= now <= AFTERNOON_END
    )


def load_config(path: str = "config.yaml") -> dict:
    config_path = Path(path)
    if not config_path.exists():
        logger.error("配置文件 %s 不存在", path)
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def main() -> None:
    config = load_config()
    stocks = config.get("stocks", [])
    if not stocks:
        logger.error("配置中未指定监控股票")
        sys.exit(1)

    poll_interval = config.get("poll_interval", 5)
    thresholds = config.get("thresholds", {})

    monitor = StockMonitor(thresholds)
    alerter = Alerter(config)

    logger.info("=== A 股实时监控系统启动 ===")
    logger.info("监控标的: %s", ", ".join(f"{s['name']}({s['code']})" for s in stocks))
    logger.info("轮询间隔: %d 秒", poll_interval)
    pullback_levels = thresholds.get("pullback_levels", [1.3, 1.5, 2.0, 2.5])
    bounce_levels = thresholds.get("bounce_levels", [1.0, 1.5, 2.0])
    logger.info("回落告警阈值: %s%%", pullback_levels)
    logger.info("反弹告警阈值: %s%%", bounce_levels)

    while True:
        if not is_trading_time():
            now = datetime.now().time()
            if now < MORNING_START:
                logger.info("未到交易时段，等待开盘...")
            elif MORNING_END < now < AFTERNOON_START:
                logger.info("午间休市，等待下午开盘...")
            elif now > AFTERNOON_END:
                logger.info("今日交易已结束，程序退出")
                break
            time.sleep(60)
            continue

        codes = [s["code"] for s in stocks]
        names = {s["code"]: s["name"] for s in stocks}

        quotes = fetch_batch_quotes(codes)

        # 打印当前价格概览
        price_parts = []
        for code in codes:
            quote = quotes.get(code)
            if quote:
                chg = (quote["current"] - quote["prev_close"]) / quote["prev_close"] * 100
                price_parts.append(f"{names[code]} {quote['current']:.2f}({chg:+.2f}%)")
        if price_parts:
            ts = datetime.now().strftime("%H:%M:%S")
            print(f"[{ts}] {' | '.join(price_parts)}", flush=True)

        for code, quote in quotes.items():
            if quote is None:
                continue
            name = names[code]
            signals = monitor.update(code, name, quote)
            for signal in signals:
                alerter.send(signal)

        time.sleep(poll_interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\n用户中断，程序退出")
