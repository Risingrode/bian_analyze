"""
报警系统模块
支持多种报警方式：Telegram、邮件、Webhook等
"""

import asyncio
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
import logging
import json
import requests
from telegram import Bot
from telegram.error import TelegramError


class AlertRule:
    """报警规则基类"""
    
    def __init__(self, rule_id: str, name: str, enabled: bool = True):
        self.rule_id = rule_id
        self.name = name
        self.enabled = enabled
        self.last_triggered = None
        self.cooldown = 300  # 默认5分钟冷却时间
    
    def can_trigger(self) -> bool:
        """检查是否可以触发报警"""
        if not self.enabled:
            return False
        
        if self.last_triggered is None:
            return True
        
        elapsed = (datetime.now() - self.last_triggered).total_seconds()
        return elapsed >= self.cooldown
    
    def mark_triggered(self):
        """标记已触发"""
        self.last_triggered = datetime.now()
    
    def check(self, data: Dict) -> Optional[Dict]:
        """
        检查规则，需要子类实现
        
        Returns:
            如果触发，返回报警信息字典；否则返回None
        """
        raise NotImplementedError


class PriceChangeRule(AlertRule):
    """价格变动报警规则"""
    
    def __init__(self, threshold_percent: float = 5.0, time_window: int = 300, **kwargs):
        super().__init__(**kwargs)
        self.threshold_percent = threshold_percent
        self.time_window = time_window
        self.price_history = []
    
    def check(self, data: Dict) -> Optional[Dict]:
        """检查价格变动"""
        if not self.can_trigger():
            return None
        
        current_price = data.get('current_price')
        if current_price is None:
            return None
        
        # 记录价格历史
        now = datetime.now()
        self.price_history.append((now, current_price))
        
        # 清理过期数据
        cutoff_time = now - timedelta(seconds=self.time_window)
        self.price_history = [(t, p) for t, p in self.price_history if t > cutoff_time]
        
        if len(self.price_history) < 2:
            return None
        
        # 计算价格变动
        oldest_price = self.price_history[0][1]
        price_change_percent = ((current_price - oldest_price) / oldest_price) * 100
        
        if abs(price_change_percent) >= self.threshold_percent:
            self.mark_triggered()
            return {
                'type': 'price_change',
                'message': f"价格在{self.time_window}秒内变动{price_change_percent:.2f}%",
                'data': {
                    'old_price': oldest_price,
                    'new_price': current_price,
                    'change_percent': price_change_percent
                }
            }
        
        return None


class RSIRule(AlertRule):
    """RSI报警规则"""
    
    def __init__(self, oversold: float = 30, overbought: float = 70, **kwargs):
        super().__init__(**kwargs)
        self.oversold = oversold
        self.overbought = overbought
    
    def check(self, data: Dict) -> Optional[Dict]:
        """检查RSI"""
        if not self.can_trigger():
            return None
        
        rsi = data.get('rsi')
        if rsi is None:
            return None
        
        if rsi <= self.oversold:
            self.mark_triggered()
            return {
                'type': 'rsi_oversold',
                'message': f"RSI进入超卖区域：{rsi:.2f}",
                'data': {'rsi': rsi}
            }
        elif rsi >= self.overbought:
            self.mark_triggered()
            return {
                'type': 'rsi_overbought',
                'message': f"RSI进入超买区域：{rsi:.2f}",
                'data': {'rsi': rsi}
            }
        
        return None


class MACDRule(AlertRule):
    """MACD报警规则"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.last_hist = None
    
    def check(self, data: Dict) -> Optional[Dict]:
        """检查MACD金叉死叉"""
        if not self.can_trigger():
            return None
        
        macd_hist = data.get('macd_hist')
        if macd_hist is None:
            return None
        
        alert = None
        
        if self.last_hist is not None:
            # 金叉：从负转正
            if self.last_hist < 0 and macd_hist > 0:
                alert = {
                    'type': 'macd_golden_cross',
                    'message': "MACD金叉出现",
                    'data': {'macd_hist': macd_hist}
                }
            # 死叉：从正转负
            elif self.last_hist > 0 and macd_hist < 0:
                alert = {
                    'type': 'macd_death_cross',
                    'message': "MACD死叉出现",
                    'data': {'macd_hist': macd_hist}
                }
        
        self.last_hist = macd_hist
        
        if alert:
            self.mark_triggered()
        
        return alert


class VolumeRule(AlertRule):
    """成交量异常报警规则"""
    
    def __init__(self, spike_multiplier: float = 3.0, **kwargs):
        super().__init__(**kwargs)
        self.spike_multiplier = spike_multiplier
    
    def check(self, data: Dict) -> Optional[Dict]:
        """检查成交量异常"""
        if not self.can_trigger():
            return None
        
        volume_analysis = data.get('volume_analysis')
        if not volume_analysis:
            return None
        
        volume_ratio = volume_analysis.get('volume_ratio', 0)
        
        if volume_ratio >= self.spike_multiplier:
            self.mark_triggered()
            return {
                'type': 'volume_spike',
                'message': f"成交量异常放大：{volume_ratio:.2f}倍",
                'data': volume_analysis
            }
        
        return None


class AlertSystem:
    """报警系统"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.rules = {}
        self.notifiers = []
        
        # 初始化Telegram通知器
        if config.get('telegram', {}).get('enabled'):
            telegram_config = config['telegram']
            self.telegram_bot = TelegramNotifier(
                token=telegram_config.get('bot_token'),
                chat_ids=telegram_config.get('chat_ids', [])
            )
            self.notifiers.append(self.telegram_bot)
        
        # 初始化报警规则
        self._init_rules()
    
    def _init_rules(self):
        """初始化报警规则"""
        alert_config = self.config.get('alerts', {})
        
        # 价格变动规则
        if alert_config.get('price_change', {}).get('enabled'):
            pc_config = alert_config['price_change']
            self.add_rule(PriceChangeRule(
                rule_id='price_change',
                name='价格变动报警',
                threshold_percent=pc_config.get('threshold_percent', 5.0),
                time_window=pc_config.get('time_window', 300)
            ))
        
        # RSI规则
        if alert_config.get('rsi', {}).get('enabled'):
            rsi_config = alert_config['rsi']
            self.add_rule(RSIRule(
                rule_id='rsi',
                name='RSI报警',
                oversold=rsi_config.get('oversold', 30),
                overbought=rsi_config.get('overbought', 70)
            ))
        
        # MACD规则
        if alert_config.get('macd', {}).get('enabled'):
            self.add_rule(MACDRule(
                rule_id='macd',
                name='MACD信号报警'
            ))
        
        # 成交量规则
        if alert_config.get('volume', {}).get('enabled'):
            vol_config = alert_config['volume']
            self.add_rule(VolumeRule(
                rule_id='volume',
                name='成交量异常报警',
                spike_multiplier=vol_config.get('spike_multiplier', 3.0)
            ))
        
        self.logger.info(f"已初始化{len(self.rules)}个报警规则")
    
    def add_rule(self, rule: AlertRule):
        """添加报警规则"""
        self.rules[rule.rule_id] = rule
        self.logger.info(f"添加报警规则: {rule.name}")
    
    def remove_rule(self, rule_id: str):
        """移除报警规则"""
        if rule_id in self.rules:
            del self.rules[rule_id]
            self.logger.info(f"移除报警规则: {rule_id}")
    
    async def check_alerts(self, symbol: str, data: Dict) -> List[Dict]:
        """
        检查所有报警规则
        
        Args:
            symbol: 交易对
            data: 分析数据
            
        Returns:
            触发的报警列表
        """
        alerts = []
        
        for rule_id, rule in self.rules.items():
            try:
                alert = rule.check(data)
                if alert:
                    alert['symbol'] = symbol
                    alert['timestamp'] = datetime.now()
                    alerts.append(alert)
                    self.logger.info(f"{symbol} 触发报警: {alert['type']}")
            except Exception as e:
                self.logger.error(f"检查规则{rule_id}时出错: {e}")
        
        return alerts
    
    async def send_alert(self, alert: Dict):
        """发送报警"""
        for notifier in self.notifiers:
            try:
                await notifier.send(alert)
            except Exception as e:
                self.logger.error(f"发送报警失败: {e}")
    
    async def process_alerts(self, symbol: str, data: Dict):
        """处理报警"""
        alerts = await self.check_alerts(symbol, data)
        
        for alert in alerts:
            await self.send_alert(alert)


class TelegramNotifier:
    """Telegram通知器"""
    
    def __init__(self, token: str, chat_ids: List[str]):
        self.bot = Bot(token=token)
        self.chat_ids = chat_ids
        self.logger = logging.getLogger(__name__)
    
    async def send(self, alert: Dict):
        """发送Telegram消息"""
        message = self._format_message(alert)
        
        for chat_id in self.chat_ids:
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode='HTML'
                )
                self.logger.info(f"已发送Telegram报警到 {chat_id}")
            except TelegramError as e:
                self.logger.error(f"发送Telegram消息失败: {e}")
    
    def _format_message(self, alert: Dict) -> str:
        """格式化报警消息"""
        symbol = alert.get('symbol', 'Unknown')
        alert_type = alert.get('type', 'Unknown')
        message = alert.get('message', '')
        timestamp = alert.get('timestamp', datetime.now())
        data = alert.get('data', {})
        
        # 根据报警类型选择emoji
        emoji_map = {
            'price_change': '📊',
            'rsi_oversold': '📉',
            'rsi_overbought': '📈',
            'macd_golden_cross': '🟢',
            'macd_death_cross': '🔴',
            'volume_spike': '📢'
        }
        emoji = emoji_map.get(alert_type, '⚠️')
        
        text = f"""
{emoji} <b>币安交易报警</b>

<b>币种:</b> {symbol}
<b>时间:</b> {timestamp.strftime('%Y-%m-%d %H:%M:%S')}
<b>类型:</b> {alert_type}

<b>消息:</b> {message}
"""
        
        # 添加详细数据
        if data:
            text += "\n<b>详细信息:</b>\n"
            for key, value in data.items():
                if isinstance(value, (int, float)):
                    text += f"  • {key}: {value:.4f}\n"
                else:
                    text += f"  • {key}: {value}\n"
        
        return text


class WebhookNotifier:
    """Webhook通知器"""
    
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
        self.logger = logging.getLogger(__name__)
    
    async def send(self, alert: Dict):
        """发送Webhook请求"""
        try:
            response = requests.post(
                self.webhook_url,
                json=alert,
                timeout=10
            )
            response.raise_for_status()
            self.logger.info("已发送Webhook报警")
        except Exception as e:
            self.logger.error(f"发送Webhook失败: {e}")

