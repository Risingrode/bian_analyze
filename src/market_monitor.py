"""
多市场监控模块
支持现货、永续合约、Alpha项目监控
"""

import asyncio
import logging
from typing import Dict, List, Optional
from datetime import datetime
import pandas as pd
from binance.client import Client
from binance import AsyncClient
import ccxt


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
        self.logger = logging.getLogger(__name__)
        
        # 初始化CCXT（用于更多交易所支持）
        self.ccxt_client = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
    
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
            
            return {
                'market_type': MarketType.SPOT,
                'symbol': symbol,
                'price': float(ticker['lastPrice']),
                'volume_24h': float(ticker['volume']),
                'quote_volume_24h': float(ticker['quoteVolume']),
                'price_change_percent': float(ticker['priceChangePercent']),
                'high_24h': float(ticker['highPrice']),
                'low_24h': float(ticker['lowPrice']),
                'bid_price': float(depth['bids'][0][0]) if depth['bids'] else 0,
                'ask_price': float(depth['asks'][0][0]) if depth['asks'] else 0,
                'spread_percent': self._calculate_spread(depth),
                'buy_sell_ratio': self._calculate_buy_sell_ratio(trades),
                'timestamp': datetime.now()
            }
            
        except Exception as e:
            self.logger.error(f"获取现货数据失败 {symbol}: {e}")
            return {}
    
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
    
    async def monitor_all_markets(self, spot_symbols: List[str], 
                                 futures_symbols: List[str]) -> Dict:
        """
        监控所有市场
        
        Args:
            spot_symbols: 现货交易对列表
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

