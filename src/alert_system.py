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


class VolatilityRule(AlertRule):
    """异常波动（波动率/ATR）报警规则"""
    
    def __init__(self, atr_percent_threshold: float = 5.0, **kwargs):
        super().__init__(**kwargs)
        self.atr_percent_threshold = atr_percent_threshold
    
    def check(self, data: Dict) -> Optional[Dict]:
        if not self.can_trigger():
            return None
        atr_pct = data.get('atr_percent')
        if atr_pct is None:
            return None
        if atr_pct >= self.atr_percent_threshold:
            self.mark_triggered()
            return {
                'type': 'volatility_spike',
                'message': f'ATR波动率异常：{atr_pct:.2f}%',
                'data': {'atr_percent': atr_pct}
            }
        return None


class ExtremeMoveRule(AlertRule):
    """暴涨暴跌报警规则 - 专注于极端行情"""
    
    def __init__(self, big_pump_threshold: float = 15.0, 
                 big_dump_threshold: float = -15.0,
                 significant_move: float = 7.0,
                 **kwargs):
        super().__init__(**kwargs)
        self.big_pump_threshold = big_pump_threshold
        self.big_dump_threshold = big_dump_threshold
        self.significant_move = significant_move
        self.cooldown = 900  # 15分钟冷却
    
    def check(self, data: Dict) -> Optional[Dict]:
        """检查暴涨暴跌"""
        if not self.can_trigger():
            return None
        
        price_change_percent = data.get('price_change_percent', 0)
        current_price = data.get('current_price', 0)
        volume_analysis = data.get('volume_analysis', {})
        volume_status = volume_analysis.get('volume_status', '正常')
        
        alert = None
        priority = 'normal'
        
        # 暴涨检测
        if price_change_percent >= self.big_pump_threshold:
            alert = {
                'type': 'extreme_pump',
                'priority': 'high',
                'message': f'🚀 暴涨预警！价格暴涨 {price_change_percent:+.2f}%',
                'data': {
                    'price_change': price_change_percent,
                    'current_price': current_price,
                    'volume_status': volume_status
                }
            }
            priority = 'high'
        
        # 暴跌检测
        elif price_change_percent <= self.big_dump_threshold:
            alert = {
                'type': 'extreme_dump',
                'priority': 'high',
                'message': f'💥 暴跌预警！价格暴跌 {price_change_percent:+.2f}%',
                'data': {
                    'price_change': price_change_percent,
                    'current_price': current_price,
                    'volume_status': volume_status
                }
            }
            priority = 'high'
        
        # 显著波动检测
        elif abs(price_change_percent) >= self.significant_move:
            direction = "上涨" if price_change_percent > 0 else "下跌"
            alert = {
                'type': 'significant_move',
                'priority': 'normal',
                'message': f'📊 显著波动！价格{direction} {abs(price_change_percent):.2f}%',
                'data': {
                    'price_change': price_change_percent,
                    'current_price': current_price,
                    'volume_status': volume_status
                }
            }
            priority = 'normal'
        
        if alert:
            self.mark_triggered()
            
        return alert

class AlertSystem:
    """报警系统"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.rules = {}
        self.notifiers = []

        # 初始化邮件通知器（QQ邮箱）
        email_cfg = config.get('email', {})
        if email_cfg.get('enabled'):
            self.email_notifier = EmailNotifier(
                smtp_server=email_cfg.get('smtp_server', 'smtp.qq.com'),
                smtp_port=int(email_cfg.get('smtp_port', 465)),
                use_ssl=bool(email_cfg.get('use_ssl', True)),
                username=email_cfg.get('username'),
                password=email_cfg.get('password'),
                from_addr=email_cfg.get('from_addr', email_cfg.get('username')),
                to_addrs=email_cfg.get('to_addrs', [])
            )
            self.notifiers.append(self.email_notifier)
        
        # 初始化报警规则
        self._init_rules()
    
    def _init_rules(self):
        """初始化报警规则"""
        alert_config = self.config.get('alerts', {})
        
        # 暴涨暴跌规则（高优先级）
        if alert_config.get('extreme_moves', {}).get('enabled', True):
            em_config = alert_config.get('extreme_moves', {})
            self.add_rule(ExtremeMoveRule(
                rule_id='extreme_moves',
                name='暴涨暴跌预警',
                big_pump_threshold=em_config.get('big_pump_threshold', 15.0),
                big_dump_threshold=em_config.get('big_dump_threshold', -15.0),
                significant_move=em_config.get('significant_move', 7.0)
            ))
        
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
        
        # 波动率异常
        if alert_config.get('volatility', {}).get('enabled', True):
            vol_conf = alert_config.get('volatility', {})
            self.add_rule(VolatilityRule(
                rule_id='volatility',
                name='异常波动报警',
                atr_percent_threshold=vol_conf.get('atr_percent_threshold', 5.0)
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
    
    # Telegram/Webhook 功能已移除，专注邮件通知
