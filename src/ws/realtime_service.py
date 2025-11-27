"""
WebSocket 实时数据服务

提供实时行情数据推送功能
支持自动重连、订阅管理等
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Callable, Set, Any
from datetime import datetime
from enum import Enum
import websockets
from websockets.exceptions import ConnectionClosed


class ConnectionState(Enum):
    """连接状态枚举"""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"


class StreamType(Enum):
    """数据流类型枚举"""
    TICKER = "ticker"           # 24小时ticker
    MINI_TICKER = "miniTicker"  # 精简ticker
    KLINE = "kline"             # K线
    TRADE = "trade"             # 逐笔成交
    DEPTH = "depth"             # 深度
    AGG_TRADE = "aggTrade"      # 归集成交


class RealtimeService:
    """WebSocket 实时数据服务"""
    
    # 币安 WebSocket 基础URL
    WS_BASE_URL = "wss://stream.binance.com:9443/ws"
    WS_COMBINED_URL = "wss://stream.binance.com:9443/stream"
    
    # 最大重连次数
    MAX_RECONNECT_ATTEMPTS = 10
    
    # 重连延迟（秒）
    RECONNECT_DELAYS = [1, 2, 5, 10, 30, 60, 120, 300, 600, 1800]
    
    # 心跳间隔（秒）
    HEARTBEAT_INTERVAL = 180
    
    def __init__(self):
        """初始化实时数据服务"""
        self.logger = logging.getLogger(__name__)
        
        # 连接状态
        self.state = ConnectionState.DISCONNECTED
        self._websocket = None
        
        # 订阅管理
        self._subscriptions: Dict[str, Set[str]] = {}  # {stream_name: {callback_ids}}
        self._callbacks: Dict[str, Callable] = {}       # {callback_id: callback_fn}
        
        # 重连控制
        self._reconnect_count = 0
        self._should_reconnect = True
        
        # 任务管理
        self._receive_task = None
        self._heartbeat_task = None
        
        # 数据缓存（用于断线重连后恢复）
        self._last_data: Dict[str, Any] = {}
        
        # 统计信息
        self._stats = {
            'messages_received': 0,
            'reconnect_count': 0,
            'last_message_time': None,
            'connected_since': None
        }
    
    async def connect(self) -> bool:
        """
        建立 WebSocket 连接
        
        Returns:
            是否连接成功
        """
        if self.state == ConnectionState.CONNECTED:
            self.logger.info("已经处于连接状态")
            return True
        
        self.state = ConnectionState.CONNECTING
        self._should_reconnect = True
        
        try:
            # 构建连接URL
            if self._subscriptions:
                streams = list(self._subscriptions.keys())
                url = f"{self.WS_COMBINED_URL}?streams={'/'.join(streams)}"
            else:
                url = self.WS_BASE_URL
            
            self.logger.info(f"正在连接 WebSocket: {url}")
            
            self._websocket = await websockets.connect(
                url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5
            )
            
            self.state = ConnectionState.CONNECTED
            self._reconnect_count = 0
            self._stats['connected_since'] = datetime.now()
            
            # 启动接收和心跳任务
            self._receive_task = asyncio.create_task(self._receive_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            
            self.logger.info("WebSocket 连接成功")
            return True
            
        except Exception as e:
            self.logger.error(f"WebSocket 连接失败: {e}")
            self.state = ConnectionState.DISCONNECTED
            return False
    
    async def disconnect(self):
        """断开 WebSocket 连接"""
        self.logger.info("正在断开 WebSocket 连接...")
        self._should_reconnect = False
        
        # 取消任务
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        
        # 关闭连接
        if self._websocket:
            await self._websocket.close()
            self._websocket = None
        
        self.state = ConnectionState.DISCONNECTED
        self._stats['connected_since'] = None
        self.logger.info("WebSocket 连接已断开")
    
    async def subscribe(self, symbol: str, stream_type: StreamType,
                       callback: Callable, interval: str = "1m") -> str:
        """
        订阅数据流
        
        Args:
            symbol: 交易对符号（小写）
            stream_type: 数据流类型
            callback: 数据回调函数
            interval: K线周期（仅对kline类型有效）
            
        Returns:
            订阅ID，用于取消订阅
        """
        symbol = symbol.lower()
        
        # 构建流名称
        if stream_type == StreamType.KLINE:
            stream_name = f"{symbol}@kline_{interval}"
        elif stream_type == StreamType.DEPTH:
            stream_name = f"{symbol}@depth20@100ms"
        else:
            stream_name = f"{symbol}@{stream_type.value}"
        
        # 生成回调ID
        callback_id = f"{stream_name}_{id(callback)}_{time.time()}"
        
        # 注册订阅
        if stream_name not in self._subscriptions:
            self._subscriptions[stream_name] = set()
        
        self._subscriptions[stream_name].add(callback_id)
        self._callbacks[callback_id] = callback
        
        # 如果已连接，发送订阅请求
        if self.state == ConnectionState.CONNECTED and self._websocket:
            await self._send_subscribe(stream_name)
        
        self.logger.info(f"订阅成功: {stream_name}, ID: {callback_id}")
        return callback_id
    
    async def unsubscribe(self, callback_id: str) -> bool:
        """
        取消订阅
        
        Args:
            callback_id: 订阅ID
            
        Returns:
            是否成功取消
        """
        if callback_id not in self._callbacks:
            self.logger.warning(f"订阅ID不存在: {callback_id}")
            return False
        
        # 从回调中移除
        del self._callbacks[callback_id]
        
        # 从订阅中移除
        for stream_name, callback_ids in list(self._subscriptions.items()):
            if callback_id in callback_ids:
                callback_ids.remove(callback_id)
                
                # 如果流没有任何订阅者，取消订阅
                if not callback_ids:
                    del self._subscriptions[stream_name]
                    
                    if self.state == ConnectionState.CONNECTED and self._websocket:
                        await self._send_unsubscribe(stream_name)
                
                break
        
        self.logger.info(f"取消订阅成功: {callback_id}")
        return True
    
    async def subscribe_ticker(self, symbol: str, callback: Callable) -> str:
        """订阅24小时ticker"""
        return await self.subscribe(symbol, StreamType.TICKER, callback)
    
    async def subscribe_mini_ticker(self, symbol: str, callback: Callable) -> str:
        """订阅精简ticker"""
        return await self.subscribe(symbol, StreamType.MINI_TICKER, callback)
    
    async def subscribe_kline(self, symbol: str, callback: Callable,
                             interval: str = "1m") -> str:
        """订阅K线数据"""
        return await self.subscribe(symbol, StreamType.KLINE, callback, interval)
    
    async def subscribe_trade(self, symbol: str, callback: Callable) -> str:
        """订阅逐笔成交"""
        return await self.subscribe(symbol, StreamType.TRADE, callback)
    
    async def subscribe_depth(self, symbol: str, callback: Callable) -> str:
        """订阅深度数据"""
        return await self.subscribe(symbol, StreamType.DEPTH, callback)
    
    async def subscribe_all_mini_tickers(self, callback: Callable) -> str:
        """订阅所有交易对的精简ticker"""
        stream_name = "!miniTicker@arr"
        callback_id = f"{stream_name}_{id(callback)}_{time.time()}"
        
        if stream_name not in self._subscriptions:
            self._subscriptions[stream_name] = set()
        
        self._subscriptions[stream_name].add(callback_id)
        self._callbacks[callback_id] = callback
        
        if self.state == ConnectionState.CONNECTED and self._websocket:
            await self._send_subscribe(stream_name)
        
        return callback_id
    
    async def _send_subscribe(self, stream_name: str):
        """发送订阅请求"""
        if not self._websocket:
            return
        
        message = {
            "method": "SUBSCRIBE",
            "params": [stream_name],
            "id": int(time.time() * 1000)
        }
        
        try:
            await self._websocket.send(json.dumps(message))
            self.logger.debug(f"发送订阅请求: {stream_name}")
        except Exception as e:
            self.logger.error(f"发送订阅请求失败: {e}")
    
    async def _send_unsubscribe(self, stream_name: str):
        """发送取消订阅请求"""
        if not self._websocket:
            return
        
        message = {
            "method": "UNSUBSCRIBE",
            "params": [stream_name],
            "id": int(time.time() * 1000)
        }
        
        try:
            await self._websocket.send(json.dumps(message))
            self.logger.debug(f"发送取消订阅请求: {stream_name}")
        except Exception as e:
            self.logger.error(f"发送取消订阅请求失败: {e}")
    
    async def _receive_loop(self):
        """消息接收循环"""
        while self._should_reconnect:
            try:
                if not self._websocket:
                    await asyncio.sleep(1)
                    continue
                
                message = await self._websocket.recv()
                await self._handle_message(message)
                
            except ConnectionClosed as e:
                self.logger.warning(f"WebSocket 连接断开: {e}")
                await self._handle_disconnect()
                
            except asyncio.CancelledError:
                break
                
            except Exception as e:
                self.logger.error(f"接收消息异常: {e}")
                await asyncio.sleep(1)
    
    async def _handle_message(self, message: str):
        """处理接收到的消息"""
        try:
            data = json.loads(message)
            
            self._stats['messages_received'] += 1
            self._stats['last_message_time'] = datetime.now()
            
            # 组合流格式
            if 'stream' in data:
                stream_name = data['stream']
                payload = data['data']
            else:
                # 单流格式
                if 'e' in data:  # 事件类型
                    event_type = data['e']
                    symbol = data.get('s', '').lower()
                    
                    if event_type == 'kline':
                        stream_name = f"{symbol}@kline_{data['k']['i']}"
                    else:
                        stream_name = f"{symbol}@{event_type}"
                    
                    payload = data
                else:
                    # 订阅响应
                    self.logger.debug(f"收到响应: {data}")
                    return
            
            # 缓存最新数据
            self._last_data[stream_name] = payload
            
            # 调用回调函数
            if stream_name in self._subscriptions:
                for callback_id in self._subscriptions[stream_name]:
                    if callback_id in self._callbacks:
                        callback = self._callbacks[callback_id]
                        try:
                            # 支持同步和异步回调
                            if asyncio.iscoroutinefunction(callback):
                                await callback(payload)
                            else:
                                callback(payload)
                        except Exception as e:
                            self.logger.error(f"回调执行失败: {e}")
            
            # 处理全市场ticker
            if stream_name == '!miniTicker@arr' or isinstance(payload, list):
                if '!miniTicker@arr' in self._subscriptions:
                    for callback_id in self._subscriptions['!miniTicker@arr']:
                        if callback_id in self._callbacks:
                            callback = self._callbacks[callback_id]
                            try:
                                if asyncio.iscoroutinefunction(callback):
                                    await callback(payload)
                                else:
                                    callback(payload)
                            except Exception as e:
                                self.logger.error(f"回调执行失败: {e}")
                                
        except json.JSONDecodeError as e:
            self.logger.error(f"JSON解析失败: {e}")
        except Exception as e:
            self.logger.error(f"处理消息失败: {e}")
    
    async def _handle_disconnect(self):
        """处理断开连接"""
        self.state = ConnectionState.DISCONNECTED
        self._websocket = None
        
        if self._should_reconnect:
            await self._reconnect()
    
    async def _reconnect(self):
        """重连逻辑"""
        if not self._should_reconnect:
            return
        
        self.state = ConnectionState.RECONNECTING
        
        while self._reconnect_count < self.MAX_RECONNECT_ATTEMPTS and self._should_reconnect:
            delay = self.RECONNECT_DELAYS[min(self._reconnect_count, 
                                              len(self.RECONNECT_DELAYS) - 1)]
            
            self.logger.info(f"第 {self._reconnect_count + 1} 次重连尝试，"
                           f"等待 {delay} 秒...")
            
            await asyncio.sleep(delay)
            
            self._reconnect_count += 1
            self._stats['reconnect_count'] += 1
            
            if await self.connect():
                # 重新订阅所有流
                for stream_name in self._subscriptions:
                    await self._send_subscribe(stream_name)
                
                self.logger.info("重连成功，已恢复所有订阅")
                return
        
        self.logger.error(f"重连失败，已达到最大尝试次数 {self.MAX_RECONNECT_ATTEMPTS}")
        self.state = ConnectionState.DISCONNECTED
    
    async def _heartbeat_loop(self):
        """心跳检测循环"""
        while self._should_reconnect:
            try:
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)
                
                if self.state == ConnectionState.CONNECTED and self._websocket:
                    # 发送ping
                    pong = await self._websocket.ping()
                    await asyncio.wait_for(pong, timeout=10)
                    self.logger.debug("心跳检测成功")
                    
            except asyncio.TimeoutError:
                self.logger.warning("心跳超时，准备重连")
                await self._handle_disconnect()
                
            except asyncio.CancelledError:
                break
                
            except Exception as e:
                self.logger.error(f"心跳检测异常: {e}")
    
    def get_state(self) -> ConnectionState:
        """获取连接状态"""
        return self.state
    
    def is_connected(self) -> bool:
        """是否已连接"""
        return self.state == ConnectionState.CONNECTED
    
    def get_subscriptions(self) -> List[str]:
        """获取当前订阅列表"""
        return list(self._subscriptions.keys())
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            **self._stats,
            'state': self.state.value,
            'subscriptions_count': len(self._subscriptions),
            'callbacks_count': len(self._callbacks)
        }
    
    def get_last_data(self, stream_name: str) -> Optional[Any]:
        """获取指定流的最新数据"""
        return self._last_data.get(stream_name)
    
    def clear_cache(self):
        """清空数据缓存"""
        self._last_data.clear()


class RealtimeDataManager:
    """实时数据管理器 - 简化使用的包装类"""
    
    def __init__(self):
        self.service = RealtimeService()
        self._price_data: Dict[str, float] = {}
        self._ticker_data: Dict[str, Dict] = {}
    
    async def start(self):
        """启动服务"""
        await self.service.connect()
    
    async def stop(self):
        """停止服务"""
        await self.service.disconnect()
    
    async def watch_price(self, symbol: str, 
                         on_update: Optional[Callable] = None) -> str:
        """
        监听价格变化
        
        Args:
            symbol: 交易对
            on_update: 价格更新回调
            
        Returns:
            订阅ID
        """
        def handle_ticker(data):
            price = float(data.get('c', 0))
            self._price_data[symbol.upper()] = price
            self._ticker_data[symbol.upper()] = {
                'price': price,
                'change': float(data.get('P', 0)),
                'volume': float(data.get('q', 0)),
                'high': float(data.get('h', 0)),
                'low': float(data.get('l', 0))
            }
            if on_update:
                on_update(symbol, price, self._ticker_data[symbol.upper()])
        
        return await self.service.subscribe_mini_ticker(symbol, handle_ticker)
    
    def get_price(self, symbol: str) -> Optional[float]:
        """获取当前价格"""
        return self._price_data.get(symbol.upper())
    
    def get_ticker(self, symbol: str) -> Optional[Dict]:
        """获取ticker数据"""
        return self._ticker_data.get(symbol.upper())
    
    def get_all_prices(self) -> Dict[str, float]:
        """获取所有价格"""
        return dict(self._price_data)
