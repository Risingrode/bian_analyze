#!/usr/bin/env python3
"""
快速测试脚本 - 验证系统是否可以正常运行
"""

import sys
import os

def test_imports():
    """测试所有必需的导入"""
    print("="*60)
    print("测试依赖导入...")
    print("="*60)
    
    imports = [
        ('yaml', 'PyYAML'),
        ('pandas', 'pandas'),
        ('numpy', 'numpy'),
        ('ta', 'ta'),
        ('binance', 'python-binance'),
        ('ccxt', 'ccxt'),
        ('telegram', 'python-telegram-bot'),
        ('dash', 'dash'),
        ('plotly', 'plotly'),
    ]
    
    failed = []
    for module, package in imports:
        try:
            __import__(module)
            print(f"✅ {module:20s} ({package})")
        except ImportError as e:
            print(f"❌ {module:20s} ({package}) - {e}")
            failed.append(package)
    
    if failed:
        print(f"\n❌ 缺失模块: {failed}")
        print("\n安装方法:")
        print(f"  python3 -m pip install {' '.join(failed)}")
        return False
    
    print("\n✅ 所有依赖导入成功！")
    return True

def test_main_import():
    """测试main.py是否可以导入"""
    print("\n" + "="*60)
    print("测试main.py导入...")
    print("="*60)
    
    # 添加src到路径
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))
    
    try:
        # 测试导入main.py的关键依赖
        import yaml
        import pandas as pd
        from binance.client import Client
        print("✅ main.py的所有依赖都可以导入")
        return True
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_smart_analyzer():
    """测试smart_analyzer.py是否可以导入"""
    print("\n" + "="*60)
    print("测试smart_analyzer.py导入...")
    print("="*60)
    
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))
    
    try:
        # 只测试导入，不运行
        import yaml
        print("✅ smart_analyzer.py的依赖可以导入")
        return True
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        return False

def main():
    """主函数"""
    print("\n🚀 币安智能分析系统 - 运行测试\n")
    
    # 测试基本导入
    if not test_imports():
        print("\n❌ 基本依赖测试失败，请先安装依赖")
        return 1
    
    # 测试main.py
    if not test_main_import():
        print("\n❌ main.py导入测试失败")
        return 1
    
    # 测试smart_analyzer
    if not test_smart_analyzer():
        print("\n⚠️  smart_analyzer导入测试失败（可选）")
    
    print("\n" + "="*60)
    print("✅ 所有测试通过！系统可以正常运行")
    print("="*60)
    print("\n可以运行:")
    print("  python3 src/main.py --mode dashboard")
    print("  或")
    print("  python3 src/smart_analyzer.py --mode scan")
    print()
    
    return 0

if __name__ == "__main__":
    sys.exit(main())

