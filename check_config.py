#!/usr/bin/env python3
"""
配置检测脚本
检查系统配置是否正确
"""

import yaml
import os
import sys
from pathlib import Path


def check_file_exists(path):
    """检查文件是否存在"""
    return Path(path).exists()


def check_binance_config(config):
    """检查币安配置"""
    print("\n📊 检查币安API配置...")
    
    binance = config.get('binance', {})
    api_key = binance.get('api_key', '')
    api_secret = binance.get('api_secret', '')
    
    if not api_key or api_key == 'YOUR_BINANCE_API_KEY':
        print("  ❌ 币安API Key未配置")
        return False
    
    if not api_secret or api_secret == 'YOUR_BINANCE_API_SECRET':
        print("  ❌ 币安API Secret未配置")
        return False
    
    print("  ✅ 币安API配置完成")
    return True


def check_email_config(config):
    """检查邮件配置"""
    print("\n📧 检查邮件配置...")
    
    email = config.get('email', {})
    
    if not email.get('enabled'):
        print("  ⚠️  邮件预警未启用")
        return True
    
    username = email.get('username', '')
    password = email.get('password', '')
    to_addrs = email.get('to_addrs', [])
    
    if not username or username == 'YOUR_QQ_EMAIL@qq.com':
        print("  ❌ QQ邮箱未配置")
        return False
    
    if not password or password == 'YOUR_QQ_AUTH_CODE':
        print("  ❌ QQ邮箱授权码未配置")
        return False
    
    if not to_addrs or to_addrs[0] == 'RECIPIENT_EMAIL@example.com':
        print("  ❌ 收件人地址未配置")
        return False
    
    print("  ✅ 邮件配置完成")
    print(f"     发件人: {username}")
    print(f"     收件人: {', '.join(to_addrs)}")
    return True


def check_llm_config(config):
    """检查LLM配置"""
    print("\n🤖 检查AI配置...")
    
    llm = config.get('llm', {})
    
    if not llm.get('enabled'):
        print("  ⚠️  AI分析未启用（可选功能）")
        return True
    
    priority = llm.get('provider_priority', [])
    configured = []
    
    for provider in priority:
        provider_config = llm.get(provider, {})
        api_key = provider_config.get('api_key', '')
        
        if api_key and not api_key.startswith('YOUR_'):
            configured.append(provider)
    
    if not configured:
        print("  ❌ 未配置任何AI提供商的API Key")
        print("     建议配置: Grok, Qwen 或 DeepSeek")
        return False
    
    print(f"  ✅ AI配置完成: {', '.join(configured)}")
    return True


def check_twitter_config(config):
    """检查推特配置"""
    print("\n🐦 检查推特配置...")
    
    twitter = config.get('twitter', {})
    
    if not twitter.get('enabled'):
        print("  ⚠️  推特监控未启用（可选功能）")
        return True
    
    api_key = twitter.get('api_key', '')
    api_secret = twitter.get('api_secret', '')
    
    if not api_key or api_key.startswith('YOUR_'):
        print("  ❌ Twitter API Key未配置")
        return False
    
    if not api_secret or api_secret.startswith('YOUR_'):
        print("  ❌ Twitter API Secret未配置")
        return False
    
    print("  ✅ 推特配置完成")
    return True


def check_monitoring_config(config):
    """检查监控配置"""
    print("\n📡 检查监控配置...")
    
    monitoring = config.get('monitoring', {})
    auto_spot = monitoring.get('auto_spot', False)
    auto_futures = monitoring.get('auto_futures', False)
    
    if not auto_spot and not auto_futures:
        spot_symbols = monitoring.get('spot_symbols', [])
        futures_symbols = monitoring.get('futures_symbols', [])
        
        if not spot_symbols and not futures_symbols:
            print("  ❌ 未配置任何监控交易对")
            print("     建议启用 auto_spot 和 auto_futures")
            return False
    
    print("  ✅ 监控配置完成")
    if auto_spot:
        print("     自动监控现货: 已启用")
    if auto_futures:
        print("     自动监控合约: 已启用")
    
    return True


def check_alerts_config(config):
    """检查预警配置"""
    print("\n🚨 检查预警配置...")
    
    alerts = config.get('alerts', {})
    extreme_moves = alerts.get('extreme_moves', {})
    
    if not extreme_moves.get('enabled', True):
        print("  ⚠️  暴涨暴跌预警未启用")
    else:
        pump = extreme_moves.get('big_pump_threshold', 15.0)
        dump = extreme_moves.get('big_dump_threshold', -15.0)
        print("  ✅ 暴涨暴跌预警已启用")
        print(f"     暴涨阈值: {pump}%")
        print(f"     暴跌阈值: {dump}%")
    
    return True


def main():
    """主函数"""
    print("=" * 60)
    print("  币安分析系统 - 配置检测")
    print("=" * 60)
    
    # 检查配置文件
    config_path = 'config/config.yaml'
    if not check_file_exists(config_path):
        print(f"\n❌ 配置文件不存在: {config_path}")
        print("\n建议执行：")
        print("  cp config/config.example.yaml config/config.yaml")
        sys.exit(1)
    
    print(f"\n✅ 配置文件存在: {config_path}")
    
    # 加载配置
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
    except Exception as e:
        print(f"\n❌ 配置文件加载失败: {e}")
        sys.exit(1)
    
    # 检查各项配置
    results = []
    results.append(check_binance_config(config))
    results.append(check_email_config(config))
    results.append(check_llm_config(config))
    results.append(check_twitter_config(config))
    results.append(check_monitoring_config(config))
    results.append(check_alerts_config(config))
    
    # 总结
    print("\n" + "=" * 60)
    print("  检测结果")
    print("=" * 60)
    
    required_pass = results[0] and results[1] and results[4]  # 币安、邮件、监控
    optional_pass = results[2] and results[3]  # AI、推特
    
    if required_pass:
        print("\n✅ 必需配置已完成，系统可以正常运行！")
    else:
        print("\n❌ 必需配置未完成，请修改配置文件后重试")
    
    if not optional_pass:
        print("⚠️  可选配置未完成（不影响基本功能）")
    
    print("\n📖 配置帮助：")
    print("   - 详细配置说明：使用指南.md")
    print("   - 配置示例：config/config.example.yaml")
    print("   - QQ邮箱授权码：https://service.mail.qq.com/")
    
    print("\n🚀 启动命令：")
    print("   ./start_web.sh")
    
    print("\n" + "=" * 60)
    
    return 0 if required_pass else 1


if __name__ == '__main__':
    sys.exit(main())

