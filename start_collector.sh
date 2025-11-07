#!/bin/bash
# 启动实时K线数据采集器

cd /home/bian_analyze

# 确保日志目录存在
mkdir -p logs data

# 启动采集器（后台运行）
nohup python3 kline_collector.py > logs/collector.log 2>&1 &

echo "✅ K线采集器已启动"
echo "📊 查看日志: tail -f logs/kline_collector.log"
echo "📊 查看输出: tail -f logs/collector.log"
echo "🛑 停止采集器: pkill -f kline_collector.py"

