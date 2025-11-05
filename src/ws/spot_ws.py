"""
Spot WebSocket client (Binance) with combined streams

Refs:
- WebSocket Streams: https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams

Features:
- Subscribe/unsubscribe kline and miniTicker streams
- Single combined connection with automatic reconnect + backoff
- Thread-safe callbacks; lightweight and dependency-free (uses websockets)
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from typing import Callable, Dict, List, Optional, Set

import websockets


StreamCallback = Callable[[Dict], None]


class AsyncSpotWSClient:
    def __init__(self, base_url: str = "wss://stream.binance.com:9443"):
        self.base_url = base_url.rstrip("/")
        self.logger = logging.getLogger(__name__)
        self._streams: Set[str] = set()
        self._callbacks: Dict[str, List[StreamCallback]] = {}
        self._task: Optional[asyncio.Task] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._restart_event: Optional[asyncio.Event] = None
        self._stop = False

    # -------- Public API --------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run_loop, name="spot-ws-loop", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._signal_restart(), self._loop)
        if self._thread:
            self._thread.join(timeout=2)

    def subscribe_kline(self, symbol: str, interval: str, callback: StreamCallback):
        symbol = symbol.lower()
        stream = f"{symbol}@kline_{interval}"
        self._add_stream(stream, callback)

    def subscribe_mini_ticker(self, symbol: str, callback: StreamCallback):
        symbol = symbol.lower()
        stream = f"{symbol}@miniTicker"
        self._add_stream(stream, callback)

    # -------- Internal --------
    def _add_stream(self, stream: str, callback: StreamCallback):
        self.start()
        # wait loop ready
        for _ in range(50):
            if self._loop is not None:
                break
            time.sleep(0.02)
        if self._loop is None:
            self.logger.error("Spot WS loop not ready")
            return
        def _submit():
            self._streams.add(stream)
            self._callbacks.setdefault(stream, []).append(callback)
            return self._signal_restart()
        asyncio.run_coroutine_threadsafe(_submit(), self._loop)

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._restart_event = asyncio.Event()
        self._task = self._loop.create_task(self._runner())
        try:
            self._loop.run_until_complete(self._task)
        finally:
            pending = asyncio.all_tasks(self._loop)
            for t in pending:
                t.cancel()
            try:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            self._loop.stop()
            self._loop.close()

    async def _signal_restart(self):
        if self._restart_event:
            self._restart_event.set()

    async def _runner(self):
        backoff = 1
        while not self._stop:
            try:
                if not self._streams:
                    # no streams -> wait for subscribe
                    self._restart_event.clear()
                    await self._restart_event.wait()
                    continue

                url = self._build_url()
                self.logger.info(f"Spot WS connecting: {url}")
                async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                    self.logger.info("Spot WS connected")
                    backoff = 1
                    await self._read_loop(ws)
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.warning(f"Spot WS error: {e}")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    async def _read_loop(self, ws: websockets.WebSocketClientProtocol):
        assert self._restart_event is not None
        self._restart_event.clear()
        while not self._stop:
            # restart requested -> break to reconnect
            if self._restart_event.is_set():
                self.logger.info("Spot WS restart requested")
                break
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=30)
            except asyncio.TimeoutError:
                # keepalive ping by sending nothing; loop continues
                continue
            if not msg:
                continue
            try:
                payload = json.loads(msg)
            except Exception:
                continue
            # Combined stream wraps data in {stream, data}
            if 'data' in payload and 'stream' in payload:
                stream = payload['stream']
                data = payload['data']
            else:
                # single stream
                stream = None
                data = payload

            await self._dispatch(stream, data)

    async def _dispatch(self, stream: Optional[str], data: Dict):
        # Determine event type
        et = data.get('e')
        if et == 'kline':
            k = data.get('k', {})
            # 确保所有必要字段都存在
            if not k:
                self.logger.warning(f"K线数据缺少'k'字段: {data}")
                return
            
            norm = {
                'symbol': k.get('s', ''),
                'timestamp': k.get('t', 0),  # 开始时间（毫秒）
                'open': k.get('o', '0'),
                'high': k.get('h', '0'),
                'low': k.get('l', '0'),
                'close': k.get('c', '0'),
                'volume': k.get('v', '0'),
                'is_closed': k.get('x', False),  # K线是否完结
                'interval': k.get('i', '')
            }
            sname = (stream or '').split('@')[0] if stream else (k.get('s') or '').lower()
            sstream = f"{sname}@kline_{k.get('i')}"
            self.logger.debug(f"分发K线数据: {sstream}, closed={norm['is_closed']}, ts={norm['timestamp']}")
            await self._emit(sstream, norm)
        elif et in ('24hrMiniTicker', '24hrTicker'):
            norm = {
                'symbol': data.get('s', ''),
                'close': data.get('c', '0'),
                'open': data.get('o', '0'),
                'high': data.get('h', '0'),
                'low': data.get('l', '0'),
                'volume': data.get('v', '0'),
                'change': data.get('p', '0'),
                'change_percent': data.get('P', '0')
            }
            sname = (stream or '').split('@')[0] if stream else (data.get('s') or '').lower()
            sstream = f"{sname}@miniTicker"
            await self._emit(sstream, norm)
        else:
            # ignore other events for now
            self.logger.debug(f"忽略事件类型: {et}")
            return

    async def _emit(self, stream: str, obj: Dict):
        # Run callbacks in loop thread
        cbs = list(self._callbacks.get(stream, []))
        for cb in cbs:
            try:
                cb(self._normalize_numbers(obj))
            except Exception as e:
                self.logger.warning(f"Spot WS callback error: {e}")

    def _build_url(self) -> str:
        if not self._streams:
            raise RuntimeError("no streams subscribed")
        streams = "/".join(sorted(self._streams))
        return f"{self.base_url}/stream?streams={streams}"

    @staticmethod
    def _normalize_numbers(d: Dict) -> Dict:
        out = {}
        for k, v in d.items():
            if isinstance(v, str) and v.replace('.', '', 1).isdigit():
                try:
                    out[k] = float(v)
                    continue
                except Exception:
                    pass
            out[k] = v
        # timestamp to ms int if present
        if 'timestamp' in out and isinstance(out['timestamp'], (int, float)):
            out['timestamp'] = int(out['timestamp'])
        return out
