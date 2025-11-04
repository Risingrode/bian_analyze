#!/bin/bash

# 币安行情分析系统启动脚本

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}================================${NC}"
echo -e "${GREEN}币安行情分析系统${NC}"
echo -e "${GREEN}================================${NC}"
echo ""

# 检查Python版本
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}错误: 未找到Python3${NC}"
    exit 1
fi

echo -e "${YELLOW}Python版本:${NC}"
python3 --version
echo ""

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}创建虚拟环境...${NC}"
    python3 -m venv venv
fi

# # 激活虚拟环境
# echo -e "${YELLOW}激活虚拟环境...${NC}"
# source venv/bin/activate

# 安装依赖
if [ ! -f ".dependencies_installed" ]; then
    echo -e "${YELLOW}安装依赖包...${NC}"
    python3 -m pip install -r requirements.txt
    touch .dependencies_installed
    echo -e "${GREEN}依赖安装完成${NC}"
fi

# 验证关键依赖
echo -e "${YELLOW}验证依赖...${NC}"
if python3 -c "import yaml, pandas, numpy, ta, binance" 2>/dev/null; then
    echo -e "${GREEN}✅ 核心依赖验证通过${NC}"
else
    echo -e "${YELLOW}⚠️  部分依赖缺失，尝试重新安装...${NC}"
    python3 -m pip install --upgrade PyYAML pandas numpy ta python-binance -q
    # 再次验证
    if python3 -c "import yaml, pandas, numpy, ta, binance" 2>/dev/null; then
        echo -e "${GREEN}✅ 依赖修复完成${NC}"
    else
        echo -e "${RED}❌ 依赖安装失败，请手动运行: python3 -m pip install -r requirements.txt${NC}"
        exit 1
    fi
fi
echo ""

# 检查配置文件
if [ ! -f "config/config.yaml" ]; then
    echo -e "${RED}错误: 配置文件不存在${NC}"
    echo -e "${YELLOW}请先配置 config/config.yaml${NC}"
    exit 1
fi

# 创建必要的目录
mkdir -p logs data

# 运行模式选择
echo ""
echo -e "${YELLOW}选择运行模式:${NC}"
echo "1) Web仪表盘 (推荐)"
echo "2) 实时监控"
echo "3) 一次性分析"
echo "4) 生成报告"
read -p "请选择 [1-4]: " choice

case $choice in
    1)
        echo -e "${GREEN}启动Web仪表盘...${NC}"
        python3 src/main.py --mode dashboard
        ;;
    2)
        echo -e "${GREEN}启动实时监控...${NC}"
        python3 src/main.py --mode monitor
        ;;
    3)
        echo -e "${GREEN}执行一次性分析...${NC}"
        python3 src/main.py --mode analyze
        ;;
    4)
        read -p "请输入交易对 (如: BTCUSDT): " symbol
        echo -e "${GREEN}生成报告...${NC}"
        python3 src/main.py --mode report --symbol $symbol
        ;;
    *)
        echo -e "${RED}无效选择${NC}"
        exit 1
        ;;
esac

