# 使用示例

本文档提供了币安行情分析系统的详细使用示例。

## 目录
- [基础使用](#基础使用)
- [Web仪表盘](#web仪表盘)
- [实时监控](#实时监控)
- [数据分析](#数据分析)
- [报警配置](#报警配置)
- [自定义开发](#自定义开发)

## 基础使用

### 示例1: 分析单个币种

```python
from src.main import BinanceAnalyzer
import asyncio

# 初始化分析器
analyzer = BinanceAnalyzer('config/config.yaml')

# 分析BTC
result = asyncio.run(analyzer.analyze_symbol('BTCUSDT', '1h'))

# 打印结果
print(f"当前价格: ${result['current_price']:,.2f}")
print(f"趋势: {result['trend']}")
print(f"RSI: {result['rsi']:.2f}")
print(f"建议: {result['suggestion']}")
```

### 示例2: 批量分析多个币种

```python
import asyncio
from src.main import BinanceAnalyzer

async def analyze_multiple():
    analyzer = BinanceAnalyzer()
    
    symbols = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']
    
    for symbol in symbols:
        result = await analyzer.analyze_symbol(symbol, '1h')
        print(f"\n{symbol}:")
        print(f"  价格: ${result['current_price']:,.2f}")
        print(f"  建议: {result['suggestion']}")

asyncio.run(analyze_multiple())
```

### 示例3: 生成技术分析报告

```python
from src.main import BinanceAnalyzer

analyzer = BinanceAnalyzer()

# 生成BTC的分析报告
analyzer.generate_report('BTCUSDT', 'data/btc_analysis.png')
print("报告已生成: data/btc_analysis.png")
```

## Web仪表盘

### 启动仪表盘

```bash
# 方法1: 使用启动脚本
./run.sh
# 然后选择选项 1

# 方法2: 直接运行
python src/main.py --mode dashboard

# 方法3: 自定义端口
python src/main.py --mode dashboard --port 8080
```

访问 http://localhost:8050 查看仪表盘。

### 仪表盘功能

1. **实时价格监控**
   - 当前价格
   - 24小时涨跌幅
   - 成交量
   - 趋势判断

2. **交互式K线图**
   - 缩放查看
   - 鼠标悬停查看详情
   - 多指标叠加显示

3. **技术指标面板**
   - RSI
   - MACD
   - 布林带
   - 综合信号

4. **交易建议**
   - 基于多指标综合分析
   - 实时更新

## 实时监控

### 示例4: 启动实时监控

```bash
# 后台运行监控
nohup python src/main.py --mode monitor > monitor.log 2>&1 &

# 查看日志
tail -f logs/binance_analyzer.log
```

### 示例5: 监控特定币种

修改 `config/config.yaml`:

```yaml
monitoring:
  symbols:
    - "BTCUSDT"
    - "ETHUSDT"
  intervals:
    - "1m"
    - "5m"
  update_interval: 60  # 每60秒更新一次
```

### 示例6: WebSocket实时数据

```python
from src.binance_client import BinanceDataCollector

def on_kline(data):
    print(f"收到K线: {data['symbol']} - {data['close']}")

client = BinanceDataCollector(api_key, api_secret)
client.start_kline_socket('BTCUSDT', '1m', on_kline)

# 保持运行
import time
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    client.stop_all_sockets()
```

## 数据分析

### 示例7: 计算技术指标

```python
from src.binance_client import BinanceDataCollector
from src.technical_analyzer import TechnicalAnalyzer

# 获取数据
client = BinanceDataCollector(api_key, api_secret)
klines = client.get_klines('BTCUSDT', '1h', 200)

# 计算指标
analyzer = TechnicalAnalyzer()

# RSI
rsi = analyzer.calculate_rsi(klines['close'])
print(f"当前RSI: {rsi.iloc[-1]:.2f}")

# MACD
macd_data = analyzer.calculate_macd(klines['close'])
print(f"MACD: {macd_data['MACD'].iloc[-1]:.4f}")
print(f"信号线: {macd_data['MACD_signal'].iloc[-1]:.4f}")

# 布林带
bb = analyzer.calculate_bollinger_bands(klines['close'])
print(f"上轨: {bb['BB_upper'].iloc[-1]:.2f}")
print(f"下轨: {bb['BB_lower'].iloc[-1]:.2f}")
```

### 示例8: 支撑阻力位检测

```python
from src.binance_client import BinanceDataCollector
from src.technical_analyzer import TechnicalAnalyzer

client = BinanceDataCollector(api_key, api_secret)
klines = client.get_klines('BTCUSDT', '1d', 100)

analyzer = TechnicalAnalyzer()
levels = analyzer.detect_support_resistance(klines)

print("阻力位:")
for level in levels['resistance']:
    print(f"  ${level:,.2f}")

print("\n支撑位:")
for level in levels['support']:
    print(f"  ${level:,.2f}")
```

### 示例9: 综合分析

```python
from src.binance_client import BinanceDataCollector
from src.technical_analyzer import TechnicalAnalyzer

client = BinanceDataCollector(api_key, api_secret)
klines = client.get_klines('BTCUSDT', '1h', 500)

analyzer = TechnicalAnalyzer()
analysis = analyzer.comprehensive_analysis(klines)

print("="*50)
print("BTC/USDT 综合分析")
print("="*50)
print(f"当前价格: ${analysis['current_price']:,.2f}")
print(f"涨跌幅: {analysis['price_change_percent']:+.2f}%")
print(f"趋势: {analysis['trend']}")
print(f"RSI: {analysis['rsi']:.2f}")
print(f"MACD柱: {analysis['macd_hist']:.4f}")
print(f"综合信号: {analysis['combined_signal']:.2f}")
print(f"交易建议: {analysis['suggestion']}")
print("="*50)
```

## 报警配置

### 示例10: 配置价格报警

```yaml
alerts:
  price_change:
    enabled: true
    threshold_percent: 5.0    # 价格变动5%报警
    time_window: 300          # 5分钟内
  
  cooldown: 300               # 5分钟冷却期
```

### 示例11: 配置RSI报警

```yaml
alerts:
  rsi:
    enabled: true
    oversold: 30              # RSI低于30报警
    overbought: 70            # RSI高于70报警
```

### 示例12: 自定义报警规则

```python
from src.alert_system import AlertRule

class CustomPriceRule(AlertRule):
    def __init__(self, target_price, **kwargs):
        super().__init__(**kwargs)
        self.target_price = target_price
    
    def check(self, data):
        if not self.can_trigger():
            return None
        
        current_price = data.get('current_price')
        
        if current_price >= self.target_price:
            self.mark_triggered()
            return {
                'type': 'price_target',
                'message': f'价格达到目标: ${current_price:,.2f}',
                'data': {'price': current_price}
            }
        
        return None

# 使用自定义规则
from src.alert_system import AlertSystem

alert_system = AlertSystem(config)
alert_system.add_rule(CustomPriceRule(
    rule_id='btc_50k',
    name='BTC达到50K',
    target_price=50000
))
```

### 示例13: Telegram报警测试

```python
import asyncio
from telegram import Bot

async def test_telegram():
    bot = Bot(token='your_bot_token')
    
    message = """
🚨 测试报警
    
币种: BTCUSDT
价格: $45,123.45
类型: 测试

这是一条测试消息！
"""
    
    await bot.send_message(
        chat_id='your_chat_id',
        text=message,
        parse_mode='HTML'
    )
    print("测试消息已发送!")

asyncio.run(test_telegram())
```

## 自定义开发

### 示例14: 添加新的技术指标

```python
# 在 technical_analyzer.py 中添加
def calculate_adx(self, high, low, close, period=14):
    """计算ADX指标"""
    import talib
    return talib.ADX(high, low, close, timeperiod=period)
```

### 示例15: 创建自定义可视化

```python
from src.visualizer import Visualizer
import matplotlib.pyplot as plt

class CustomVisualizer(Visualizer):
    def plot_custom_chart(self, data, save_path=None):
        """自定义图表"""
        fig, ax = plt.subplots(figsize=(15, 8))
        
        # 绘制自定义内容
        ax.plot(data.index, data['close'], label='价格')
        ax.fill_between(data.index, data['low'], data['high'], alpha=0.3)
        
        ax.set_title('自定义图表')
        ax.legend()
        ax.grid(True)
        
        if save_path:
            plt.savefig(save_path)
        
        return fig
```

### 示例16: 开发交易策略

```python
from src.technical_analyzer import TechnicalAnalyzer

class TradingStrategy:
    def __init__(self):
        self.analyzer = TechnicalAnalyzer()
    
    def generate_signal(self, klines):
        """生成交易信号"""
        # 计算指标
        rsi = self.analyzer.calculate_rsi(klines['close'])
        macd_data = self.analyzer.calculate_macd(klines['close'])
        
        # 策略逻辑
        buy_signal = (
            rsi.iloc[-1] < 30 and  # RSI超卖
            macd_data['MACD_hist'].iloc[-1] > 0  # MACD金叉
        )
        
        sell_signal = (
            rsi.iloc[-1] > 70 and  # RSI超买
            macd_data['MACD_hist'].iloc[-1] < 0  # MACD死叉
        )
        
        if buy_signal:
            return 'BUY'
        elif sell_signal:
            return 'SELL'
        else:
            return 'HOLD'

# 使用策略
strategy = TradingStrategy()
signal = strategy.generate_signal(klines)
print(f"交易信号: {signal}")
```

### 示例17: 数据导出

```python
from src.binance_client import BinanceDataCollector
import pandas as pd

# 获取数据
client = BinanceDataCollector(api_key, api_secret)
klines = client.get_klines('BTCUSDT', '1h', 1000)

# 导出为CSV
klines.to_csv('data/btc_1h.csv')

# 导出为Excel
klines.to_excel('data/btc_1h.xlsx')

# 导出为JSON
klines.to_json('data/btc_1h.json', orient='records', date_format='iso')

print("数据已导出!")
```

## 实用脚本

### 示例18: 定时任务脚本

```bash
#!/bin/bash
# daily_report.sh - 每日生成报告

cd /home/bian_analyze
source venv/bin/activate

python src/main.py --mode analyze > reports/daily_$(date +%Y%m%d).txt

# 添加到crontab
# 0 9 * * * /home/bian_analyze/daily_report.sh
```

### 示例19: 监控脚本

```bash
#!/bin/bash
# monitor_health.sh - 监控系统健康状态

# 检查进程是否运行
if ! pgrep -f "python.*main.py" > /dev/null; then
    echo "系统未运行，正在重启..."
    cd /home/bian_analyze
    source venv/bin/activate
    nohup python src/main.py --mode monitor > monitor.log 2>&1 &
fi

# 检查日志大小
LOG_SIZE=$(du -m logs/binance_analyzer.log | cut -f1)
if [ $LOG_SIZE -gt 100 ]; then
    echo "日志文件过大，正在归档..."
    mv logs/binance_analyzer.log logs/binance_analyzer_$(date +%Y%m%d).log
fi
```

## 性能优化示例

### 示例20: 使用缓存

```python
from src.binance_client import BinanceDataCollector
import redis

# 使用Redis缓存
r = redis.Redis(host='localhost', port=6379, db=0)
client = BinanceDataCollector(api_key, api_secret, redis_client=r)

# 第一次获取（从API）
klines = client.get_klines('BTCUSDT', '1h', 100)

# 从缓存获取
cached_klines = client.get_cached_klines('BTCUSDT', '1h', 100)
```

---

## 更多示例

查看 `examples/` 目录获取更多完整示例代码。

## 获取帮助

- 📖 [完整文档](README.md)
- 🔧 [安装指南](INSTALL.md)
- 💬 [提交问题](https://github.com/yourusername/bian_analyze/issues)

