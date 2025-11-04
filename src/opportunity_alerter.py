"""
投资机会报警系统
专注于发现和报警重大投资机会
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging
from telegram import Bot
from telegram.error import TelegramError


class OpportunityAlerter:
    """投资机会报警器"""
    
    def __init__(self, telegram_token: str, chat_ids: List[str]):
        self.bot = Bot(token=telegram_token) if telegram_token else None
        self.chat_ids = chat_ids
        self.logger = logging.getLogger(__name__)
        self.alert_history = {}  # 报警历史
        self.cooldown = 1800  # 30分钟冷却期
    
    async def check_and_alert(self, symbol: str, opportunity_data: Dict, 
                            market_data: Dict):
        """
        检查并发送投资机会报警
        
        Args:
            symbol: 交易对
            opportunity_data: 机会分析数据
            market_data: 市场数据
        """
        alerts = []
        
        # 1. 大涨大跌报警
        price_alert = self._check_price_extreme(symbol, market_data)
        if price_alert:
            alerts.append(price_alert)
        
        # 2. 高分投资机会
        opportunity_alert = self._check_high_score_opportunity(symbol, opportunity_data)
        if opportunity_alert:
            alerts.append(opportunity_alert)
        
        # 3. 突破报警
        breakout_alert = self._check_breakout(symbol, opportunity_data)
        if breakout_alert:
            alerts.append(breakout_alert)
        
        # 4. 放量异常
        volume_alert = self._check_volume_extreme(symbol, market_data, opportunity_data)
        if volume_alert:
            alerts.append(volume_alert)
        
        # 5. 合约特殊情况（资金费率异常）
        if market_data.get('market_type') == 'FUTURES':
            funding_alert = self._check_funding_rate(symbol, market_data)
            if funding_alert:
                alerts.append(funding_alert)
        
        # 发送所有报警
        for alert in alerts:
            await self._send_alert(alert)
    
    def _check_price_extreme(self, symbol: str, market_data: Dict) -> Optional[Dict]:
        """检查价格极端变动"""
        price_change = market_data.get('price_change_percent', 0)
        current_price = market_data.get('price', 0)
        
        # 大涨：24h涨幅 > 15%
        if price_change > 15:
            return {
                'type': '🚀 大涨机会',
                'symbol': symbol,
                'priority': 'high',
                'message': f'{symbol} 24小时暴涨 {price_change:+.2f}%',
                'current_price': current_price,
                'details': {
                    'price_change': price_change,
                    'high_24h': market_data.get('high_24h'),
                    'low_24h': market_data.get('low_24h'),
                    'volume_24h': market_data.get('quote_volume_24h')
                },
                'suggestion': '关注回调买入机会，或追踪热点'
            }
        
        # 大跌：24h跌幅 > 15%
        elif price_change < -15:
            return {
                'type': '📉 大跌抄底',
                'symbol': symbol,
                'priority': 'high',
                'message': f'{symbol} 24小时暴跌 {price_change:+.2f}%',
                'current_price': current_price,
                'details': {
                    'price_change': price_change,
                    'high_24h': market_data.get('high_24h'),
                    'low_24h': market_data.get('low_24h'),
                    'volume_24h': market_data.get('quote_volume_24h')
                },
                'suggestion': '评估是否超跌反弹机会'
            }
        
        # 中等波动：7-15%
        elif abs(price_change) > 7:
            direction = "上涨" if price_change > 0 else "下跌"
            return {
                'type': f'⚡ 显著{direction}',
                'symbol': symbol,
                'priority': 'medium',
                'message': f'{symbol} 24小时{direction} {abs(price_change):.2f}%',
                'current_price': current_price,
                'details': {
                    'price_change': price_change,
                    'volume_24h': market_data.get('quote_volume_24h')
                }
            }
        
        return None
    
    def _check_high_score_opportunity(self, symbol: str, 
                                     opportunity_data: Dict) -> Optional[Dict]:
        """检查高分投资机会"""
        score = opportunity_data.get('opportunity_score', 0)
        risk = opportunity_data.get('risk_level', '未知')
        opportunities = opportunity_data.get('opportunities', [])
        
        # 高分且中低风险
        if score >= 70 and risk in ['低风险', '中风险']:
            opp_types = [opp['type'] for opp in opportunities]
            
            return {
                'type': '💎 优质机会',
                'symbol': symbol,
                'priority': 'high',
                'message': f'{symbol} 发现高分投资机会！',
                'current_price': opportunity_data['technical_analysis']['current_price'],
                'details': {
                    'score': score,
                    'risk_level': risk,
                    'opportunities': opp_types,
                    'recommendation': opportunity_data.get('recommendation'),
                    'entry_points': opportunity_data.get('entry_points', []),
                    'exit_points': opportunity_data.get('exit_points', {})
                },
                'suggestion': opportunity_data.get('recommendation')
            }
        
        return None
    
    def _check_breakout(self, symbol: str, 
                       opportunity_data: Dict) -> Optional[Dict]:
        """检查突破情况"""
        opportunities = opportunity_data.get('opportunities', [])
        
        for opp in opportunities:
            if opp['type'] in ['突破', '放量突破']:
                return {
                    'type': '🔥 突破信号',
                    'symbol': symbol,
                    'priority': 'high',
                    'message': f'{symbol} {opp["type"]}！',
                    'current_price': opportunity_data['technical_analysis']['current_price'],
                    'details': {
                        'description': opp['description'],
                        'confidence': opp.get('confidence', 0),
                        'target_price': opp.get('target_price'),
                        'stop_loss': opp.get('stop_loss')
                    },
                    'suggestion': f'建议目标价: ${opp.get("target_price", 0):.2f}, 止损: ${opp.get("stop_loss", 0):.2f}'
                }
        
        return None
    
    def _check_volume_extreme(self, symbol: str, market_data: Dict,
                             opportunity_data: Dict) -> Optional[Dict]:
        """检查成交量异常"""
        opportunities = opportunity_data.get('opportunities', [])
        
        for opp in opportunities:
            if opp['type'] == '放量突破':
                volume_ratio = opp.get('volume_ratio', 1)
                
                return {
                    'type': '📢 放量异常',
                    'symbol': symbol,
                    'priority': 'high',
                    'message': f'{symbol} 成交量异常放大 {volume_ratio:.1f}倍！',
                    'current_price': market_data.get('price'),
                    'details': {
                        'volume_ratio': volume_ratio,
                        'description': opp['description'],
                        'price_change': market_data.get('price_change_percent')
                    },
                    'suggestion': '成交量放大可能预示重大行情'
                }
        
        return None
    
    def _check_funding_rate(self, symbol: str, 
                           market_data: Dict) -> Optional[Dict]:
        """检查合约资金费率异常"""
        funding_rate = market_data.get('funding_rate', 0)
        funding_rate_percent = funding_rate * 100
        
        # 资金费率异常高（多头过热）
        if funding_rate_percent > 0.1:  # 0.1%
            return {
                'type': '⚠️ 资金费率高',
                'symbol': symbol,
                'priority': 'medium',
                'message': f'{symbol} 合约资金费率异常: {funding_rate_percent:.3f}%',
                'current_price': market_data.get('price'),
                'details': {
                    'funding_rate': funding_rate_percent,
                    'long_short_ratio': market_data.get('long_short_ratio'),
                    'open_interest': market_data.get('open_interest_value')
                },
                'suggestion': '多头过热，注意回调风险'
            }
        
        # 资金费率异常低（空头过热）
        elif funding_rate_percent < -0.1:
            return {
                'type': '⚠️ 资金费率低',
                'symbol': symbol,
                'priority': 'medium',
                'message': f'{symbol} 合约资金费率异常: {funding_rate_percent:.3f}%',
                'current_price': market_data.get('price'),
                'details': {
                    'funding_rate': funding_rate_percent,
                    'long_short_ratio': market_data.get('long_short_ratio'),
                    'open_interest': market_data.get('open_interest_value')
                },
                'suggestion': '空头过热，可能反弹'
            }
        
        return None
    
    def _can_send_alert(self, alert: Dict) -> bool:
        """检查是否可以发送报警（冷却机制）"""
        alert_key = f"{alert['symbol']}_{alert['type']}"
        
        if alert_key in self.alert_history:
            last_alert_time = self.alert_history[alert_key]
            elapsed = (datetime.now() - last_alert_time).total_seconds()
            
            # 高优先级报警冷却期短
            if alert.get('priority') == 'high' and elapsed < 900:  # 15分钟
                return False
            elif elapsed < self.cooldown:  # 30分钟
                return False
        
        return True
    
    async def _send_alert(self, alert: Dict):
        """发送报警"""
        if not self._can_send_alert(alert):
            self.logger.debug(f"跳过报警（冷却期）: {alert['symbol']} - {alert['type']}")
            return
        
        # 格式化消息
        message = self._format_alert_message(alert)
        
        # 发送Telegram消息
        if self.bot and self.chat_ids:
            for chat_id in self.chat_ids:
                try:
                    await self.bot.send_message(
                        chat_id=chat_id,
                        text=message,
                        parse_mode='HTML'
                    )
                    self.logger.info(f"已发送报警: {alert['symbol']} - {alert['type']}")
                except TelegramError as e:
                    self.logger.error(f"发送Telegram消息失败: {e}")
        
        # 记录报警历史
        alert_key = f"{alert['symbol']}_{alert['type']}"
        self.alert_history[alert_key] = datetime.now()
    
    def _format_alert_message(self, alert: Dict) -> str:
        """格式化报警消息"""
        symbol = alert['symbol']
        alert_type = alert['type']
        message = alert['message']
        current_price = alert.get('current_price', 0)
        details = alert.get('details', {})
        suggestion = alert.get('suggestion', '')
        
        # 优先级emoji
        priority_emoji = {
            'high': '🔴',
            'medium': '🟡',
            'low': '🟢'
        }
        priority = alert.get('priority', 'medium')
        
        msg = f"""
{priority_emoji.get(priority, '⚪')} <b>{alert_type}</b>

<b>币种:</b> {symbol}
<b>当前价格:</b> ${current_price:,.4f}
<b>时间:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

<b>详情:</b>
{message}
"""
        
        # 添加详细信息
        if 'price_change' in details:
            msg += f"\n📊 <b>涨跌幅:</b> {details['price_change']:+.2f}%"
        
        if 'score' in details:
            msg += f"\n⭐ <b>机会评分:</b> {details['score']:.1f}/100"
        
        if 'risk_level' in details:
            msg += f"\n🎯 <b>风险等级:</b> {details['risk_level']}"
        
        if 'volume_ratio' in details:
            msg += f"\n📢 <b>成交量:</b> 平均的 {details['volume_ratio']:.1f} 倍"
        
        if 'funding_rate' in details:
            msg += f"\n💰 <b>资金费率:</b> {details['funding_rate']:.3f}%"
        
        # 入场和出场建议
        if 'entry_points' in details and details['entry_points']:
            entry_points = details['entry_points']
            msg += f"\n\n<b>💵 建议入场点:</b>"
            for i, price in enumerate(entry_points[:3], 1):
                msg += f"\n  {i}. ${price:,.4f}"
        
        if 'exit_points' in details:
            exits = details['exit_points']
            if exits:
                msg += f"\n\n<b>🎯 建议出场点:</b>"
                if 'take_profit_1' in exits:
                    msg += f"\n  目标1: ${exits['take_profit_1']:,.4f}"
                if 'take_profit_2' in exits:
                    msg += f"\n  目标2: ${exits['take_profit_2']:,.4f}"
                if 'stop_loss' in exits:
                    msg += f"\n  止损: ${exits['stop_loss']:,.4f}"
        
        # 建议
        if suggestion:
            msg += f"\n\n<b>💡 建议:</b>\n{suggestion}"
        
        msg += f"\n\n<i>*投资有风险，仅供参考*</i>"
        
        return msg
    
    async def send_market_summary(self, market_overview: Dict, 
                                 top_opportunities: List[Dict]):
        """
        发送市场总结报告
        
        Args:
            market_overview: 市场概览数据
            top_opportunities: 前N个投资机会
        """
        if not self.bot or not self.chat_ids:
            return
        
        message = self._format_market_summary(market_overview, top_opportunities)
        
        for chat_id in self.chat_ids:
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode='HTML'
                )
            except TelegramError as e:
                self.logger.error(f"发送市场总结失败: {e}")
    
    def _format_market_summary(self, overview: Dict, 
                              opportunities: List[Dict]) -> str:
        """格式化市场总结"""
        btc_price = overview.get('btc_price', 0)
        btc_change = overview.get('btc_change_percent', 0)
        market_sentiment = overview.get('market_sentiment', 0.5)
        market_status = overview.get('market_status', '中性')
        
        msg = f"""
📊 <b>市场总结报告</b>

<b>📈 BTC价格:</b> ${btc_price:,.2f} ({btc_change:+.2f}%)
<b>😊 市场情绪:</b> {market_status} ({market_sentiment*100:.1f}%)
<b>📊 上涨币种:</b> {overview.get('gainers_count', 0)} 个
<b>📉 下跌币种:</b> {overview.get('losers_count', 0)} 个

<b>🔥 今日TOP投资机会:</b>
"""
        
        for i, opp in enumerate(opportunities[:5], 1):
            symbol = opp.get('symbol', 'Unknown')
            score = opp.get('opportunity_score', 0)
            risk = opp.get('risk_level', '未知')
            price = opp.get('technical_analysis', {}).get('current_price', 0)
            
            msg += f"\n{i}. <b>{symbol}</b>"
            msg += f"\n   价格: ${price:,.4f}"
            msg += f"\n   评分: {score:.1f}/100  风险: {risk}\n"
        
        msg += f"\n<i>报告时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</i>"
        
        return msg

