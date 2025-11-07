#!/bin/bash
# ORM架构安装脚本

echo "🚀 安装ORM架构和依赖..."
echo ""

# 1. 安装依赖
echo "📦 安装Python依赖..."
pip install -q sqlalchemy python-binance websocket-client redis

# 2. 初始化数据库
echo "🗄️  初始化数据库..."
python3 -c "
import sys
sys.path.insert(0, 'src')
from models import init_db
engine = init_db()
print(f'✓ 数据库初始化完成: {engine.url}')
"

# 3. 测试ORM
echo ""
echo "🧪 测试ORM功能..."
python3 example_orm_usage.py

# 4. 完成
echo ""
echo "="
echo "✅ ORM架构安装完成！"
echo "="
echo ""
echo "📚 接下来可以："
echo "  1. 运行简化采集器: python3 collector_simple.py"
echo "  2. 查看使用示例: python3 example_orm_usage.py"
echo "  3. 测试数据操作: python3 test_orm.py"
echo ""

