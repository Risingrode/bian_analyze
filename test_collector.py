#!/usr/bin/env python3
"""
测试K线采集器和数据库

功能：
1. 检查采集器是否运行
2. 查看数据库统计
3. 测试Redis连接
4. 查看最新K线数据
"""

import sys
import os
import sqlite3
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

try:
    import redis
    REDIS_AVAILABLE = True
except:
    REDIS_AVAILABLE = False

def check_database():
    """检查数据库"""
    print("\n" + "="*60)
    print("📊 检查SQLite数据库")
    print("="*60)
    
    db_path = "data/market.db"
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 总记录数
        cursor.execute("SELECT COUNT(*) FROM klines")
        total = cursor.fetchone()[0]
        print(f"✓ 总K线数: {total:,}")
        
        # 币种数
        cursor.execute("SELECT COUNT(DISTINCT symbol) FROM klines")
        symbols_count = cursor.fetchone()[0]
        print(f"✓ 币种数: {symbols_count}")
        
        # 最新数据
        cursor.execute("""
            SELECT symbol, interval, ts, close, volume
            FROM klines
            ORDER BY ts DESC
            LIMIT 10
        """)
        
        print(f"\n最新10条K线:")
        print(f"{'币种':<15} {'间隔':<5} {'时间':<20} {'价格':<15} {'成交量':<15}")
        print("-" * 80)
        
        for row in cursor.fetchall():
            symbol, interval, ts, close, volume = row
            dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M:%S')
            print(f"{symbol:<15} {interval:<5} {dt:<20} {close:<15.8f} {volume:<15.2f}")
        
        # 时间范围
        cursor.execute("SELECT MIN(ts), MAX(ts) FROM klines")
        min_ts, max_ts = cursor.fetchone()
        if min_ts and max_ts:
            min_dt = datetime.fromtimestamp(min_ts / 1000)
            max_dt = datetime.fromtimestamp(max_ts / 1000)
            duration = max_dt - min_dt
            print(f"\n✓ 数据时间范围: {min_dt} 至 {max_dt}")
            print(f"✓ 数据跨度: {duration}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 查询数据库失败: {e}")

def check_redis():
    """检查Redis"""
    print("\n" + "="*60)
    print("📊 检查Redis缓存")
    print("="*60)
    
    if not REDIS_AVAILABLE:
        print("⚠️ Redis未安装")
        return
    
    try:
        r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
        r.ping()
        
        # 获取所有K线键
        kline_keys = r.keys("kline:*")
        print(f"✓ Redis连接成功")
        print(f"✓ 缓存的K线数: {len(kline_keys)}")
        
        # 获取列表键
        list_keys = r.keys("kline_list:*")
        print(f"✓ 缓存的K线列表数: {len(list_keys)}")
        
        # 显示几个示例
        if kline_keys:
            print(f"\n示例缓存键:")
            for key in list(kline_keys)[:5]:
                ttl = r.ttl(key)
                print(f"  {key} (TTL: {ttl}秒)")
        
    except redis.ConnectionError:
        print("❌ Redis连接失败（未启动？）")
    except Exception as e:
        print(f"❌ 检查Redis失败: {e}")

def check_collector_process():
    """检查采集器进程"""
    print("\n" + "="*60)
    print("🔍 检查采集器进程")
    print("="*60)
    
    import subprocess
    
    try:
        result = subprocess.run(
            ["ps", "aux"],
            capture_output=True,
            text=True
        )
        
        for line in result.stdout.split('\n'):
            if 'kline_collector.py' in line and 'grep' not in line:
                print("✅ 采集器正在运行:")
                print(f"  {line}")
                return True
        
        print("❌ 采集器未运行")
        print("\n💡 启动采集器:")
        print("  bash start_collector.sh")
        print("  或")
        print("  python3 kline_collector.py")
        return False
        
    except Exception as e:
        print(f"❌ 检查进程失败: {e}")
        return False

def show_summary():
    """显示总结"""
    print("\n" + "="*60)
    print("📋 系统状态总结")
    print("="*60)
    
    # 检查各组件
    db_ok = os.path.exists("data/market.db")
    redis_ok = False
    collector_ok = False
    
    if REDIS_AVAILABLE:
        try:
            r = redis.Redis(host='localhost', port=6379, db=0)
            r.ping()
            redis_ok = True
        except:
            pass
    
    collector_ok = check_collector_process()
    
    print(f"\n组件状态:")
    print(f"  SQLite数据库: {'✅' if db_ok else '❌'}")
    print(f"  Redis缓存: {'✅' if redis_ok else '❌'}")
    print(f"  K线采集器: {'✅' if collector_ok else '❌'}")
    
    if not collector_ok:
        print(f"\n⚠️ 采集器未运行，请先启动:")
        print(f"  bash start_collector.sh")
    elif not db_ok:
        print(f"\n⚠️ 数据库为空，采集器正在初始化，请稍候...")
    else:
        print(f"\n✅ 系统运行正常！")

def main():
    """主函数"""
    print("\n🔍 K线采集器测试工具")
    
    check_collector_process()
    check_database()
    check_redis()
    show_summary()
    
    print("\n" + "="*60)
    print("✅ 测试完成")
    print("="*60 + "\n")

if __name__ == "__main__":
    main()

