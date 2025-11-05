#!/usr/bin/env python3
"""
测试 WebSocket 数据接收
验证币安 K线数据流是否正常工作
"""

import sys
import time
import logging
from datetime import datetime

# 添加项目路径
sys.path.insert(0, '/home/bian_analyze')
sys.path.insert(0, '/home/bian_analyze/src')

from ws.spot_ws import AsyncSpotWSClient

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# 数据接收计数器
data_count = 0
last_data = None

def on_kline_data(data):
    """K线数据回调"""
    global data_count, last_data
    data_count += 1
    last_data = data
    
    logger.info(f"收到第 {data_count} 条K线数据:")
    logger.info(f"  交易对: {data.get('symbol')}")
    logger.info(f"  时间戳: {data.get('timestamp')} ({datetime.fromtimestamp(data.get('timestamp', 0)/1000)})")
    logger.info(f"  开盘价: {data.get('open')}")
    logger.info(f"  最高价: {data.get('high')}")
    logger.info(f"  最低价: {data.get('low')}")
    logger.info(f"  收盘价: {data.get('close')}")
    logger.info(f"  成交量: {data.get('volume')}")
    logger.info(f"  是否完结: {data.get('is_closed')}")
    logger.info(f"  周期: {data.get('interval')}")
    logger.info("-" * 60)

def main():
    """主函数"""
    # 测试参数
    test_symbol = "BTCUSDT"
    test_interval = "1m"
    test_duration = 120  # 测试2分钟
    
    logger.info("=" * 60)
    logger.info("开始测试币安 WebSocket 数据接收")
    logger.info(f"测试交易对: {test_symbol}")
    logger.info(f"测试周期: {test_interval}")
    logger.info(f"测试时长: {test_duration} 秒")
    logger.info("=" * 60)
    
    # 创建 WebSocket 客户端
    ws_client = AsyncSpotWSClient()
    
    # 启动客户端
    logger.info("启动 WebSocket 客户端...")
    ws_client.start()
    time.sleep(2)  # 等待连接建立
    
    # 订阅 K线数据
    logger.info(f"订阅 {test_symbol} {test_interval} K线数据...")
    ws_client.subscribe_kline(test_symbol, test_interval, on_kline_data)
    
    # 等待并接收数据
    logger.info(f"等待 {test_duration} 秒接收数据...")
    logger.info("(在1分钟周期内，你应该会看到实时更新和完结的K线)")
    logger.info("")
    
    start_time = time.time()
    try:
        while time.time() - start_time < test_duration:
            time.sleep(1)
            elapsed = int(time.time() - start_time)
            if elapsed % 10 == 0:
                logger.info(f"已运行 {elapsed}/{test_duration} 秒，收到 {data_count} 条数据")
    except KeyboardInterrupt:
        logger.info("\n测试被用户中断")
    
    # 停止客户端
    logger.info("\n停止 WebSocket 客户端...")
    ws_client.stop()
    
    # 显示测试结果
    logger.info("=" * 60)
    logger.info("测试完成！")
    logger.info(f"总共接收到 {data_count} 条K线数据")
    
    if data_count > 0:
        logger.info("\n✅ WebSocket 数据流正常！")
        logger.info("\n最后一条数据:")
        if last_data:
            for key, value in last_data.items():
                logger.info(f"  {key}: {value}")
    else:
        logger.error("\n❌ 没有接收到任何数据！")
        logger.error("可能的原因：")
        logger.error("  1. 网络连接问题")
        logger.error("  2. 币安API限制")
        logger.error("  3. 交易对或周期格式错误")
        logger.error("  4. WebSocket 消息解析问题")
    
    logger.info("=" * 60)

if __name__ == "__main__":
    main()

