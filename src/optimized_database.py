"""
高性能数据库操作模块
优化SQLite性能，支持连接池、批量操作、索引优化等
"""

import sqlite3
import asyncio
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any, Union
from datetime import datetime, timedelta
import logging
import time
import threading
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path


class OptimizedDatabaseManager:
    """优化的数据库管理器"""
    
    def __init__(self, db_path: str = "data/market.db", max_connections: int = 10):
        self.db_path = Path(db_path)
        self.max_connections = max_connections
        self.logger = logging.getLogger(__name__)
        
        # 确保数据目录存在
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 连接池
        self._connection_pool = []
        self._pool_lock = threading.Lock()
        self._pool_semaphore = threading.Semaphore(max_connections)
        
        # 线程池执行器
        self._executor = ThreadPoolExecutor(max_workers=max_connections)
        
        # 批量操作缓存
        self._batch_cache = []
        self._batch_size = 1000
        self._batch_lock = threading.Lock()
        self._batch_timer = None
        self._batch_timeout = 5  # 5秒刷写一次
        
        # 性能统计
        self.stats = {
            'total_queries': 0,
            'total_transactions': 0,
            'query_time': 0,
            'transaction_time': 0,
            'pool_hits': 0,
            'pool_misses': 0,
            'batch_operations': 0,
            'errors': 0
        }
        
        # 初始化数据库
        self._initialize_database()
    
    def _initialize_database(self):
        """初始化数据库结构和连接池"""
        try:
            # 创建初始连接并设置数据库
            with sqlite3.connect(str(self.db_path)) as conn:
                # 启用WAL模式以支持并发读写
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")  # 平衡性能和安全性
                conn.execute("PRAGMA cache_size=-10000")  # 10MB缓存
                conn.execute("PRAGMA temp_store=memory")
                conn.execute("PRAGMA mmap_size=30000000")  # 30MB内存映射
                
                # 创建表结构
                self._create_tables(conn)
                
                # 创建优化索引
                self._create_optimized_indexes(conn)
                
                conn.commit()
            
            # 初始化连接池
            self._initialize_connection_pool()
            
            self.logger.info(f"✓ 数据库初始化完成: {self.db_path}")
            
        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise
    
    def _create_tables(self, conn: sqlite3.Connection):
        """创建数据库表"""
        # K线数据表 - 优化的存储结构
        conn.execute("""
            CREATE TABLE IF NOT EXISTS klines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market TEXT NOT NULL,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                open_time INTEGER NOT NULL,
                close_time INTEGER NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                quote_volume REAL,
                trades INTEGER,
                taker_buy_base REAL,
                taker_buy_quote REAL,
                is_closed BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(market, symbol, interval, open_time)
            )
        """)
        
        # 技术分析结果表
        conn.execute("""
            CREATE TABLE IF NOT EXISTS technical_analysis (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                analysis_type TEXT NOT NULL,
                indicator_name TEXT NOT NULL,
                indicator_value REAL,
                indicator_data TEXT,  -- JSON格式存储复杂数据
                timestamp INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, interval, analysis_type, indicator_name, timestamp)
            )
        """)
        
        # 评分结果表
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scoring_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                total_score REAL NOT NULL,
                technical_score REAL,
                momentum_score REAL,
                volume_score REAL,
                trend_score REAL,
                volatility_score REAL,
                pattern_score REAL,
                multi_timeframe_bonus REAL,
                analysis_data TEXT,  -- JSON格式存储详细分析
                timestamp INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timestamp)
            )
        """)
        
        # 交易信号表
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trading_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                signal_type TEXT NOT NULL,
                signal_strength REAL,
                signal_data TEXT,  -- JSON格式
                confidence REAL,
                timestamp INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, signal_type, timestamp)
            )
        """)
        
        # 系统状态表
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                component TEXT NOT NULL,
                status TEXT NOT NULL,
                metrics TEXT,  -- JSON格式
                timestamp INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(component, timestamp)
            )
        """)
        
        # 分区表 - 用于历史数据管理
        conn.execute("""
            CREATE TABLE IF NOT EXISTS klines_archive (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market TEXT NOT NULL,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                open_time INTEGER NOT NULL,
                data TEXT NOT NULL,  -- 压缩的JSON数据
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(market, symbol, interval, open_time)
            )
        """)
    
    def _create_optimized_indexes(self, conn: sqlite3.Connection):
        """创建优化的数据库索引"""
        # K线数据索引
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_klines_symbol_interval_time 
            ON klines(symbol, interval, open_time DESC)
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_klines_market_symbol 
            ON klines(market, symbol, interval)
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_klines_close_time 
            ON klines(close_time DESC)
        """)
        
        # 技术分析索引
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_tech_analysis_symbol_interval 
            ON technical_analysis(symbol, interval, timestamp DESC)
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_tech_analysis_type_time 
            ON technical_analysis(analysis_type, indicator_name, timestamp DESC)
        """)
        
        # 评分结果索引
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_scoring_symbol_time 
            ON scoring_results(symbol, timestamp DESC)
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_scoring_total_score 
            ON scoring_results(total_score DESC, timestamp DESC)
        """)
        
        # 交易信号索引
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_symbol_type_time 
            ON trading_signals(symbol, signal_type, timestamp DESC)
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_strength_time 
            ON trading_signals(signal_strength DESC, timestamp DESC)
        """)
        
        # 系统状态索引
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_system_status_component_time 
            ON system_status(component, timestamp DESC)
        """)
    
    def _initialize_connection_pool(self):
        """初始化数据库连接池"""
        for _ in range(self.max_connections):
            conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,  # 允许跨线程使用
                timeout=30.0,  # 超时时间
                isolation_level=None  # 自动提交模式
            )
            
            # 优化连接设置
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA cache_size=-10000")
            conn.execute("PRAGMA temp_store=memory")
            conn.execute("PRAGMA mmap_size=30000000")
            
            self._connection_pool.append(conn)
        
        self.logger.info(f"✓ 连接池初始化完成，共 {len(self._connection_pool)} 个连接")
    
    @contextmanager
    def get_connection(self) -> sqlite3.Connection:
        """从连接池获取数据库连接"""
        self._pool_semaphore.acquire()
        conn = None
        
        try:
            with self._pool_lock:
                if self._connection_pool:
                    conn = self._connection_pool.pop()
                    self.stats['pool_hits'] += 1
                else:
                    self.stats['pool_misses'] += 1
                    conn = sqlite3.connect(str(self.db_path), timeout=30.0)
            
            yield conn
            
        finally:
            if conn:
                # 归还连接到池
                with self._pool_lock:
                    if len(self._connection_pool) < self.max_connections:
                        self._connection_pool.append(conn)
                    else:
                        conn.close()
            
            self._pool_semaphore.release()
    
    async def execute_query_async(self, query: str, params: Tuple = None) -> List[Dict]:
        """异步执行查询"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self._executor, self.execute_query, query, params)
    
    def execute_query(self, query: str, params: Tuple = None) -> List[Dict]:
        """执行查询并返回结果"""
        start_time = time.time()
        
        try:
            with self.get_connection() as conn:
                conn.row_factory = sqlite3.Row  # 启用列名访问
                cursor = conn.cursor()
                
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                
                results = [dict(row) for row in cursor.fetchall()]
                
                # 更新统计
                self.stats['total_queries'] += 1
                self.stats['query_time'] += time.time() - start_time
                
                return results
                
        except Exception as e:
            self.stats['errors'] += 1
            self.logger.error(f"查询执行失败: {query[:100]}... 错误: {e}")
            raise
    
    async def execute_batch_async(self, queries: List[Tuple[str, Tuple]]) -> int:
        """异步批量执行查询"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self._executor, self.execute_batch, queries)
    
    def execute_batch(self, queries: List[Tuple[str, Tuple]]) -> int:
        """批量执行查询"""
        start_time = time.time()
        affected_rows = 0
        
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # 开始事务
                cursor.execute("BEGIN TRANSACTION")
                
                try:
                    for query, params in queries:
                        cursor.execute(query, params)
                        affected_rows += cursor.rowcount
                    
                    # 提交事务
                    cursor.execute("COMMIT")
                    
                    # 更新统计
                    self.stats['total_transactions'] += 1
                    self.stats['transaction_time'] += time.time() - start_time
                    
                    return affected_rows
                    
                except Exception as e:
                    # 回滚事务
                    cursor.execute("ROLLBACK")
                    raise e
                    
        except Exception as e:
            self.stats['errors'] += 1
            self.logger.error(f"批量查询执行失败: {e}")
            raise
    
    def batch_insert_klines(self, klines_data: List[Dict]) -> int:
        """批量插入K线数据 - 优化版本使用executemany"""
        if not klines_data:
            return 0
        
        query = """
            INSERT OR REPLACE INTO klines 
            (market, symbol, interval, open_time, close_time, open, high, low, close, 
             volume, quote_volume, trades, taker_buy_base, taker_buy_quote, is_closed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        # 预处理所有参数
        params_list = [
            (
                kline.get('market', 'binance'),
                kline['symbol'],
                kline['interval'],
                kline['ts'],
                kline.get('close_time', kline['ts'] + 60000),
                float(kline['open']),
                float(kline['high']),
                float(kline['low']),
                float(kline['close']),
                float(kline['volume']),
                float(kline.get('quote_volume', 0)),
                int(kline.get('trades', 0)),
                float(kline.get('taker_buy_base', 0)),
                float(kline.get('taker_buy_quote', 0)),
                bool(kline.get('is_closed', True))
            )
            for kline in klines_data
        ]
        
        # 使用executemany一次性插入
        start_time = time.time()
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("BEGIN TRANSACTION")
                try:
                    cursor.executemany(query, params_list)
                    affected_rows = cursor.rowcount
                    cursor.execute("COMMIT")
                    
                    self.stats['total_transactions'] += 1
                    self.stats['transaction_time'] += time.time() - start_time
                    
                    return affected_rows
                except Exception as e:
                    cursor.execute("ROLLBACK")
                    raise e
        except Exception as e:
            self.stats['errors'] += 1
            self.logger.error(f"批量插入K线数据失败: {e}")
            raise
    
    def batch_insert_analysis(self, analysis_data: List[Dict]) -> int:
        """批量插入技术分析结果"""
        if not analysis_data:
            return 0
        
        queries = []
        
        for analysis in analysis_data:
            query = """
                INSERT OR REPLACE INTO technical_analysis 
                (symbol, interval, analysis_type, indicator_name, indicator_value, indicator_data, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            
            indicator_data = analysis.get('indicator_data')
            if isinstance(indicator_data, (dict, list)):
                indicator_data = json.dumps(indicator_data)
            
            params = (
                analysis['symbol'],
                analysis['interval'],
                analysis['analysis_type'],
                analysis['indicator_name'],
                analysis.get('indicator_value'),
                indicator_data,
                analysis['timestamp']
            )
            
            queries.append((query, params))
        
        return self.execute_batch(queries)
    
    def batch_insert_scores(self, scores_data: List[Dict]) -> int:
        """批量插入评分结果"""
        if not scores_data:
            return 0
        
        queries = []
        
        for score in scores_data:
            query = """
                INSERT OR REPLACE INTO scoring_results 
                (symbol, total_score, technical_score, momentum_score, volume_score, 
                 trend_score, volatility_score, pattern_score, multi_timeframe_bonus, 
                 analysis_data, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            
            analysis_data = score.get('analysis_data', {})
            if isinstance(analysis_data, (dict, list)):
                analysis_data = json.dumps(analysis_data)
            
            params = (
                score['symbol'],
                score['total_score'],
                score.get('technical_score', 0),
                score.get('momentum_score', 0),
                score.get('volume_score', 0),
                score.get('trend_score', 0),
                score.get('volatility_score', 0),
                score.get('pattern_score', 0),
                score.get('multi_timeframe_bonus', 0),
                analysis_data,
                score['timestamp']
            )
            
            queries.append((query, params))
        
        return self.execute_batch(queries)
    
    def get_klines(self, symbol: str, interval: str, limit: int = 500, 
                   start_time: int = None, end_time: int = None) -> pd.DataFrame:
        """获取K线数据"""
        query = """
            SELECT * FROM klines 
            WHERE symbol = ? AND interval = ?
        """
        params = [symbol, interval]
        
        if start_time:
            query += " AND open_time >= ?"
            params.append(start_time)
        
        if end_time:
            query += " AND close_time <= ?"
            params.append(end_time)
        
        query += " ORDER BY open_time DESC LIMIT ?"
        params.append(limit)
        
        results = self.execute_query(query, tuple(params))
        
        if not results:
            return pd.DataFrame()
        
        # 转换为DataFrame
        df = pd.DataFrame(results)
        
        # 转换时间戳
        df['open_time'] = pd.to_datetime(df['open_time'], unit='ms')
        df['close_time'] = pd.to_datetime(df['close_time'], unit='ms')
        df['created_at'] = pd.to_datetime(df['created_at'])
        
        # 设置索引
        df.set_index('open_time', inplace=True)
        df.sort_index(inplace=True)
        
        return df
    
    def get_latest_analysis(self, symbol: str, interval: str, 
                          analysis_type: str = None, limit: int = 1) -> List[Dict]:
        """获取最新的技术分析结果"""
        query = """
            SELECT * FROM technical_analysis 
            WHERE symbol = ? AND interval = ?
        """
        params = [symbol, interval]
        
        if analysis_type:
            query += " AND analysis_type = ?"
            params.append(analysis_type)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        return self.execute_query(query, tuple(params))
    
    def get_top_scored_symbols(self, limit: int = 50, min_score: float = 0) -> List[Dict]:
        """获取评分最高的币种"""
        query = """
            SELECT symbol, total_score, technical_score, momentum_score, 
                   volume_score, trend_score, volatility_score, pattern_score,
                   multi_timeframe_bonus, analysis_data, timestamp
            FROM scoring_results 
            WHERE total_score >= ?
            ORDER BY total_score DESC, timestamp DESC
            LIMIT ?
        """
        
        return self.execute_query(query, (min_score, limit))
    
    def get_symbols_by_score_range(self, min_score: float, max_score: float, 
                                 limit: int = 100) -> List[Dict]:
        """获取指定评分范围的币种"""
        query = """
            SELECT symbol, total_score, timestamp
            FROM scoring_results 
            WHERE total_score BETWEEN ? AND ?
            ORDER BY total_score DESC, timestamp DESC
            LIMIT ?
        """
        
        return self.execute_query(query, (min_score, max_score, limit))
    
    def get_performance_metrics(self, hours: int = 24) -> Dict[str, Any]:
        """获取性能指标"""
        since_timestamp = int((datetime.now() - timedelta(hours=hours)).timestamp() * 1000)
        
        # 查询统计数据
        metrics_query = """
            SELECT 
                COUNT(*) as total_records,
                COUNT(DISTINCT symbol) as unique_symbols,
                AVG(total_score) as avg_score,
                MAX(total_score) as max_score,
                MIN(total_score) as min_score
            FROM scoring_results 
            WHERE timestamp > ?
        """
        
        metrics = self.execute_query(metrics_query, (since_timestamp,))
        
        # 查询热门币种
        popular_query = """
            SELECT symbol, COUNT(*) as analysis_count
            FROM scoring_results 
            WHERE timestamp > ?
            GROUP BY symbol
            ORDER BY analysis_count DESC
            LIMIT 10
        """
        
        popular = self.execute_query(popular_query, (since_timestamp,))
        
        return {
            'period_hours': hours,
            'total_records': metrics[0]['total_records'] if metrics else 0,
            'unique_symbols': metrics[0]['unique_symbols'] if metrics else 0,
            'average_score': metrics[0]['avg_score'] if metrics else 0,
            'max_score': metrics[0]['max_score'] if metrics else 0,
            'min_score': metrics[0]['min_score'] if metrics else 0,
            'most_analyzed': popular,
            'database_stats': self.get_database_stats()
        }
    
    def cleanup_old_data(self, days_to_keep: int = 30) -> int:
        """清理旧数据"""
        cutoff_timestamp = int((datetime.now() - timedelta(days=days_to_keep)).timestamp() * 1000)
        
        queries = [
            ("DELETE FROM klines WHERE close_time < ?", (cutoff_timestamp,)),
            ("DELETE FROM technical_analysis WHERE timestamp < ?", (cutoff_timestamp,)),
            ("DELETE FROM scoring_results WHERE timestamp < ?", (cutoff_timestamp,)),
            ("DELETE FROM trading_signals WHERE timestamp < ?", (cutoff_timestamp,)),
            ("DELETE FROM system_status WHERE timestamp < ?", (cutoff_timestamp,)),
            ("VACUUM", ())  # 压缩数据库
        ]
        
        total_deleted = 0
        for query, params in queries[:-1]:  # 排除VACUUM
            try:
                cursor = self.execute_query(query, params)
                total_deleted += len(cursor)
            except Exception as e:
                self.logger.error(f"清理数据失败: {e}")
        
        # 执行VACUUM
        try:
            self.execute_query("VACUUM")
        except Exception as e:
            self.logger.error(f"数据库压缩失败: {e}")
        
        self.logger.info(f"✓ 清理完成，共删除 {total_deleted} 条旧数据")
        return total_deleted
    
    def get_database_stats(self) -> Dict:
        """获取数据库统计信息"""
        try:
            # 获取表大小统计
            table_stats_query = """
                SELECT name, sql
                FROM sqlite_master 
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
            """
            
            tables = self.execute_query(table_stats_query)
            
            table_info = {}
            for table in tables:
                table_name = table['name']
                
                # 获取记录数
                count_query = f"SELECT COUNT(*) as count FROM {table_name}"
                count_result = self.execute_query(count_query)
                record_count = count_result[0]['count'] if count_result else 0
                
                table_info[table_name] = {
                    'record_count': record_count,
                    'schema': table['sql']
                }
            
            # 获取数据库文件大小
            try:
                file_size = self.db_path.stat().st_size
            except:
                file_size = 0
            
            return {
                'tables': table_info,
                'file_size_bytes': file_size,
                'file_size_mb': round(file_size / (1024 * 1024), 2),
                'performance_stats': self.stats.copy(),
                'connection_pool_size': len(self._connection_pool),
                'cache_hit_rate': (self.stats['pool_hits'] / max(self.stats['pool_hits'] + self.stats['pool_misses'], 1) * 100)
            }
            
        except Exception as e:
            self.logger.error(f"获取数据库统计失败: {e}")
            return {'error': str(e)}
    
    def close(self):
        """关闭数据库连接"""
        try:
            # 关闭所有连接池中的连接
            with self._pool_lock:
                for conn in self._connection_pool:
                    try:
                        conn.close()
                    except:
                        pass
                self._connection_pool.clear()
            
            # 关闭线程池
            if self._executor:
                self._executor.shutdown(wait=True)
            
            self.logger.info("✓ 数据库连接已关闭")
            
        except Exception as e:
            self.logger.error(f"关闭数据库连接失败: {e}")


class ShardedDatabaseManager:
    """分片数据库管理器 - 支持数据分片存储"""
    
    def __init__(self, shard_count: int = 4, base_path: str = "data/shards"):
        self.shard_count = shard_count
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(__name__)
        
        # 初始化分片
        self.shards = []
        for i in range(shard_count):
            shard_path = self.base_path / f"market_shard_{i}.db"
            shard_db = OptimizedDatabaseManager(
                db_path=str(shard_path),
                max_connections=5  # 每个分片较少的连接
            )
            self.shards.append(shard_db)
        
        self.logger.info(f"✓ 分片数据库初始化完成，共 {shard_count} 个分片")
    
    def _get_shard_for_symbol(self, symbol: str) -> OptimizedDatabaseManager:
        """根据币种选择分片"""
        # 简单的哈希分片
        shard_index = hash(symbol) % self.shard_count
        return self.shards[shard_index]
    
    def batch_insert_klines_sharded(self, klines_data: List[Dict]) -> int:
        """分片批量插入K线数据"""
        # 按币种分组
        shard_data = {i: [] for i in range(self.shard_count)}
        
        for kline in klines_data:
            symbol = kline['symbol']
            shard_index = hash(symbol) % self.shard_count
            shard_data[shard_index].append(kline)
        
        # 并行插入到各个分片
        total_inserted = 0
        for shard_index, data in shard_data.items():
            if data:
                inserted = self.shards[shard_index].batch_insert_klines(data)
                total_inserted += inserted
                self.logger.debug(f"分片 {shard_index}: 插入 {inserted} 条记录")
        
        return total_inserted
    
    def get_klines_sharded(self, symbol: str, interval: str, **kwargs) -> pd.DataFrame:
        """从分片获取K线数据"""
        shard = self._get_shard_for_symbol(symbol)
        return shard.get_klines(symbol, interval, **kwargs)
    
    def get_top_symbols_sharded(self, limit: int = 50, **kwargs) -> List[Dict]:
        """从所有分片获取评分最高的币种"""
        all_results = []
        
        # 从每个分片获取结果
        for shard_index, shard in enumerate(self.shards):
            try:
                shard_results = shard.get_top_scored_symbols(limit=limit//self.shard_count + 1, **kwargs)
                all_results.extend(shard_results)
                self.logger.debug(f"分片 {shard_index}: 获取 {len(shard_results)} 个结果")
            except Exception as e:
                self.logger.error(f"分片 {shard_index} 查询失败: {e}")
        
        # 合并并排序
        all_results.sort(key=lambda x: x.get('total_score', 0), reverse=True)
        return all_results[:limit]
    
    def cleanup_old_data_sharded(self, **kwargs) -> int:
        """清理所有分片的旧数据"""
        total_deleted = 0
        
        for shard_index, shard in enumerate(self.shards):
            try:
                deleted = shard.cleanup_old_data(**kwargs)
                total_deleted += deleted
                self.logger.debug(f"分片 {shard_index}: 清理 {deleted} 条数据")
            except Exception as e:
                self.logger.error(f"分片 {shard_index} 清理失败: {e}")
        
        return total_deleted
    
    def get_database_stats_sharded(self) -> Dict:
        """获取所有分片的数据库统计"""
        all_stats = {}
        total_size = 0
        
        for shard_index, shard in enumerate(self.shards):
            try:
                stats = shard.get_database_stats()
                all_stats[f'shard_{shard_index}'] = stats
                total_size += stats.get('file_size_bytes', 0)
            except Exception as e:
                self.logger.error(f"分片 {shard_index} 统计失败: {e}")
                all_stats[f'shard_{shard_index}'] = {'error': str(e)}
        
        all_stats['total_size_bytes'] = total_size
        all_stats['total_size_mb'] = round(total_size / (1024 * 1024), 2)
        all_stats['shard_count'] = self.shard_count
        
        return all_stats
    
    def close(self):
        """关闭所有分片连接"""
        for shard_index, shard in enumerate(self.shards):
            try:
                shard.close()
                self.logger.debug(f"分片 {shard_index} 已关闭")
            except Exception as e:
                self.logger.error(f"关闭分片 {shard_index} 失败: {e}")
        
        self.logger.info("✓ 所有分片数据库连接已关闭")


# 使用示例和测试
async def test_optimized_database():
    """测试优化的数据库"""
    import logging
    
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建数据库管理器
    db_manager = OptimizedDatabaseManager("data/test_market.db", max_connections=10)
    
    try:
        # 测试数据
        test_klines = []
        base_time = int(datetime.now().timestamp() * 1000)
        
        for i in range(100):
            test_klines.append({
                'market': 'binance',
                'symbol': 'BTCUSDT',
                'interval': '1h',
                'ts': base_time + i * 3600000,  # 每小时
                'open_time': base_time + i * 3600000,
                'close_time': base_time + (i + 1) * 3600000 - 1,
                'open': 50000 + i * 100,
                'high': 50100 + i * 100,
                'low': 49900 + i * 100,
                'close': 50050 + i * 100,
                'volume': 1000 + i * 10,
                'quote_volume': 50000000 + i * 500000,
                'trades': 1000 + i * 5,
                'taker_buy_base': 500 + i * 5,
                'taker_buy_quote': 25000000 + i * 250000,
                'is_closed': True
            })
        
        # 测试批量插入
        print("测试批量插入K线数据...")
        start_time = time.time()
        inserted = db_manager.batch_insert_klines(test_klines)
        insert_time = time.time() - start_time
        
        print(f"✓ 插入 {inserted} 条K线数据，耗时: {insert_time:.3f}秒")
        
        # 测试查询
        print("\n测试K线数据查询...")
        start_time = time.time()
        klines_df = db_manager.get_klines('BTCUSDT', '1h', limit=50)
        query_time = time.time() - start_time
        
        print(f"✓ 查询到 {len(klines_df)} 条K线数据，耗时: {query_time:.3f}秒")
        print(f"数据形状: {klines_df.shape}")
        print(f"列名: {list(klines_df.columns)}")
        
        # 测试分片数据库
        print("\n测试分片数据库...")
        sharded_db = ShardedDatabaseManager(shard_count=4, base_path="data/test_shards")
        
        # 生成更多测试数据（不同币种）
        all_klines = []
        symbols = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'DOTUSDT']
        
        for symbol in symbols:
            for i in range(50):
                all_klines.append({
                    'market': 'binance',
                    'symbol': symbol,
                    'interval': '1h',
                    'ts': base_time + i * 3600000,
                    'open_time': base_time + i * 3600000,
                    'close_time': base_time + (i + 1) * 3600000 - 1,
                    'open': 100 + i * 2,
                    'high': 101 + i * 2,
                    'low': 99 + i * 2,
                    'close': 100.5 + i * 2,
                    'volume': 1000 + i * 10,
                    'quote_volume': 100000 + i * 1000,
                    'trades': 500 + i * 5,
                    'taker_buy_base': 300 + i * 3,
                    'taker_buy_quote': 30000 + i * 300,
                    'is_closed': True
                })
        
        # 测试分片插入
        start_time = time.time()
        sharded_inserted = sharded_db.batch_insert_klines_sharded(all_klines)
        sharded_insert_time = time.time() - start_time
        
        print(f"✓ 分片插入 {sharded_inserted} 条K线数据，耗时: {sharded_insert_time:.3f}秒")
        
        # 测试分片查询
        start_time = time.time()
        btc_klines = sharded_db.get_klines_sharded('BTCUSDT', '1h', limit=20)
        sharded_query_time = time.time() - start_time
        
        print(f"✓ 分片查询BTCUSDT数据，获取 {len(btc_klines)} 条，耗时: {sharded_query_time:.3f}秒")
        
        # 获取数据库统计
        db_stats = db_manager.get_database_stats()
        sharded_stats = sharded_db.get_database_stats_sharded()
        
        print(f"\n📊 数据库统计:")
        print(f"普通数据库大小: {db_stats['file_size_mb']} MB")
        print(f"分片数据库总大小: {sharded_stats['total_size_mb']} MB")
        print(f"连接池命中率: {db_stats['performance_stats']['cache_hit_rate']:.1f}%")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        return False
        
    finally:
        # 清理
        db_manager.close()
        if 'sharded_db' in locals():
            sharded_db.close()


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_optimized_database())