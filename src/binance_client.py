"""
币安数据采集客户端
功能：实时采集K线、深度、交易等数据
"""

import asyncio
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
import logging
from binance.client import Client
from binance.streams import ThreadedWebsocketManager
import pandas as pd
import redis


class BinanceDataCollector:
    """币安数据采集器"""
    
    def __init__(self, api_key: str, api_secret: str, redis_client: redis.Redis = None):
        """
        初始化币安客户端
        
        Args:
            api_key: API密钥
            api_secret: API密钥
            redis_client: Redis客户端实例
        """
        self.client = Client(api_key, api_secret)
        self.redis = redis_client
        self.twm = None
        self.logger = logging.getLogger(__name__)
        self.websocket_callbacks = {}
        
    def get_exchange_info(self) -> Dict:
        """获取交易所信息"""
        try:
            return self.client.get_exchange_info()
        except Exception as e:
            self.logger.error(f"获取交易所信息失败: {e}")
            return {}
    
    def get_all_tickers(self) -> List[Dict]:
        """获取所有交易对的价格"""
        try:
            tickers = self.client.get_all_tickers()
            return tickers
        except Exception as e:
            self.logger.error(f"获取所有价格失败: {e}")
            return []
    
    def get_ticker_24h(self, symbol: str) -> Dict:
        """获取24小时价格变动情况"""
        try:
            ticker = self.client.get_ticker(symbol=symbol)
            return ticker
        except Exception as e:
            self.logger.error(f"获取{symbol}的24h数据失败: {e}")
            return {}
    
    def get_klines(self, symbol: str, interval: str, limit: int = 500, 
                   start_time: Optional[datetime] = None) -> pd.DataFrame:
        """
        获取K线数据
        
        Args:
            symbol: 交易对
            interval: K线周期 (1m, 5m, 15m, 1h, 4h, 1d等)
            limit: 数量限制
            start_time: 起始时间
            
        Returns:
            DataFrame格式的K线数据
        """
        try:
            if start_time:
                klines = self.client.get_historical_klines(
                    symbol, interval, start_time.strftime("%d %b %Y %H:%M:%S"), limit=limit
                )
            else:
                klines = self.client.get_klines(symbol=symbol, interval=interval, limit=limit)
            
            # 转换为DataFrame
            df = pd.DataFrame(klines, columns=[
                'timestamp', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_volume', 'trades', 'taker_buy_base',
                'taker_buy_quote', 'ignore'
            ])
            
            # 数据类型转换
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df['close_time'] = pd.to_datetime(df['close_time'], unit='ms')
            
            numeric_columns = ['open', 'high', 'low', 'close', 'volume', 
                             'quote_volume', 'taker_buy_base', 'taker_buy_quote']
            for col in numeric_columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            
            df['trades'] = df['trades'].astype(int)
            df.set_index('timestamp', inplace=True)
            
            return df
            
        except Exception as e:
            self.logger.error(f"获取{symbol}的K线数据失败: {e}")
            return pd.DataFrame()
    
    def get_order_book(self, symbol: str, limit: int = 100) -> Dict:
        """获取订单簿数据"""
        try:
            depth = self.client.get_order_book(symbol=symbol, limit=limit)
            return depth
        except Exception as e:
            self.logger.error(f"获取{symbol}的订单簿失败: {e}")
            return {}
    
    def get_recent_trades(self, symbol: str, limit: int = 500) -> List[Dict]:
        """获取最近成交"""
        try:
            trades = self.client.get_recent_trades(symbol=symbol, limit=limit)
            return trades
        except Exception as e:
            self.logger.error(f"获取{symbol}的最近成交失败: {e}")
            return []
    
    def get_aggregated_trades(self, symbol: str, limit: int = 500) -> List[Dict]:
        """获取归集成交"""
        try:
            trades = self.client.get_aggregate_trades(symbol=symbol, limit=limit)
            return trades
        except Exception as e:
            self.logger.error(f"获取{symbol}的归集成交失败: {e}")
            return []
    
    def start_kline_socket(self, symbol: str, interval: str, callback: Callable):
        """启动K线WebSocket"""
        if not self.twm:
            self.twm = ThreadedWebsocketManager(
                api_key=self.client.API_KEY,
                api_secret=self.client.API_SECRET
            )
            self.twm.start()
        
        socket_key = f"{symbol}_{interval}_kline"
        
        def process_message(msg):
            """处理K线消息"""
            if msg['e'] == 'kline':
                kline = msg['k']
                data = {
                    'symbol': kline['s'],
                    'timestamp': datetime.fromtimestamp(kline['t'] / 1000),
                    'open': float(kline['o']),
                    'high': float(kline['h']),
                    'low': float(kline['l']),
                    'close': float(kline['c']),
                    'volume': float(kline['v']),
                    'is_closed': kline['x']
                }
                
                # 缓存到Redis
                if self.redis and kline['x']:  # 只存储已完成的K线
                    key = f"kline:{symbol}:{interval}"
                    self.redis.lpush(key, json.dumps(data, default=str))
                    self.redis.ltrim(key, 0, 999)  # 保留最新1000条
                
                callback(data)
        
        self.twm.start_kline_socket(callback=process_message, symbol=symbol, interval=interval)
        self.websocket_callbacks[socket_key] = process_message
        self.logger.info(f"已启动{symbol} {interval}K线WebSocket")
    
    def start_trade_socket(self, symbol: str, callback: Callable):
        """启动交易WebSocket"""
        if not self.twm:
            self.twm = ThreadedWebsocketManager(
                api_key=self.client.API_KEY,
                api_secret=self.client.API_SECRET
            )
            self.twm.start()
        
        socket_key = f"{symbol}_trade"
        
        def process_message(msg):
            """处理交易消息"""
            if msg['e'] == 'trade':
                data = {
                    'symbol': msg['s'],
                    'price': float(msg['p']),
                    'quantity': float(msg['q']),
                    'timestamp': datetime.fromtimestamp(msg['T'] / 1000),
                    'is_buyer_maker': msg['m']
                }
                
                # 缓存到Redis
                if self.redis:
                    key = f"trade:{symbol}"
                    self.redis.lpush(key, json.dumps(data, default=str))
                    self.redis.ltrim(key, 0, 9999)  # 保留最新10000条
                
                callback(data)
        
        self.twm.start_trade_socket(callback=process_message, symbol=symbol)
        self.websocket_callbacks[socket_key] = process_message
        self.logger.info(f"已启动{symbol}交易WebSocket")
    
    def start_ticker_socket(self, symbol: str, callback: Callable):
        """启动ticker WebSocket"""
        if not self.twm:
            self.twm = ThreadedWebsocketManager(
                api_key=self.client.API_KEY,
                api_secret=self.client.API_SECRET
            )
            self.twm.start()
        
        socket_key = f"{symbol}_ticker"
        
        def process_message(msg):
            """处理ticker消息"""
            if msg['e'] == '24hrMiniTicker' or msg['e'] == '24hrTicker':
                data = {
                    'symbol': msg['s'],
                    'close': float(msg['c']),
                    'open': float(msg['o']),
                    'high': float(msg['h']),
                    'low': float(msg['l']),
                    'volume': float(msg['v']),
                    'change': float(msg['p']) if 'p' in msg else 0,
                    'change_percent': float(msg['P']) if 'P' in msg else 0,
                }
                
                callback(data)
        
        self.twm.start_symbol_ticker_socket(callback=process_message, symbol=symbol)
        self.websocket_callbacks[socket_key] = process_message
        self.logger.info(f"已启动{symbol} Ticker WebSocket")
    
    def stop_all_sockets(self):
        """停止所有WebSocket连接"""
        if self.twm:
            self.twm.stop()
            self.logger.info("已停止所有WebSocket连接")
    
    def get_cached_klines(self, symbol: str, interval: str, limit: int = 100) -> pd.DataFrame:
        """从Redis获取缓存的K线数据"""
        if not self.redis:
            return pd.DataFrame()
        
        key = f"kline:{symbol}:{interval}"
        data = self.redis.lrange(key, 0, limit - 1)
        
        if not data:
            return pd.DataFrame()
        
        klines = [json.loads(d) for d in data]
        df = pd.DataFrame(klines)
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)
        
        return df
    
    def __del__(self):
        """析构函数，确保关闭连接"""
        self.stop_all_sockets()

