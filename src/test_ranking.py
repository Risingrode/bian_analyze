"""
测试现货排行榜引擎
"""

import sys
import yaml
import logging
from binance_client import BinanceDataCollector
from spot_ranking_engine import SpotRankingEngine

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def test_ranking_engine():
    """测试排行榜引擎"""
    logger.info("=" * 80)
    logger.info("开始测试现货排行榜引擎")
    logger.info("=" * 80)
    
    # 加载配置
    with open('config/config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    api_key = config['binance']['api_key']
    api_secret = config['binance']['api_secret']
    
    # 初始化
    logger.info("初始化数据收集器...")
    collector = BinanceDataCollector(api_key, api_secret)
    
    logger.info("初始化排行榜引擎...")
    engine = SpotRankingEngine(collector)
    
    # 测试获取交易对
    logger.info("\n测试1: 获取所有现货交易对")
    symbols = engine.get_all_spot_symbols()
    logger.info(f"✅ 成功获取 {len(symbols)} 个交易对")
    logger.info(f"示例: {symbols[:5]}")
    
    # 测试筛选Top N
    logger.info("\n测试2: 按成交量筛选Top 10")
    top_10 = engine.get_top_by_volume(symbols, 10)
    logger.info("✅ Top 10 by Volume:")
    for i, (symbol, volume) in enumerate(top_10, 1):
        logger.info(f"  {i}. {symbol}: ${volume/1e6:.2f}M")
    
    # 测试分析单个币种
    logger.info("\n测试3: 分析单个币种")
    test_symbol = top_10[0][0] if top_10 else "BTCUSDT"
    logger.info(f"分析 {test_symbol}...")
    
    result = engine.analyze_single_coin(test_symbol)
    if result:
        logger.info("✅ 分析成功!")
        logger.info(f"  币种: {result['symbol']}")
        logger.info(f"  价格: ${result['price']:.4f}")
        logger.info(f"  24h涨跌: {result['change_24h']:+.2f}%")
        logger.info(f"  潜力评分: {result['potential_score']:.1f}/100")
        logger.info(f"  风险评分: {result['risk_score']:.1f}/100")
        logger.info(f"  趋势: {result['trend']}")
        logger.info(f"  动量: {result['momentum']}")
        logger.info(f"  建议: {result['recommendation']}")
        logger.info(f"  信号: {', '.join(result['signals'][:3])}")
    else:
        logger.error("❌ 分析失败")
    
    # 测试完整扫描（少量币种）
    logger.info("\n测试4: 扫描Top 20生成排行榜")
    rankings = engine.scan_and_rank(top_n=20)
    
    if rankings:
        logger.info(f"✅ 成功生成排行榜，共 {len(rankings)} 个币种")
        logger.info("\n📊 Top 10 上涨潜力币种:")
        logger.info("-" * 80)
        for i, coin in enumerate(rankings[:10], 1):
            logger.info(
                f"{i:2d}. {coin['symbol']:12s} | "
                f"潜力: {coin['potential_score']:5.1f} | "
                f"风险: {coin['risk_score']:5.1f} | "
                f"趋势: {coin['trend']:8s} | "
                f"24h: {coin['change_24h']:+6.2f}%"
            )
        logger.info("-" * 80)
    else:
        logger.error("❌ 排行榜生成失败")
    
    logger.info("\n" + "=" * 80)
    logger.info("测试完成！")
    logger.info("=" * 80)


if __name__ == '__main__':
    try:
        test_ranking_engine()
    except KeyboardInterrupt:
        logger.info("\n用户中断测试")
    except Exception as e:
        logger.error(f"测试失败: {e}", exc_info=True)
        sys.exit(1)

