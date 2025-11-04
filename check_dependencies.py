#!/usr/bin/env python3
"""
依赖检查脚本
检查所有必需的Python模块是否已安装
"""

import sys

def check_module(module_name, package_name=None):
    """检查模块是否可以导入"""
    try:
        __import__(module_name)
        return True, None
    except ImportError as e:
        return False, str(e)

def main():
    """主函数"""
    print("="*60)
    print("检查项目依赖...")
    print("="*60)
    print()
    
    # 必需的核心模块
    required_modules = {
        'yaml': 'PyYAML',
        'pandas': 'pandas',
        'numpy': 'numpy',
        'ta': 'ta',
        'binance': 'python-binance',
        'ccxt': 'ccxt',
        'telegram': 'python-telegram-bot',
        'dash': 'dash',
        'plotly': 'plotly',
        'matplotlib': 'matplotlib',
        'redis': 'redis',
        'schedule': 'schedule',
        'dotenv': 'python-dotenv',
    }
    
    # 可选模块
    optional_modules = {
        'talib': 'TA-Lib (可选)',
        'pymongo': 'pymongo (可选)',
    }
    
    missing_required = []
    missing_optional = []
    
    # 检查必需模块
    print("必需模块:")
    for module, package in required_modules.items():
        success, error = check_module(module)
        if success:
            print(f"  ✅ {module:20s} ({package})")
        else:
            print(f"  ❌ {module:20s} ({package}) - {error}")
            missing_required.append(package)
    
    print()
    print("可选模块:")
    for module, package in optional_modules.items():
        success, error = check_module(module)
        if success:
            print(f"  ✅ {module:20s} ({package})")
        else:
            print(f"  ⚠️  {module:20s} ({package}) - 可选")
            missing_optional.append(package)
    
    print()
    print("="*60)
    
    if missing_required:
        print("❌ 缺失必需模块:")
        for pkg in missing_required:
            print(f"   - {pkg}")
        print()
        print("安装方法:")
        print("  pip install " + " ".join(missing_required))
        print()
        print("或安装所有依赖:")
        print("  pip install -r requirements.txt")
        return 1
    else:
        print("✅ 所有必需模块都已安装！")
        if missing_optional:
            print()
            print("⚠️  可选模块未安装（不影响使用）:")
            for pkg in missing_optional:
                print(f"   - {pkg}")
        return 0

if __name__ == "__main__":
    sys.exit(main())

