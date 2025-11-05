#!/usr/bin/env python3
"""
测试币安 REST API 数据获取
验证历史K线数据是否能正常获取
"""

import sys
import yaml
import logging
from datetime import datetime

# 添加项目路径
sys.path.insert(0, '/home/bian_analyze')
sys.path.insert(0, '/home/bian_analyze/src')

from binance_client import BinanceDataCollector

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def load_config():
    """加载配置文件"""
    with open('/home/bian_analyze/config/config.yaml', 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def main():
    """主函数"""
    logger.info("=" * 60)
    logger.info("开始测试币安 REST API 数据获取")
    logger.info("=" * 60)
    
    # 加载配置
    logger.info("加载配置文件...")
    config = load_config()
    
    api_key = config['binance']['api_key']
    api_secret = config['binance']['api_secret']
    
    # 创建客户端
    logger.info("创建币安客户端...")
    client = BinanceDataCollector(api_key, api_secret)
    
    # 测试参数
    test_symbols = ["BTCUSDT", "ETHUSDT", "0GUSDT"]
    test_intervals = ["1m", "1h"]
    
    # 测试获取K线数据
    for symbol in test_symbols:
        logger.info(f"\n{'=' * 60}")
        logger.info(f"测试交易对: {symbol}")
        logger.info(f"{'=' * 60}")
        
        for interval in test_intervals:
            logger.info(f"\n测试周期: {interval}")
            logger.info("-" * 40)
            
            try:
                # 获取K线数据
                df = client.get_klines(symbol, interval, limit=10)
                
                if df.empty:
                    logger.error(f"❌ 没有获取到 {symbol} {interval} 的数据")
                    continue
                
                logger.info(f"✅ 成功获取 {len(df)} 条K线数据")
                logger.info(f"\n数据概览:")
                logger.info(f"  数据时间范围: {df.index[0]} 到 {df.index[-1]}")
                logger.info(f"  最新收盘价: {df['close'].iloc[-1]:.8f}")
                logger.info(f"  价格区间: {df['low'].min():.8f} - {df['high'].max():.8f}")
                logger.info(f"  总成交量: {df['volume'].sum():.2f}")
                
                logger.info(f"\n最近3条数据:")
                logger.info(df[['open', 'high', 'low', 'close', 'volume']].tail(3).to_string())
                
            except Exception as e:
                logger.error(f"❌ 获取 {symbol} {interval} 数据失败: {e}")
    
    # 测试获取24小时行情
    logger.info(f"\n{'=' * 60}")
    logger.info("测试24小时行情数据")
    logger.info(f"{'=' * 60}")
    
    for symbol in test_symbols:
        try:
            ticker = client.get_ticker_24h(symbol)
            if ticker:
                logger.info(f"\n{symbol} 24小时行情:")
                logger.info(f"  最新价: {ticker.get('lastPrice')}")
                logger.info(f"  涨跌幅: {ticker.get('priceChangePercent')}%")
                logger.info(f"  24h成交量: {ticker.get('volume')}")
                logger.info(f"  24h成交额: {ticker.get('quoteVolume')}")
            else:
                logger.error(f"❌ 没有获取到 {symbol} 的24h数据")
        except Exception as e:
            logger.error(f"❌ 获取 {symbol} 24h数据失败: {e}")
    
    logger.info(f"\n{'=' * 60}")
    logger.info("测试完成！")
    logger.info(f"{'=' * 60}")

if __name__ == "__main__":
    main()

