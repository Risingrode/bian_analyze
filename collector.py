#!/usr/bin/env python3
"""
🚀 简化版实时K线采集器 (使用ORM)

特点：
- 使用SQLAlchemy ORM，代码更清晰
- Repository模式，操作更简单
- 自动批量写入，性能优异
- 实时WebSocket订阅

作者：AI Assistant
版本：v2.0 (ORM版本)
"""

import os
import sys
import logging
import time
from datetime import datetime
from typing import List
from collections import deque

# 添加src目录
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

try:
    from binance.client import Client
    from binance.streams import ThreadedWebsocketManager
except ImportError:
    print("❌ 请安装: pip install python-binance sqlalchemy")
    sys.exit(1)

from models import init_db, Kline
from database import KlineRepository


# ============================================================
#  简化配置
# ============================================================

class Config:
    """简化的配置"""
    KLINE_INTERVAL = "1m"
    BATCH_SIZE = 50
    BATCH_TIMEOUT = 2
    LOG_LEVEL = logging.INFO


# ============================================================
#  简化的采集器
# ============================================================

class SimpleKlineCollector:
    """简化的K线采集器（使用ORM）"""
    
    def __init__(self):
        self.config = Config()
        self.setup_logging()
        
        # 初始化数据库（自动创建表）
        init_db()
        self.logger.info("✓ 数据库初始化完成")
        
        # 初始化Repository
        self.kline_repo = KlineRepository()
        
        # 币安客户端
        self.client = Client()
        self.twm = None
        
        # 批量写入缓冲区
        self.buffer = deque(maxlen=1000)
        self.last_write_time = time.time()
        
        # 统计
        self.stats = {'received': 0, 'written': 0, 'start_time': datetime.now()}
        self.running = False
    
    def setup_logging(self):
        """设置日志"""
        os.makedirs('logs', exist_ok=True)
        logging.basicConfig(
            level=self.config.LOG_LEVEL,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('logs/collector_simple.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def get_usdt_symbols(self) -> List[str]:
        """获取USDT交易对"""
        self.logger.info("📊 获取USDT交易对...")
        try:
            info = self.client.get_exchange_info()
            symbols = [
                s['symbol'].lower()
                for s in info['symbols']
                if s['symbol'].endswith('USDT') and s['status'] == 'TRADING'
                and not any(x in s['symbol'] for x in ['UP', 'DOWN', 'BULL', 'BEAR'])
            ]
            self.logger.info(f"✓ 找到 {len(symbols)} 个交易对")
            return symbols
        except Exception as e:
            self.logger.error(f"❌ 获取交易对失败: {e}")
            return []
    
    def handle_kline(self, msg: dict):
        """处理K线消息（简化版）"""
        try:
            if msg.get('e') != 'kline':
                return
            
            k = msg['k']
            
            # 只处理已关闭的K线
            if not k.get('x'):
                return
            
            # 使用ORM模型
            kline = Kline(
                market='binance',
                symbol=k['s'],
                interval=k['i'],
                timestamp=k['t'],
                open=float(k['o']),
                high=float(k['h']),
                low=float(k['l']),
                close=float(k['c']),
                volume=float(k['v']),
                is_closed=1
            )
            
            # 添加到缓冲区
            self.buffer.append(kline)
            self.stats['received'] += 1
            
            # 批量写入检查
            self.maybe_flush()
            
        except Exception as e:
            self.logger.error(f"❌ 处理消息失败: {e}")
    
    def maybe_flush(self):
        """检查是否需要写入数据库"""
        now = time.time()
        should_flush = (
            len(self.buffer) >= self.config.BATCH_SIZE or
            (self.buffer and now - self.last_write_time >= self.config.BATCH_TIMEOUT)
        )
        
        if should_flush:
            self.flush()
    
    def flush(self):
        """批量写入数据库（使用ORM）"""
        if not self.buffer:
            return
        
        try:
            # 取出所有待写入数据
            klines = list(self.buffer)
            self.buffer.clear()
            
            # 批量upsert（防重复）
            self.kline_repo.upsert_many(klines)
            
            self.stats['written'] += len(klines)
            self.last_write_time = time.time()
            
            self.logger.debug(f"✓ 写入 {len(klines)} 条K线")
            
        except Exception as e:
            self.logger.error(f"❌ 写入失败: {e}")
    
    def print_stats(self):
        """打印统计"""
        uptime = datetime.now() - self.stats['start_time']
        rate = self.stats['received'] / uptime.total_seconds() if uptime.total_seconds() > 0 else 0
        
        self.logger.info(
            f"\n{'='*60}\n"
            f"📊 运行统计\n"
            f"{'='*60}\n"
            f"运行时长: {uptime}\n"
            f"接收K线: {self.stats['received']} 条\n"
            f"写入数据: {self.stats['written']} 条\n"
            f"接收速率: {rate:.2f} 条/秒\n"
            f"缓冲队列: {len(self.buffer)} 条\n"
            f"{'='*60}\n"
        )
    
    def start(self):
        """启动采集器"""
        self.logger.info("\n" + "="*60)
        self.logger.info("🚀 简化版K线采集器 (ORM)")
        self.logger.info("="*60)
        
        # 获取交易对
        symbols = self.get_usdt_symbols()
        if not symbols:
            self.logger.error("❌ 无法获取交易对")
            return
        
        self.running = True
        
        # 启动WebSocket
        self.logger.info("🌐 启动WebSocket...")
        self.twm = ThreadedWebsocketManager()
        self.twm.start()
        
        # 订阅K线流（分批）
        batch_size = 200
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i:i+batch_size]
            streams = [f"{s}@kline_{self.config.KLINE_INTERVAL}" for s in batch]
            
            self.logger.info(f"📡 订阅 {len(batch)} 个币种")
            self.twm.start_multiplex_socket(
                callback=self.handle_kline,
                streams=streams
            )
            time.sleep(0.5)
        
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"✅ 采集器启动成功！监控 {len(symbols)} 个币种")
        self.logger.info(f"💡 按 Ctrl+C 停止")
        self.logger.info(f"{'='*60}\n")
        
        # 主循环（定期打印统计）
        try:
            while self.running:
                time.sleep(60)
                self.print_stats()
        except KeyboardInterrupt:
            self.logger.info("\n⚠️ 收到停止信号...")
            self.stop()
    
    def stop(self):
        """停止采集器"""
        self.logger.info("🛑 正在停止...")
        self.running = False
        
        # 写入剩余数据
        if self.buffer:
            self.logger.info(f"💾 写入剩余 {len(self.buffer)} 条数据...")
            self.flush()
        
        # 停止WebSocket
        if self.twm:
            self.twm.stop()
        
        # 关闭数据库连接
        self.kline_repo.session.close()
        
        self.logger.info("="*60)
        self.logger.info("✅ 采集器已停止")
        self.logger.info("="*60)


# ============================================================
#  主程序
# ============================================================

def main():
    collector = SimpleKlineCollector()
    collector.start()


if __name__ == "__main__":
    main()

