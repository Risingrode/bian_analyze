"""
多市场监控模块
支持现货、永续合约、Alpha项目监控
"""

import asyncio
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import pandas as pd
from binance.client import Client
from binance import AsyncClient
import ccxt
import smtplib # 导入 smtplib
from email.mime.text import MIMEText # 导入 MIMEText
from email.header import Header # 导入 Header
from telegram import Bot # 导入 Bot
import telegram.error # 导入 telegram.error


class MarketType:
    """市场类型"""
    SPOT = "SPOT"           # 现货
    FUTURES = "FUTURES"     # 永续合约
    ALPHA = "ALPHA"         # Alpha新币


class MultiMarketMonitor:
    """多市场监控器"""
    
    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.client = Client(api_key, api_secret)
        self.async_client = AsyncClient(api_key, api_secret) # 初始化 AsyncClient
        self.logger = logging.getLogger(__name__)
        self.price_history: Dict[str, List[Dict]] = {} # 存储每个币种的历史价格和时间戳
        self.alert_rules: Dict[str, Dict] = {} # 存储报警规则
        self.default_alert_rule: Optional[Dict] = None # 默认报警规则
        
        # 邮件通知配置
        self.email_config = {
            "smtp_server": "smtp.qq.com",  # 邮件服务器，例如QQ邮箱为smtp.qq.com
            "smtp_port": 465,              # SMTP端口，SSL通常是465
            "sender_email": "YOUR_SENDER_EMAIL@qq.com", # 发件人邮箱
            "sender_password": "YOUR_SENDER_PASSWORD", # 邮箱授权码，而非登录密码
            "receiver_emails": ["YOUR_RECEIVER_EMAIL@example.com"] # 收件人邮箱列表
        }

        # Telegram Bot 通知配置 (暂时留空，后续实现)
        self.telegram_config = {
            "bot_token": "YOUR_TELEGRAM_BOT_TOKEN",
            "chat_id": "YOUR_TELEGRAM_CHAT_ID"
        }
        self.telegram_bot = Bot(token=self.telegram_config["bot_token"]) if self.telegram_config["bot_token"] else None
        
        # 初始化CCXT（用于更多交易所支持）
        self.ccxt_client = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })

    def _send_email_alert(self, subject: str, message: str):
        """
        发送邮件报警
        """
        if not all([self.email_config["smtp_server"], self.email_config["sender_email"], 
                    self.email_config["sender_password"], self.email_config["receiver_emails"]]):
            self.logger.warning("邮件通知配置不完整，无法发送邮件。")
            return

        try:
            msg = MIMEText(message, 'plain', 'utf-8')
            msg['From'] = Header(self.email_config["sender_email"], 'utf-8')
            msg['To'] = Header(",".join(self.email_config["receiver_emails"]), 'utf-8')
            msg['Subject'] = Header(subject, 'utf-8')

            smtp_obj = smtplib.SMTP_SSL(self.email_config["smtp_server"], self.email_config["smtp_port"])
            smtp_obj.login(self.email_config["sender_email"], self.email_config["sender_password"])
            smtp_obj.sendmail(self.email_config["sender_email"], self.email_config["receiver_emails"], msg.as_string())
            smtp_obj.quit()
            self.logger.info("邮件报警发送成功。")
        except Exception as e:
            self.logger.error(f"邮件报警发送失败: {e}")

    async def _send_telegram_alert(self, message: str):
        """
        发送Telegram报警
        """
        if not self.telegram_bot or not self.telegram_config["chat_id"]:
            self.logger.warning("Telegram Bot 配置不完整，无法发送消息。")
            return

        try:
            await self.telegram_bot.send_message(chat_id=self.telegram_config["chat_id"], text=message)
            self.logger.info("Telegram 报警发送成功。")
        except telegram.error.TelegramError as e:
            self.logger.error(f"Telegram 报警发送失败: {e}")
        except Exception as e:
            self.logger.error(f"发送Telegram消息时发生未知错误: {e}")

    async def get_spot_market_data(self, symbol: str) -> Dict:
        """
        获取现货市场数据
        
        Args:
            symbol: 交易对（如BTCUSDT）
            
        Returns:
            现货市场数据
        """
        try:
            # 24小时行情
            ticker = self.client.get_ticker(symbol=symbol)
            
            # 订单簿深度
            depth = self.client.get_order_book(symbol=symbol, limit=20)
            
            # 最近成交
            trades = self.client.get_recent_trades(symbol=symbol, limit=100)
            
            current_price = float(ticker['lastPrice'])
            current_timestamp = datetime.now()

            # 更新价格历史
            if symbol not in self.price_history:
                self.price_history[symbol] = []
            self.price_history[symbol].append({'price': current_price, 'timestamp': current_timestamp})

            # 清理过期历史数据（例如，只保留60分钟数据）
            self.price_history[symbol] = [
                data for data in self.price_history[symbol]
                if current_timestamp - data['timestamp'] < timedelta(minutes=60)
            ]

            # 计算5分钟价格变动
            price_change_5min_pct = 0.0
            if len(self.price_history[symbol]) > 1:
                oldest_price_5min = None
                for data in self.price_history[symbol]:
                    if current_timestamp - data['timestamp'] >= timedelta(minutes=5):
                        oldest_price_5min = data['price']
                        break
                
                if oldest_price_5min is not None and oldest_price_5min != 0:
                    price_change_5min_pct = (current_price - oldest_price_5min) / oldest_price_5min * 100

            # 检查报警
            self.check_price_alert(symbol, current_price, price_change_5min_pct)

            return {
                'market_type': MarketType.SPOT,
                'symbol': symbol,
                'price': current_price,
                'volume_24h': float(ticker['volume']),
                'quote_volume_24h': float(ticker['quoteVolume']),
                'price_change_percent': float(ticker['priceChangePercent']),
                'price_change_5min_pct': price_change_5min_pct, # 新增5分钟价格变动
                'high_24h': float(ticker['highPrice']),
                'low_24h': float(ticker['lowPrice']),
                'bid_price': float(depth['bids'][0][0]) if depth['bids'] else 0,
                'ask_price': float(depth['asks'][0][0]) if depth['asks'] else 0,
                'spread_percent': self._calculate_spread(depth),
                'buy_sell_ratio': self._calculate_buy_sell_ratio(trades),
                'timestamp': current_timestamp
            }
            
        except Exception as e:
            self.logger.error(f"获取现货数据失败 {symbol}: {e}")
            return {}
    
    async def get_all_spot_symbols(self) -> List[str]:
        """
        获取所有现货交易对
        """
        try:
            exchange_info = await self.async_client.get_exchange_info()
            symbols = [
                s['symbol'] for s in exchange_info['symbols']
                if s['status'] == 'TRADING' and s['isSpotTradingAllowed']
            ]
            return symbols
        except Exception as e:
            self.logger.error(f"获取所有现货交易对失败: {e}")
            return []

    def set_alert_rule(self, symbol: str, interval_minutes: int, change_percent: float, direction: str = "any"):
        """
        设置单个币种的报警规则
        Args:
            symbol: 交易对
            interval_minutes: 价格变动统计的时间间隔（分钟）
            change_percent: 价格变动百分比阈值
            direction: "up" (上涨), "down" (下跌), "any" (任意方向)
        """
        self.alert_rules[symbol] = {
            'interval_minutes': interval_minutes,
            'change_percent': change_percent,
            'direction': direction,
            'last_alert_time': None
        }
        self.logger.info(f"为 {symbol} 设置了报警规则：{interval_minutes} 分钟内变动 {change_percent}%，方向：{direction}")

    def set_default_alert_rule(self, interval_minutes: int, change_percent: float, direction: str = "any"):
        """
        设置默认报警规则
        Args:
            interval_minutes: 价格变动统计的时间间隔（分钟）
            change_percent: 价格变动百分比阈值
            direction: "up" (上涨), "down" (下跌), "any" (任意方向)
        """
        self.default_alert_rule = {
            'interval_minutes': interval_minutes,
            'change_percent': change_percent,
            'direction': direction,
            'last_alert_time': None # 默认规则不需要last_alert_time
        }
        self.logger.info(f"设置了默认报警规则：{interval_minutes} 分钟内变动 {change_percent}%，方向：{direction}")

    def set_alert_rules_batch(self, symbols: List[str], interval_minutes: int, change_percent: float, direction: str = "any"):
        """
        批量设置报警规则
        Args:
            symbols: 交易对列表
            interval_minutes: 价格变动统计的时间间隔（分钟）
            change_percent: 价格变动百分比阈值
            direction: "up" (上涨), "down" (下跌), "any" (任意方向)
        """
        for symbol in symbols:
            self.set_alert_rule(symbol, interval_minutes, change_percent, direction)
        self.logger.info(f"为 {len(symbols)} 个币种批量设置了报警规则。")

    def check_price_alert(self, symbol: str, current_price: float, price_change_pct: float):
        """
        检查价格是否触发报警
        Args:
            symbol: 交易对
            current_price: 当前价格
            price_change_pct: 指定时间窗口内的价格变动百分比
        """
        rule = self.alert_rules.get(symbol)
        if rule is None and self.default_alert_rule:
            rule = self.default_alert_rule.copy() # 使用默认规则的副本，避免修改原始默认规则的last_alert_time
            rule['last_alert_time'] = self.alert_rules.get(symbol, {}).get('last_alert_time') # 尝试保留特定币种的last_alert_time

        if rule:
            interval_minutes = rule['interval_minutes']
            change_percent = rule['change_percent']
            direction = rule['direction']

            alert_triggered = False
            if direction == "up" and price_change_pct >= change_percent:
                alert_triggered = True
            elif direction == "down" and price_change_pct <= -change_percent:
                alert_triggered = True
            elif direction == "any" and abs(price_change_pct) >= change_percent:
                alert_triggered = True
            
            if alert_triggered:
                # 避免重复报警
                # 这里对于默认规则，每个币种需要独立判断上次报警时间
                current_last_alert_time = self.alert_rules.get(symbol, {}).get('last_alert_time')
                if current_last_alert_time is None or \
                   (datetime.now() - current_last_alert_time) > timedelta(minutes=interval_minutes):
                    alert_message = (
                        f"ALERT! {symbol} 在过去 {interval_minutes} 分钟内价格变动 {price_change_pct:.2f}% (当前价格: {current_price:.2f})，"
                        f"触发了 {direction} 方向 {change_percent}% 的报警规则！"
                    )
                    self.logger.warning(alert_message)
                    self._send_email_alert(f"加密货币报警: {symbol} 价格异动", alert_message) # 调用邮件发送
                    asyncio.create_task(self._send_telegram_alert(alert_message)) # 异步调用Telegram发送
                    # 更新特定币种的last_alert_time，即使使用的是默认规则
                    if symbol not in self.alert_rules:
                        self.alert_rules[symbol] = {}
                    self.alert_rules[symbol]['last_alert_time'] = datetime.now()

    async def get_futures_market_data(self, symbol: str) -> Dict:
        """
        获取永续合约市场数据
        
        Args:
            symbol: 合约交易对（如BTCUSDT）
            
        Returns:
            合约市场数据
        """
        try:
            # 切换到合约市场
            from binance.um_futures import UMFutures
            futures_client = UMFutures(key=self.api_key, secret=self.api_secret)
            
            # 24小时行情
            ticker = futures_client.ticker_24hr_price_change(symbol=symbol)
            
            # 资金费率
            funding_rate = futures_client.funding_rate(symbol=symbol, limit=1)
            
            # 持仓量
            open_interest = futures_client.open_interest(symbol=symbol)
            
            # 大户持仓
            long_short_ratio = futures_client.top_long_short_position_ratio(
                symbol=symbol, period='5m', limit=1
            )
            
            return {
                'market_type': MarketType.FUTURES,
                'symbol': symbol,
                'price': float(ticker['lastPrice']),
                'volume_24h': float(ticker['volume']),
                'quote_volume_24h': float(ticker['quoteVolume']),
                'price_change_percent': float(ticker['priceChangePercent']),
                'high_24h': float(ticker['highPrice']),
                'low_24h': float(ticker['lowPrice']),
                'funding_rate': float(funding_rate[0]['fundingRate']) if funding_rate else 0,
                'open_interest': float(open_interest['openInterest']),
                'open_interest_value': float(open_interest['openInterest']) * float(ticker['lastPrice']),
                'long_short_ratio': float(long_short_ratio[0]['longShortRatio']) if long_short_ratio else 1,
                'timestamp': datetime.now()
            }
            
        except Exception as e:
            self.logger.error(f"获取合约数据失败 {symbol}: {e}")
            return {}
    
    async def get_alpha_opportunities(self, min_volume: float = 1000000) -> List[Dict]:
        """
        获取Alpha机会（新上线币种、热门币种）
        
        Args:
            min_volume: 最小24h成交量（USDT）
            
        Returns:
            Alpha机会列表
        """
        try:
            # 获取所有交易对
            tickers = self.client.get_ticker()
            
            alpha_coins = []
            
            for ticker in tickers:
                symbol = ticker['symbol']
                
                # 只关注USDT交易对
                if not symbol.endswith('USDT'):
                    continue
                
                volume_usdt = float(ticker['quoteVolume'])
                price_change = float(ticker['priceChangePercent'])
                
                # 筛选条件：
                # 1. 成交量足够（流动性）
                # 2. 价格有显著变化（有热度）
                if volume_usdt >= min_volume and abs(price_change) >= 5:
                    
                    # 获取币种信息
                    exchange_info = self.client.get_symbol_info(symbol)
                    
                    alpha_coins.append({
                        'market_type': MarketType.ALPHA,
                        'symbol': symbol,
                        'price': float(ticker['lastPrice']),
                        'volume_24h': float(ticker['volume']),
                        'quote_volume_24h': volume_usdt,
                        'price_change_percent': price_change,
                        'high_24h': float(ticker['highPrice']),
                        'low_24h': float(ticker['lowPrice']),
                        'volatility': self._calculate_volatility(ticker),
                        'is_new': self._is_new_listing(exchange_info),
                        'timestamp': datetime.now()
                    })
            
            # 按成交量和涨跌幅排序
            alpha_coins.sort(
                key=lambda x: abs(x['price_change_percent']) * x['quote_volume_24h'],
                reverse=True
            )
            
            return alpha_coins[:20]  # 返回前20个机会
            
        except Exception as e:
            self.logger.error(f"获取Alpha机会失败: {e}")
            return []
    
    def _calculate_spread(self, depth: Dict) -> float:
        """计算买卖价差百分比"""
        if not depth.get('bids') or not depth.get('asks'):
            return 0
        
        bid = float(depth['bids'][0][0])
        ask = float(depth['asks'][0][0])
        
        if bid == 0:
            return 0
        
        return ((ask - bid) / bid) * 100
    
    def _calculate_buy_sell_ratio(self, trades: List) -> float:
        """计算买卖比率"""
        if not trades:
            return 1.0
        
        buy_volume = sum(float(t['qty']) for t in trades if not t['isBuyerMaker'])
        sell_volume = sum(float(t['qty']) for t in trades if t['isBuyerMaker'])
        
        if sell_volume == 0:
            return 10.0
        
        return buy_volume / sell_volume
    
    def _calculate_volatility(self, ticker: Dict) -> float:
        """计算波动率"""
        high = float(ticker['highPrice'])
        low = float(ticker['lowPrice'])
        close = float(ticker['lastPrice'])
        
        if close == 0:
            return 0
        
        return ((high - low) / close) * 100
    
    def _is_new_listing(self, symbol_info: Dict) -> bool:
        """判断是否是新上线币种（简化版）"""
        # 这里可以根据实际情况调整判断逻辑
        # 例如检查上线时间等
        return False
    
    async def get_market_overview(self) -> Dict:
        """
        获取市场概览
        
        Returns:
            市场整体数据
        """
        try:
            # BTC市值占比
            btc_ticker = self.client.get_ticker(symbol='BTCUSDT')
            
            # 全市场数据
            all_tickers = self.client.get_ticker()
            
            # 计算市场指标
            total_volume = sum(float(t['quoteVolume']) for t in all_tickers 
                             if t['symbol'].endswith('USDT'))
            
            gainers = [t for t in all_tickers 
                      if t['symbol'].endswith('USDT') and float(t['priceChangePercent']) > 0]
            losers = [t for t in all_tickers 
                     if t['symbol'].endswith('USDT') and float(t['priceChangePercent']) < 0]
            
            # 市场情绪
            market_sentiment = len(gainers) / (len(gainers) + len(losers)) if (len(gainers) + len(losers)) > 0 else 0.5
            
            return {
                'btc_price': float(btc_ticker['lastPrice']),
                'btc_change_percent': float(btc_ticker['priceChangePercent']),
                'total_volume_24h': total_volume,
                'gainers_count': len(gainers),
                'losers_count': len(losers),
                'market_sentiment': market_sentiment,  # 0-1，越接近1越贪婪
                'market_status': self._get_market_status(market_sentiment),
                'timestamp': datetime.now()
            }
            
        except Exception as e:
            self.logger.error(f"获取市场概览失败: {e}")
            return {}
    
    def _get_market_status(self, sentiment: float) -> str:
        """获取市场状态描述"""
        if sentiment >= 0.7:
            return "极度贪婪"
        elif sentiment >= 0.6:
            return "贪婪"
        elif sentiment >= 0.4:
            return "中性"
        elif sentiment >= 0.3:
            return "恐惧"
        else:
            return "极度恐惧"
    
    async def monitor_all_markets(self, spot_symbols: Optional[List[str]] = None, 
                                 futures_symbols: List[str] = []) -> Dict:
        """
        监控所有市场
        
        Args:
            spot_symbols: 现货交易对列表。如果为None，则获取所有可用现货交易对。
            futures_symbols: 合约交易对列表
            
        Returns:
            所有市场数据
        """
        results = {
            'spot': {},
            'futures': {},
            'alpha': [],
            'overview': {}
        }
        
        if spot_symbols is None:
            spot_symbols = await self.get_all_spot_symbols()
            self.logger.info(f"动态获取到 {len(spot_symbols)} 个现货交易对。")

        # 并发获取数据
        tasks = []
        
        # 现货市场
        for symbol in spot_symbols:
            tasks.append(self.get_spot_market_data(symbol))
        
        # 合约市场
        for symbol in futures_symbols:
            tasks.append(self.get_futures_market_data(symbol))
        
        # Alpha机会
        tasks.append(self.get_alpha_opportunities())
        
        # 市场概览
        tasks.append(self.get_market_overview())
        
        # 执行所有任务
        data = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        idx = 0
        for symbol in spot_symbols:
            if idx < len(data) and isinstance(data[idx], dict):
                results['spot'][symbol] = data[idx]
            idx += 1
        
        for symbol in futures_symbols:
            if idx < len(data) and isinstance(data[idx], dict):
                results['futures'][symbol] = data[idx]
            idx += 1
        
        if idx < len(data) and isinstance(data[idx], list):
            results['alpha'] = data[idx]
            idx += 1
        
        if idx < len(data) and isinstance(data[idx], dict):
            results['overview'] = data[idx]
        
        return results

