#!/bin/bash

# 检查服务状态

echo "=================================="
echo "📊 币安分析服务状态"
echo "=================================="
echo ""

# 查找所有相关进程
PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py" | grep -v grep)

if [ -z "$PROCESSES" ]; then
    echo "🔴 没有服务在运行"
    echo ""
    echo "💡 启动提示:"
    echo "  - 排行榜: ./start_ranking.sh 或 python3 src/ranking_web.py"
    echo "  - 移动端: python3 src/web_mobile.py"
    echo "  - 主程序: python3 src/main.py"
else
    echo "🟢 发现以下正在运行的服务:"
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
    echo "🌐 端口占用情况:"
    netstat -tlnp 2>/dev/null | grep -E ":(8080|5000|8888)" | awk '{
        split($4, a, ":")
        port = a[length(a)]
        pid = $7
        gsub(/\/.*/, "", pid)
        printf "  - 端口 %s: %s\n", port, pid
    }' || echo "  (需要安装 net-tools: apt install net-tools)"
fi

echo ""
echo "=================================="
echo "💡 管理命令:"
echo "  - 查看状态: ./check_status.sh"
echo "  - 停止服务: ./stop_all.sh"
echo "  - 启动排行榜: ./start_ranking.sh"
echo "=================================="

