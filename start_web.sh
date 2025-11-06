#!/bin/bash
# 币安分析系统 - Web界面启动脚本

echo "========================================="
echo "  币安行情分析系统 - 暗黑版"
echo "========================================="
echo ""
echo "📊 功能特点："
echo "  ✓ 缠论技术分析"
echo "  ✓ 暴涨暴跌预警"
echo "  ✓ 推特情绪监控"
echo "  ✓ Grok AI分析"
echo "  ✓ 暗黑模式界面"
echo "  ✓ 现货/合约/Alpha分类"
echo ""
echo "🚀 正在启动..."
echo ""

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "❌ 错误: 未找到Python3"
    exit 1
fi

# 检查配置文件
if [ ! -f "config/config.yaml" ]; then
    echo "❌ 错误: 未找到配置文件 config/config.yaml"
    exit 1
fi

# 进入项目目录
cd "$(dirname "$0")"

# 激活虚拟环境（如果存在）
if [ -d "venv" ]; then
    echo "📦 激活虚拟环境..."
    source venv/bin/activate 2>/dev/null || true
elif [ -d ".venv" ]; then
    echo "📦 激活虚拟环境..."
    source .venv/bin/activate 2>/dev/null || true
fi

# 启动Web服务
echo "🌐 启动Web服务器..."
echo ""
echo "访问地址: http://localhost:8080"
echo "按 Ctrl+C 停止服务"
echo ""

python3 src/web_mobile.py

