#!/bin/bash

# 停止所有币安分析服务

echo "=================================="
echo "🛑 停止币安分析服务"
echo "=================================="
echo ""

# 查找并停止所有相关Python进程
PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py" | grep -v grep | awk '{print $2}')

if [ -z "$PROCESSES" ]; then
    echo "✅ 没有发现正在运行的服务"
    exit 0
fi

echo "🔍 发现以下进程:"
ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py" | grep -v grep | awk '{print "  PID " $2 ": " $11 " " $12 " " $13}'
echo ""

echo "⏳ 正在停止..."
for PID in $PROCESSES; do
    kill $PID 2>/dev/null
    if [ $? -eq 0 ]; then
        echo "  ✓ 已停止进程 $PID"
    else
        echo "  ✗ 无法停止进程 $PID (可能需要 sudo)"
    fi
done

# 等待进程结束
sleep 2

# 检查是否还有残留进程
REMAINING=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py" | grep -v grep | wc -l)

if [ $REMAINING -eq 0 ]; then
    echo ""
    echo "✅ 所有服务已停止"
else
    echo ""
    echo "⚠️  仍有 $REMAINING 个进程在运行，尝试强制停止..."
    PROCESSES=$(ps aux | grep -E "src/(ranking_web|web_mobile|dashboard|main).py" | grep -v grep | awk '{print $2}')
    for PID in $PROCESSES; do
        kill -9 $PID 2>/dev/null
        echo "  ✓ 强制停止进程 $PID"
    done
    sleep 1
    echo "✅ 强制停止完成"
fi

echo ""
echo "=================================="
echo "👋 服务管理完成"
echo "=================================="

