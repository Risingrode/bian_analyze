#!/usr/bin/env python3
"""
📚 ORM使用示例

展示如何使用新的ORM架构进行数据操作
"""

import sys
import os
sys.path.insert(0, 'src')

from models import init_db, Kline, Coin, CoinAnalysis
from database import KlineRepository, CoinRepository, AnalysisRepository


def example_1_init_database():
    """示例1：初始化数据库"""
    print("\n" + "="*60)
    print("示例1：初始化数据库")
    print("="*60)
    
    # 一行代码初始化数据库（自动创建所有表）
    engine = init_db()
    print(f"✓ 数据库初始化完成: {engine.url}")


def example_2_kline_operations():
    """示例2：K线数据操作"""
    print("\n" + "="*60)
    print("示例2：K线数据操作")
    print("="*60)
    
    # 使用Repository
    with KlineRepository() as repo:
        # 查询最近的K线
        klines = repo.get_recent('BTCUSDT', '1m', limit=10)
        print(f"✓ 查询到 {len(klines)} 条BTC K线")
        
        if klines:
            latest = klines[0]
            print(f"  最新: {latest.symbol} 价格:{latest.close} 时间:{latest.timestamp}")
        
        # 统计
        total = repo.count_total()
        print(f"✓ 数据库总K线数: {total:,}")
        
        # 获取所有币种
        symbols = repo.get_symbols()
        print(f"✓ 有数据的币种数: {len(symbols)}")


def example_3_coin_operations():
    """示例3：币种信息操作"""
    print("\n" + "="*60)
    print("示例3：币种信息操作")
    print("="*60)
    
    with CoinRepository() as repo:
        # 添加币种
        import time
        coin = Coin(
            symbol='BTCUSDT',
            base_asset='BTC',
            quote_asset='USDT',
            category='SPOT',
            status='TRADING',
            current_price=67000.0,
            price_change_24h=2.5,
            volume_24h=1000000.0,
            update_time=int(time.time() * 1000)
        )
        repo.add_or_update(coin)
        print("✓ 添加/更新币种: BTCUSDT")
        
        # 查询币种
        btc = repo.get('BTCUSDT')
        if btc:
            print(f"✓ 查询币种: {btc.symbol} 价格:{btc.current_price}")
        
        # 按分类查询
        spot_coins = repo.get_by_category('SPOT')
        print(f"✓ SPOT分类币种数: {len(spot_coins)}")


def example_4_analysis_operations():
    """示例4：分析结果操作"""
    print("\n" + "="*60)
    print("示例4：分析结果操作")
    print("="*60)
    
    with AnalysisRepository() as repo:
        # 保存分析结果
        import time
        analysis = CoinAnalysis(
            symbol='BTCUSDT',
            category='SPOT',
            potential_score=75.5,
            risk_score=35.2,
            rsi=65.0,
            macd=120.5,
            trend='上涨',
            current_price=67000.0,
            recommendation='推荐',
            analysis_time=int(time.time() * 1000)
        )
        repo.save(analysis)
        print("✓ 保存分析结果: BTCUSDT")
        
        # 查询高潜力币种
        top_coins = repo.get_top_potential(limit=5)
        print(f"\n✓ Top 5 高潜力币种:")
        for i, coin in enumerate(top_coins, 1):
            print(f"  {i}. {coin.symbol} - 潜力:{coin.potential_score:.1f} 风险:{coin.risk_score:.1f}")
        
        # 查询低风险币种
        low_risk = repo.get_low_risk(limit=5)
        print(f"\n✓ Top 5 低风险币种:")
        for i, coin in enumerate(low_risk, 1):
            print(f"  {i}. {coin.symbol} - 风险:{coin.risk_score:.1f}")


def example_5_batch_operations():
    """示例5：批量操作"""
    print("\n" + "="*60)
    print("示例5：批量操作（高性能）")
    print("="*60)
    
    import time
    
    with KlineRepository() as repo:
        # 创建测试数据
        klines = []
        base_ts = int(time.time() * 1000)
        
        for i in range(100):
            kline = Kline(
                market='binance',
                symbol='TESTUSDT',
                interval='1m',
                timestamp=base_ts + i * 60000,
                open=100.0 + i * 0.1,
                high=100.0 + i * 0.1 + 1,
                low=100.0 + i * 0.1 - 1,
                close=100.0 + i * 0.1 + 0.5,
                volume=1000.0,
                is_closed=1
            )
            klines.append(kline)
        
        # 批量upsert（自动防重复）
        start = time.time()
        repo.upsert_many(klines)
        duration = time.time() - start
        
        print(f"✓ 批量写入 100 条K线，耗时: {duration*1000:.1f}ms")
        print(f"  平均速度: {100/duration:.0f} 条/秒")


def example_6_simple_query():
    """示例6：简洁的查询方式"""
    print("\n" + "="*60)
    print("示例6：简洁的查询示例")
    print("="*60)
    
    # 方式1：使用with自动管理连接
    with KlineRepository() as repo:
        klines = repo.get_recent('BTCUSDT', limit=5)
        print(f"✓ 方式1: 查询到 {len(klines)} 条")
    
    # 方式2：手动创建和关闭
    repo = KlineRepository()
    klines = repo.get_recent('ETHUSDT', limit=5)
    print(f"✓ 方式2: 查询到 {len(klines)} 条")
    repo.session.close()
    
    # 方式3：转换为字典
    with KlineRepository() as repo:
        klines = repo.get_recent('BTCUSDT', limit=3)
        dicts = [k.to_dict() for k in klines]
        print(f"✓ 方式3: 转换为字典格式")
        if dicts:
            print(f"  示例: {dicts[0]}")


def main():
    """运行所有示例"""
    print("\n🎓 ORM使用示例教程")
    print("="*60)
    
    try:
        example_1_init_database()
        example_2_kline_operations()
        example_3_coin_operations()
        example_4_analysis_operations()
        example_5_batch_operations()
        example_6_simple_query()
        
        print("\n" + "="*60)
        print("✅ 所有示例运行完成！")
        print("="*60)
        
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

