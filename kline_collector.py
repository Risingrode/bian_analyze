#!/usr/bin/env python3
"""
🚀 实时K线数据采集器 (独立后台进程)

功能：
1. 通过WebSocket订阅币安所有USDT币种的1分钟K线
2. 实时存入SQLite数据库和Redis缓存
3. 24/7不间断运行，自动重连
4. 支持多线程，高性能写入

作者：AI Assistant
版本：v1.0
日期：2025-11-07
"""

import os
import sys
import json
import time
import logging
import sqlite3
import threading
from datetime import datetime
from typing import List, Dict, Set, Tuple
from collections import deque
from queue import Queue, Empty

# 添加src目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    print("⚠️ Redis未安装，将只使用SQLite")

try:
    import websocket
    from binance.client import Client
    from binance.streams import ThreadedWebsocketManager
except ImportError:
    print("❌ 缺少依赖！请安装：pip install python-binance websocket-client")
    sys.exit(1)

from storage.db import MarketDB


# ============================================================
#  配置
# ============================================================

class Config:
    """采集器配置"""
    
    # 数据库
    DB_PATH = "data/market.db"
    REDIS_HOST = "localhost"
    REDIS_PORT = 6379
    REDIS_DB = 0
    
    # 采集参数
    QUOTE_ASSET = "USDT"  # 只采集USDT交易对
    KLINE_INTERVAL = "1m"  # 1分钟K线
    
    LEVERAGED_TOKEN_SUFFIXES = ['UP', 'DOWN', 'BULL', 'BEAR'] # 杠杆代币后缀，用于排除

    # 性能参数
    BATCH_SIZE = 50  # 批量写入大小
    BATCH_TIMEOUT = 2  # 批量写入超时（秒）
    MAX_SYMBOLS_PER_STREAM = 200  # 每个WebSocket流最多订阅数
    
    # 重连参数
    RECONNECT_DELAY = 5  # 重连延迟（秒）
    MAX_RECONNECT_ATTEMPTS = 999  # 最大重连次数
    
    # 日志
    LOG_LEVEL = logging.INFO
    LOG_FILE = "logs/kline_collector.log"

    SQLITE_PRAGMAS = { # SQLite PRAGMA 配置
        "journal_mode": "WAL",
        "synchronous": "NORMAL",
        "temp_store": "MEMORY",
        "cache_size": "-200000" # ~200MB cache
    }

    ALERT_RULES = [ # 报警规则配置
        {'symbol': 'btcusdt', 'interval': '5m', 'percentage_change': 0.6}, # BTC 5分钟涨幅0.6%报警
        {'symbol': 'ethusdt', 'interval': '5m', 'percentage_change': 1.0}, # ETH 5分钟涨幅1.0%报警
        {'symbol': 'bnbusdt', 'interval': '5m', 'percentage_change': 1.5}  # BNB 5分钟涨幅1.5%报警
    ]


# ============================================================
#  数据采集器
# ============================================================

class KlineCollector:
    """实时K线数据采集器"""
    
    def __init__(self):
        self.config = Config()
        self.setup_logging()
        
        # 初始化数据库
        try:
            self.db = MarketDB(self.config.DB_PATH, self.config)
            self.logger.info(f"✓ SQLite数据库连接成功: {self.config.DB_PATH}")
        except Exception as e:
            self.logger.critical(f"❌ SQLite数据库初始化失败，程序将退出: {e}")
            sys.exit(1) # 严重错误，直接退出

        self.redis = self.init_redis()
        
        # 初始化币安客户端
        self.client = Client()
        self.twm = None
        
        # 数据队列（用于批量写入）
        self.write_queue = Queue(maxsize=10000)
        
        # 统计
        self.stats = {
            'total_received': 0,
            'total_written': 0,
            'last_update': None,
            'symbols_count': 0,
            'errors': 0,
            'start_time': datetime.now()
        }
        self.stats_lock = threading.Lock()
        
        # 运行状态
        self.running = False
        self.symbols: List[str] = []
        
        self.writer_thread = None
        self.stats_thread = None
    
    def setup_logging(self):
        """设置日志"""
        os.makedirs(os.path.dirname(self.config.LOG_FILE), exist_ok=True)
        
        logging.basicConfig(
            level=self.config.LOG_LEVEL,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.config.LOG_FILE),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def init_redis(self):
        """初始化Redis"""
        if not REDIS_AVAILABLE:
            return None
        
        try:
            client = redis.Redis(
                host=self.config.REDIS_HOST,
                port=self.config.REDIS_PORT,
                db=self.config.REDIS_DB,
                decode_responses=False
            )
            client.ping()
            self.logger.info("✓ Redis连接成功")
            return client
        except Exception as e:
            self.logger.warning(f"⚠️ Redis连接失败: {e}. 将不使用Redis缓存。")
            return None
    
    def get_all_usdt_symbols(self) -> List[str]:
        """获取所有USDT交易对"""
        self.logger.info("📊 获取所有USDT交易对...")
        
        try:
            exchange_info = self.client.get_exchange_info()
            symbols = []
            
            for s in exchange_info['symbols']:
                symbol = s['symbol']
                if s['status'] == 'TRADING' and self._is_valid_usdt_symbol(symbol):
                    symbols.append(symbol.lower())
            
            self.logger.info(f"✓ 找到 {len(symbols)} 个USDT交易对")
            return symbols
            
        except Exception as e:
            self.logger.error(f"❌ 获取交易对失败: {e}")
            return []
    

    def _is_valid_usdt_symbol(self, symbol: str) -> bool:
        """检查是否是有效的USDT交易对，并排除杠杆代币"""
        return symbol.endswith(self.config.QUOTE_ASSET) and \
               not any(x in symbol for x in self.config.LEVERAGED_TOKEN_SUFFIXES)

    def handle_kline_message(self, msg: Dict):
        """处理K线消息"""
        try:
            if msg.get('e') != 'kline':
                return
            
            k = msg['k']
            
            # 提取原始K线数据字段
            k_symbol = k['s']
            k_interval = k['i']
            k_ts = k['t']
            k_open = float(k['o'])
            k_high = float(k['h'])
            k_low = float(k['l'])
            k_close = float(k['c'])
            k_volume = float(k['v'])
            k_is_closed = k['x']

            # 构建K线数据字典
            kline_data = {
                'market': 'binance',
                'symbol': k_symbol,
                'interval': k_interval,
                'ts': k_ts,
                'open': k_open,
                'high': k_high,
                'low': k_low,
                'close': k_close,
                'volume': k_volume,
                'is_closed': k_is_closed
            }
            
            # 只有K线关闭时才写入数据库（避免重复写入）
            if kline_data['is_closed']:
                self.write_queue.put(kline_data)
                
                # 更新统计
                with self.stats_lock:
                    self.stats['total_received'] += 1
                    self.stats['last_update'] = datetime.now()
                
                self.check_alerts() # 添加此行：检查报警
            
            # 始终更新Redis（包括未关闭的K线，用于实时显示）
            if self.redis:
                self.update_redis_cache(kline_data)
                
        except Exception as e:
            self.logger.error(f"❌ 处理K线消息失败: {e}")
            with self.stats_lock:
                self.stats['errors'] += 1
    
    def update_redis_cache(self, kline: Dict):
        """更新Redis缓存"""
        try:
            if not self.redis:
                return
            
            # 缓存最新K线（用于实时查询）
            key = f"kline:{kline['symbol']}:{kline['interval']}"
            value = json.dumps({
                'ts': kline['ts'],
                'open': kline['open'],
                'high': kline['high'],
                'low': kline['low'],
                'close': kline['close'],
                'volume': kline['volume'],
                'is_closed': kline['is_closed']
            })
            
            self.redis.setex(key, 120, value)  # 缓存2分钟
            
            # 缓存最近的K线列表（用于图表）
            list_key = f"kline_list:{kline['symbol']}:{kline['interval']}"
            if kline['is_closed']:
                self.redis.lpush(list_key, value)
                self.redis.ltrim(list_key, 0, 999)  # 保留最近1000条
                self.redis.expire(list_key, 86400)  # 缓存1天
                
        except Exception as e:
            self.logger.debug(f"更新Redis缓存失败: {e}")

    def _get_kline_data_for_alert(self, symbol: str, interval: str, limit: int) -> List[Tuple]:
        """从Redis或SQLite获取最近的K线数据"""
        # 优先从Redis获取
        if self.redis:
            list_key = f"kline_list:{symbol}:{interval}"
            redis_klines_raw = self.redis.lrange(list_key, 0, limit - 1)
            if redis_klines_raw:
                klines = []
                for k_raw in redis_klines_raw:
                    k = json.loads(k_raw)
                    # 转换成与db查询结果一致的格式: (ts, open, high, low, close, volume, is_closed)
                    klines.append((k['ts'], k['open'], k['high'], k['low'], k['close'], k['volume'], k['is_closed']))
                return klines[::-1] # Redis返回的是倒序，这里需要正序

        # 如果Redis没有，或者Redis不可用，则从SQLite获取
        try:
            return self.db.query_klines(symbol, interval, limit)
        except Exception as e:
            self.logger.error(f"❌ 从SQLite获取K线数据失败 ({symbol}-{interval}): {e}")
            return []

    def check_alerts(self):
        """检查所有报警规则，并在满足条件时发出警报"""
        for rule in self.config.ALERT_RULES:
            symbol = rule['symbol']
            interval = rule['interval']
            percentage_change = rule['percentage_change']

            # 获取最近的K线数据
            klines = self._get_kline_data_for_alert(symbol, interval, 2) # 需要至少2条K线来计算涨幅

            if len(klines) < 2:
                # self.logger.debug(f"ℹ️ 报警规则 {symbol}-{interval}：K线数据不足，无法检查。")
                continue

            # klines 返回的是升序排列的，所以 klines[-1] 是最新的，klines[0] 是倒数第二新的
            # 实际上，如果获取2条，klines[1]是最新，klines[0]是前一个
            old_kline = klines[0]
            new_kline = klines[1]

            # 计算涨幅
            # K线数据格式: (ts, open, high, low, close, volume, is_closed)
            old_close = old_kline[4] # 倒数第二根K线的收盘价
            new_close = new_kline[4] # 最新K线的收盘价

            if old_close == 0: # 避免除以零
                continue

            change = (new_close - old_close) / old_close * 100

            if change >= percentage_change:
                alert_message = (
                    f"🚨 报警！{symbol.upper()} 在 {interval} 周期内上涨 {change:.2f}% (阈值: {percentage_change:.2f}%) "
                    f"[时间: {datetime.fromtimestamp(new_kline[0]/1000).strftime('%Y-%m-%d %H:%M:%S')}]"
                )
                self.logger.warning(alert_message)
                
                # 将警报写入数据库
                self.db.insert_alert(
                    symbol=symbol,
                    interval=interval,
                    timestamp=new_kline[0], # 使用K线的开始时间作为报警时间戳
                    percentage_change=change,
                    alert_message=alert_message
                )

    def batch_writer_thread(self):
        """批量写入线程"""
        self.logger.info("🔄 批量写入线程启动")
        
        batch = []
        last_write = time.time()
        
        while self.running:
            try:
                # 尝试获取数据（带超时）
                try:
                    kline = self.write_queue.get(timeout=1)
                    batch.append((
                        kline['market'],
                        kline['symbol'],
                        kline['interval'],
                        kline['ts'],
                        kline['open'],
                        kline['high'],
                        kline['low'],
                        kline['close'],
                        kline['volume'],
                        kline['is_closed']
                    ))
                except Empty:
                    pass
                
                # 批量写入条件：达到批量大小或超时
                now = time.time()
                should_write = (
                    len(batch) >= self.config.BATCH_SIZE or
                    (batch and now - last_write >= self.config.BATCH_TIMEOUT)
                )
                
                if should_write:
                    try:
                        self.db.upsert_klines_bulk(batch)
                        
                        with self.stats_lock:
                            self.stats['total_written'] += len(batch)
                        
                        self.logger.info(f"✓ 批量写入 {len(batch)} 条K线数据")
                        batch = []
                        last_write = now
                        
                    except Exception as e:
                        self.logger.error(f"❌ 批量写入失败: {e}")
                        batch = []
                        
            except Exception as e:
                self.logger.error(f"❌ 写入线程错误: {e}")
                time.sleep(1)
        
        # 退出前写入剩余数据
        if batch:
            try:
                self.db.upsert_klines_bulk(batch)
                self.logger.info(f"✓ 退出前写入剩余 {len(batch)} 条数据")
            except Exception as e:
                self.logger.error(f"❌ 最后写入失败: {e}")
        
        self.logger.info("🔄 批量写入线程停止")
    
    def stats_reporter_thread(self):
        """统计报告线程"""
        self.logger.info("📊 统计报告线程启动")
        
        while self.running:
            time.sleep(60)  # 每分钟报告一次
            
            try:
                with self.stats_lock:
                    stats = self.stats.copy()
                
                if stats['last_update']:
                    uptime = datetime.now() - stats['start_time']
                    rate = stats['total_received'] / uptime.total_seconds() if uptime.total_seconds() > 0 else 0
                    
                    self.logger.info(
                        f"\n{'='*60}\n"
                        f"📊 运行统计\n"
                        f"{'='*60}\n"
                        f"运行时长: {uptime}\n"
                        f"监控币种: {stats['symbols_count']}\n"
                        f"接收K线: {stats['total_received']} 条\n"
                        f"写入数据: {stats['total_written']} 条\n"
                        f"接收速率: {rate:.2f} 条/秒\n"
                        f"错误次数: {stats['errors']}\n"
                        f"最后更新: {stats['last_update'].strftime('%Y-%m-%d %H:%M:%S')}\n"
                        f"{'='*60}\n"
                    )
                    
            except Exception as e:
                self.logger.error(f"❌ 统计报告错误: {e}")
        
        self.logger.info("📊 统计报告线程停止")
    
    def start(self):
        """启动采集器"""
        self.logger.info("\n" + "="*60)
        self.logger.info("🚀 实时K线数据采集器")
        self.logger.info("="*60)
        
        # 获取所有交易对
        self.symbols = self.get_all_usdt_symbols()
        if not self.symbols:
            self.logger.error("❌ 无法获取交易对，退出")
            return
        
        with self.stats_lock:
            self.stats['symbols_count'] = len(self.symbols)
        
        self.running = True
        
        # 启动批量写入线程
        self.writer_thread = threading.Thread(target=self.batch_writer_thread, daemon=True)
        self.writer_thread.start()
        
        # 启动统计报告线程
        self.stats_thread = threading.Thread(target=self.stats_reporter_thread, daemon=True)
        self.stats_thread.start()
        
        # 启动WebSocket流
        self.logger.info("🌐 启动WebSocket连接...")
        self.twm = ThreadedWebsocketManager()
        self.twm.start()
        
        # 订阅所有币种的K线流
        # 币安限制：单个连接最多1024个流，我们分批订阅
        max_per_stream = self.config.MAX_SYMBOLS_PER_STREAM
        
        for i in range(0, len(self.symbols), max_per_stream):
            batch_symbols = self.symbols[i:i+max_per_stream]
            streams = [f"{s}@kline_{self.config.KLINE_INTERVAL}" for s in batch_symbols]
            
            self.logger.info(f"📡 订阅 {len(batch_symbols)} 个币种 (批次 {i//max_per_stream + 1})")
            
            self.twm.start_multiplex_socket(
                callback=self.handle_kline_message,
                streams=streams
            )
            
            time.sleep(0.5)  # 避免频繁请求
        
        self.logger.info("\n" + "="*60)
        self.logger.info(f"✅ 采集器启动成功！正在监控 {len(self.symbols)} 个币种")
        self.logger.info(f"📊 数据库: {self.config.DB_PATH}")
        self.logger.info(f"📊 Redis: {'启用' if self.redis else '未启用'}")
        self.logger.info(f"📊 K线间隔: {self.config.KLINE_INTERVAL}")
        self.logger.info(f"💡 按 Ctrl+C 停止")
        self.logger.info("="*60 + "\n")
        
        # 主循环（保持运行）
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.logger.info("\n⚠️ 收到停止信号...")
            self.stop()
    
    def stop(self):
        """停止采集器"""
        self.logger.info("🛑 正在停止采集器...")
        
        self.running = False
        
        # 等待所有线程完成
        if self.writer_thread and self.writer_thread.is_alive():
            self.logger.info("⏳ 正在等待批量写入线程完成...")
            self.writer_thread.join()
        if self.stats_thread and self.stats_thread.is_alive():
            self.logger.info("⏳ 正在等待统计报告线程完成...")
            self.stats_thread.join()
        
        # 停止WebSocket
        if self.twm:
            try:
                self.twm.stop()
                self.logger.info("✓ WebSocket已停止")
            except Exception as e:
                self.logger.error(f"停止WebSocket失败: {e}")
        
        # 关闭数据库
        try:
            self.db.close()
            self.logger.info("✓ 数据库已关闭")
        except Exception as e:
            self.logger.error(f"关闭数据库失败: {e}")
        
        # 关闭Redis
        if self.redis:
            try:
                self.redis.close()
                self.logger.info("✓ Redis已关闭")
            except Exception as e:
                self.logger.error(f"关闭Redis失败: {e}")
        
        self.logger.info("="*60)
        self.logger.info("✅ 采集器已停止")
        self.logger.info("="*60)


# ============================================================
#  主程序
# ============================================================

def main():
    """主函数"""
    collector = KlineCollector()
    collector.start()


if __name__ == "__main__":
    main()

