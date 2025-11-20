import asyncio
import logging
from binance.client import Client
from market_monitor import MultiMarketMonitor
import os

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

async def main():
    # 从环境变量获取API密钥和密匙，或者替换为您的实际密钥
    api_key = os.getenv("BINANCE_API_KEY", "YOUR_BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET", "YOUR_BINANCE_API_SECRET")

    monitor = MultiMarketMonitor(api_key, api_secret)

    # 示例1: 设置默认报警规则
    # 所有没有特定规则的币种，在5分钟内任意方向变动0.5%时报警
    monitor.set_default_alert_rule(interval_minutes=5, change_percent=0.5, direction='any')
    
    # 示例2: 为特定币种设置更具体的报警规则（会覆盖默认规则）
    monitor.set_alert_rule('BTCUSDT', interval_minutes=5, change_percent=0.6, direction='up')
    monitor.set_alert_rule('ETHUSDT', interval_minutes=5, change_percent=1.0, direction='down')
    
    # 示例3: 批量为一些币种设置相同的报警规则
    # 假设我们想要监控一些热门山寨币
    altcoins_to_monitor = ['BNBUSDT', 'ADAUSDT', 'SOLUSDT', 'XRPUSDT']
    monitor.set_alert_rules_batch(altcoins_to_monitor, interval_minutes=10, change_percent=0.7, direction='any')


    # 动态获取所有现货交易对，并监控
    # 如果spot_symbols参数为None，monitor_all_markets将自动获取所有现货交易对
    futures_symbols = [] # 本示例不监控合约

    while True:
        logging.info("正在获取市场数据并检查报警...")
        # 调用 monitor_all_markets，不传入spot_symbols，使其动态获取所有币种
        market_data = await monitor.monitor_all_markets(spot_symbols=None, futures_symbols=futures_symbols)
        
        # 仅打印有报警规则的币种数据
        monitored_symbols = set(monitor.alert_rules.keys())
        if monitor.default_alert_rule:
            # 如果有默认规则，我们实际上会监控所有币种，所以可以打印一部分数据来展示
            # 这里为了演示，我们只打印一些主要的币种
            monitored_symbols.update(['BTCUSDT', 'ETHUSDT', 'BNBUSDT'])


        for symbol in monitored_symbols:
            if symbol in market_data['spot'] and 'price_change_5min_pct' in market_data['spot'][symbol]:
                logging.info(
                    f"{symbol}: 当前价格 {market_data['spot'][symbol]['price']:.2f}, "
                    f"5分钟变动: {market_data['spot'][symbol]['price_change_5min_pct']:.2f}%"
                )
            #else:
                #logging.warning(f"未能获取 {symbol} 的现货市场数据或5分钟变动数据。")
        
        # 为了避免过于频繁的API请求，我们等待一段时间
        await asyncio.sleep(60) # 每60秒获取一次数据

if __name__ == "__main__":
    asyncio.run(main())
