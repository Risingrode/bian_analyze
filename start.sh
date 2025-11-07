#!/bin/bash
#
# 币安现货排行榜系统 - 启动脚本
# 简洁、可靠、易用
#

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# 脚本目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# ==================== 工具函数 ====================

print_header() {
    clear
    echo -e "${CYAN}╔════════════════════════════════════════════════════════╗${NC}"
    echo -e "${CYAN}║                                                        ║${NC}"
    echo -e "${CYAN}║        🏆 币安现货排行榜系统 v2.0                      ║${NC}"
    echo -e "${CYAN}║                                                        ║${NC}"
    echo -e "${CYAN}╚════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

log_step() {
    echo -e "${YELLOW}[$1]${NC} $2"
}

log_ok() {
    echo -e "${GREEN}✅${NC} $1"
}

log_error() {
    echo -e "${RED}❌${NC} $1"
}

# ==================== 初始化检查 ====================

init_check() {
    print_header
    
    # Python检查
    log_step "1/5" "检查Python环境..."
    if ! command -v python3 &> /dev/null; then
        log_error "未找到Python3"
        exit 1
    fi
    PYTHON_VERSION=$(python3 --version | awk '{print $2}')
    log_ok "Python ${PYTHON_VERSION}"
    
    # 虚拟环境检查
    log_step "2/5" "配置虚拟环境..."
    setup_venv
    
    # 依赖安装
    log_step "3/5" "检查依赖包..."
    install_deps
    
    # 配置检查
    log_step "4/5" "检查配置文件..."
    check_config
    
    # 创建目录
    log_step "5/5" "创建工作目录..."
    mkdir -p logs data
    log_ok "初始化完成"
}

setup_venv() {
    VENV_DIR="venv"
    VENV_PY="$VENV_DIR/bin/python3"
    
    # 检查虚拟环境是否完整
    if [ -d "$VENV_DIR" ] && [ -f "$VENV_PY" ]; then
        log_ok "虚拟环境已存在"
        return
    fi
    
    # 删除不完整的虚拟环境
    if [ -d "$VENV_DIR" ]; then
        log_step "2/5" "清理旧虚拟环境..."
        rm -rf "$VENV_DIR"
    fi
    
    # 创建新虚拟环境
    log_step "2/5" "创建虚拟环境..."
    if ! python3 -m venv "$VENV_DIR" 2>/dev/null; then
        log_error "虚拟环境创建失败"
        exit 1
    fi
    
    # 验证创建成功
    if [ ! -f "$VENV_PY" ]; then
        log_error "虚拟环境Python不存在"
        exit 1
    fi
    
    log_ok "虚拟环境创建完成"
}

install_deps() {
    VENV_PY="venv/bin/python3"
    VENV_PIP="venv/bin/pip"
    
    # 检查标记文件
    if [ -f ".dependencies_installed" ]; then
        # 验证核心依赖是否真的存在
        if "$VENV_PY" -c "import flask, pandas, numpy, ta, binance" 2>/dev/null; then
            log_ok "依赖已安装"
            return
        else
            log_step "3/5" "检测到依赖缺失，重新安装..."
            rm -f .dependencies_installed
        fi
    fi
    
    log_step "3/5" "安装依赖包..."
    
    # 确保pip存在
    if [ ! -f "$VENV_PIP" ]; then
        log_step "3/5" "安装pip..."
        "$VENV_PY" -m ensurepip --upgrade 2>/dev/null || {
            # 如果ensurepip失败，使用get-pip.py
            log_step "3/5" "使用get-pip.py安装pip..."
            curl -sS https://bootstrap.pypa.io/get-pip.py | "$VENV_PY" - 2>/dev/null || {
                log_error "pip安装失败"
                exit 1
            }
        }
    fi
    
    # 升级pip
    "$VENV_PIP" install --upgrade pip setuptools wheel -q 2>/dev/null || true
    
    # 检查requirements.txt是否存在
    if [ ! -f "requirements.txt" ]; then
        log_error "requirements.txt文件不存在"
        exit 1
    fi
    
    # 安装依赖
    log_step "3/5" "正在安装依赖包（可能需要几分钟）..."
    "$VENV_PIP" install -r requirements.txt
    
    # 验证核心依赖
    if "$VENV_PY" -c "import yaml, pandas, numpy, ta, binance, flask" 2>/dev/null; then
        touch .dependencies_installed
        log_ok "依赖安装完成"
    else
        log_error "依赖安装失败，请检查requirements.txt"
        exit 1
    fi
}

check_config() {
    if [ ! -f "config/config.yaml" ]; then
        log_error "配置文件不存在"
        echo ""
        echo "快速配置："
        echo "  cp config/config.example.yaml config/config.yaml"
        echo "  nano config/config.yaml"
        exit 1
    fi
    
    log_ok "配置文件存在"
}

# ==================== 主菜单 ====================

show_menu() {
    print_header
    echo -e "${CYAN}╔════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}请选择运行模式：${NC}"
    echo ""
    echo -e "  ${YELLOW}1)${NC} 🏆 现货排行榜 (推荐)"
    echo -e "  ${YELLOW}2)${NC} 📱 移动端界面"
    echo -e "  ${YELLOW}3)${NC} 📊 检查服务状态"
    echo -e "  ${YELLOW}4)${NC} 🛑 停止所有服务"
    echo -e "  ${YELLOW}5)${NC} 🧪 系统测试"
    echo -e "  ${YELLOW}6)${NC} 🚪 退出"
    echo ""
    echo -e "${CYAN}╚════════════════════════════════════════════════════════╝${NC}"
    echo -n -e "${GREEN}请输入选项 [1-6]: ${NC}"
}

# ==================== 启动函数 ====================

start_ranking() {
    echo ""
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}🚀 启动现货排行榜系统${NC}"
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo ""
    echo -e "${CYAN}📊 功能特点：${NC}"
    echo "  • 多维度上涨潜力评分"
    echo "  • 智能风险评估"
    echo "  • Top 50 实时排行榜"
    echo "  • 自动扫描更新"
    echo ""
    echo -e "${CYAN}🌐 访问地址: http://localhost:8080${NC}"
    echo -e "${YELLOW}⏱️  初始化需要10-30秒，请耐心等待...${NC}"
    echo -e "${RED}Ctrl+C 可停止服务${NC}"
    echo ""
    
    VENV_PY="venv/bin/python3"
    if [ ! -f "$VENV_PY" ]; then
        log_error "虚拟环境Python不存在，请重新运行初始化"
        return 1
    fi
    
    "$VENV_PY" src/ranking_web.py
}

start_mobile() {
    echo ""
    echo -e "${GREEN}启动移动端暗黑界面...${NC}"
    echo -e "${CYAN}访问地址: http://localhost:8080${NC}"
    echo ""
    
    VENV_PY="venv/bin/python3"
    if [ ! -f "$VENV_PY" ]; then
        log_error "虚拟环境Python不存在，请重新运行初始化"
        return 1
    fi
    
    "$VENV_PY" src/web_mobile.py
}

run_tests() {
    echo ""
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}🧪 运行系统测试${NC}"
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo ""
    
    VENV_PY="venv/bin/python3"
    if [ ! -f "$VENV_PY" ]; then
        log_error "虚拟环境Python不存在，请重新运行初始化"
        return 1
    fi
    
    # 测试导入
    echo -e "${YELLOW}[1/3] 测试模块导入...${NC}"
    "$VENV_PY" -c "
import sys
sys.path.insert(0, 'src')
from binance_client import BinanceDataCollector
from spot_ranking_engine import SpotRankingEngine
from ranking_web import app
print('✅ 所有模块导入成功')
" || {
        log_error "模块导入失败"
        return 1
    }
    
    # 测试配置
    echo -e "${YELLOW}[2/3] 测试配置文件...${NC}"
    "$VENV_PY" -c "
import yaml
with open('config/config.yaml', 'r') as f:
    config = yaml.safe_load(f)
    
api_key = config.get('binance', {}).get('api_key', '')
if not api_key:
    print('⚠️  警告: API密钥未配置')
else:
    print('✅ 配置文件正常')
" || {
        log_error "配置检查失败"
        return 1
    }
    
    # 功能测试
    echo -e "${YELLOW}[3/3] 运行功能测试...${NC}"
    if [ -f "src/test_ranking.py" ]; then
        "$VENV_PY" src/test_ranking.py || {
            log_error "功能测试失败"
            return 1
        }
    else
        echo "跳过功能测试（test_ranking.py不存在）"
    fi
    
    echo ""
    log_ok "测试完成"
    echo ""
    read -p "按Enter键返回主菜单..."
}

# ==================== 主函数 ====================

main() {
    # 初始化
    init_check
    
    # 主循环
    while true; do
        show_menu
        read choice
        
        case $choice in
            1)
                start_ranking
                ;;
            2)
                start_mobile
                ;;
            3)
                run_tests
                ;;
            4)
                echo ""
                log_ok "再见！"
                exit 0
                ;;
            *)
                log_error "无效选项，请重新选择"
                sleep 2
                ;;
        esac
        
        # 程序退出后返回菜单
        if [ $? -ne 0 ]; then
            echo ""
            echo -e "${YELLOW}程序已停止${NC}"
        fi
        read -p "按Enter键返回主菜单..."
    done
}

# ==================== 入口 ====================

# 捕获Ctrl+C
trap 'echo -e "\n${YELLOW}正在停止...${NC}"; exit 0' INT

# 运行主函数
main
