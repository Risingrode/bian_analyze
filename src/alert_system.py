"""
报警系统模块
仅使用邮件通知（QQ邮箱）
"""

import asyncio
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
import logging
import json
try:
    from src.notifiers.email_notifier import EmailNotifier  # when imported as package
except Exception:  # pragma: no cover - fallback when running from src/
    from notifiers.email_notifier import EmailNotifier

import pandas as pd

class AlertSystem:
    """加密货币价格变动报警系统"""

    def __init__(self, alert_configs: Dict[str, float]):
        self.logger = logging.getLogger(__name__)
        self.alert_configs = alert_configs  # 例如: {"BTCUSDT": 0.6, "ETHUSDT": 1.0}
        self.last_prices: Dict[str, float] = {}

    def check_and_trigger_alerts(self, symbol: str, klines_df: pd.DataFrame):
        """检查并触发报警"""
        if symbol not in self.alert_configs:
            return

        if klines_df.empty:
            return

        current_price = klines_df['close'].iloc[-1]

        if symbol in self.last_prices:
            previous_price = self.last_prices[symbol]
            price_change_percent = ((current_price - previous_price) / previous_price) * 100

            threshold = self.alert_configs[symbol]
            if price_change_percent >= threshold:
                self.logger.warning(
                    f"🚨 报警! {symbol} 5分钟内上涨 {price_change_percent:.2f}% (阈值: {threshold:.2f}%)"
                )
        
        self.last_prices[symbol] = current_price
