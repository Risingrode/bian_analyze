#!/bin/bash
#
# 🏆 币安分析系统 - 统一管理脚本 v2.0
# 
# 功能特点：
# ✓ 现货排行榜（多维度评分）
# ✓ 市场分析（情绪 + 相关性分析）
# ✓ 智能预警（实时信号）
# ✓ 移动端界面（暗黑模式）
# ✓ 并发优化引擎（10倍速度提升）
# ✓ 智能缓存（减少API调用）
#
# 使用方法:
#   ./manage.sh        - 启动交互式菜单
#   ./manage.sh 1      - 直接启动排行榜
#
# 项目结构:
#   src/                    - 核心业务逻辑
#   templates/              - Web前端页面
#   static/                 - CSS样式表
#   config/                 - 配置文件
#   manage.sh               - 统一管理入口（本文件）
#   kline_collector.py      - K线数据采集器
#   requirements.txt        - 依赖包列表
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
    echo -e "${CYAN}║        🏆 币安分析系统 - 统一管理工具 v2.0            ║${NC}"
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

log_info() {
    echo -e "${BLUE}ℹ️${NC} $1"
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

# ==================== 服务管理 ====================

check_status() {
    print_header
    echo -e "${CYAN}╔════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}📊 币安分析服务状态${NC}"
    echo -e "${CYAN}╚════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    # 查找所有相关进程
    PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main|kline_collector).py|kline_collector.py" | grep -v grep)
    
    if [ -z "$PROCESSES" ]; then
        echo -e "${RED}🔴 没有服务在运行${NC}"
        echo ""
        echo -e "${YELLOW}💡 启动提示:${NC}"
        echo "  - 排行榜: 选择菜单选项 1"
        echo "  - 移动端: 选择菜单选项 2"
        echo "  - K线采集器: 选择菜单选项 5"
    else
        echo -e "${GREEN}🟢 发现以下正在运行的服务:${NC}"
        echo ""
        echo "$PROCESSES" | awk '{
            pid = $2
            cpu = $3
            mem = $4
            cmd = ""
            for(i=11; i<=NF; i++) cmd = cmd " " $i
            printf "  ├─ PID %s (CPU: %s%%, MEM: %s%%)\n", pid, cpu, mem
            printf "  │  %s\n", cmd
            printf "  │\n"
        }'
        echo ""
        
        # 检查端口占用
        echo -e "${CYAN}🌐 端口占用情况:${NC}"
        if command -v netstat &> /dev/null; then
            netstat -tlnp 2>/dev/null | grep -E ":(8080|5000|8888)" | awk '{
                split($4, a, ":")
                port = a[length(a)]
                pid = $7
                gsub(/\/.*/, "", pid)
                printf "  - 端口 %s: PID %s\n", port, pid
            }' || echo "  (无端口占用)"
        else
            echo "  (需要安装 net-tools: apt install net-tools)"
        fi
    fi
    
    echo ""
    read -p "按Enter键返回主菜单..."
}

stop_all() {
    print_header
    echo -e "${CYAN}╔════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}🛑 停止币安分析服务${NC}"
    echo -e "${CYAN}╚════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    # 查找并停止所有相关Python进程
    PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py|kline_collector.py" | grep -v grep | awk '{print $2}')
    
    if [ -z "$PROCESSES" ]; then
        log_ok "没有发现正在运行的服务"
        sleep 2
        return
    fi
    
    echo -e "${YELLOW}🔍 发现以下进程:${NC}"
    ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py|kline_collector.py" | grep -v grep | awk '{print "  PID " $2 ": " $11 " " $12 " " $13}'
    echo ""
    
    echo -e "${YELLOW}⏳ 正在停止...${NC}"
    for PID in $PROCESSES; do
        kill $PID 2>/dev/null
        if [ $? -eq 0 ]; then
            log_ok "已停止进程 $PID"
        else
            log_error "无法停止进程 $PID (可能需要 sudo)"
        fi
    done
    
    # 等待进程结束
    sleep 2
    
    # 检查是否还有残留进程
    REMAINING=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py|kline_collector.py" | grep -v grep | wc -l)
    
    if [ $REMAINING -eq 0 ]; then
        echo ""
        log_ok "所有服务已停止"
    else
        echo ""
        echo -e "${YELLOW}⚠️  仍有 $REMAINING 个进程在运行，尝试强制停止...${NC}"
        PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py|kline_collector.py" | grep -v grep | awk '{print $2}')
        for PID in $PROCESSES; do
            kill -9 $PID 2>/dev/null
            log_ok "强制停止进程 $PID"
        done
        sleep 1
        log_ok "强制停止完成"
    fi
    
    echo ""
    sleep 2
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
    echo "  • 市场分析页面"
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

start_collector() {
    echo ""
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}📡 启动K线数据采集器${NC}"
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo ""
    
    # 确保日志目录存在
    mkdir -p logs data
    
    # 检查是否已经在运行
    if ps aux | grep -E "kline_collector.py" | grep -v grep > /dev/null; then
        log_error "K线采集器已在运行中"
        sleep 2
        return
    fi
    
    # 启动采集器（后台运行）
    nohup python3 kline_collector.py > logs/collector.log 2>&1 &
    
    sleep 1
    
    if ps aux | grep -E "kline_collector.py" | grep -v grep > /dev/null; then
        log_ok "K线采集器已启动"
        echo ""
        echo -e "${CYAN}📊 查看日志: tail -f logs/collector.log${NC}"
        echo -e "${CYAN}🛑 停止采集器: 选择菜单选项 4${NC}"
    else
        log_error "K线采集器启动失败，请检查日志"
    fi
    
    echo ""
    sleep 2
}

setup_orm() {
    echo ""
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}🗄️  安装ORM架构${NC}"
    echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
    echo ""
    
    VENV_PY="venv/bin/python3"
    VENV_PIP="venv/bin/pip"
    
    if [ ! -f "$VENV_PY" ]; then
        log_error "虚拟环境Python不存在，请先运行初始化"
        sleep 2
        return
    fi
    
    # 1. 安装依赖
    log_step "1/4" "安装Python依赖..."
    "$VENV_PIP" install -q sqlalchemy python-binance websocket-client redis
    
    # 2. 初始化数据库
    log_step "2/4" "初始化数据库..."
    "$VENV_PY" -c "
import sys
sys.path.insert(0, 'src')
from models import init_db
engine = init_db()
print(f'✓ 数据库初始化完成: {engine.url}')
" || {
        log_error "数据库初始化失败"
        sleep 2
        return
    }
    
    # 3. 测试ORM
    log_step "3/4" "测试ORM功能..."
    if [ -f "example_orm_usage.py" ]; then
        "$VENV_PY" example_orm_usage.py || {
            log_error "ORM测试失败"
            sleep 2
            return
        }
    else
        log_info "跳过ORM测试（example_orm_usage.py不存在）"
    fi
    
    # 4. 完成
    echo ""
    log_ok "ORM架构安装完成！"
    echo ""
    echo -e "${CYAN}📚 接下来可以：${NC}"
    echo "  1. 运行简化采集器: python3 collector_simple.py"
    echo "  2. 查看使用示例: python3 example_orm_usage.py"
    echo ""
    
    sleep 2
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
        sleep 2
        return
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
        sleep 2
        return
    }
    
    # 测试配置
    echo -e "${YELLOW}[2/3] 测试配置文件...${NC}"
    "$VENV_PY" -c "
import yaml
with open('config/config.yaml', 'r') as f:
    config = yaml.safe_load(f)
    
api_key = config.get('binance', {}).get('api_key', '')
if not api_key:
    print('⚠️  警告: API密钥未配置（使用免费API）')
else:
    print('✅ 配置文件正常')
" || {
        log_error "配置检查失败"
        sleep 2
        return
    }
    
    # 功能测试
    echo -e "${YELLOW}[3/3] 运行功能测试...${NC}"
    if [ -f "src/test_ranking.py" ]; then
        "$VENV_PY" src/test_ranking.py || {
            log_error "功能测试失败"
            sleep 2
            return
        }
    else
        echo "跳过功能测试（test_ranking.py不存在）"
    fi
    
    echo ""
    log_ok "测试完成"
    echo ""
    sleep 2
}

# ==================== 主菜单 ====================

show_menu() {
    print_header
    echo -e "${CYAN}╔════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}请选择操作：${NC}"
    echo ""
    echo -e "  ${YELLOW}1)${NC} 🏆 启动现货排行榜 (推荐)"
    echo -e "  ${YELLOW}2)${NC} 📱 启动移动端界面"
    echo -e "  ${YELLOW}3)${NC} 📊 检查服务状态"
    echo -e "  ${YELLOW}4)${NC} 🛑 停止所有服务"
    echo -e "  ${YELLOW}5)${NC} 📡 启动K线采集器"
    echo -e "  ${YELLOW}6)${NC} 🗄️  安装ORM架构"
    echo -e "  ${YELLOW}7)${NC} 🧪 系统测试"
    echo -e "  ${YELLOW}8)${NC} 🚪 退出"
    echo ""
    echo -e "${CYAN}╚════════════════════════════════════════════════════════╝${NC}"
    echo -n -e "${GREEN}请输入选项 [1-8]: ${NC}"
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
                check_status
                ;;
            4)
                stop_all
                ;;
            5)
                start_collector
                ;;
            6)
                setup_orm
                ;;
            7)
                run_tests
                ;;
            8)
                echo ""
                log_ok "再见！"
                exit 0
                ;;
            *)
                log_error "无效选项，请重新选择"
                sleep 2
                ;;
        esac
    done
}

# ==================== 入口 ====================

# 捕获Ctrl+C
trap 'echo -e "\n${YELLOW}正在停止...${NC}"; exit 0' INT

# 运行主函数
main

