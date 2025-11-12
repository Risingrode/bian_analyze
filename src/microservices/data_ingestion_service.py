"""
数据摄取微服务
负责从多个数据源实时收集加密货币市场数据
"""

import asyncio
import aiohttp
import json
import logging
import time
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timedelta
import redis.asyncio as redis
from dataclasses import dataclass
from abc import ABC, abstractmethod
import websocket
import threading
import queue

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus
from binance_client_async import AsyncBinanceDataCollector


@dataclass
class MarketData:
    """市场数据结构"""
    symbol: str
    exchange: str
    data_type: str  # kline, ticker, depth, trade
    timestamp: int
    data: Dict[str, Any]
    metadata: Dict[str, Any]


class DataSource(ABC):
    """数据源抽象基类"""
    
    def __init__(self, name: str, config: Dict[str, Any]):
        self.name = name
        self.config = config
        self.logger = logging.getLogger(f"{name}_source")
        self.is_connected = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """连接到数据源"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    async def subscribe(self, symbols: List[str], channels: List[str]) -> bool:
        """订阅数据"""
        pass
    
    @abstractmethod
    async def unsubscribe(self, symbols: List[str], channels: List[str]):
        """取消订阅"""
        pass
    
    @abstractmethod
    async def get_data(self) -> Optional[MarketData]:
        """获取数据"""
        pass


class BinanceDataSource(DataSource):
    """币安数据源"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("binance", config)
        self.collector = AsyncBinanceDataCollector(
            api_key=config.get('api_key'),
            api_secret=config.get('api_secret'),
            max_concurrent_requests=config.get('max_concurrent_requests', 20)
        )
        self.subscriptions = set()
        self.data_queue = asyncio.Queue(maxsize=10000)
        self.ws_manager = None
    
    async def connect(self) -> bool:
        """连接到币安"""
        try:
            await self.collector._init_session()
            self.is_connected = True
            self.logger.info("✅ 币安数据源连接成功")
            return True
        except Exception as e:
            self.logger.error(f"币安数据源连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        try:
            await self.collector.close()
            self.is_connected = False
            self.logger.info("✅ 币安数据源断开连接")
        except Exception as e:
            self.logger.error(f"币安数据源断开连接失败: {e}")
    
    async def subscribe(self, symbols: List[str], channels: List[str]) -> bool:
        """订阅币安数据"""
        try:
            for symbol in symbols:
                for channel in channels:
                    subscription = f"{symbol.lower()}@{channel}"
                    self.subscriptions.add(subscription)
            
            # 启动WebSocket连接
            await self._start_websocket()
            
            self.logger.info(f"✅ 币安数据订阅成功: {len(self.subscriptions)} 个订阅")
            return True
            
        except Exception as e:
            self.logger.error(f"币安数据订阅失败: {e}")
            return False
    
    async def _start_websocket(self):
        """启动WebSocket连接"""
        try:
            from binance.streams import ThreadedWebsocketManager
            
            self.ws_manager = ThreadedWebsocketManager()
            self.ws_manager.start()
            
            # 订阅K线数据
            kline_streams = [sub for sub in self.subscriptions if "kline" in sub]
            if kline_streams:
                self.ws_manager.start_multiplex_socket(
                    callback=self._handle_kline_message,
                    streams=kline_streams
                )
            
            # 订阅深度数据
            depth_streams = [sub for sub in self.subscriptions if "depth" in sub]
            if depth_streams:
                self.ws_manager.start_multiplex_socket(
                    callback=self._handle_depth_message,
                    streams=depth_streams
                )
            
            # 订阅交易数据
            trade_streams = [sub for sub in self.subscriptions if "trade" in sub]
            if trade_streams:
                self.ws_manager.start_multiplex_socket(
                    callback=self._handle_trade_message,
                    streams=trade_streams
                )
            
            self.logger.info("✅ WebSocket连接启动成功")
            
        except Exception as e:
            self.logger.error(f"WebSocket连接启动失败: {e}")
    
    def _handle_kline_message(self, msg):
        """处理K线消息"""
        try:
            if msg.get('e') == 'kline':
                k = msg['k']
                market_data = MarketData(
                    symbol=k['s'],
                    exchange="binance",
                    data_type="kline",
                    timestamp=k['t'],
                    data={
                        'open': float(k['o']),
                        'high': float(k['h']),
                        'low': float(k['l']),
                        'close': float(k['c']),
                        'volume': float(k['v']),
                        'interval': k['i'],
                        'is_closed': k['x']
                    },
                    metadata={
                        'event_time': msg.get('E'),
                        'transaction_time': k['T']
                    }
                )
                
                try:
                    self.data_queue.put_nowait(market_data)
                except asyncio.QueueFull:
                    self.logger.warning("数据队列已满，丢弃数据")
                    
        except Exception as e:
            self.logger.error(f"处理K线消息失败: {e}")
    
    def _handle_depth_message(self, msg):
        """处理深度消息"""
        try:
            if 'bids' in msg and 'asks' in msg:
                symbol = msg.get('s', '')
                market_data = MarketData(
                    symbol=symbol,
                    exchange="binance",
                    data_type="depth",
                    timestamp=msg.get('E', time.time() * 1000),
                    data={
                        'bids': [[float(price), float(qty)] for price, qty in msg['bids']],
                        'asks': [[float(price), float(qty)] for price, qty in msg['asks']],
                        'last_update_id': msg.get('lastUpdateId')
                    },
                    metadata={
                        'first_update_id': msg.get('firstUpdateId'),
                        'final_update_id': msg.get('finalUpdateId')
                    }
                )
                
                try:
                    self.data_queue.put_nowait(market_data)
                except asyncio.QueueFull:
                    self.logger.warning("数据队列已满，丢弃数据")
                    
        except Exception as e:
            self.logger.error(f"处理深度消息失败: {e}")
    
    def _handle_trade_message(self, msg):
        """处理交易消息"""
        try:
            if msg.get('e') == 'trade':
                market_data = MarketData(
                    symbol=msg['s'],
                    exchange="binance",
                    data_type="trade",
                    timestamp=msg['T'],
                    data={
                        'price': float(msg['p']),
                        'quantity': float(msg['q']),
                        'buyer_order_id': msg['b'],
                        'seller_order_id': msg['a'],
                        'trade_id': msg['t'],
                        'is_buyer_maker': msg['m']
                    },
                    metadata={
                        'event_time': msg.get('E'),
                        'trade_time': msg.get('T')
                    }
                )
                
                try:
                    self.data_queue.put_nowait(market_data)
                except asyncio.QueueFull:
                    self.logger.warning("数据队列已满，丢弃数据")
                    
        except Exception as e:
            self.logger.error(f"处理交易消息失败: {e}")
    
    async def unsubscribe(self, symbols: List[str], channels: List[str]):
        """取消订阅"""
        try:
            for symbol in symbols:
                for channel in channels:
                    subscription = f"{symbol.lower()}@{channel}"
                    self.subscriptions.discard(subscription)
            
            self.logger.info(f"✅ 币安数据取消订阅成功")
            
        except Exception as e:
            self.logger.error(f"币安数据取消订阅失败: {e}")
    
    async def get_data(self) -> Optional[MarketData]:
        """获取数据"""
        try:
            return await asyncio.wait_for(self.data_queue.get(), timeout=1.0)
        except asyncio.TimeoutError:
            return None
        except Exception as e:
            self.logger.error(f"获取数据失败: {e}")
            return None


class CoinGeckoDataSource(DataSource):
    """CoinGecko数据源（REST API）"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("coingecko", config)
        self.base_url = "https://api.coingecko.com/api/v3"
        self.session = None
        self.rate_limiter = RateLimiter(requests_per_minute=50)
    
    async def connect(self) -> bool:
        """连接到CoinGecko"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            self.is_connected = True
            self.logger.info("✅ CoinGecko数据源连接成功")
            return True
        except Exception as e:
            self.logger.error(f"CoinGecko数据源连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        try:
            if self.session:
                await self.session.close()
            self.is_connected = False
            self.logger.info("✅ CoinGecko数据源断开连接")
        except Exception as e:
            self.logger.error(f"CoinGecko数据源断开连接失败: {e}")
    
    async def subscribe(self, symbols: List[str], channels: List[str]) -> bool:
        """订阅CoinGecko数据"""
        try:
            # CoinGecko使用ID而非符号
            self.subscriptions.update(symbols)
            self.logger.info(f"✅ CoinGecko数据订阅成功: {len(symbols)} 个币种")
            return True
        except Exception as e:
            self.logger.error(f"CoinGecko数据订阅失败: {e}")
            return False
    
    async def unsubscribe(self, symbols: List[str], channels: List[str]):
        """取消订阅"""
        try:
            for symbol in symbols:
                self.subscriptions.discard(symbol)
            self.logger.info("✅ CoinGecko数据取消订阅成功")
        except Exception as e:
            self.logger.error(f"CoinGecko数据取消订阅失败: {e}")
    
    async def get_data(self) -> Optional[MarketData]:
        """获取CoinGecko数据"""
        try:
            if not self.subscriptions:
                return None
            
            # 获取价格和市值数据
            ids = ",".join(list(self.subscriptions)[:10])  # 限制10个币种
            url = f"{self.base_url}/simple/price"
            params = {
                'ids': ids,
                'vs_currencies': 'usd',
                'include_market_cap': 'true',
                'include_24hr_vol': 'true',
                'include_24hr_change': 'true',
                'include_last_updated_at': 'true'
            }
            
            await self.rate_limiter.acquire()
            
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    # 创建市场数据
                    for coin_id, price_data in data.items():
                        market_data = MarketData(
                            symbol=coin_id,
                            exchange="coingecko",
                            data_type="ticker",
                            timestamp=int(time.time() * 1000),
                            data={
                                'price': price_data.get('usd'),
                                'market_cap': price_data.get('usd_market_cap'),
                                'volume_24h': price_data.get('usd_24h_vol'),
                                'change_24h': price_data.get('usd_24h_change'),
                                'last_updated': price_data.get('last_updated_at')
                            },
                            metadata={
                                'source': 'coingecko',
                                'coin_id': coin_id
                            }
                        )
                        
                        return market_data
                
            return None
            
        except Exception as e:
            self.logger.error(f"获取CoinGecko数据失败: {e}")
            return None


class RateLimiter:
    """速率限制器"""
    
    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.request_times = []
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        """获取请求许可"""
        async with self.lock:
            now = time.time()
            
            # 清理过期的请求记录
            self.request_times = [t for t in self.request_times if now - t < 60]
            
            # 检查是否超过限制
            if len(self.request_times) >= self.requests_per_minute:
                # 计算等待时间
                oldest_request = min(self.request_times)
                wait_time = 60 - (now - oldest_request) + 0.1
                await asyncio.sleep(wait_time)
                
                # 重新检查
                now = time.time()
                self.request_times = [t for t in self.request_times if now - t < 60]
            
            # 记录当前请求
            self.request_times.append(now)


class DataIngestionService(BaseMicroservice):
    """数据摄取微服务"""
    
    def __init__(self):
        config = ServiceConfig(
            service_name="data-ingestion",
            service_id=f"data-ingestion-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8081,
            version="2.0.0",
            description="加密货币市场数据摄取服务",
            dependencies=["redis"],
            tags={
                "type": "data_ingestion",
                "sources": "binance,coingecko",
                "data_types": "kline,ticker,depth,trade"
            }
        )
        
        super().__init__(config)
        
        # 数据源管理
        self.data_sources: Dict[str, DataSource] = {}
        self.active_sources = set()
        
        # 数据处理和路由
        self.data_processors = []
        self.data_router = DataRouter(self.redis_client)
        
        # 数据质量监控
        self.data_quality_monitor = DataQualityMonitor()
        
        # 配置参数
        self.max_data_queue_size = 100000
        self.data_retention_hours = 24
        self.quality_check_interval = 60  # 秒
    
    async def _initialize_components(self):
        """初始化数据摄取组件"""
        self.logger.info("初始化数据摄取组件...")
        
        # 初始化数据源
        await self._initialize_data_sources()
        
        # 初始化数据处理器
        await self._initialize_data_processors()
        
        # 初始化数据路由器
        await self.data_router.initialize()
        
        # 初始化数据质量监控
        await self.data_quality_monitor.initialize()
        
        self.logger.info("✅ 数据摄取组件初始化完成")
    
    async def _initialize_data_sources(self):
        """初始化数据源"""
        # 币安数据源配置
        binance_config = {
            'api_key': os.getenv('BINANCE_API_KEY'),
            'api_secret': os.getenv('BINANCE_API_SECRET'),
            'max_concurrent_requests': 50
        }
        
        binance_source = BinanceDataSource(binance_config)
        self.data_sources['binance'] = binance_source
        
        # CoinGecko数据源配置
        coingecko_config = {
            'rate_limit': 50,  # 每分钟请求数
            'timeout': 30
        }
        
        coingecko_source = CoinGeckoDataSource(coingecko_config)
        self.data_sources['coingecko'] = coingecko_source
        
        self.logger.info(f"✅ 初始化 {len(self.data_sources)} 个数据源")
    
    async def _initialize_data_processors(self):
        """初始化数据处理器"""
        # 数据验证处理器
        validation_processor = DataValidationProcessor()
        self.data_processors.append(validation_processor)
        
        # 数据转换处理器
        transformation_processor = DataTransformationProcessor()
        self.data_processors.append(transformation_processor)
        
        # 数据增强处理器
        enrichment_processor = DataEnrichmentProcessor(self.redis_client)
        self.data_processors.append(enrichment_processor)
        
        self.logger.info(f"✅ 初始化 {len(self.data_processors)} 个数据处理器")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动数据摄取业务逻辑...")
        
        # 连接所有数据源
        for name, source in self.data_sources.items():
            success = await source.connect()
            if success:
                self.active_sources.add(name)
                self.logger.info(f"✅ 数据源 {name} 连接成功")
            else:
                self.logger.error(f"❌ 数据源 {name} 连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("数据摄取主循环启动...")
        
        # 启动数据收集任务
        data_collection_tasks = []
        for source_name in self.active_sources:
            source = self.data_sources[source_name]
            task = asyncio.create_task(self._collect_data_from_source(source))
            data_collection_tasks.append(task)
        
        # 启动数据处理任务
        data_processing_task = asyncio.create_task(self._process_data_loop())
        
        # 启动数据质量监控任务
        quality_monitoring_task = asyncio.create_task(self._quality_monitoring_loop())
        
        # 等待所有任务完成
        await asyncio.gather(
            *data_collection_tasks,
            data_processing_task,
            quality_monitoring_task,
            return_exceptions=True
        )
    
    async def _collect_data_from_source(self, source: DataSource):
        """从数据源收集数据"""
        source_name = source.name
        self.logger.info(f"开始从 {source_name} 收集数据...")
        
        # 默认订阅主要交易对
        major_symbols = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'DOTUSDT']
        channels = ['kline_1m', 'ticker', 'depth20', 'trade']
        
        # 订阅数据
        await source.subscribe(major_symbols, channels)
        
        data_count = 0
        error_count = 0
        
        while not self._shutdown_event.is_set():
            try:
                # 获取数据
                market_data = await source.get_data()
                
                if market_data:
                    # 路由数据到处理队列
                    await self.data_router.route_data(market_data)
                    
                    data_count += 1
                    
                    # 更新指标
                    self.metrics.requests_total += 1
                    self.metrics.requests_success += 1
                    
                    # 每1000条数据记录一次日志
                    if data_count % 1000 == 0:
                        self.logger.info(f"从 {source_name} 收集数据: {data_count} 条")
                
                # 短暂休眠避免CPU过载
                await asyncio.sleep(0.001)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                error_count += 1
                self.metrics.requests_error += 1
                self.logger.error(f"从 {source_name} 收集数据失败: {e}")
                
                if error_count > 10:  # 连续错误超过10次，暂停该数据源
                    self.logger.error(f"数据源 {source_name} 错误过多，暂停收集")
                    break
                
                await asyncio.sleep(1)  # 错误后等待1秒
        
        self.logger.info(f"数据源 {source_name} 收集完成: {data_count} 条数据, {error_count} 个错误")
    
    async def _process_data_loop(self):
        """数据处理循环"""
        self.logger.info("数据处理循环启动...")
        
        processed_count = 0
        error_count = 0
        
        while not self._shutdown_event.is_set():
            try:
                # 从路由器获取待处理数据
                market_data = await self.data_router.get_data_for_processing(timeout=1.0)
                
                if market_data:
                    # 应用数据处理器
                    processed_data = market_data
                    
                    for processor in self.data_processors:
                        try:
                            processed_data = await processor.process(processed_data)
                            if processed_data is None:
                                break  # 处理器返回None，跳过该数据
                        except Exception as e:
                            self.logger.error(f"数据处理器 {processor.__class__.__name__} 失败: {e}")
                            processed_data = None
                            break
                    
                    if processed_data:
                        # 存储处理后的数据
                        await self._store_processed_data(processed_data)
                        
                        # 发布数据到消息总线
                        await self._publish_data(processed_data)
                        
                        processed_count += 1
                        
                        # 每1000条数据记录一次日志
                        if processed_count % 1000 == 0:
                            self.logger.info(f"数据处理进度: {processed_count} 条")
                
            except asyncio.TimeoutError:
                continue  # 没有数据，继续循环
            except asyncio.CancelledError:
                break
            except Exception as e:
                error_count += 1
                self.logger.error(f"数据处理循环异常: {e}")
                await asyncio.sleep(1)
        
        self.logger.info(f"数据处理循环完成: {processed_count} 条处理, {error_count} 个错误")
    
    async def _quality_monitoring_loop(self):
        """数据质量监控循环"""
        self.logger.info("数据质量监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 执行数据质量检查
                quality_report = await self.data_quality_monitor.check_quality()
                
                if quality_report:
                    # 记录质量报告
                    self.logger.info(f"数据质量报告: {quality_report}")
                    
                    # 如果质量低于阈值，触发告警
                    if quality_report.get('overall_score', 0) < 0.8:
                        self.logger.warning(f"数据质量低于阈值: {quality_report['overall_score']}")
                        
                        # 可以采取质量改善措施
                        await self._improve_data_quality(quality_report)
                
                await asyncio.sleep(self.quality_check_interval)
                
            except Exception as e:
                self.logger.error(f"数据质量监控异常: {e}")
                await asyncio.sleep(10)
        
        self.logger.info("数据质量监控循环完成")
    
    async def _store_processed_data(self, data: MarketData):
        """存储处理后的数据"""
        try:
            # 构建存储键
            storage_key = f"market_data:{data.exchange}:{data.symbol}:{data.data_type}"
            
            # 序列化数据
            data_dict = {
                'symbol': data.symbol,
                'exchange': data.exchange,
                'data_type': data.data_type,
                'timestamp': data.timestamp,
                'data': data.data,
                'metadata': data.metadata,
                'processed_at': int(time.time() * 1000)
            }
            
            # 存储到Redis
            await self.redis_client.lpush(storage_key, json.dumps(data_dict))
            
            # 设置过期时间（24小时）
            await self.redis_client.expire(storage_key, 86400)
            
            # 同时存储时间序列数据
            timeseries_key = f"timeseries:{data.exchange}:{data.symbol}:{data.data_type}"
            await self.redis_client.zadd(timeseries_key, {json.dumps(data_dict): data.timestamp})
            await self.redis_client.expire(timeseries_key, 86400)
            
        except Exception as e:
            self.logger.error(f"存储处理数据失败: {e}")
    
    async def _publish_data(self, data: MarketData):
        """发布数据到消息总线"""
        try:
            # 发布到Redis Pub/Sub
            channel = f"market_data:{data.exchange}:{data.data_type}"
            message = json.dumps({
                'symbol': data.symbol,
                'timestamp': data.timestamp,
                'data': data.data,
                'exchange': data.exchange
            })
            
            await self.redis_client.publish(channel, message)
            
            # 同时发布到通用市场数据频道
            await self.redis_client.publish("market_data:all", message)
            
        except Exception as e:
            self.logger.error(f"发布数据失败: {e}")
    
    async def _improve_data_quality(self, quality_report: Dict):
        """改善数据质量"""
        try:
            # 根据质量报告采取改善措施
            issues = quality_report.get('issues', [])
            
            for issue in issues:
                issue_type = issue.get('type')
                severity = issue.get('severity', 'low')
                
                if severity == 'high':
                    # 高严重性issue需要立即处理
                    if issue_type == 'missing_data':
                        # 重新获取缺失的数据
                        await self._refetch_missing_data(issue)
                    
                    elif issue_type == 'data_corruption':
                        # 清理损坏的数据
                        await self._cleanup_corrupted_data(issue)
                    
                    elif issue_type == 'source_unavailable':
                        # 切换到备用数据源
                        await self._switch_to_backup_source(issue)
                
                elif severity == 'medium':
                    # 中等严重性issue记录并监控
                    self.logger.warning(f"中等数据质量问题: {issue}")
                
                else:
                    # 低严重性issue仅记录
                    self.logger.info(f"低严重性数据质量问题: {issue}")
            
        except Exception as e:
            self.logger.error(f"改善数据质量失败: {e}")
    
    async def _refetch_missing_data(self, issue: Dict):
        """重新获取缺失的数据"""
        # 实现数据重新获取逻辑
        pass
    
    async def _cleanup_corrupted_data(self, issue: Dict):
        """清理损坏的数据"""
        # 实现数据清理逻辑
        pass
    
    async def _switch_to_backup_source(self, issue: Dict):
        """切换到备用数据源"""
        # 实现数据源切换逻辑
        pass


class DataRouter:
    """数据路由器"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
        self.processing_queue = "market_data:processing"
    
    async def initialize(self):
        """初始化路由器"""
        self.logger.info("初始化数据路由器...")
    
    async def route_data(self, data: MarketData):
        """路由数据到处理队列"""
        try:
            data_dict = {
                'symbol': data.symbol,
                'exchange': data.exchange,
                'data_type': data.data_type,
                'timestamp': data.timestamp,
                'data': data.data,
                'metadata': data.metadata
            }
            
            # 将数据推入处理队列
            await self.redis.lpush(self.processing_queue, json.dumps(data_dict))
            
            # 限制队列长度，避免内存溢出
            queue_length = await self.redis.llen(self.processing_queue)
            if queue_length > 10000:
                # 移除最老的数据
                await self.redis.rpop(self.processing_queue)
            
        except Exception as e:
            self.logger.error(f"数据路由失败: {e}")
    
    async def get_data_for_processing(self, timeout: float = 1.0) -> Optional[MarketData]:
        """获取待处理的数据"""
        try:
            result = await self.redis.brpop(self.processing_queue, timeout=timeout)
            
            if result:
                _, data_json = result
                data_dict = json.loads(data_json.decode())
                
                return MarketData(
                    symbol=data_dict['symbol'],
                    exchange=data_dict['exchange'],
                    data_type=data_dict['data_type'],
                    timestamp=data_dict['timestamp'],
                    data=data_dict['data'],
                    metadata=data_dict['metadata']
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取待处理数据失败: {e}")
            return None


class DataProcessor(ABC):
    """数据处理器抽象基类"""
    
    @abstractmethod
    async def process(self, data: MarketData) -> Optional[MarketData]:
        """处理数据"""
        pass


class DataValidationProcessor(DataProcessor):
    """数据验证处理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def process(self, data: MarketData) -> Optional[MarketData]:
        """验证数据完整性和有效性"""
        try:
            # 检查必需字段
            if not data.symbol or not data.exchange:
                self.logger.warning(f"数据缺少必需字段: symbol={data.symbol}, exchange={data.exchange}")
                return None
            
            # 检查时间戳
            current_time = int(time.time() * 1000)
            if abs(current_time - data.timestamp) > 300000:  # 5分钟偏差
                self.logger.warning(f"数据时间戳异常: {data.timestamp}")
                return None
            
            # 根据数据类型验证具体字段
            if data.data_type == 'kline':
                if not self._validate_kline_data(data.data):
                    return None
            
            elif data.data_type == 'ticker':
                if not self._validate_ticker_data(data.data):
                    return None
            
            elif data.data_type == 'trade':
                if not self._validate_trade_data(data.data):
                    return None
            
            # 添加验证通过标记
            if 'metadata' not in data.metadata:
                data.metadata['validation'] = {}
            
            data.metadata['validation']['passed'] = True
            data.metadata['validation']['validated_at'] = int(time.time() * 1000)
            
            return data
            
        except Exception as e:
            self.logger.error(f"数据验证失败: {e}")
            return None
    
    def _validate_kline_data(self, data: Dict) -> bool:
        """验证K线数据"""
        required_fields = ['open', 'high', 'low', 'close', 'volume']
        
        for field in required_fields:
            if field not in data:
                self.logger.warning(f"K线数据缺少字段: {field}")
                return False
            
            value = data[field]
            if not isinstance(value, (int, float)) or value < 0:
                self.logger.warning(f"K线数据字段值异常: {field} = {value}")
                return False
        
        # 检查价格逻辑
        if float(data['high']) < float(data['low']):
            self.logger.warning(f"K线数据价格逻辑错误: high < low")
            return False
        
        if float(data['high']) < max(float(data['open']), float(data['close'])):
            self.logger.warning(f"K线数据最高价异常")
            return False
        
        if float(data['low']) > min(float(data['open']), float(data['close'])):
            self.logger.warning(f"K线数据最低价异常")
            return False
        
        return True
    
    def _validate_ticker_data(self, data: Dict) -> bool:
        """验证行情数据"""
        if 'price' in data:
            price = float(data['price'])
            if price <= 0:
                self.logger.warning(f"行情数据价格异常: {price}")
                return False
        
        return True
    
    def _validate_trade_data(self, data: Dict) -> bool:
        """验证交易数据"""
        if 'price' in data and 'quantity' in data:
            price = float(data['price'])
            quantity = float(data['quantity'])
            
            if price <= 0 or quantity <= 0:
                self.logger.warning(f"交易数据价格或数量异常: price={price}, quantity={quantity}")
                return False
        
        return True


class DataTransformationProcessor(DataProcessor):
    """数据转换处理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def process(self, data: MarketData) -> Optional[MarketData]:
        """转换数据格式"""
        try:
            # 标准化符号格式
            data.symbol = data.symbol.upper().replace('-', '').replace('_', '')
            
            # 标准化交易所名称
            data.exchange = data.exchange.lower()
            
            # 标准化时间戳（确保是毫秒）
            if data.timestamp < 10000000000:  # 秒级时间戳
                data.timestamp *= 1000
            
            # 根据数据类型进行特定转换
            if data.data_type == 'kline':
                data = self._transform_kline_data(data)
            
            elif data.data_type == 'ticker':
                data = self._transform_ticker_data(data)
            
            elif data.data_type == 'trade':
                data = self._transform_trade_data(data)
            
            # 添加转换标记
            if 'transformation' not in data.metadata:
                data.metadata['transformation'] = {}
            
            data.metadata['transformation']['transformed'] = True
            data.metadata['transformation']['transformed_at'] = int(time.time() * 1000)
            
            return data
            
        except Exception as e:
            self.logger.error(f"数据转换失败: {e}")
            return None
    
    def _transform_kline_data(self, data: MarketData) -> MarketData:
        """转换K线数据"""
        # 确保所有价格字段都是float类型
        price_fields = ['open', 'high', 'low', 'close']
        for field in price_fields:
            if field in data.data:
                data.data[field] = float(data.data[field])
        
        # 确保成交量是float类型
        if 'volume' in data.data:
            data.data['volume'] = float(data.data['volume'])
        
        # 计算额外的派生数据
        if all(field in data.data for field in ['high', 'low']):
            data_range = data.data['high'] - data.data['low']
            if data.data['low'] > 0:
                data.data['range_percent'] = (data_range / data.data['low']) * 100
        
        return data
    
    def _transform_ticker_data(self, data: MarketData) -> MarketData:
        """转换行情数据"""
        # 标准化24小时变化百分比
        if 'change_24h' in data.data:
            data.data['change_24h_percent'] = data.data['change_24h']
            del data.data['change_24h']  # 删除旧的字段
        
        return data
    
    def _transform_trade_data(self, data: MarketData) -> MarketData:
        """转换交易数据"""
        # 计算交易价值
        if 'price' in data.data and 'quantity' in data.data:
            data.data['value'] = data.data['price'] * data.data['quantity']
        
        return data


class DataEnrichmentProcessor(DataProcessor):
    """数据增强处理器"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def process(self, data: MarketData) -> Optional[MarketData]:
        """增强数据内容"""
        try:
            # 添加市场状态信息
            await self._add_market_status(data)
            
            # 添加历史对比信息
            await self._add_historical_comparison(data)
            
            # 添加相关性信息
            await self._add_correlation_info(data)
            
            # 添加异常检测标记
            await self._add_anomaly_detection(data)
            
            # 添加增强标记
            if 'enrichment' not in data.metadata:
                data.metadata['enrichment'] = {}
            
            data.metadata['enrichment']['enriched'] = True
            data.metadata['enrichment']['enriched_at'] = int(time.time() * 1000)
            
            return data
            
        except Exception as e:
            self.logger.error(f"数据增强失败: {e}")
            return None
    
    async def _add_market_status(self, data: MarketData):
        """添加市场状态信息"""
        try:
            # 获取市场状态（牛市/熊市）
            market_status_key = f"market_status:{data.exchange}"
            market_status = await self.redis.get(market_status_key)
            
            if market_status:
                data.metadata['enrichment']['market_status'] = market_status.decode()
            
            # 获取市场波动率
            volatility_key = f"volatility:{data.exchange}:{data.symbol}:24h"
            volatility = await self.redis.get(volatility_key)
            
            if volatility:
                data.metadata['enrichment']['volatility_24h'] = float(volatility.decode())
            
        except Exception as e:
            self.logger.error(f"添加市场状态失败: {e}")
    
    async def _add_historical_comparison(self, data: MarketData):
        """添加历史对比信息"""
        try:
            # 获取历史价格数据
            history_key = f"price_history:{data.exchange}:{data.symbol}"
            
            # 获取最近7天的平均价格
            end_time = int(time.time() * 1000)
            start_time = end_time - 7 * 24 * 3600 * 1000  # 7天前
            
            # 从时间序列数据中获取历史价格
            timeseries_key = f"timeseries:{data.exchange}:{data.symbol}:ticker"
            
            # 获取范围内的数据
            historical_data = await self.redis.zrangebyscore(
                timeseries_key, start_time, end_time,
                withscores=True
            )
            
            if historical_data:
                prices = []
                for data_json, timestamp in historical_data:
                    try:
                        hist_data = json.loads(data_json.decode())
                        if 'price' in hist_data.get('data', {}):
                            prices.append(hist_data['data']['price'])
                    except:
                        continue
                
                if prices:
                    avg_price_7d = sum(prices) / len(prices)
                    current_price = data.data.get('price', avg_price_7d)
                    
                    if avg_price_7d > 0:
                        price_change_7d = ((current_price - avg_price_7d) / avg_price_7d) * 100
                        data.metadata['enrichment']['price_vs_7d_avg'] = price_change_7d
            
        except Exception as e:
            self.logger.error(f"添加历史对比失败: {e}")
    
    async def _add_correlation_info(self, data: MarketData):
        """添加相关性信息"""
        try:
            # 获取BTC相关性（如果当前数据不是BTC）
            if data.symbol != 'BTCUSDT' and data.data_type == 'ticker':
                btc_correlation_key = f"correlation:{data.exchange}:BTCUSDT:{data.symbol}:24h"
                correlation = await self.redis.get(btc_correlation_key)
                
                if correlation:
                    data.metadata['enrichment']['btc_correlation_24h'] = float(correlation.decode())
            
        except Exception as e:
            self.logger.error(f"添加相关性信息失败: {e}")
    
    async def _add_anomaly_detection(self, data: MarketData):
        """添加异常检测标记"""
        try:
            # 简单的异常检测逻辑
            if data.data_type == 'ticker' and 'price' in data.data:
                current_price = data.data['price']
                
                # 获取历史价格范围
                price_range_key = f"price_range:{data.exchange}:{data.symbol}:30d"
                price_range = await self.redis.get(price_range_key)
                
                if price_range:
                    min_price, max_price = map(float, price_range.decode().split(','))
                    
                    # 检查是否超出正常范围
                    if current_price < min_price * 0.8 or current_price > max_price * 1.2:
                        data.metadata['enrichment']['price_anomaly'] = True
                        data.metadata['enrichment']['anomaly_type'] = 'price_outlier'
                        data.metadata['enrichment']['normal_range'] = [min_price, max_price]
            
        except Exception as e:
            self.logger.error(f"异常检测失败: {e}")


class DataQualityMonitor:
    """数据质量监控器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.quality_metrics = {
            'total_records': 0,
            'valid_records': 0,
            'invalid_records': 0,
            'missing_data_count': 0,
            'late_data_count': 0,
            'duplicate_data_count': 0
        }
        self.recent_data = deque(maxlen=1000)
    
    async def initialize(self):
        """初始化质量监控"""
        self.logger.info("初始化数据质量监控...")
    
    async def check_quality(self) -> Optional[Dict]:
        """检查数据质量"""
        try:
            if self.quality_metrics['total_records'] == 0:
                return None
            
            # 计算质量分数
            valid_rate = self.quality_metrics['valid_records'] / self.quality_metrics['total_records']
            
            # 构建质量报告
            quality_report = {
                'timestamp': int(time.time() * 1000),
                'overall_score': valid_rate,
                'metrics': self.quality_metrics.copy(),
                'issues': []
            }
            
            # 识别质量问题
            if valid_rate < 0.95:  # 有效率低
                quality_report['issues'].append({
                    'type': 'low_valid_rate',
                    'severity': 'high' if valid_rate < 0.8 else 'medium',
                    'details': f'Valid rate: {valid_rate:.2%}'
                })
            
            if self.quality_metrics['missing_data_count'] > 100:
                quality_report['issues'].append({
                    'type': 'missing_data',
                    'severity': 'medium',
                    'details': f'Missing data count: {self.quality_metrics["missing_data_count"]}'
                })
            
            if self.quality_metrics['late_data_count'] > 50:
                quality_report['issues'].append({
                    'type': 'late_data',
                    'severity': 'medium',
                    'details': f'Late data count: {self.quality_metrics["late_data_count"]}'
                })
            
            # 重置计数器
            self._reset_metrics()
            
            return quality_report
            
        except Exception as e:
            self.logger.error(f"数据质量检查失败: {e}")
            return None
    
    def record_data_quality(self, is_valid: bool, data_type: str = 'unknown'):
        """记录数据质量"""
        self.quality_metrics['total_records'] += 1
        
        if is_valid:
            self.quality_metrics['valid_records'] += 1
        else:
            self.quality_metrics['invalid_records'] += 1
            
            if data_type == 'missing':
                self.quality_metrics['missing_data_count'] += 1
            elif data_type == 'late':
                self.quality_metrics['late_data_count'] += 1
            elif data_type == 'duplicate':
                self.quality_metrics['duplicate_data_count'] += 1
    
    def _reset_metrics(self):
        """重置质量指标"""
        self.quality_metrics = {
            'total_records': 0,
            'valid_records': 0,
            'invalid_records': 0,
            'missing_data_count': 0,
            'late_data_count': 0,
            'duplicate_data_count': 0
        }


class DataIngestionService(BaseMicroservice):
    """数据摄取微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="data-ingestion",
            service_id=f"data-ingestion-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8081,
            version="2.0.0",
            description="加密货币市场数据摄取服务",
            dependencies=["redis"],
            tags={
                "type": "data_ingestion",
                "sources": "binance,coingecko",
                "data_types": "kline,ticker,depth,trade"
            }
        )
        
        super().__init__(config)
        
        # 数据源管理
        self.data_sources: Dict[str, DataSource] = {}
        self.active_sources = set()
        
        # 数据处理和路由
        self.data_processors = []
        self.data_router = DataRouter(self.redis_client)
        
        # 数据质量监控
        self.data_quality_monitor = DataQualityMonitor()
        
        # 配置参数
        self.max_data_queue_size = 100000
        self.data_retention_hours = 24
        self.quality_check_interval = 60  # 秒
    
    async def _initialize_components(self):
        """初始化数据摄取组件"""
        self.logger.info("初始化数据摄取组件...")
        
        # 初始化数据源
        await self._initialize_data_sources()
        
        # 初始化数据处理器
        await self._initialize_data_processors()
        
        # 初始化数据路由器
        await self.data_router.initialize()
        
        # 初始化数据质量监控
        await self.data_quality_monitor.initialize()
        
        self.logger.info("✅ 数据摄取组件初始化完成")
    
    async def _initialize_data_sources(self):
        """初始化数据源"""
        # 币安数据源配置
        binance_config = {
            'api_key': os.getenv('BINANCE_API_KEY'),
            'api_secret': os.getenv('BINANCE_API_SECRET'),
            'max_concurrent_requests': 50
        }
        
        binance_source = BinanceDataSource(binance_config)
        self.data_sources['binance'] = binance_source
        
        # CoinGecko数据源配置
        coingecko_config = {
            'rate_limit': 50,  # 每分钟请求数
            'timeout': 30
        }
        
        coingecko_source = CoinGeckoDataSource(coingecko_config)
        self.data_sources['coingecko'] = coingecko_source
        
        self.logger.info(f"✅ 初始化 {len(self.data_sources)} 个数据源")
    
    async def _initialize_data_processors(self):
        """初始化数据处理器"""
        # 数据验证处理器
        validation_processor = DataValidationProcessor()
        self.data_processors.append(validation_processor)
        
        # 数据转换处理器
        transformation_processor = DataTransformationProcessor()
        self.data_processors.append(transformation_processor)
        
        # 数据增强处理器
        enrichment_processor = DataEnrichmentProcessor(self.redis_client)
        self.data_processors.append(enrichment_processor)
        
        self.logger.info(f"✅ 初始化 {len(self.data_processors)} 个数据处理器")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动数据摄取业务逻辑...")
        
        # 连接所有数据源
        for name, source in self.data_sources.items():
            success = await source.connect()
            if success:
                self.active_sources.add(name)
                self.logger.info(f"✅ 数据源 {name} 连接成功")
            else:
                self.logger.error(f"❌ 数据源 {name} 连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("数据摄取主循环启动...")
        
        # 启动数据收集任务
        data_collection_tasks = []
        for source_name in self.active_sources:
            source = self.data_sources[source_name]
            task = asyncio.create_task(self._collect_data_from_source(source))
            data_collection_tasks.append(task)
        
        # 启动数据处理任务
        data_processing_task = asyncio.create_task(self._process_data_loop())
        
        # 启动数据质量监控任务
        quality_monitoring_task = asyncio.create_task(self._quality_monitoring_loop())
        
        # 等待所有任务完成
        await asyncio.gather(
            *data_collection_tasks,
            data_processing_task,
            quality_monitoring_task,
            return_exceptions=True
        )
    
    async def _collect_data_from_source(self, source: DataSource):
        """从数据源收集数据"""
        source_name = source.name
        self.logger.info(f"开始从 {source_name} 收集数据...")
        
        # 默认订阅主要交易对
        major_symbols = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'DOTUSDT']
        channels = ['kline_1m', 'ticker', 'depth20', 'trade']
        
        # 订阅数据
        await source.subscribe(major_symbols, channels)
        
        data_count = 0
        error_count = 0
        
        while not self._shutdown_event.is_set():
            try:
                # 获取数据
                market_data = await source.get_data()
                
                if market_data:
                    # 路由数据到处理队列
                    await self.data_router.route_data(market_data)
                    
                    data_count += 1
                    
                    # 更新指标
                    self.metrics.requests_total += 1
                    self.metrics.requests_success += 1
                    
                    # 每1000条数据记录一次日志
                    if data_count % 1000 == 0:
                        self.logger.info(f"从 {source_name} 收集数据: {data_count} 条")
                
                # 短暂休眠避免CPU过载
                await asyncio.sleep(0.001)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                error_count += 1
                self.metrics.requests_error += 1
                self.logger.error(f"从 {source_name} 收集数据失败: {e}")
                
                if error_count > 10:  # 连续错误超过10次，暂停该数据源
                    self.logger.error(f"数据源 {source_name} 错误过多，暂停收集")
                    break
                
                await asyncio.sleep(1)  # 错误后等待1秒
        
        self.logger.info(f"数据源 {source_name} 收集完成: {data_count} 条数据, {error_count} 个错误")
    
    async def _process_data_loop(self):
        """数据处理循环"""
        self.logger.info("数据处理循环启动...")
        
        processed_count = 0
        error_count = 0
        
        while not self._shutdown_event.is_set():
            try:
                # 从路由器获取待处理数据
                market_data = await self.data_router.get_data_for_processing(timeout=1.0)
                
                if market_data:
                    # 应用数据处理器
                    processed_data = market_data
                    
                    for processor in self.data_processors:
                        try:
                            processed_data = await processor.process(processed_data)
                            if processed_data is None:
                                break  # 处理器返回None，跳过该数据
                        except Exception as e:
                            self.logger.error(f"数据处理器 {processor.__class__.__name__} 失败: {e}")
                            processed_data = None
                            break
                    
                    if processed_data:
                        # 存储处理后的数据
                        await self._store_processed_data(processed_data)
                        
                        # 发布数据到消息总线
                        await self._publish_data(processed_data)
                        
                        processed_count += 1
                        
                        # 每1000条数据记录一次日志
                        if processed_count % 1000 == 0:
                            self.logger.info(f"数据处理进度: {processed_count} 条")
                
            except asyncio.TimeoutError:
                continue  # 没有数据，继续循环
            except asyncio.CancelledError:
                break
            except Exception as e:
                error_count += 1
                self.logger.error(f"数据处理循环异常: {e}")
                await asyncio.sleep(1)
        
        self.logger.info(f"数据处理循环完成: {processed_count} 条处理, {error_count} 个错误")
    
    async def _quality_monitoring_loop(self):
        """数据质量监控循环"""
        self.logger.info("数据质量监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 执行数据质量检查
                quality_report = await self.data_quality_monitor.check_quality()
                
                if quality_report:
                    # 记录质量报告
                    self.logger.info(f"数据质量报告: {quality_report}")
                    
                    # 如果质量低于阈值，触发告警
                    if quality_report.get('overall_score', 0) < 0.8:
                        self.logger.warning(f"数据质量低于阈值: {quality_report['overall_score']}")
                        
                        # 可以采取质量改善措施
                        await self._improve_data_quality(quality_report)
                
                await asyncio.sleep(self.quality_check_interval)
                
            except Exception as e:
                self.logger.error(f"数据质量监控异常: {e}")
                await asyncio.sleep(10)
        
        self.logger.info("数据质量监控循环完成")
    
    async def _store_processed_data(self, data: MarketData):
        """存储处理后的数据"""
        try:
            # 构建存储键
            storage_key = f"market_data:{data.exchange}:{data.symbol}:{data.data_type}"
            
            # 序列化数据
            data_dict = {
                'symbol': data.symbol,
                'exchange': data.exchange,
                'data_type': data.data_type,
                'timestamp': data.timestamp,
                'data': data.data,
                'metadata': data.metadata,
                'processed_at': int(time.time() * 1000)
            }
            
            # 存储到Redis
            await self.redis.lpush(storage_key, json.dumps(data_dict))
            
            # 设置过期时间（24小时）
            await self.redis.expire(storage_key, 86400)
            
            # 同时存储时间序列数据
            timeseries_key = f"timeseries:{data.exchange}:{data.symbol}:{data.data_type}"
            await self.redis.zadd(timeseries_key, {json.dumps(data_dict): data.timestamp})
            await self.redis.expire(timeseries_key, 86400)
            
        except Exception as e:
            self.logger.error(f"存储处理数据失败: {e}")
    
    async def _publish_data(self, data: MarketData):
        """发布数据到消息总线"""
        try:
            # 发布到Redis Pub/Sub
            channel = f"market_data:{data.exchange}:{data.data_type}"
            message = json.dumps({
                'symbol': data.symbol,
                'timestamp': data.timestamp,
                'data': data.data,
                'exchange': data.exchange
            })
            
            await self.redis.publish(channel, message)
            
            # 同时发布到通用市场数据频道
            await self.redis.publish("market_data:all", message)
            
        except Exception as e:
            self.logger.error(f"发布数据失败: {e}")
    
    async def _improve_data_quality(self, quality_report: Dict):
        """改善数据质量"""
        try:
            # 根据质量报告采取改善措施
            issues = quality_report.get('issues', [])
            
            for issue in issues:
                issue_type = issue.get('type')
                severity = issue.get('severity', 'low')
                
                if severity == 'high':
                    # 高严重性issue需要立即处理
                    if issue_type == 'missing_data':
                        # 重新获取缺失的数据
                        await self._refetch_missing_data(issue)
                    
                    elif issue_type == 'data_corruption':
                        # 清理损坏的数据
                        await self._cleanup_corrupted_data(issue)
                    
                    elif issue_type == 'source_unavailable':
                        # 切换到备用数据源
                        await self._switch_to_backup_source(issue)
                
                elif severity == 'medium':
                    # 中等严重性issue记录并监控
                    self.logger.warning(f"中等数据质量问题: {issue}")
                
                else:
                    # 低严重性issue仅记录
                    self.logger.info(f"低严重性数据质量问题: {issue}")
            
        except Exception as e:
            self.logger.error(f"改善数据质量失败: {e}")
    
    async def _refetch_missing_data(self, issue: Dict):
        """重新获取缺失的数据"""
        # 实现数据重新获取逻辑
        pass
    
    async def _cleanup_corrupted_data(self, issue: Dict):
        """清理损坏的数据"""
        # 实现数据清理逻辑
        pass
    
    async def _switch_to_backup_source(self, issue: Dict):
        """切换到备用数据源"""
        # 实现数据源切换逻辑
        pass


class DataRouter:
    """数据路由器"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
        self.processing_queue = "market_data:processing"
    
    async def initialize(self):
        """初始化路由器"""
        self.logger.info("初始化数据路由器...")
    
    async def route_data(self, data: MarketData):
        """路由数据到处理队列"""
        try:
            data_dict = {
                'symbol': data.symbol,
                'exchange': data.exchange,
                'data_type': data.data_type,
                'timestamp': data.timestamp,
                'data': data.data,
                'metadata': data.metadata
            }
            
            # 将数据推入处理队列
            await self.redis.lpush(self.processing_queue, json.dumps(data_dict))
            
            # 限制队列长度，避免内存溢出
            queue_length = await self.redis.llen(self.processing_queue)
            if queue_length > 10000:
                # 移除最老的数据
                await self.redis.rpop(self.processing_queue)
            
        except Exception as e:
            self.logger.error(f"数据路由失败: {e}")
    
    async def get_data_for_processing(self, timeout: float = 1.0) -> Optional[MarketData]:
        """获取待处理的数据"""
        try:
            result = await self.redis.brpop(self.processing_queue, timeout=timeout)
            
            if result:
                _, data_json = result
                data_dict = json.loads(data_json.decode())
                
                return MarketData(
                    symbol=data_dict['symbol'],
                    exchange=data_dict['exchange'],
                    data_type=data_dict['data_type'],
                    timestamp=data_dict['timestamp'],
                    data=data_dict['data'],
                    metadata=data_dict['metadata']
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取待处理数据失败: {e}")
            return None


# 使用示例和测试
async def test_data_ingestion_service():
    """测试数据摄取服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🚀 启动数据摄取服务测试...")
    
    # 创建服务
    service = DataIngestionService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 数据摄取服务已启动，运行30秒...")
        
        # 运行一段时间
        await asyncio.sleep(30)
        
        print("🛑 停止数据摄取服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 数据摄取服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_data_ingestion_service())