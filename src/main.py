"""
主程序入口
整合所有模块，提供统一的接口
"""

import asyncio
import logging
import logging.handlers
import yaml
import sys
import os
from datetime import datetime
from typing import Dict, Optional
import redis
import argparse
import pandas as pd

from binance_client import BinanceDataCollector
from technical_analyzer import TechnicalAnalyzer
from alert_system import AlertSystem
from visualizer import Visualizer
from dashboard import Dashboard
from llm_client import LLMManager
from storage.db import MarketDB
from symbols import list_spot_usdt_symbols, list_um_perpetual_symbols


class BinanceAnalyzer:
    """币安分析器主类"""
    
    def __init__(self, config_path: str = 'config/config.yaml'):
        """
        初始化分析器
        
        Args:
            config_path: 配置文件路径
        """
        # 加载配置
        self.config = self._load_config(config_path)
        
        # 设置日志
        self._setup_logging()
        self.logger = logging.getLogger(__name__)
        self.logger.info("正在初始化币安分析器...")
        
        # 初始化Redis
        self.redis_client = self._init_redis()
        
        # 初始化数据库
        self.db = None
        db_cfg = self.config.get('database', {})
        if db_cfg.get('enabled', True) and db_cfg.get('engine', 'sqlite') == 'sqlite':
            path = db_cfg.get('path', 'data/market.db')
            try:
                self.db = MarketDB(path)
                self.logger.info(f"SQLite数据库已启用: {path}")
            except Exception as e:
                self.logger.warning(f"数据库初始化失败: {e}")
        
        # 初始化各个模块
        self.binance_client = BinanceDataCollector(
            api_key=self.config['binance']['api_key'],
            api_secret=self.config['binance']['api_secret'],
            redis_client=self.redis_client,
            db=self.db
        )
        
        self.technical_analyzer = TechnicalAnalyzer()
        self.alert_system = AlertSystem(self.config)
        self.visualizer = Visualizer()
        self.llm = LLMManager(self.config)
        
        # 数据缓存
        self.data_cache = {}

        # 计算监控交易对（现货USDT + 永续UM）
        self._build_monitored_symbols()
        
        self.logger.info("币安分析器初始化完成！")
    
    def _load_config(self, config_path: str) -> Dict:
        """加载配置文件"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            return config
        except Exception as e:
            print(f"加载配置文件失败: {e}")
            sys.exit(1)
    
    def _setup_logging(self):
        """设置日志"""
        log_config = self.config.get('logging', {})
        log_level = getattr(logging, log_config.get('level', 'INFO'))
        log_file = log_config.get('file', 'logs/binance_analyzer.log')
        
        # 确保日志目录存在
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        
        # 配置日志格式
        log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        
        # 文件处理器
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=log_config.get('max_bytes', 10485760),  # 10MB
            backupCount=log_config.get('backup_count', 5),
            encoding='utf-8'
        )
        file_handler.setLevel(log_level)
        file_handler.setFormatter(logging.Formatter(log_format))
        
        # 控制台处理器
        console_handler = logging.StreamHandler()
        console_handler.setLevel(log_level)
        console_handler.setFormatter(logging.Formatter(log_format))
        
        # 配置根日志器
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)
        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)

    def _build_monitored_symbols(self):
        """根据配置构建需要监控的交易对列表"""
        mon_cfg = self.config.get('monitoring', {})
        auto_spot = bool(mon_cfg.get('auto_spot', True))
        auto_futures = bool(mon_cfg.get('auto_futures', True))
        top_n = mon_cfg.get('top_n_by_volume')  # 可选，限制数量

        spot_symbols = mon_cfg.get('spot_symbols', [])
        futures_symbols = mon_cfg.get('futures_symbols', [])

        # 自动发现
        if auto_spot:
            spot_symbols = list_spot_usdt_symbols(self.binance_client.client, limit_top_by_volume=top_n)
        if auto_futures:
            futures_symbols = list_um_perpetual_symbols(
                self.config['binance']['api_key'],
                self.config['binance']['api_secret'],
                limit_top_by_volume=top_n
            )

        # 去重合并
        symbols = sorted(set(spot_symbols + futures_symbols))
        self.config['monitoring']['symbols'] = symbols
        self.config['monitoring']['spot_symbols'] = spot_symbols
        self.config['monitoring']['futures_symbols'] = futures_symbols
        self.logger.info(f"监控交易对数: 现货 {len(spot_symbols)} / 合约 {len(futures_symbols)} / 总 {len(symbols)}")
    
    def _init_redis(self) -> Optional[redis.Redis]:
        """初始化Redis连接"""
        try:
            redis_config = self.config.get('redis', {})
            client = redis.Redis(
                host=redis_config.get('host', 'localhost'),
                port=redis_config.get('port', 6379),
                db=redis_config.get('db', 0),
                password=redis_config.get('password'),
                decode_responses=False
            )
            client.ping()
            self.logger.info("Redis连接成功")
            return client
        except Exception as e:
            self.logger.warning(f"Redis连接失败: {e}，将不使用缓存")
            return None
    
    async def analyze_symbol(self, symbol: str, interval: str = '1h') -> Dict:
        """
        分析单个交易对
        
        Args:
            symbol: 交易对
            interval: K线周期
            
        Returns:
            分析结果
        """
        self.logger.info(f"开始分析 {symbol} ({interval})")
        
        try:
            # 获取K线数据
            klines = self.binance_client.get_klines(symbol, interval, limit=500)

            if klines.empty:
                self.logger.warning(f"{symbol} 数据为空")
                return {}

            # 将K线持久化到数据库（历史补齐）
            if self.db is not None:
                try:
                    rows = []
                    for ts, row in klines.iterrows():
                        rows.append((
                            'SPOT', symbol.upper(), interval,
                            int(pd.Timestamp(ts).value // 1_000_000),
                            float(row['open']), float(row['high']), float(row['low']), float(row['close']), float(row['volume']), True
                        ))
                    if rows:
                        self.db.upsert_klines_bulk(rows)
                except Exception as e:
                    self.logger.debug(f"历史K线写库失败: {e}")
            
            # 综合分析
            analysis = self.technical_analyzer.comprehensive_analysis(klines)
            analysis['symbol'] = symbol
            analysis['interval'] = interval
            analysis['timestamp'] = datetime.now()
            
            # 缓存结果
            self.data_cache[symbol] = {
                'klines': klines,
                'analysis': analysis,
                'updated_at': datetime.now()
            }
            
            # 检查报警
            await self.alert_system.process_alerts(symbol, analysis)
            
            self.logger.info(f"{symbol} 分析完成: {analysis['suggestion']}")
            
            return analysis
            
        except Exception as e:
            self.logger.error(f"分析 {symbol} 时出错: {e}")
            return {}
    
    async def analyze_all_symbols(self):
        """分析所有配置的交易对"""
        symbols = self.config['monitoring'].get('symbols', [])
        intervals = self.config['monitoring']['intervals']
        
        self.logger.info(f"开始分析 {len(symbols)} 个交易对")
        
        results = {}
        
        for symbol in symbols:
            for interval in intervals[:1]:  # 默认只分析第一个周期
                result = await self.analyze_symbol(symbol, interval)
                if result:
                    results[f"{symbol}_{interval}"] = result
        
        return results
    
    async def start_monitoring(self):
        """启动实时监控"""
        self.logger.info("启动实时监控...")
        
        symbols = self.config['monitoring'].get('symbols', [])
        update_interval = self.config['monitoring'].get('update_interval', 60)
        
        # 定义回调函数
        def create_kline_callback(symbol):
            async def callback(data):
                if data.get('is_closed'):  # 只处理已完成的K线
                    self.logger.info(f"{symbol} 新K线: {data['close']}")
                    await self.analyze_symbol(symbol, '1m')
            return callback
        
        # 启动WebSocket
        for symbol in symbols:
            self.binance_client.start_kline_socket(
                symbol, '1m', create_kline_callback(symbol)
            )
        
        # 定期全面分析
        while True:
            try:
                await self.analyze_all_symbols()
                await asyncio.sleep(update_interval)
            except KeyboardInterrupt:
                self.logger.info("收到停止信号")
                break
            except Exception as e:
                self.logger.error(f"监控过程中出错: {e}")
                await asyncio.sleep(10)
    
    def start_dashboard(self):
        """启动Web仪表盘"""
        dashboard_config = self.config.get('dashboard', {})
        
        if not dashboard_config.get('enabled', True):
            self.logger.info("Web仪表盘未启用")
            return
        
        dashboard = Dashboard(self, self.config)
        dashboard.run(
            host=dashboard_config.get('host', '0.0.0.0'),
            port=dashboard_config.get('port', 8080),
            debug=dashboard_config.get('debug', False)
        )
    
    def generate_report(self, symbol: str, save_path: str = None):
        """
        生成分析报告
        
        Args:
            symbol: 交易对
            save_path: 保存路径
        """
        self.logger.info(f"生成 {symbol} 分析报告")
        
        # 获取数据
        klines = self.binance_client.get_klines(symbol, '1d', limit=200)
        
        if klines.empty:
            self.logger.warning(f"{symbol} 数据为空")
            return
        
        # 计算指标
        ma_data = self.technical_analyzer.calculate_ma(klines['close'], [7, 25, 99])
        rsi = self.technical_analyzer.calculate_rsi(klines['close'])
        macd_data = self.technical_analyzer.calculate_macd(klines['close'])
        
        indicators = {
            'ma': ma_data,
            'rsi': rsi,
            'macd': macd_data
        }
        
        # 生成图表
        if save_path is None:
            save_path = f"data/{symbol}_report_{datetime.now().strftime('%Y%m%d')}.png"
        
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        self.visualizer.plot_indicators(klines, indicators, save_path)
        
        self.logger.info(f"报告已保存至 {save_path}")
    
    def __del__(self):
        """析构函数"""
        if hasattr(self, 'binance_client'):
            self.binance_client.stop_all_sockets()
        if hasattr(self, 'db') and self.db:
            try:
                self.db.close()
            except Exception:
                pass


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='币安行情分析系统')
    parser.add_argument('--config', default='config/config.yaml', 
                       help='配置文件路径')
    parser.add_argument('--mode', choices=['dashboard', 'monitor', 'analyze', 'report'],
                       default='dashboard', help='运行模式')
    parser.add_argument('--symbol', help='指定交易对（report模式）')
    
    args = parser.parse_args()
    
    # 初始化分析器
    analyzer = BinanceAnalyzer(args.config)
    
    try:
        if args.mode == 'dashboard':
            # 启动Web仪表盘
            analyzer.start_dashboard()
            
        elif args.mode == 'monitor':
            # 启动实时监控
            asyncio.run(analyzer.start_monitoring())
            
        elif args.mode == 'analyze':
            # 分析所有交易对
            results = asyncio.run(analyzer.analyze_all_symbols())
            
            # 打印结果
            print("\n" + "="*80)
            print("分析结果".center(80))
            print("="*80 + "\n")
            
            for key, result in results.items():
                print(f"\n{key}:")
                print(f"  当前价格: ${result['current_price']:,.4f}")
                print(f"  涨跌幅: {result['price_change_percent']:+.2f}%")
                print(f"  趋势: {result['trend']}")
                print(f"  RSI: {result['rsi']:.2f}")
                print(f"  建议: {result['suggestion']}")
            
            print("\n" + "="*80 + "\n")
            
        elif args.mode == 'report':
            # 生成报告
            if not args.symbol:
                print("错误: report模式需要指定 --symbol 参数")
                sys.exit(1)
            
            analyzer.generate_report(args.symbol)
            
    except KeyboardInterrupt:
        print("\n程序已停止")
    except Exception as e:
        logging.error(f"程序运行出错: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    import logging.handlers
    main()
