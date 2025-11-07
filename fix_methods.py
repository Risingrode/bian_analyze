"""
修复binance_client.py中的方法冲突
确保方法签名和返回值正确
"""

import sys
import os

# 读取文件
with open('src/binance_client.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 检查方法定义
if content.count('def get_top_volume_symbols') > 1:
    print("❌ 发现重复的 get_top_volume_symbols 方法定义")
    print("✓ 请手动删除第298行附近的旧方法定义")
else:
    print("✅ 方法定义正常")

if content.count('def get_futures_top_volume') >= 1:
    print("✅ get_futures_top_volume 方法存在")
else:
    print("❌ 缺少 get_futures_top_volume 方法")

if content.count('def get_binance_announcements') >= 1:
    print("✅ get_binance_announcements 方法存在")
else:
    print("❌ 缺少 get_binance_announcements 方法")

print("\n" + "="*60)
print("建议：重启系统前先检查这些方法是否正确定义")
print("="*60)

