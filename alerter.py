"""告警通知模块：终端输出 + Server酱微信推送"""

import logging
from datetime import datetime

import requests

from models import Signal

logger = logging.getLogger(__name__)

SIGNAL_ICONS = {
    "new_high": "📈",
    "new_low": "📉",
    "pullback_alert": "🚨",
    "bounce": "🔄",
    "limit_break": "💥",
}

SIGNAL_LABELS = {
    "new_high": "新高",
    "new_low": "新低",
    "pullback_alert": "回落",
    "bounce": "反弹",
    "limit_break": "炸板",
}


def alert_terminal(signal: Signal) -> None:
    """终端彩色输出告警"""
    icon = SIGNAL_ICONS.get(signal.signal_type, "📢")
    label = SIGNAL_LABELS.get(signal.signal_type, signal.signal_type)
    ts = datetime.now().strftime("%H:%M:%S")

    color = "\033[0m"
    if signal.signal_type in ("pullback_alert", "new_low", "limit_break"):
        color = "\033[91m"  # 红色
    elif signal.signal_type in ("new_high", "bounce"):
        color = "\033[92m"  # 绿色

    reset = "\033[0m"
    print(
        f"{color}[{ts}] {icon} [{label}] "
        f"{signal.stock_name}({signal.stock_code}) "
        f"{signal.message}{reset}",
        flush=True,
    )


def alert_serverchan(signal: Signal, key: str) -> None:
    """通过 Server酱 推送微信通知"""
    label = SIGNAL_LABELS.get(signal.signal_type, signal.signal_type)
    title = f"[{label}] {signal.stock_name}({signal.stock_code})"
    desp = (
        f"**{signal.message}**\n\n"
        f"- 当前价: {signal.current_price:.2f}\n"
        f"- 参考价: {signal.reference_price:.2f}\n"
        f"- 偏离: {signal.deviation_pct:.2f}%\n"
        f"- 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    )

    url = f"https://sctapi.ftqq.com/{key}.send"
    try:
        resp = requests.post(url, data={"title": title, "desp": desp}, timeout=10)
        if resp.status_code == 200:
            logger.info("Server酱推送成功: %s", title)
        else:
            logger.warning("Server酱推送失败 status=%d", resp.status_code)
    except requests.RequestException as e:
        logger.warning("Server酱推送异常: %s", e)


class Alerter:
    def __init__(self, config: dict):
        alerts_cfg = config.get("alerts", {})
        self.terminal_enabled = alerts_cfg.get("terminal", True)
        sc_cfg = alerts_cfg.get("serverchan", {})
        self.serverchan_enabled = sc_cfg.get("enabled", False)
        self.serverchan_key = sc_cfg.get("key", "")

    def send(self, signal: Signal) -> None:
        if self.terminal_enabled:
            alert_terminal(signal)

        if self.serverchan_enabled and self.serverchan_key:
            alert_serverchan(signal, self.serverchan_key)
