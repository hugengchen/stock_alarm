from dataclasses import dataclass, field


@dataclass
class StockConfig:
    code: str
    name: str


@dataclass
class StockState:
    code: str
    name: str
    day_high: float = 0.0
    day_low: float = float("inf")
    current: float = 0.0
    prev_close: float = 0.0
    high_alerted: bool = False
    low_alerted: bool = False
    pullback_alerted_level: float = 0.0
    bounce_alerted_level: float = 0.0
    bounce_tracking: bool = False  # 只有刷新新低后才开始追踪反弹
    last_high_for_pullback: float = 0.0
    limit_up_price: float = 0.0  # 涨停价
    was_at_limit: bool = False  # 是否曾触及涨停
    limit_break_alerted_level: float = 0.0  # 炸板回落已通知级别

    def reset_for_new_high(self) -> None:
        """当价格刷新新高时重置回落告警状态"""
        self.high_alerted = False
        self.pullback_alerted_level = 0.0

    def reset_for_new_low(self) -> None:
        """当价格刷新新低时重置反弹告警状态"""
        self.low_alerted = False
        self.bounce_alerted_level = 0.0
        self.bounce_tracking = True


@dataclass
class Signal:
    stock_code: str
    stock_name: str
    signal_type: str  # "new_high", "new_low", "pullback_warning", "pullback_alert", "bounce"
    current_price: float
    reference_price: float  # 参考价格(最高/最低)
    deviation_pct: float  # 偏离百分比
    message: str = field(default="")
