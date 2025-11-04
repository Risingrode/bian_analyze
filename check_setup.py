#!/usr/bin/env python3
"""
项目完整性检查脚本
检查依赖、配置和文件完整性
"""

import sys
import os
from pathlib import Path

def print_header(text):
    """打印标题"""
    print("\n" + "="*60)
    print(f"  {text}")
    print("="*60)

def check_python_version():
    """检查Python版本"""
    print_header("检查Python版本")
    version = sys.version_info
    print(f"Python版本: {version.major}.{version.minor}.{version.micro}")
    
    if version.major >= 3 and version.minor >= 8:
        print("✅ Python版本满足要求 (>= 3.8)")
        return True
    else:
        print("❌ Python版本过低，需要 >= 3.8")
        return False

def check_dependencies():
    """检查依赖包"""
    print_header("检查依赖包")
    
    required_packages = {
        'binance': 'python-binance',
        'pandas': 'pandas',
        'numpy': 'numpy',
        'yaml': 'PyYAML',
        'redis': 'redis',
        'telegram': 'python-telegram-bot',
        'dash': 'dash',
        'plotly': 'plotly',
        'matplotlib': 'matplotlib',
        'seaborn': 'seaborn',
        'ta': 'ta',
    }
    
    missing = []
    installed = []
    
    for module, package in required_packages.items():
        try:
            __import__(module)
            installed.append(package)
            print(f"✅ {package}")
        except ImportError:
            missing.append(package)
            print(f"❌ {package}")
    
    # 检查TA-Lib（可选）
    try:
        import talib
        print(f"✅ TA-Lib (可选，已安装)")
    except ImportError:
        print(f"⚠️  TA-Lib (可选，未安装 - 将使用ta库)")
    
    print(f"\n已安装: {len(installed)}/{len(required_packages)}")
    
    if missing:
        print(f"\n缺失依赖: {', '.join(missing)}")
        print("\n安装方法: pip install -r requirements.txt")
        return False
    
    return True

def check_project_structure():
    """检查项目结构"""
    print_header("检查项目结构")
    
    required_dirs = [
        'src',
        'config',
        'data',
        'logs',
        'static',
        'templates'
    ]
    
    required_files = [
        'src/__init__.py',
        'src/binance_client.py',
        'src/technical_analyzer.py',
        'src/alert_system.py',
        'src/visualizer.py',
        'src/dashboard.py',
        'src/main.py',
        'config/config.yaml',
        'requirements.txt',
        'README.md',
        'run.sh'
    ]
    
    all_ok = True
    
    # 检查目录
    print("\n目录:")
    for dir_name in required_dirs:
        if os.path.isdir(dir_name):
            print(f"✅ {dir_name}/")
        else:
            print(f"❌ {dir_name}/")
            all_ok = False
    
    # 检查文件
    print("\n关键文件:")
    for file_path in required_files:
        if os.path.isfile(file_path):
            size = os.path.getsize(file_path)
            print(f"✅ {file_path} ({size} bytes)")
        else:
            print(f"❌ {file_path}")
            all_ok = False
    
    return all_ok

def check_config():
    """检查配置文件"""
    print_header("检查配置文件")
    
    config_file = 'config/config.yaml'
    
    if not os.path.exists(config_file):
        print(f"❌ 配置文件不存在: {config_file}")
        return False
    
    try:
        import yaml
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        print("✅ 配置文件格式正确")
        
        # 检查必要配置项
        required_sections = ['binance', 'monitoring', 'alerts']
        for section in required_sections:
            if section in config:
                print(f"✅ 配置节 [{section}] 存在")
            else:
                print(f"❌ 配置节 [{section}] 缺失")
                return False
        
        # 检查API配置
        api_key = config.get('binance', {}).get('api_key', '')
        api_secret = config.get('binance', {}).get('api_secret', '')
        
        if api_key and api_secret and api_key != "":
            print(f"✅ API密钥已配置")
        else:
            print(f"⚠️  API密钥未配置（需要配置才能使用）")
        
        # 检查监控币种
        symbols = config.get('monitoring', {}).get('symbols', [])
        print(f"✅ 监控币种: {len(symbols)} 个 ({', '.join(symbols[:3])}...)")
        
        return True
        
    except Exception as e:
        print(f"❌ 配置文件解析错误: {e}")
        return False

def check_redis():
    """检查Redis连接"""
    print_header("检查Redis连接")
    
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, db=0)
        r.ping()
        print("✅ Redis连接成功")
        return True
    except Exception as e:
        print(f"⚠️  Redis连接失败: {e}")
        print("   （Redis是可选的，系统会自动降级运行）")
        return True  # Redis是可选的

def check_permissions():
    """检查文件权限"""
    print_header("检查文件权限")
    
    # 检查run.sh是否可执行
    if os.path.exists('run.sh'):
        if os.access('run.sh', os.X_OK):
            print("✅ run.sh 可执行")
        else:
            print("⚠️  run.sh 不可执行")
            print("   修复: chmod +x run.sh")
    
    # 检查目录写权限
    writable_dirs = ['data', 'logs']
    for dir_name in writable_dirs:
        if os.path.exists(dir_name):
            if os.access(dir_name, os.W_OK):
                print(f"✅ {dir_name}/ 可写")
            else:
                print(f"❌ {dir_name}/ 不可写")
                return False
    
    return True

def print_summary(results):
    """打印总结"""
    print_header("检查总结")
    
    total = len(results)
    passed = sum(results.values())
    
    for check, result in results.items():
        status = "✅" if result else "❌"
        print(f"{status} {check}")
    
    print(f"\n通过: {passed}/{total}")
    
    if passed == total:
        print("\n🎉 所有检查通过！系统已准备就绪。")
        print("\n快速开始:")
        print("  ./run.sh")
        print("  或")
        print("  python src/main.py --mode dashboard")
        return True
    else:
        print("\n⚠️  部分检查未通过，请根据上述提示进行修复。")
        return False

def main():
    """主函数"""
    print("""
╔═══════════════════════════════════════════════════════════╗
║                                                           ║
║          币安行情分析系统 - 环境检查工具                    ║
║                                                           ║
╚═══════════════════════════════════════════════════════════╝
    """)
    
    results = {
        'Python版本': check_python_version(),
        '依赖包': check_dependencies(),
        '项目结构': check_project_structure(),
        '配置文件': check_config(),
        'Redis连接': check_redis(),
        '文件权限': check_permissions()
    }
    
    success = print_summary(results)
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()

