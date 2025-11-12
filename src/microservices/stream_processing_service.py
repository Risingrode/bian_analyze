"""
流数据处理微服务
使用Apache Kafka构建实时流处理管道，处理高频市场数据
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import redis.asyncio as redis
import numpy as np
from collections import defaultdict, deque
import asyncio
from abc import ABC, abstractmethod

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class StreamType(Enum):
    """流数据类型"""
    MARKET_DATA = "market_data"
    ORDERBOOK = "orderbook"
    TRADES = "trades"
    INDICATORS = "indicators"
    PREDICTIONS = "predictions"
    ALERTS = "alerts"


@dataclass
class StreamEvent:
    """流事件数据结构"""
    event_type: str
    symbol: str
    timestamp: int
    data: Dict[str, Any]
    metadata: Dict[str, Any]
    source: str
    sequence_id: int


@dataclass
class ProcessingResult:
    """处理结果"""
    success: bool
    result_data: Optional[Dict[str, Any]]
    error_message: Optional[str]
    processing_time_ms: float
    timestamp: int


class StreamProcessor(ABC):
    """流处理器抽象基类"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"stream_processor_{name}")
        self.processing_count = 0
        self.error_count = 0
        self.last_processed = None
    
    @abstractmethod
    async def process(self, event: StreamEvent) -> ProcessingResult:
        """处理流事件"""
        pass
    
    def get_stats(self) -> Dict[str, Any]:
        """获取处理器统计信息"""
        return {
            'name': self.name,
            'processing_count': self.processing_count,
            'error_count': self.error_count,
            'success_rate': (self.processing_count - self.error_count) / max(self.processing_count, 1),
            'last_processed': self.last_processed
        }


class MarketDataProcessor(StreamProcessor):
    """市场数据处理器"""
    
    def __init__(self):
        super().__init__("market_data")
        self.price_cache = {}
        self.volume_stats = defaultdict(lambda: {'count': 0, 'total_volume': 0, 'avg_price': 0})
    
    async def process(self, event: StreamEvent) -> ProcessingResult:
        """处理市场数据"""
        start_time = time.time()
        
        try:
            symbol = event.symbol
            data = event.data
            
            # 验证数据完整性
            if not self._validate_market_data(data):
                return ProcessingResult(
                    success=False,
                    result_data=None,
                    error_message="Invalid market data format",
                    processing_time_ms=(time.time() - start_time) * 1000,
                    timestamp=int(time.time() * 1000)
                )
            
            # 处理价格数据
            processed_data = await self._process_price_data(symbol, data)
            
            # 更新统计信息
            self.processing_count += 1
            self.last_processed = event.timestamp
            
            # 更新价格缓存
            self.price_cache[symbol] = {
                'price': data.get('price', data.get('close')),
                'timestamp': event.timestamp,
                'volume': data.get('volume', 0)
            }
            
            # 更新交易量统计
            if 'volume' in data:
                stats = self.volume_stats[symbol]
                stats['count'] += 1
                stats['total_volume'] += data['volume']
                stats['avg_price'] = (stats['avg_price'] * (stats['count'] - 1) + data.get('price', data.get('close', 0))) / stats['count']
            
            return ProcessingResult(
                success=True,
                result_data=processed_data,
                error_message=None,
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.error_count += 1
            self.logger.error(f"市场数据处理失败: {e}")
            
            return ProcessingResult(
                success=False,
                result_data=None,
                error_message=str(e),
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
    
    def _validate_market_data(self, data: Dict) -> bool:
        """验证市场数据格式"""
        required_fields = ['symbol', 'timestamp']
        for field in required_fields:
            if field not in data:
                return False
        
        # 检查价格字段
        price_fields = ['price', 'open', 'high', 'low', 'close']
        has_price = any(field in data for field in price_fields)
        
        return has_price
    
    async def _process_price_data(self, symbol: str, data: Dict) -> Dict[str, Any]:
        """处理价格数据"""
        # 标准化价格数据
        processed_data = {
            'symbol': symbol,
            'timestamp': data['timestamp'],
            'price': data.get('price', data.get('close', 0)),
            'volume': data.get('volume', 0),
            'spread': data.get('spread', 0)
        }
        
        # 计算价格变化
        if symbol in self.price_cache:
            prev_data = self.price_cache[symbol]
            price_change = (processed_data['price'] - prev_data['price']) / prev_data['price'] * 100
            processed_data['price_change_pct'] = price_change
        
        # 添加统计信息
        if symbol in self.volume_stats:
            stats = self.volume_stats[symbol]
            processed_data['avg_price_24h'] = stats['avg_price']
            processed_data['volume_24h'] = stats['total_volume']
        
        return processed_data


class TechnicalIndicatorProcessor(StreamProcessor):
    """技术指标处理器"""
    
    def __init__(self):
        super().__init__("technical_indicators")
        self.price_windows = defaultdict(lambda: deque(maxlen=100))
        self.indicator_cache = {}
    
    async def process(self, event: StreamEvent) -> ProcessingResult:
        """计算技术指标"""
        start_time = time.time()
        
        try:
            symbol = event.symbol
            data = event.data
            
            # 只处理价格数据
            if 'price' not in data:
                return ProcessingResult(
                    success=True,
                    result_data=None,
                    error_message=None,
                    processing_time_ms=(time.time() - start_time) * 1000,
                    timestamp=int(time.time() * 1000)
                )
            
            # 更新价格窗口
            self.price_windows[symbol].append({
                'price': data['price'],
                'volume': data.get('volume', 0),
                'timestamp': event.timestamp
            })
            
            # 计算技术指标
            indicators = await self._calculate_indicators(symbol, self.price_windows[symbol])
            
            # 缓存结果
            self.indicator_cache[symbol] = indicators
            
            self.processing_count += 1
            self.last_processed = event.timestamp
            
            return ProcessingResult(
                success=True,
                result_data={
                    'symbol': symbol,
                    'indicators': indicators,
                    'timestamp': event.timestamp
                },
                error_message=None,
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.error_count += 1
            self.logger.error(f"技术指标计算失败: {e}")
            
            return ProcessingResult(
                success=False,
                result_data=None,
                error_message=str(e),
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
    
    async def _calculate_indicators(self, symbol: str, price_window: deque) -> Dict[str, float]:
        """计算技术指标"""
        if len(price_window) < 20:  # 至少需要20个数据点
            return {}
        
        prices = [item['price'] for item in price_window]
        volumes = [item['volume'] for item in price_window]
        
        indicators = {}
        
        # 简单移动平均
        if len(prices) >= 20:
            indicators['sma_20'] = np.mean(prices[-20:])
        
        if len(prices) >= 50:
            indicators['sma_50'] = np.mean(prices[-50:])
        
        # 指数移动平均
        if len(prices) >= 20:
            indicators['ema_20'] = self._calculate_ema(prices, 20)
        
        # RSI
        if len(prices) >= 14:
            indicators['rsi'] = self._calculate_rsi(prices, 14)
        
        # MACD
        if len(prices) >= 26:
            macd, signal = self._calculate_macd(prices)
            indicators['macd'] = macd
            indicators['macd_signal'] = signal
        
        # 布林带
        if len(prices) >= 20:
            bb_upper, bb_middle, bb_lower = self._calculate_bollinger_bands(prices, 20)
            indicators['bb_upper'] = bb_upper
            indicators['bb_middle'] = bb_middle
            indicators['bb_lower'] = bb_lower
        
        # 成交量指标
        if len(volumes) >= 20:
            indicators['volume_sma_20'] = np.mean(volumes[-20:])
            indicators['volume_ratio'] = volumes[-1] / indicators['volume_sma_20'] if indicators['volume_sma_20'] > 0 else 1
        
        return indicators
    
    def _calculate_ema(self, prices: List[float], period: int) -> float:
        """计算指数移动平均"""
        if len(prices) < period:
            return np.mean(prices)
        
        alpha = 2 / (period + 1)
        ema = prices[-period]
        
        for i in range(len(prices) - period + 1, len(prices)):
            ema = alpha * prices[i] + (1 - alpha) * ema
        
        return ema
    
    def _calculate_rsi(self, prices: List[float], period: int) -> float:
        """计算RSI"""
        if len(prices) < period + 1:
            return 50.0
        
        deltas = np.diff(prices[-period-1:])
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains)
        avg_loss = np.mean(losses)
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def _calculate_macd(self, prices: List[float]) -> Tuple[float, float]:
        """计算MACD"""
        if len(prices) < 26:
            return 0.0, 0.0
        
        # 计算EMA(12)和EMA(26)
        ema_12 = self._calculate_ema(prices[-12:], 12)
        ema_26 = self._calculate_ema(prices[-26:], 26)
        
        macd = ema_12 - ema_26
        
        # 计算信号线 (EMA of MACD)
        # 这里简化处理，实际应该维护MACD历史
        signal = macd * 0.8  # 近似值
        
        return macd, signal
    
    def _calculate_bollinger_bands(self, prices: List[float], period: int) -> Tuple[float, float, float]:
        """计算布林带"""
        if len(prices) < period:
            return prices[-1], prices[-1], prices[-1]
        
        recent_prices = prices[-period:]
        middle = np.mean(recent_prices)
        std = np.std(recent_prices)
        
        upper = middle + 2 * std
        lower = middle - 2 * std
        
        return upper, middle, lower


class AnomalyDetectionProcessor(StreamProcessor):
    """异常检测处理器"""
    
    def __init__(self):
        super().__init__("anomaly_detection")
        self.price_history = defaultdict(lambda: deque(maxlen=1000))
        self.anomaly_threshold = 2.5  # 2.5个标准差
        self.anomaly_count = defaultdict(int)
    
    async def process(self, event: StreamEvent) -> ProcessingResult:
        """检测异常"""
        start_time = time.time()
        
        try:
            symbol = event.symbol
            data = event.data
            
            # 只处理价格数据
            if 'price' not in data:
                return ProcessingResult(
                    success=True,
                    result_data=None,
                    error_message=None,
                    processing_time_ms=(time.time() - start_time) * 1000,
                    timestamp=int(time.time() * 1000)
                )
            
            price = data['price']
            
            # 更新价格历史
            self.price_history[symbol].append({
                'price': price,
                'timestamp': event.timestamp,
                'volume': data.get('volume', 0)
            })
            
            # 需要足够的历史数据进行异常检测
            if len(self.price_history[symbol]) < 100:
                return ProcessingResult(
                    success=True,
                    result_data={'is_anomaly': False, 'reason': 'insufficient_data'},
                    error_message=None,
                    processing_time_ms=(time.time() - start_time) * 1000,
                    timestamp=int(time.time() * 1000)
                )
            
            # 进行异常检测
            is_anomaly, anomaly_score, reason = await self._detect_anomaly(symbol, price)
            
            if is_anomaly:
                self.anomaly_count[symbol] += 1
                self.logger.warning(f"检测到异常: {symbol} - 价格: {price} - 得分: {anomaly_score:.2f}")
            
            self.processing_count += 1
            self.last_processed = event.timestamp
            
            return ProcessingResult(
                success=True,
                result_data={
                    'symbol': symbol,
                    'is_anomaly': is_anomaly,
                    'anomaly_score': anomaly_score,
                    'reason': reason,
                    'anomaly_count': self.anomaly_count[symbol]
                },
                error_message=None,
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.error_count += 1
            self.logger.error(f"异常检测失败: {e}")
            
            return ProcessingResult(
                success=False,
                result_data=None,
                error_message=str(e),
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
    
    async def _detect_anomaly(self, symbol: str, current_price: float) -> Tuple[bool, float, str]:
        """检测价格异常"""
        try:
            # 获取最近的价格数据
            recent_prices = [item['price'] for item in list(self.price_history[symbol])[-100:]]
            
            if len(recent_prices) < 50:
                return False, 0.0, "insufficient_data"
            
            # 计算统计指标
            mean_price = np.mean(recent_prices)
            std_price = np.std(recent_prices)
            
            # Z-score异常检测
            z_score = abs(current_price - mean_price) / std_price if std_price > 0 else 0
            
            # 判断是否为异常
            is_anomaly = z_score > self.anomaly_threshold
            anomaly_score = min(z_score / self.anomaly_threshold, 2.0)  # 归一化异常得分
            
            reason = "price_outlier" if is_anomaly else "normal"
            
            return is_anomaly, anomaly_score, reason
            
        except Exception as e:
            self.logger.error(f"异常检测计算失败: {e}")
            return False, 0.0, "calculation_error"


class AggregationProcessor(StreamProcessor):
    """聚合处理器"""
    
    def __init__(self):
        super().__init__("aggregation")
        self.time_windows = {
            '1m': 60 * 1000,
            '5m': 5 * 60 * 1000,
            '15m': 15 * 60 * 1000,
            '1h': 60 * 60 * 1000,
            '4h': 4 * 60 * 60 * 1000,
            '1d': 24 * 60 * 60 * 1000
        }
        
        self.aggregation_buffers = defaultdict(lambda: defaultdict(list))
        self.last_aggregation = defaultdict(lambda: defaultdict(int))
    
    async def process(self, event: StreamEvent) -> ProcessingResult:
        """聚合处理"""
        start_time = time.time()
        
        try:
            symbol = event.symbol
            data = event.data
            
            # 只处理价格数据
            if 'price' not in data:
                return ProcessingResult(
                    success=True,
                    result_data=None,
                    error_message=None,
                    processing_time_ms=(time.time() - start_time) * 1000,
                    timestamp=int(time.time() * 1000)
                )
            
            # 添加到聚合缓冲区
            for window_name, window_size in self.time_windows.items():
                window_start = (event.timestamp // window_size) * window_size
                
                if window_start > self.last_aggregation[symbol][window_name]:
                    # 新的时间窗口，处理上一个窗口的数据
                    if symbol in self.aggregation_buffers and window_name in self.aggregation_buffers[symbol]:
                        aggregation_result = await self._aggregate_window(symbol, window_name, self.aggregation_buffers[symbol][window_name])
                        
                        # 清空旧缓冲区
                        self.aggregation_buffers[symbol][window_name] = []
                        self.last_aggregation[symbol][window_name] = window_start
                    
                    # 开始新窗口
                    self.aggregation_buffers[symbol][window_name] = []
                
                # 添加当前数据到缓冲区
                self.aggregation_buffers[symbol][window_name].append({
                    'price': data['price'],
                    'volume': data.get('volume', 0),
                    'timestamp': event.timestamp
                })
            
            self.processing_count += 1
            self.last_processed = event.timestamp
            
            return ProcessingResult(
                success=True,
                result_data={'aggregation_status': 'buffered', 'symbol': symbol},
                error_message=None,
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.error_count += 1
            self.logger.error(f"聚合处理失败: {e}")
            
            return ProcessingResult(
                success=False,
                result_data=None,
                error_message=str(e),
                processing_time_ms=(time.time() - start_time) * 1000,
                timestamp=int(time.time() * 1000)
            )
    
    async def _aggregate_window(self, symbol: str, window_name: str, data_points: List[Dict]) -> Dict[str, Any]:
        """聚合时间窗口数据"""
        if not data_points:
            return {}
        
        prices = [dp['price'] for dp in data_points]
        volumes = [dp['volume'] for dp in data_points]
        
        result = {
            'symbol': symbol,
            'window': window_name,
            'open': prices[0],
            'high': max(prices),
            'low': min(prices),
            'close': prices[-1],
            'volume': sum(volumes),
            'vwap': np.average(prices, weights=volumes) if sum(volumes) > 0 else np.mean(prices),
            'data_points': len(data_points),
            'start_time': data_points[0]['timestamp'],
            'end_time': data_points[-1]['timestamp']
        }
        
        return result


class StreamProcessingEngine:
    """流处理引擎"""
    
    def __init__(self):
        self.processors = {}
        self.event_queue = asyncio.Queue(maxsize=10000)
        self.result_queue = asyncio.Queue(maxsize=10000)
        self.logger = logging.getLogger(__name__)
        
        # 性能监控
        self.processing_stats = {
            'total_events': 0,
            'processed_events': 0,
            'failed_events': 0,
            'avg_processing_time': 0.0,
            'queue_size': 0
        }
    
    def register_processor(self, stream_type: str, processor: StreamProcessor):
        """注册流处理器"""
        if stream_type not in self.processors:
            self.processors[stream_type] = []
        
        self.processors[stream_type].append(processor)
        self.logger.info(f"注册流处理器: {processor.name} for {stream_type}")
    
    async def process_event(self, event: StreamEvent) -> List[ProcessingResult]:
        """处理单个事件"""
        results = []
        
        # 找到对应的处理器
        processors = self.processors.get(event.event_type, [])
        
        for processor in processors:
            try:
                result = await processor.process(event)
                results.append(result)
                
                # 更新统计信息
                self.processing_stats['total_events'] += 1
                if result.success:
                    self.processing_stats['processed_events'] += 1
                else:
                    self.processing_stats['failed_events'] += 1
                
                # 更新平均处理时间
                self.processing_stats['avg_processing_time'] = (
                    (self.processing_stats['avg_processing_time'] * (self.processing_stats['total_events'] - 1) + 
                     result.processing_time_ms) / self.processing_stats['total_events']
                )
                
            except Exception as e:
                self.logger.error(f"流处理异常: {e}")
                
                error_result = ProcessingResult(
                    success=False,
                    result_data=None,
                    error_message=str(e),
                    processing_time_ms=0.0,
                    timestamp=int(time.time() * 1000)
                )
                results.append(error_result)
        
        return results
    
    async def process_batch(self, events: List[StreamEvent]) -> List[List[ProcessingResult]]:
        """批量处理事件"""
        tasks = []
        
        for event in events:
            task = asyncio.create_task(self.process_event(event))
            tasks.append(task)
        
        # 并发处理所有事件
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理异常
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"批处理事件 {i} 失败: {result}")
                processed_results.append([])
            else:
                processed_results.append(result)
        
        return processed_results
    
    def get_stats(self) -> Dict[str, Any]:
        """获取处理引擎统计信息"""
        processor_stats = {}
        for stream_type, processors in self.processors.items():
            processor_stats[stream_type] = [p.get_stats() for p in processors]
        
        return {
            'engine_stats': self.processing_stats.copy(),
            'processor_stats': processor_stats,
            'queue_size': self.event_queue.qsize(),
            'result_queue_size': self.result_queue.qsize()
        }


class StreamProcessingService(BaseMicroservice):
    """流数据处理微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="stream-processing",
            service_id=f"stream-processing-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8084,
            version="2.0.0",
            description="流数据处理服务 - 实时市场数据流处理和分析",
            dependencies=["redis", "data-ingestion"],
            tags={
                "type": "stream_processing",
                "processors": "market_data,technical_indicators,anomaly_detection,aggregation",
                "features": "real_time,low_latency,scalable"
            }
        )
        
        super().__init__(config)
        
        # 流处理引擎
        self.processing_engine = StreamProcessingEngine()
        
        # 数据缓冲和窗口
        self.data_buffers = defaultdict(lambda: defaultdict(deque))
        self.time_windows = {}
        
        # 实时分析
        self.real_time_analytics = RealTimeAnalytics()
        
        # 背压控制
        self.backpressure_controller = BackpressureController()
        
        # 流状态监控
        self.stream_monitor = StreamMonitor()
        
        # 配置参数
        self.batch_size = 100
        self.processing_timeout = 5.0
        self.max_queue_size = 10000
    
    async def _initialize_components(self):
        """初始化流处理组件"""
        self.logger.info("初始化流处理组件...")
        
        # 初始化流处理引擎
        await self._initialize_processing_engine()
        
        # 初始化实时分析
        await self.real_time_analytics.initialize()
        
        # 初始化背压控制
        await self.backpressure_controller.initialize()
        
        # 初始化流监控
        await self.stream_monitor.initialize()
        
        self.logger.info("✅ 流处理组件初始化完成")
    
    async def _initialize_processing_engine(self):
        """初始化流处理引擎"""
        # 注册各种流处理器
        
        # 市场数据处理器
        market_processor = MarketDataProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, market_processor)
        
        # 技术指标处理器
        indicator_processor = TechnicalIndicatorProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, indicator_processor)
        
        # 异常检测处理器
        anomaly_processor = AnomalyDetectionProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, anomaly_processor)
        
        # 聚合处理器
        aggregation_processor = AggregationProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, aggregation_processor)
        
        self.logger.info("✅ 流处理引擎初始化完成")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动流处理业务逻辑...")
        
        # 启动数据摄取
        await self._start_data_ingestion()
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("流处理主循环启动...")
        
        # 启动各种处理循环
        tasks = [
            asyncio.create_task(self._data_ingestion_loop()),
            asyncio.create_task(self._processing_loop()),
            asyncio.create_task(self._analytics_loop()),
            asyncio.create_task(self._monitoring_loop()),
            asyncio.create_task(self._backpressure_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _data_ingestion_loop(self):
        """数据摄取循环"""
        self.logger.info("数据摄取循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 从Redis获取市场数据
                market_data = await self._get_market_data_from_redis()
                
                if market_data:
                    # 创建流事件
                    event = StreamEvent(
                        event_type=StreamType.MARKET_DATA.value,
                        symbol=market_data['symbol'],
                        timestamp=market_data['timestamp'],
                        data=market_data,
                        metadata={'source': 'redis', 'ingestion_time': int(time.time() * 1000)},
                        source='redis',
                        sequence_id=int(time.time() * 1000)
                    )
                    
                    # 添加到处理队列
                    try:
                        self.processing_engine.event_queue.put_nowait(event)
                    except asyncio.QueueFull:
                        # 应用背压控制
                        await self.backpressure_controller.apply_backpressure()
                        continue
                
                # 短暂休眠避免CPU过载
                await asyncio.sleep(0.1)
                
            except Exception as e:
                self.logger.error(f"数据摄取循环异常: {e}")
                await asyncio.sleep(1)
    
    async def _processing_loop(self):
        """处理循环"""
        self.logger.info("处理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 批量获取事件
                events = []
                for _ in range(self.batch_size):
                    try:
                        event = self.processing_engine.event_queue.get_nowait()
                        events.append(event)
                    except asyncio.QueueEmpty:
                        break
                
                if events:
                    # 批量处理事件
                    results = await self.processing_engine.process_batch(events)
                    
                    # 处理结果
                    for i, event_results in enumerate(results):
                        for result in event_results:
                            if result.success and result.result_data:
                                # 发送到结果队列
                                try:
                                    self.processing_engine.result_queue.put_nowait(result.result_data)
                                except asyncio.QueueFull:
                                    # 处理结果队列满的情况
                                    pass
                                
                                # 发送到实时分析
                                await self.real_time_analytics.process_result(result.result_data)
                                
                                # 存储到Redis
                                await self._store_result(result.result_data)
                
                # 如果没有事件，短暂休眠
                if not events:
                    await asyncio.sleep(0.01)
                
            except Exception as e:
                self.logger.error(f"处理循环异常: {e}")
                await asyncio.sleep(1)
    
    async def _analytics_loop(self):
        """分析循环"""
        self.logger.info("实时分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5秒进行一次分析
                await asyncio.sleep(5)
                
                # 获取分析结果
                analytics_result = await self.real_time_analytics.get_analytics()
                
                if analytics_result:
                    # 发布分析结果
                    await self._publish_analytics(analytics_result)
                    
                    # 检查异常
                    if analytics_result.get('has_anomalies', False):
                        self.logger.warning(f"检测到异常活动: {analytics_result.get('anomaly_summary', {})}")
                
            except Exception as e:
                self.logger.error(f"分析循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _monitoring_loop(self):
        """监控循环"""
        self.logger.info("流监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒报告一次状态
                await asyncio.sleep(30)
                
                # 获取引擎统计
                stats = self.processing_engine.get_stats()
                
                # 检查背压状态
                backpressure_status = await self.backpressure_controller.get_status()
                
                # 记录状态
                self.logger.info(f"流处理状态 - 事件: {stats['engine_stats']['total_events']}, "
                               f"处理: {stats['engine_stats']['processed_events']}, "
                               f"失败: {stats['engine_stats']['failed_events']}, "
                               f"背压: {backpressure_status.get('is_active', False)}")
                
                # 发送到监控系统
                await self.stream_monitor.record_stats(stats, backpressure_status)
                
            except Exception as e:
                self.logger.error(f"监控循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _backpressure_loop(self):
        """背压控制循环"""
        self.logger.info("背压控制循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10秒检查一次背压状态
                await asyncio.sleep(10)
                
                # 检查是否需要背压控制
                queue_size = self.processing_engine.event_queue.qsize()
                
                if queue_size > self.max_queue_size * 0.8:  # 80%阈值
                    await self.backpressure_controller.activate_backpressure()
                elif queue_size < self.max_queue_size * 0.3:  # 30%阈值
                    await self.backpressure_controller.deactivate_backpressure()
                
            except Exception as e:
                self.logger.error(f"背压控制循环异常: {e}")
                await asyncio.sleep(5)
    
    # 辅助方法
    async def _get_market_data_from_redis(self) -> Optional[Dict]:
        """从Redis获取市场数据"""
        try:
            # 从市场数据频道获取数据
            # 这里简化处理，实际应该从Redis的发布/订阅获取
            
            return {
                'symbol': 'BTCUSDT',
                'price': 50000 + np.random.randn() * 100,
                'volume': 1000 + np.random.randint(-500, 500),
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取市场数据失败: {e}")
            return None
    
    async def _store_result(self, result_data: Dict):
        """存储处理结果"""
        try:
            # 存储技术指标到Redis
            if 'indicators' in result_data:
                key = f"indicators:{result_data['symbol']}"
                await self.redis.hset(key, mapping=result_data['indicators'])
                await self.redis.expire(key, 3600)  # 1小时过期
            
            # 存储异常检测结果
            if 'is_anomaly' in result_data:
                key = f"anomalies:{result_data['symbol']}"
                value = json.dumps(result_data)
                score = result_data.get('timestamp', int(time.time() * 1000))
                await self.redis.zadd(key, {value: score})
                await self.redis.expire(key, 86400)  # 24小时过期
            
            # 存储聚合结果
            if 'window' in result_data:
                key = f"aggregation:{result_data['symbol']}:{result_data['window']}"
                value = json.dumps(result_data)
                score = result_data.get('end_time', int(time.time() * 1000))
                await self.redis.zadd(key, {value: score})
                await self.redis.expire(key, 86400 * 7)  # 7天过期
            
        except Exception as e:
            self.logger.error(f"存储结果失败: {e}")
    
    async def _publish_analytics(self, analytics_result: Dict):
        """发布分析结果"""
        try:
            # 发布到Redis的发布/订阅
            channel = "stream_analytics:real_time"
            message = json.dumps(analytics_result)
            
            await self.redis.publish(channel, message)
            
        except Exception as e:
            self.logger.error(f"发布分析结果失败: {e}")
    
    async def _start_data_ingestion(self):
        """启动数据摄取"""
        # 模拟数据摄取，实际应该连接到数据源
        self.logger.info("启动数据摄取...")


class RealTimeAnalytics:
    """实时分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.analytics_data = defaultdict(lambda: defaultdict(list))
        self.anomaly_history = defaultdict(list)
        
        # 分析配置
        self.anomaly_threshold = 0.1  # 10%的异常率阈值
        self.volume_spike_threshold = 3.0  # 3倍平均交易量
    
    async def initialize(self):
        """初始化实时分析"""
        self.logger.info("初始化实时分析...")
    
    async def process_result(self, result_data: Dict):
        """处理分析结果"""
        try:
            symbol = result_data.get('symbol', 'unknown')
            
            # 根据结果类型进行分析
            if 'indicators' in result_data:
                await self._analyze_indicators(symbol, result_data['indicators'])
            
            if result_data.get('is_anomaly'):
                await self._record_anomaly(symbol, result_data)
            
            if 'volume_24h' in result_data:
                await self._analyze_volume(symbol, result_data)
            
        except Exception as e:
            self.logger.error(f"处理分析结果失败: {e}")
    
    async def _analyze_indicators(self, symbol: str, indicators: Dict):
        """分析技术指标"""
        try:
            # RSI极端值检测
            rsi = indicators.get('rsi')
            if rsi is not None:
                if rsi < 20:
                    self.logger.info(f"RSI超卖信号: {symbol} - RSI: {rsi:.1f}")
                elif rsi > 80:
                    self.logger.info(f"RSI超买信号: {symbol} - RSI: {rsi:.1f}")
            
            # MACD信号检测
            macd = indicators.get('macd')
            macd_signal = indicators.get('macd_signal')
            if macd is not None and macd_signal is not None:
                if macd > macd_signal and macd > 0:
                    self.logger.info(f"MACD看涨信号: {symbol}")
                elif macd < macd_signal and macd < 0:
                    self.logger.info(f"MACD看跌信号: {symbol}")
            
            # 布林带突破检测
            bb_position = self._calculate_bb_position(indicators)
            if bb_position is not None:
                if bb_position < 0.1:
                    self.logger.info(f"布林带下轨突破: {symbol} - 位置: {bb_position:.2f}")
                elif bb_position > 0.9:
                    self.logger.info(f"布林带上轨突破: {symbol} - 位置: {bb_position:.2f}")
            
            # 存储分析数据
            self.analytics_data[symbol]['indicators'].append({
                'timestamp': int(time.time() * 1000),
                'rsi': rsi,
                'macd': macd,
                'bb_position': bb_position
            })
            
        except Exception as e:
            self.logger.error(f"分析指标失败: {e}")
    
    async def _record_anomaly(self, symbol: str, anomaly_data: Dict):
        """记录异常"""
        try:
            anomaly_record = {
                'timestamp': anomaly_data.get('timestamp', int(time.time() * 1000)),
                'anomaly_score': anomaly_data.get('anomaly_score', 0),
                'reason': anomaly_data.get('reason', 'unknown'),
                'price': anomaly_data.get('price', 0)
            }
            
            self.anomaly_history[symbol].append(anomaly_record)
            
            # 保持最近100条记录
            if len(self.anomaly_history[symbol]) > 100:
                self.anomaly_history[symbol].pop(0)
            
            self.logger.warning(f"记录异常: {symbol} - 得分: {anomaly_record['anomaly_score']:.2f}")
            
        except Exception as e:
            self.logger.error(f"记录异常失败: {e}")
    
    async def _analyze_volume(self, symbol: str, volume_data: Dict):
        """分析交易量"""
        try:
            current_volume = volume_data.get('volume', 0)
            avg_volume = volume_data.get('volume_sma_20', current_volume)
            
            if avg_volume > 0:
                volume_ratio = current_volume / avg_volume
                
                if volume_ratio > self.volume_spike_threshold:
                    self.logger.info(f"交易量异常增长: {symbol} - 当前: {current_volume}, 平均: {avg_volume:.0f}, 比率: {volume_ratio:.1f}")
                
                # 存储交易量分析
                self.analytics_data[symbol]['volume'].append({
                    'timestamp': int(time.time() * 1000),
                    'current_volume': current_volume,
                    'avg_volume': avg_volume,
                    'volume_ratio': volume_ratio
                })
            
        except Exception as e:
            self.logger.error(f"分析交易量失败: {e}")
    
    def _calculate_bb_position(self, indicators: Dict) -> Optional[float]:
        """计算布林带位置"""
        try:
            bb_upper = indicators.get('bb_upper')
            bb_lower = indicators.get('bb_lower')
            bb_middle = indicators.get('bb_middle')
            current_price = indicators.get('price', indicators.get('close'))
            
            if all(v is not None for v in [bb_upper, bb_lower, bb_middle, current_price]):
                if bb_upper != bb_lower:
                    return (current_price - bb_lower) / (bb_upper - bb_lower)
            
            return None
            
        except Exception:
            return None
    
    async def get_analytics(self) -> Dict[str, Any]:
        """获取分析结果"""
        try:
            total_anomalies = sum(len(anomalies) for anomalies in self.anomaly_history.values())
            
            analytics_result = {
                'timestamp': int(time.time() * 1000),
                'total_anomalies': total_anomalies,
                'anomaly_rate': total_anomalies / max(sum(len(data['indicators']) for data in self.analytics_data.values()), 1),
                'symbols_analyzed': len(self.analytics_data),
                'has_anomalies': total_anomalies > 0,
                'anomaly_summary': self._generate_anomaly_summary()
            }
            
            return analytics_result
            
        except Exception as e:
            self.logger.error(f"获取分析结果失败: {e}")
            return {}
    
    def _generate_anomaly_summary(self) -> Dict[str, Any]:
        """生成异常摘要"""
        try:
            summary = {}
            
            for symbol, anomalies in self.anomaly_history.items():
                if anomalies:
                    recent_anomalies = anomalies[-10:]  # 最近10个异常
                    avg_score = np.mean([a['anomaly_score'] for a in recent_anomalies])
                    
                    summary[symbol] = {
                        'total_count': len(anomalies),
                        'recent_count': len(recent_anomalies),
                        'avg_score': avg_score,
                        'max_score': max([a['anomaly_score'] for a in recent_anomalies]) if recent_anomalies else 0
                    }
            
            return summary
            
        except Exception as e:
            self.logger.error(f"生成异常摘要失败: {e}")
            return {}


class BackpressureController:
    """背压控制器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.is_active = False
        self.backpressure_level = 0  # 0-10，背压等级
        self.last_adjustment = 0
    
    async def initialize(self):
        """初始化背压控制"""
        self.logger.info("初始化背压控制...")
    
    async def apply_backpressure(self):
        """应用背压"""
        if not self.is_active:
            self.is_active = True
            self.backpressure_level = min(self.backpressure_level + 1, 10)
            self.last_adjustment = int(time.time())
            
            self.logger.warning(f"应用背压控制 - 等级: {self.backpressure_level}")
    
    async def activate_backpressure(self):
        """激活背压"""
        await self.apply_backpressure()
    
    async def deactivate_backpressure(self):
        """停用背压"""
        if self.is_active:
            self.is_active = False
            self.backpressure_level = max(self.backpressure_level - 1, 0)
            self.last_adjustment = int(time.time())
            
            self.logger.info(f"停用背压控制 - 等级: {self.backpressure_level}")
    
    async def get_status(self) -> Dict[str, Any]:
        """获取背压状态"""
        return {
            'is_active': self.is_active,
            'backpressure_level': self.backpressure_level,
            'last_adjustment': self.last_adjustment
        }


class StreamMonitor:
    """流监控器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.monitoring_data = defaultdict(list)
    
    async def initialize(self):
        """初始化流监控"""
        self.logger.info("初始化流监控...")
    
    async def record_stats(self, engine_stats: Dict, backpressure_status: Dict):
        """记录统计信息"""
        try:
            timestamp = int(time.time() * 1000)
            
            record = {
                'timestamp': timestamp,
                'engine_stats': engine_stats,
                'backpressure_status': backpressure_status
            }
            
            # 存储监控数据
            self.monitoring_data['engine_stats'].append(record)
            
            # 保持最近100条记录
            if len(self.monitoring_data['engine_stats']) > 100:
                self.monitoring_data['engine_stats'].pop(0)
            
            # 检查异常情况
            await self._check_alerts(record)
            
        except Exception as e:
            self.logger.error(f"记录统计信息失败: {e}")
    
    async def _check_alerts(self, record: Dict):
        """检查告警条件"""
        try:
            engine_stats = record.get('engine_stats', {})
            backpressure_status = record.get('backpressure_status', {})
            
            # 检查处理失败率
            total_events = engine_stats.get('total_events', 0)
            failed_events = engine_stats.get('failed_events', 0)
            
            if total_events > 0:
                failure_rate = failed_events / total_events
                if failure_rate > 0.1:  # 失败率超过10%
                    self.logger.warning(f"流处理失败率过高: {failure_rate:.1%}")
            
            # 检查背压状态
            if backpressure_status.get('is_active', False) and backpressure_status.get('backpressure_level', 0) > 7:
                self.logger.warning(f"背压等级过高: {backpressure_status['backpressure_level']}")
            
            # 检查队列积压
            queue_size = engine_stats.get('queue_size', 0)
            if queue_size > 8000:  # 队列使用超过80%
                self.logger.warning(f"队列积压严重: {queue_size}")
            
        except Exception as e:
            self.logger.error(f"检查告警失败: {e}")


class StreamProcessingService(BaseMicroservice):
    """流数据处理微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="stream-processing",
            service_id=f"stream-processing-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8084,
            version="2.0.0",
            description="流数据处理服务 - 实时市场数据流处理和分析",
            dependencies=["redis", "data-ingestion"],
            tags={
                "type": "stream_processing",
                "processors": "market_data,technical_indicators,anomaly_detection,aggregation",
                "features": "real_time,low_latency,scalable"
            }
        )
        
        super().__init__(config)
        
        # 流处理引擎
        self.processing_engine = StreamProcessingEngine()
        
        # 数据缓冲和窗口
        self.data_buffers = defaultdict(lambda: defaultdict(deque))
        self.time_windows = {}
        
        # 实时分析
        self.real_time_analytics = RealTimeAnalytics()
        
        # 背压控制
        self.backpressure_controller = BackpressureController()
        
        # 流状态监控
        self.stream_monitor = StreamMonitor()
        
        # 配置参数
        self.batch_size = 100
        self.processing_timeout = 5.0
        self.max_queue_size = 10000
    
    async def _initialize_components(self):
        """初始化流处理组件"""
        self.logger.info("初始化流处理组件...")
        
        # 初始化流处理引擎
        await self._initialize_processing_engine()
        
        # 初始化实时分析
        await self.real_time_analytics.initialize()
        
        # 初始化背压控制
        await self.backpressure_controller.initialize()
        
        # 初始化流监控
        await self.stream_monitor.initialize()
        
        self.logger.info("✅ 流处理组件初始化完成")
    
    async def _initialize_processing_engine(self):
        """初始化流处理引擎"""
        # 注册各种流处理器
        
        # 市场数据处理器
        market_processor = MarketDataProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, market_processor)
        
        # 技术指标处理器
        indicator_processor = TechnicalIndicatorProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, indicator_processor)
        
        # 异常检测处理器
        anomaly_processor = AnomalyDetectionProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, anomaly_processor)
        
        # 聚合处理器
        aggregation_processor = AggregationProcessor()
        self.processing_engine.register_processor(StreamType.MARKET_DATA.value, aggregation_processor)
        
        self.logger.info("✅ 流处理引擎初始化完成")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动流处理业务逻辑...")
        
        # 启动数据摄取
        await self._start_data_ingestion()
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("流处理主循环启动...")
        
        # 启动各种处理循环
        tasks = [
            asyncio.create_task(self._data_ingestion_loop()),
            asyncio.create_task(self._processing_loop()),
            asyncio.create_task(self._analytics_loop()),
            asyncio.create_task(self._monitoring_loop()),
            asyncio.create_task(self._backpressure_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _data_ingestion_loop(self):
        """数据摄取循环"""
        self.logger.info("数据摄取循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 从Redis获取市场数据
                market_data = await self._get_market_data_from_redis()
                
                if market_data:
                    # 创建流事件
                    event = StreamEvent(
                        event_type=StreamType.MARKET_DATA.value,
                        symbol=market_data['symbol'],
                        timestamp=market_data['timestamp'],
                        data=market_data,
                        metadata={'source': 'redis', 'ingestion_time': int(time.time() * 1000)},
                        source='redis',
                        sequence_id=int(time.time() * 1000)
                    )
                    
                    # 添加到处理队列
                    try:
                        self.processing_engine.event_queue.put_nowait(event)
                    except asyncio.QueueFull:
                        # 应用背压控制
                        await self.backpressure_controller.apply_backpressure()
                        continue
                
                # 短暂休眠避免CPU过载
                await asyncio.sleep(0.1)
                
            except Exception as e:
                self.logger.error(f"数据摄取循环异常: {e}")
                await asyncio.sleep(1)
    
    async def _processing_loop(self):
        """处理循环"""
        self.logger.info("处理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 批量获取事件
                events = []
                for _ in range(self.batch_size):
                    try:
                        event = self.processing_engine.event_queue.get_nowait()
                        events.append(event)
                    except asyncio.QueueEmpty:
                        break
                
                if events:
                    # 批量处理事件
                    results = await self.processing_engine.process_batch(events)
                    
                    # 处理结果
                    for i, event_results in enumerate(results):
                        for result in event_results:
                            if result.success and result.result_data:
                                # 发送到结果队列
                                try:
                                    self.processing_engine.result_queue.put_nowait(result.result_data)
                                except asyncio.QueueFull:
                                    # 处理结果队列满的情况
                                    pass
                                
                                # 发送到实时分析
                                await self.real_time_analytics.process_result(result.result_data)
                                
                                # 存储到Redis
                                await self._store_result(result.result_data)
                
                # 如果没有事件，短暂休眠
                if not events:
                    await asyncio.sleep(0.01)
                
            except Exception as e:
                self.logger.error(f"处理循环异常: {e}")
                await asyncio.sleep(1)
    
    async def _analytics_loop(self):
        """分析循环"""
        self.logger.info("实时分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5秒进行一次分析
                await asyncio.sleep(5)
                
                # 获取分析结果
                analytics_result = await self.real_time_analytics.get_analytics()
                
                if analytics_result:
                    # 发布分析结果
                    await self._publish_analytics(analytics_result)
                    
                    # 检查异常
                    if analytics_result.get('has_anomalies', False):
                        self.logger.warning(f"检测到异常活动: {analytics_result.get('anomaly_summary', {})}")
                
            except Exception as e:
                self.logger.error(f"分析循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _monitoring_loop(self):
        """监控循环"""
        self.logger.info("流监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒报告一次状态
                await asyncio.sleep(30)
                
                # 获取引擎统计
                stats = self.processing_engine.get_stats()
                
                # 检查背压状态
                backpressure_status = await self.backpressure_controller.get_status()
                
                # 记录状态
                self.logger.info(f"流处理状态 - 事件: {stats['engine_stats']['total_events']}, "
                               f"处理: {stats['engine_stats']['processed_events']}, "
                               f"失败: {stats['engine_stats']['failed_events']}, "
                               f"背压: {backpressure_status.get('is_active', False)}")
                
                # 发送到监控系统
                await self.stream_monitor.record_stats(stats, backpressure_status)
                
            except Exception as e:
                self.logger.error(f"监控循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _backpressure_loop(self):
        """背压控制循环"""
        self.logger.info("背压控制循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10秒检查一次背压状态
                await asyncio.sleep(10)
                
                # 检查是否需要背压控制
                queue_size = self.processing_engine.event_queue.qsize()
                
                if queue_size > self.max_queue_size * 0.8:  # 80%阈值
                    await self.backpressure_controller.activate_backpressure()
                elif queue_size < self.max_queue_size * 0.3:  # 30%阈值
                    await self.backpressure_controller.deactivate_backpressure()
                
            except Exception as e:
                self.logger.error(f"背压控制循环异常: {e}")
                await asyncio.sleep(5)
    
    # 辅助方法
    async def _get_market_data_from_redis(self) -> Optional[Dict]:
        """从Redis获取市场数据"""
        try:
            # 从市场数据频道获取数据
            # 这里简化处理，实际应该从Redis的发布/订阅获取
            
            return {
                'symbol': 'BTCUSDT',
                'price': 50000 + np.random.randn() * 100,
                'volume': 1000 + np.random.randint(-500, 500),
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取市场数据失败: {e}")
            return None
    
    async def _store_result(self, result_data: Dict):
        """存储处理结果"""
        try:
            # 存储技术指标到Redis
            if 'indicators' in result_data:
                key = f"indicators:{result_data['symbol']}"
                await self.redis.hset(key, mapping=result_data['indicators'])
                await self.redis.expire(key, 3600)  # 1小时过期
            
            # 存储异常检测结果
            if 'is_anomaly' in result_data:
                key = f"anomalies:{result_data['symbol']}"
                value = json.dumps(result_data)
                score = result_data.get('timestamp', int(time.time() * 1000))
                await self.redis.zadd(key, {value: score})
                await self.redis.expire(key, 86400)  # 24小时过期
            
            # 存储聚合结果
            if 'window' in result_data:
                key = f"aggregation:{result_data['symbol']}:{result_data['window']}"
                value = json.dumps(result_data)
                score = result_data.get('end_time', int(time.time() * 1000))
                await self.redis.zadd(key, {value: score})
                await self.redis.expire(key, 86400 * 7)  # 7天过期
            
        except Exception as e:
            self.logger.error(f"存储结果失败: {e}")
    
    async def _publish_analytics(self, analytics_result: Dict):
        """发布分析结果"""
        try:
            # 发布到Redis的发布/订阅
            channel = "stream_analytics:real_time"
            message = json.dumps(analytics_result)
            
            await self.redis.publish(channel, message)
            
        except Exception as e:
            self.logger.error(f"发布分析结果失败: {e}")
    
    async def _start_data_ingestion(self):
        """启动数据摄取"""
        # 模拟数据摄取，实际应该连接到数据源
        self.logger.info("启动数据摄取...")


class RealTimeAnalytics:
    """实时分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.analytics_data = defaultdict(lambda: defaultdict(list))
        self.anomaly_history = defaultdict(list)
        
        # 分析配置
        self.anomaly_threshold = 0.1  # 10%的异常率阈值
        self.volume_spike_threshold = 3.0  # 3倍平均交易量
    
    async def initialize(self):
        """初始化实时分析"""
        self.logger.info("初始化实时分析...")
    
    async def process_result(self, result_data: Dict):
        """处理分析结果"""
        try:
            symbol = result_data.get('symbol', 'unknown')
            
            # 根据结果类型进行分析
            if 'indicators' in result_data:
                await self._analyze_indicators(symbol, result_data['indicators'])
            
            if result_data.get('is_anomaly'):
                await self._record_anomaly(symbol, result_data)
            
            if 'volume_24h' in result_data:
                await self._analyze_volume(symbol, result_data)
            
        except Exception as e:
            self.logger.error(f"处理分析结果失败: {e}")
    
    async def _analyze_indicators(self, symbol: str, indicators: Dict):
        """分析技术指标"""
        try:
            # RSI极端值检测
            rsi = indicators.get('rsi')
            if rsi is not None:
                if rsi < 20:
                    self.logger.info(f"RSI超卖信号: {symbol} - RSI: {rsi:.1f}")
                elif rsi > 80:
                    self.logger.info(f"RSI超买信号: {symbol} - RSI: {rsi:.1f}")
            
            # MACD信号检测
            macd = indicators.get('macd')
            macd_signal = indicators.get('macd_signal')
            if macd is not None and macd_signal is not None:
                if macd > macd_signal and macd > 0:
                    self.logger.info(f"MACD看涨信号: {symbol}")
                elif macd < macd_signal and macd < 0:
                    self.logger.info(f"MACD看跌信号: {symbol}")
            
            # 布林带突破检测
            bb_position = self._calculate_bb_position(indicators)
            if bb_position is not None:
                if bb_position < 0.1:
                    self.logger.info(f"布林带下轨突破: {symbol} - 位置: {bb_position:.2f}")
                elif bb_position > 0.9:
                    self.logger.info(f"布林带上轨突破: {symbol} - 位置: {bb_position:.2f}")
            
            # 存储分析数据
            self.analytics_data[symbol]['indicators'].append({
                'timestamp': int(time.time() * 1000),
                'rsi': rsi,
                'macd': macd,
                'bb_position': bb_position
            })
            
        except Exception as e:
            self.logger.error(f"分析指标失败: {e}")
    
    async def _record_anomaly(self, symbol: str, anomaly_data: Dict):
        """记录异常"""
        try:
            anomaly_record = {
                'timestamp': anomaly_data.get('timestamp', int(time.time() * 1000)),
                'anomaly_score': anomaly_data.get('anomaly_score', 0),
                'reason': anomaly_data.get('reason', 'unknown'),
                'price': anomaly_data.get('price', 0)
            }
            
            self.anomaly_history[symbol].append(anomaly_record)
            
            # 保持最近100条记录
            if len(self.anomaly_history[symbol]) > 100:
                self.anomaly_history[symbol].pop(0)
            
            self.logger.warning(f"记录异常: {symbol} - 得分: {anomaly_record['anomaly_score']:.2f}")
            
        except Exception as e:
            self.logger.error(f"记录异常失败: {e}")
    
    async def _analyze_volume(self, symbol: str, volume_data: Dict):
        """分析交易量"""
        try:
            current_volume = volume_data.get('volume', 0)
            avg_volume = volume_data.get('volume_sma_20', current_volume)
            
            if avg_volume > 0:
                volume_ratio = current_volume / avg_volume
                
                if volume_ratio > self.volume_spike_threshold:
                    self.logger.info(f"交易量异常增长: {symbol} - 当前: {current_volume}, 平均: {avg_volume:.0f}, 比率: {volume_ratio:.1f}")
                
                # 存储交易量分析
                self.analytics_data[symbol]['volume'].append({
                    'timestamp': int(time.time() * 1000),
                    'current_volume': current_volume,
                    'avg_volume': avg_volume,
                    'volume_ratio': volume_ratio
                })
            
        except Exception as e:
            self.logger.error(f"分析交易量失败: {e}")
    
    def _calculate_bb_position(self, indicators: Dict) -> Optional[float]:
        """计算布林带位置"""
        try:
            bb_upper = indicators.get('bb_upper')
            bb_lower = indicators.get('bb_lower')
            bb_middle = indicators.get('bb_middle')
            current_price = indicators.get('price', indicators.get('close'))
            
            if all(v is not None for v in [bb_upper, bb_lower, bb_middle, current_price]):
                if bb_upper != bb_lower:
                    return (current_price - bb_lower) / (bb_upper - bb_lower)
            
            return None
            
        except Exception:
            return None
    
    async def get_analytics(self) -> Dict[str, Any]:
        """获取分析结果"""
        try:
            total_anomalies = sum(len(anomalies) for anomalies in self.anomaly_history.values())
            
            analytics_result = {
                'timestamp': int(time.time() * 1000),
                'total_anomalies': total_anomalies,
                'anomaly_rate': total_anomalies / max(sum(len(data['indicators']) for data in self.analytics_data.values()), 1),
                'symbols_analyzed': len(self.analytics_data),
                'has_anomalies': total_anomalies > 0,
                'anomaly_summary': self._generate_anomaly_summary()
            }
            
            return analytics_result
            
        except Exception as e:
            self.logger.error(f"获取分析结果失败: {e}")
            return {}
    
    def _generate_anomaly_summary(self) -> Dict[str, Any]:
        """生成异常摘要"""
        try:
            summary = {}
            
            for symbol, anomalies in self.anomaly_history.items():
                if anomalies:
                    recent_anomalies = anomalies[-10:]  # 最近10个异常
                    avg_score = np.mean([a['anomaly_score'] for a in recent_anomalies])
                    
                    summary[symbol] = {
                        'total_count': len(anomalies),
                        'recent_count': len(recent_anomalies),
                        'avg_score': avg_score,
                        'max_score': max([a['anomaly_score'] for a in recent_anomalies]) if recent_anomalies else 0
                    }
            
            return summary
            
        except Exception as e:
            self.logger.error(f"生成异常摘要失败: {e}")
            return {}


class BackpressureController:
    """背压控制器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.is_active = False
        self.backpressure_level = 0  # 0-10，背压等级
        self.last_adjustment = 0
    
    async def initialize(self):
        """初始化背压控制"""
        self.logger.info("初始化背压控制...")
    
    async def apply_backpressure(self):
        """应用背压"""
        if not self.is_active:
            self.is_active = True
            self.backpressure_level = min(self.backpressure_level + 1, 10)
            self.last_adjustment = int(time.time())
            
            self.logger.warning(f"应用背压控制 - 等级: {self.backpressure_level}")
    
    async def activate_backpressure(self):
        """激活背压"""
        await self.apply_backpressure()
    
    async def deactivate_backpressure(self):
        """停用背压"""
        if self.is_active:
            self.is_active = False
            self.backpressure_level = max(self.backpressure_level - 1, 0)
            self.last_adjustment = int(time.time())
            
            self.logger.info(f"停用背压控制 - 等级: {self.backpressure_level}")
    
    async def get_status(self) -> Dict[str, Any]:
        """获取背压状态"""
        return {
            'is_active': self.is_active,
            'backpressure_level': self.backpressure_level,
            'last_adjustment': self.last_adjustment
        }


class StreamMonitor:
    """流监控器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.monitoring_data = defaultdict(list)
    
    async def initialize(self):
        """初始化流监控"""
        self.logger.info("初始化流监控...")
    
    async def record_stats(self, engine_stats: Dict, backpressure_status: Dict):
        """记录统计信息"""
        try:
            timestamp = int(time.time() * 1000)
            
            record = {
                'timestamp': timestamp,
                'engine_stats': engine_stats,
                'backpressure_status': backpressure_status
            }
            
            # 存储监控数据
            self.monitoring_data['engine_stats'].append(record)
            
            # 保持最近100条记录
            if len(self.monitoring_data['engine_stats']) > 100:
                self.monitoring_data['engine_stats'].pop(0)
            
            # 检查异常情况
            await self._check_alerts(record)
            
        except Exception as e:
            self.logger.error(f"记录统计信息失败: {e}")
    
    async def _check_alerts(self, record: Dict):
        """检查告警条件"""
        try:
            engine_stats = record.get('engine_stats', {})
            backpressure_status = record.get('backpressure_status', {})
            
            # 检查处理失败率
            total_events = engine_stats.get('total_events', 0)
            failed_events = engine_stats.get('failed_events', 0)
            
            if total_events > 0:
                failure_rate = failed_events / total_events
                if failure_rate > 0.1:  # 失败率超过10%
                    self.logger.warning(f"流处理失败率过高: {failure_rate:.1%}")
            
            # 检查背压状态
            if backpressure_status.get('is_active', False) and backpressure_status.get('backpressure_level', 0) > 7:
                self.logger.warning(f"背压等级过高: {backpressure_status['backpressure_level']}")
            
            # 检查队列积压
            queue_size = engine_stats.get('queue_size', 0)
            if queue_size > 8000:  # 队列使用超过80%
                self.logger.warning(f"队列积压严重: {queue_size}")
            
        except Exception as e:
            self.logger.error(f"检查告警失败: {e}")


# 使用示例和测试
async def test_stream_processing_service():
    """测试流处理服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🌊 启动流处理服务测试...")
    
    # 创建服务
    service = StreamProcessingService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 流处理服务已启动，运行30秒...")
        
        # 运行一段时间
        await asyncio.sleep(30)
        
        # 获取统计信息
        stats = service.processing_engine.get_stats()
        print(f"\n📊 流处理统计:")
        print(f"  总事件数: {stats['engine_stats']['total_events']}")
        print(f"  处理成功: {stats['engine_stats']['processed_events']}")
        print(f"  处理失败: {stats['engine_stats']['failed_events']}")
        print(f"  平均处理时间: {stats['engine_stats']['avg_processing_time']:.1f}ms")
        
        # 获取处理器统计
        for stream_type, processor_stats in stats['processor_stats'].items():
            print(f"\n  {stream_type} 处理器:")
            for stat in processor_stats:
                print(f"    {stat['name']}: 处理{stat['processing_count']}次, 成功率{stat['success_rate']:.1%}")
        
        print("\n🛑 停止流处理服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 流处理服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_stream_processing_service())