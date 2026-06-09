"""核心监控逻辑：状态追踪与信号检测"""

import logging

from models import Signal, StockState

logger = logging.getLogger(__name__)


class StockMonitor:
    def __init__(self, thresholds: dict):
        self.pullback_levels: list[float] = sorted(
            thresholds.get("pullback_levels", [1.3, 1.5, 2.0, 2.5])
        )
        self.bounce_levels: list[float] = sorted(
            thresholds.get("bounce_levels", [1.0, 1.5, 2.0])
        )
        self.limit_break_levels: list[float] = sorted(
            thresholds.get("limit_break_levels", [0.5, 1.0])
        )
        self.states: dict[str, StockState] = {}

    def get_or_create_state(self, code: str, name: str) -> tuple[StockState, bool]:
        """返回 (state, is_new)"""
        is_new = code not in self.states
        if is_new:
            self.states[code] = StockState(code=code, name=name)
        return self.states[code], is_new

    def update(self, code: str, name: str, quote: dict) -> list[Signal]:
        """
        用最新行情更新状态并检测信号。

        参数:
            code: 股票代码
            name: 股票名称
            quote: fetcher 返回的行情字典

        返回:
            触发的 Signal 列表
        """
        state, is_new = self.get_or_create_state(code, name)
        signals: list[Signal] = []

        current = quote["current"]
        high = quote["high"]
        low = quote["low"]
        prev_close = quote["prev_close"]

        state.current = current
        state.prev_close = prev_close

        if is_new:
            state.day_high = high
            state.day_low = low
            state.last_high_for_pullback = high
            state.limit_up_price = round(prev_close * 1.1, 2)
            if high >= state.limit_up_price - 0.01:
                state.was_at_limit = True
            return signals

        # 计算涨停价（首次设置后不变）
        if state.limit_up_price == 0.0:
            state.limit_up_price = round(prev_close * 1.1, 2)

        # 检测是否触及涨停（容差 1 分钱）
        if high >= state.limit_up_price - 0.01:
            state.was_at_limit = True

        # 检测日内新高
        new_high_signal = self._check_new_high(state, high)
        if new_high_signal:
            signals.append(new_high_signal)

        # 检测日内新低
        new_low_signal = self._check_new_low(state, low)
        if new_low_signal:
            signals.append(new_low_signal)

        # 检测冲高回落
        pullback_signals = self._check_pullback(state)
        signals.extend(pullback_signals)

        # 检测触底反弹
        bounce_signals = self._check_bounce(state)
        signals.extend(bounce_signals)

        # 检测炸板
        limit_break_signals = self._check_limit_break(state)
        signals.extend(limit_break_signals)

        return signals

    def _check_new_high(self, state: StockState, high: float) -> Signal | None:
        if state.day_high == 0.0 or high > state.day_high:
            old_high = state.day_high
            state.day_high = high
            state.last_high_for_pullback = high
            state.reset_for_new_high()

            if old_high > 0.0:
                pct = (high - state.prev_close) / state.prev_close * 100
                return Signal(
                    stock_code=state.code,
                    stock_name=state.name,
                    signal_type="new_high",
                    current_price=state.current,
                    reference_price=high,
                    deviation_pct=pct,
                    message=f"刷新日内新高 {high:.2f}，涨幅 {pct:.2f}%",
                )
        return None

    def _check_new_low(self, state: StockState, low: float) -> Signal | None:
        if state.day_low == float("inf") or low < state.day_low:
            old_low = state.day_low
            state.day_low = low
            state.reset_for_new_low()

            if old_low != float("inf"):
                pct = (low - state.prev_close) / state.prev_close * 100
                return Signal(
                    stock_code=state.code,
                    stock_name=state.name,
                    signal_type="new_low",
                    current_price=state.current,
                    reference_price=low,
                    deviation_pct=pct,
                    message=f"刷新日内新低 {low:.2f}，跌幅 {pct:.2f}%",
                )
        return None

    def _check_pullback(self, state: StockState) -> list[Signal]:
        signals: list[Signal] = []
        if state.day_high <= 0:
            return signals

        drop_pct = (state.day_high - state.current) / state.day_high * 100

        for level in self.pullback_levels:
            if drop_pct >= level and state.pullback_alerted_level < level:
                state.pullback_alerted_level = level
                label = "预警" if level == self.pullback_levels[0] else "告警"
                signals.append(Signal(
                    stock_code=state.code,
                    stock_name=state.name,
                    signal_type="pullback_alert",
                    current_price=state.current,
                    reference_price=state.day_high,
                    deviation_pct=drop_pct,
                    message=(
                        f"冲高回落{label}({level}%)! 当前 "
                        f"{state.current:.2f}，"
                        f"低于日最高 {state.day_high:.2f}"
                        f" 达 {drop_pct:.2f}%"
                    ),
                ))

        return signals

    def _check_bounce(self, state: StockState) -> list[Signal]:
        signals: list[Signal] = []
        if not state.bounce_tracking:
            return signals
        if state.day_low == float("inf") or state.day_low <= 0:
            return signals

        bounce_pct = (state.current - state.day_low) / state.day_low * 100

        for level in self.bounce_levels:
            if bounce_pct >= level and state.bounce_alerted_level < level:
                state.bounce_alerted_level = level
                label = "预警" if level == self.bounce_levels[0] else "告警"
                signals.append(Signal(
                    stock_code=state.code,
                    stock_name=state.name,
                    signal_type="bounce",
                    current_price=state.current,
                    reference_price=state.day_low,
                    deviation_pct=bounce_pct,
                    message=(
                        f"触底反弹{label}({level}%)! 当前 "
                        f"{state.current:.2f}，"
                        f"从日最低 {state.day_low:.2f}"
                        f" 反弹 {bounce_pct:.2f}%"
                    ),
                ))
        return signals

    def _check_limit_break(self, state: StockState) -> list[Signal]:
        """检测炸板：曾触及涨停但当前价跌破涨停价"""
        signals: list[Signal] = []
        if not state.was_at_limit:
            return signals
        if state.current >= state.limit_up_price - 0.01:
            # 还在涨停价附近（容差1分），视为封板，重置炸板告警
            state.limit_break_alerted_level = 0.0
            return signals

        drop_pct = (state.limit_up_price - state.current) / state.limit_up_price * 100

        for level in self.limit_break_levels:
            if drop_pct >= level and state.limit_break_alerted_level < level:
                state.limit_break_alerted_level = level
                signals.append(Signal(
                    stock_code=state.code,
                    stock_name=state.name,
                    signal_type="limit_break",
                    current_price=state.current,
                    reference_price=state.limit_up_price,
                    deviation_pct=drop_pct,
                    message=(
                        f"炸板警告({level}%)! 当前 "
                        f"{state.current:.2f}，"
                        f"涨停价 {state.limit_up_price:.2f}，"
                        f"已跌 {drop_pct:.2f}%"
                    ),
                ))
        return signals
