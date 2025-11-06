#!/bin/bash

# 币安排行榜启动脚本

echo "=================================="
echo "🚀 启动币安现货排行榜系统"
echo "=================================="
echo ""

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "❌ 错误: 未找到Python3"
    exit 1
fi

# 检查配置文件
if [ ! -f "config/config.yaml" ]; then
    echo "❌ 错误: 配置文件不存在 (config/config.yaml)"
    exit 1
fi

# 激活虚拟环境（如果存在）
if [ -d "venv" ]; then
    echo "🔧 激活虚拟环境..."
    source venv/bin/activate
fi

# 检查依赖
echo "🔍 检查依赖..."
python3 -c "import flask, yaml, logging" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "❌ 错误: 缺少必要的Python包"
    echo "💡 运行: pip install -r requirements.txt"
    exit 1
fi

echo "✅ 环境检查通过"
echo ""
echo "=================================="
echo "📊 启动Web服务器"
echo "=================================="
echo ""
echo "🌐 访问地址: http://localhost:8080"
echo "📱 移动端访问: http://[你的IP]:8080"
echo ""
echo "✨ 新功能:"
echo "  - 点击表头可排序"
echo "  - 使用筛选按钮快速筛选"
echo "  - 按ESC清除所有筛选"
echo "  - 页面每60秒自动刷新"
echo ""
echo "⏱️  正在启动，请稍候..."
echo "=================================="
echo ""

# 启动服务
cd "$(dirname "$0")"
python3 src/ranking_web.py

echo ""
echo "=================================="
echo "👋 服务已停止"
echo "=================================="

