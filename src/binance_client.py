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
# from binance.streams import ThreadedWebsocketManager  # 已弃用，使用自定义 WebSocket 客户端
import pandas as pd
import redis

# New lightweight WS client (Spot)
try:
    from src.ws.spot_ws import AsyncSpotWSClient
except Exception:  # running as module
    from ws.spot_ws import AsyncSpotWSClient


class BinanceDataCollector:
    """币安数据采集器"""
    
    def __init__(self, api_key: str = None, api_secret: str = None, redis_client: redis.Redis = None, db=None):
        """
        初始化币安客户端
        
        Args:
            api_key: API密钥（可选，市场数据不需要）
            api_secret: API密钥（可选，市场数据不需要）
            redis_client: Redis客户端实例
        
        注意：币安的市场数据API是完全免费和公开的，不需要API密钥
        只有交易、账户查询等功能才需要密钥
        """
        # 市场数据不需要密钥，传入None或空字符串都可以
        self.client = Client(api_key or '', api_secret or '', requests_params={'timeout': 10})
        self.redis = redis_client
        self.db = db
        # self.twm = None  # ThreadedWebsocketManager 已弃用
        self.spot_ws = None
        self.logger = logging.getLogger(__name__)
        self.websocket_callbacks = {}
        # 允许的K线周期（Binance 文档）
        self.VALID_INTERVALS = {
            '1s','1m','3m','5m','15m','30m','1h','2h','4h','6h','8h','12h','1d','3d','1w','1M'
        }
        # 调优底层 requests 连接池，减少 "Connection pool is full" 警告
        try:
            import requests
            from requests.adapters import HTTPAdapter
            sess = getattr(self.client, 'session', None)
            if isinstance(sess, requests.Session):
                adapter = HTTPAdapter(pool_connections=32, pool_maxsize=64, max_retries=2)
                sess.mount('https://', adapter)
                sess.mount('http://', adapter)
                sess.headers.update({'Connection': 'keep-alive'})
                self.logger.info("已调优Binance Client连接池: maxsize=64")
        except Exception as e:
            self.logger.debug(f"连接池调优跳过: {e}")
        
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
    
    def get_top_volume_symbols(self, quote_asset: str = 'USDT', limit: int = 30, symbol_type: str = 'SPOT') -> List[str]:
        """
        获取按24小时成交量排序的热门币种
        
        Args:
            quote_asset: 计价货币，如 USDT
            limit: 返回数量
            symbol_type: 类型 - SPOT(现货), FUTURES(合约), INNOVATION(创新区)
            
        Returns:
            交易对列表，按成交量降序
        """
        try:
            # 获取24小时ticker数据
            tickers = self.client.get_ticker()
            
            # 过滤和排序
            filtered = []
            for ticker in tickers:
                symbol = ticker['symbol']
                
                # 基本过滤
                if not symbol.endswith(quote_asset):
                    continue
                
                # 排除杠杆代币
                if any(x in symbol for x in ['DOWN', 'UP', 'BULL', 'BEAR']):
                    continue
                
                # 根据类型进行额外过滤
                if symbol_type == 'INNOVATION':
                    # 创新区：通常是新上线的币种，这里简化处理
                    # 实际可能需要调用特定API或维护创新区列表
                    pass
                
                try:
                    volume = float(ticker.get('quoteVolume', 0))
                    if volume > 0:
                        filtered.append({
                            'symbol': symbol,
                            'volume': volume,
                            'price': float(ticker.get('lastPrice', 0)),
                            'change': float(ticker.get('priceChangePercent', 0))
                        })
                except (ValueError, TypeError):
                    continue
            
            # 按成交量排序
            filtered.sort(key=lambda x: x['volume'], reverse=True)
            
            # 返回前N个交易对
            return [item['symbol'] for item in filtered[:limit]]
            
        except Exception as e:
            self.logger.error(f"获取热门币种失败: {e}")
            return []
    
    def get_futures_top_volume(self, limit: int = 30) -> List[str]:
        """
        获取U本位合约热门币种
        
        Args:
            limit: 返回数量
            
        Returns:
            合约交易对列表
        """
        try:
            import requests
            
            # 币安合约API端点
            url = 'https://fapi.binance.com/fapi/v1/ticker/24hr'
            response = requests.get(url, timeout=10)
            
            if response.status_code != 200:
                self.logger.error(f"获取合约数据失败: {response.status_code}")
                return []
            
            tickers = response.json()
            
            # 过滤USDT永续合约
            filtered = []
            for ticker in tickers:
                symbol = ticker.get('symbol', '')
                if not symbol.endswith('USDT'):
                    continue
                
                try:
                    volume = float(ticker.get('quoteVolume', 0))
                    if volume > 0:
                        filtered.append({
                            'symbol': symbol,
                            'volume': volume
                        })
                except (ValueError, TypeError):
                    continue
            
            # 按成交量排序
            filtered.sort(key=lambda x: x['volume'], reverse=True)
            
            return [item['symbol'] for item in filtered[:limit]]
            
        except Exception as e:
            self.logger.error(f"获取合约热门币种失败: {e}")
            return []
    
    def get_binance_announcements(self, limit: int = 10) -> List[Dict]:
        """
        获取币安公告（新币上线、合约上线等）
        
        Args:
            limit: 返回数量
            
        Returns:
            公告列表
        """
        try:
            import requests
            from bs4 import BeautifulSoup
            
            announcements = []
            
            # 方法1: 尝试获取币安公告API（如果有）
            # 币安的公告通常在官网，可能需要爬取
            
            # 方法2: 使用币安公开的JSON feed（如果存在）
            try:
                # 尝试获取新币上线公告
                url = 'https://www.binance.com/bapi/composite/v1/public/cms/article/list/query'
                headers = {
                    'Content-Type': 'application/json',
                    'User-Agent': 'Mozilla/5.0'
                }
                
                payload = {
                    "type": 1,
                    "catalogId": 48,
                    "pageNo": 1,
                    "pageSize": limit
                }
                
                response = requests.post(url, json=payload, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    data = response.json()
                    articles = data.get('data', {}).get('articles', [])
                    
                    for article in articles[:limit]:
                        announcements.append({
                            'title': article.get('title', ''),
                            'date': self._format_timestamp(article.get('releaseDate', 0)),
                            'type': self._classify_announcement(article.get('title', '')),
                            'url': f"https://www.binance.com/en/support/announcement/{article.get('code', '')}"
                        })
            except Exception as e:
                self.logger.debug(f"获取公告API失败: {e}")
            
            # 如果API失败，返回模拟数据作为fallback
            if not announcements:
                announcements = self._get_fallback_announcements()
            
            return announcements[:limit]
            
        except Exception as e:
            self.logger.error(f"获取币安公告失败: {e}")
            return self._get_fallback_announcements()
    
    def _format_timestamp(self, timestamp: int) -> str:
        """格式化时间戳"""
        try:
            if timestamp > 0:
                dt = datetime.fromtimestamp(timestamp / 1000)
                return dt.strftime('%Y-%m-%d %H:%M')
        except:
            pass
        return datetime.now().strftime('%Y-%m-%d %H:%M')
    
    def _classify_announcement(self, title: str) -> str:
        """分类公告类型"""
        title_lower = title.lower()
        if 'launch' in title_lower or 'listing' in title_lower or '上线' in title:
            if 'futures' in title_lower or 'perpetual' in title_lower or '合约' in title:
                return 'futures'
            return 'spot'
        elif 'delist' in title_lower or '下架' in title:
            return 'delist'
        elif 'airdrop' in title_lower or '空投' in title:
            return 'airdrop'
        return 'other'
    
    def _get_fallback_announcements(self) -> List[Dict]:
        """获取备用公告数据（模拟）"""
        from datetime import datetime, timedelta
        
        now = datetime.now()
        return [
            {
                'title': 'Binance Will List New Trading Pairs',
                'date': (now - timedelta(hours=2)).strftime('%Y-%m-%d %H:%M'),
                'type': 'spot',
                'url': 'https://www.binance.com/en/support/announcement'
            },
            {
                'title': 'Binance Futures Will Launch USDT-Margined Contracts',
                'date': (now - timedelta(hours=5)).strftime('%Y-%m-%d %H:%M'),
                'type': 'futures',
                'url': 'https://www.binance.com/en/support/announcement'
            },
            {
                'title': 'New Coin Listing Announcement',
                'date': (now - timedelta(hours=12)).strftime('%Y-%m-%d %H:%M'),
                'type': 'spot',
                'url': 'https://www.binance.com/en/support/announcement'
            }
        ]
    
    def get_futures_top_volume_old(self, limit: int = 30) -> List[Dict]:
        """
        获取U本位永续合约成交量最大的交易对
        
        Args:
            limit: 返回数量
            
        Returns:
            按24小时成交量排序的合约列表
        """
        try:
            import requests
            
            # 币安U本位合约API
            url = 'https://fapi.binance.com/fapi/v1/ticker/24hr'
            response = requests.get(url, timeout=10)
            
            if response.status_code != 200:
                self.logger.error(f"获取合约数据失败: {response.status_code}")
                return []
            
            tickers = response.json()
            
            # 筛选USDT合约
            filtered = []
            for t in tickers:
                symbol = t.get('symbol', '')
                if symbol.endswith('USDT'):
                    try:
                        volume = float(t.get('quoteVolume', 0))
                        if volume > 0:
                            filtered.append({
                                'symbol': symbol,
                                'volume': volume,
                                'price': float(t.get('lastPrice', 0)),
                                'priceChangePercent': float(t.get('priceChangePercent', 0))
                            })
                    except (ValueError, TypeError):
                        continue
            
            # 按成交量排序
            filtered.sort(key=lambda x: x['volume'], reverse=True)
            
            return filtered[:limit]
            
        except Exception as e:
            self.logger.error(f"获取合约热门币种失败: {e}")
            return []
    
    def get_binance_announcements(self, limit: int = 10) -> List[Dict]:
        """
        获取币安公告
        
        Args:
            limit: 返回数量
            
        Returns:
            公告列表
        """
        try:
            import requests
            
            # 币安公告API
            url = 'https://www.binance.com/bapi/composite/v1/public/cms/article/list/query'
            
            payload = {
                "type": 1,  # 1=新币上市公告
                "catalogId": 48,
                "pageNo": 1,
                "pageSize": limit
            }
            
            headers = {
                'Content-Type': 'application/json',
                'User-Agent': 'Mozilla/5.0'
            }
            
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code != 200:
                self.logger.error(f"获取公告失败: {response.status_code}")
                return []
            
            data = response.json()
            
            if not data.get('success'):
                return []
            
            articles = data.get('data', {}).get('catalogs', [{}])[0].get('articles', [])
            
            announcements = []
            for article in articles[:limit]:
                announcements.append({
                    'id': article.get('id'),
                    'title': article.get('title'),
                    'releaseDate': article.get('releaseDate'),
                    'code': article.get('code')
                })
            
            return announcements
            
        except Exception as e:
            self.logger.error(f"获取币安公告失败: {e}")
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
            interval = self._normalize_interval(interval)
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
            msg = str(e)
            if 'Invalid interval' in msg or 'code=-1120' in msg:
                self.logger.warning(f"{symbol} 周期 {interval} 无效，回退 1h 重试")
                try:
                    klines = self.client.get_klines(symbol=symbol, interval='1h', limit=limit)
                    df = pd.DataFrame(klines, columns=[
                        'timestamp', 'open', 'high', 'low', 'close', 'volume',
                        'close_time', 'quote_volume', 'trades', 'taker_buy_base',
                        'taker_buy_quote', 'ignore'
                    ])
                    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
                    df['close_time'] = pd.to_datetime(df['close_time'], unit='ms')
                    for col in ['open','high','low','close','volume','quote_volume','taker_buy_base','taker_buy_quote']:
                        df[col] = pd.to_numeric(df[col], errors='coerce')
                    df['trades'] = df['trades'].astype(int)
                    df.set_index('timestamp', inplace=True)
                    return df
                except Exception as ee:
                    self.logger.error(f"获取{symbol}的K线数据失败(回退也失败): {ee}")
                    return pd.DataFrame()
            else:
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
        # Prefer lightweight custom WS (Spot)
        if not self.spot_ws:
            self.spot_ws = AsyncSpotWSClient()
            self.spot_ws.start()
        
        socket_key = f"{symbol}_{interval}_kline"
        
        def process_message(msg):
            """处理K线消息（兼容TWM与自研WS）"""
            try:
                # 兼容 python-binance TWM 结构
                if isinstance(msg, dict) and 'e' in msg and msg.get('e') == 'kline':
                    kline = msg['k']
                    data = {
                        'symbol': kline['s'],
                        'timestamp': kline['t'],  # 保持毫秒时间戳
                        'open': float(kline['o']),
                        'high': float(kline['h']),
                        'low': float(kline['l']),
                        'close': float(kline['c']),
                        'volume': float(kline['v']),
                        'is_closed': kline['x']
                    }
                # 自研 WS 结构（已归一化）
                elif isinstance(msg, dict) and all(k in msg for k in ('symbol','open','high','low','close','volume','timestamp')):
                    ts = msg.get('timestamp')
                    # 确保时间戳是整数毫秒
                    if isinstance(ts, (int, float)):
                        ts = int(ts)
                    data = {
                        'symbol': msg.get('symbol'),
                        'timestamp': ts,
                        'open': float(msg.get('open', 0)),
                        'high': float(msg.get('high', 0)),
                        'low': float(msg.get('low', 0)),
                        'close': float(msg.get('close', 0)),
                        'volume': float(msg.get('volume', 0)),
                        'is_closed': bool(msg.get('is_closed', False))
                    }
                else:
                    self.logger.warning(f"未知的K线消息格式: {msg}")
                    return

                # 缓存到Redis（只存收盘K线）
                if self.redis and data.get('is_closed'):
                    key = f"kline:{symbol}:{interval}"
                    # 转换时间戳为可序列化格式
                    cache_data = {**data, 'timestamp': data['timestamp']}
                    self.redis.lpush(key, json.dumps(cache_data, default=str))
                    self.redis.ltrim(key, 0, 999)

                # 写入数据库（仅收盘K线）
                try:
                    if self.db and data.get('is_closed'):
                        ts_ms = int(data['timestamp']) if isinstance(data['timestamp'], (int, float)) else int(pd.Timestamp(data['timestamp']).value // 1_000_000)
                        self.db.upsert_kline(
                            market='SPOT', symbol=str(symbol).upper(), interval=interval,
                            ts_ms=ts_ms, o=data['open'], h=data['high'], l=data['low'], c=data['close'], v=data['volume'],
                            is_closed=True
                        )
                except Exception as exc:
                    self.logger.debug(f"写入DB失败: {exc}")

                callback(data)
            except Exception as e:
                self.logger.error(f"处理K线消息失败: {e}, 消息: {msg}")
        
        # Subscribe via custom WS（周期规范化）
        interval_norm = self._normalize_interval(interval)
        self.spot_ws.subscribe_kline(symbol, interval_norm, process_message)
        self.websocket_callbacks[socket_key] = process_message
        self.logger.info(f"已启动{symbol} {interval}K线WebSocket(Spot)")
    
    # 注释：start_trade_socket 方法已弃用
    # 原因：python-binance 1.0.20+ 版本已移除 ThreadedWebsocketManager
    # 如需 trade 流，需在 AsyncSpotWSClient 中实现 subscribe_trade 方法
    # def start_trade_socket(self, symbol: str, callback: Callable):
    #     """启动交易WebSocket（已弃用）"""
    #     pass
    
    def start_ticker_socket(self, symbol: str, callback: Callable):
        """启动ticker WebSocket"""
        if not self.spot_ws:
            self.spot_ws = AsyncSpotWSClient()
            self.spot_ws.start()
        socket_key = f"{symbol}_ticker"
        def process_message(msg):
            if msg:
                callback(msg)
        self.spot_ws.subscribe_mini_ticker(symbol, process_message)
        self.websocket_callbacks[socket_key] = process_message
        self.logger.info(f"已启动{symbol} Ticker WebSocket(Spot)")
    
    def stop_all_sockets(self):
        """停止所有WebSocket连接"""
        # if self.twm:  # ThreadedWebsocketManager 已弃用
        #     self.twm.stop()
        if self.spot_ws:
            self.spot_ws.stop()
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

    # ----------------- helpers -----------------
    def _normalize_interval(self, interval: Optional[str]) -> str:
        """将输入周期字符串规范为Binance支持的周期。
        非法或None时回退 '1h'。
        支持中文与常见同义：'1分钟'→'1m', '5min'→'5m', '60m'→'1h' 等。
        """
        if not interval:
            return '1h'
        iv = str(interval).strip()
        mapping = {
            '1分钟':'1m','5分钟':'5m','15分钟':'15m','30分钟':'30m','1小时':'1h','2小时':'2h','4小时':'4h','6小时':'6h','8小时':'8h','12小时':'12h','1天':'1d','3天':'3d','1周':'1w','1月':'1M',
            '1min':'1m','5min':'5m','15min':'15m','30min':'30m',
            '60m':'1h','120m':'2h','240m':'4h','360m':'6h','480m':'8h','720m':'12h',
        }
        iv = mapping.get(iv, iv)
        if iv not in self.VALID_INTERVALS:
            # 部分大小写或错误，尝试统一
            iv = iv.lower().replace(' ', '')
            iv = mapping.get(iv, iv)
        if iv not in self.VALID_INTERVALS:
            self.logger.warning(f"不支持的周期 {interval}，已回退为 1h")
            return '1h'
        return iv
