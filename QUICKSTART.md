# 快速开始指南

这是一个5分钟快速上手指南，让你快速体验币安行情分析系统。

## 🚀 快速开始（5分钟）

### 步骤1: 克隆项目 (30秒)

```bash
git clone https://github.com/yourusername/bian_analyze.git
cd bian_analyze
```

### 步骤2: 安装依赖 (2分钟)

```bash
# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

**注意**: 如果TA-Lib安装失败，可以先跳过，系统会使用ta库作为替代。

### 步骤3: 配置API (1分钟)

编辑 `config/config.yaml`:

```yaml
binance:
  api_key: "your_api_key_here"        # 替换成你的API Key
  api_secret: "your_api_secret_here"  # 替换成你的API Secret

# 如果暂时不需要Telegram报警，可以禁用
telegram:
  enabled: false
```

**获取币安API密钥**:
1. 登录币安: https://www.binance.com
2. 进入 账户 → API管理
3. 创建API（只勾选"读取"权限）

### 步骤4: 运行系统 (30秒)

```bash
# 方式1: 使用启动脚本（推荐）
./run.sh

# 方式2: 直接运行
python src/main.py --mode dashboard
```

### 步骤5: 访问仪表盘 (10秒)

打开浏览器访问: http://localhost:8050

🎉 恭喜！你已经成功运行了系统！

---

## 📊 快速测试功能

### 测试1: 分析单个币种

```bash
python -c "
from src.main import BinanceAnalyzer
import asyncio

analyzer = BinanceAnalyzer()
result = asyncio.run(analyzer.analyze_symbol('BTCUSDT', '1h'))

print(f'BTC当前价格: \${result[\"current_price\"]:,.2f}')
print(f'趋势: {result[\"trend\"]}')
print(f'建议: {result[\"suggestion\"]}')
"
```

### 测试2: 生成分析报告

```bash
python src/main.py --mode report --symbol BTCUSDT
# 报告保存在 data/ 目录
```

### 测试3: Web仪表盘

```bash
python src/main.py --mode dashboard
# 访问 http://localhost:8050
```

---

## 🎯 常见使用场景

### 场景1: 监控单个币种

编辑 `config/config.yaml`:
```yaml
monitoring:
  symbols:
    - "BTCUSDT"  # 只监控BTC
  update_interval: 60
```

运行:
```bash
python src/main.py --mode monitor
```

### 场景2: 设置价格报警

编辑 `config/config.yaml`:
```yaml
alerts:
  price_change:
    enabled: true
    threshold_percent: 3.0  # 价格变动3%就报警
  
telegram:
  enabled: true
  bot_token: "your_bot_token"
  chat_ids:
    - "your_chat_id"
```

### 场景3: 批量分析多个币种

```bash
python src/main.py --mode analyze
```

会在终端输出所有币种的分析结果。

---

## 🔧 无API密钥测试（仅供学习）

如果暂时没有API密钥，可以使用以下方式测试基本功能：

```python
# test_without_api.py
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.technical_analyzer import TechnicalAnalyzer

# 生成模拟数据
dates = pd.date_range(end=datetime.now(), periods=200, freq='1H')
prices = 40000 + np.cumsum(np.random.randn(200) * 100)

data = pd.DataFrame({
    'open': prices,
    'high': prices + np.random.rand(200) * 50,
    'low': prices - np.random.rand(200) * 50,
    'close': prices,
    'volume': np.random.rand(200) * 1000000
}, index=dates)

# 分析
analyzer = TechnicalAnalyzer()
analysis = analyzer.comprehensive_analysis(data)

print("="*50)
print("模拟数据分析结果")
print("="*50)
print(f"当前价格: ${analysis['current_price']:,.2f}")
print(f"趋势: {analysis['trend']}")
print(f"RSI: {analysis['rsi']:.2f}")
print(f"建议: {analysis['suggestion']}")
```

运行:
```bash
python test_without_api.py
```

---

## 📱 命令速查

| 功能 | 命令 |
|------|------|
| 启动Web仪表盘 | `./run.sh` 或 `python src/main.py --mode dashboard` |
| 实时监控 | `python src/main.py --mode monitor` |
| 一次性分析 | `python src/main.py --mode analyze` |
| 生成报告 | `python src/main.py --mode report --symbol BTCUSDT` |
| 查看日志 | `tail -f logs/binance_analyzer.log` |
| 停止监控 | `Ctrl+C` 或 `pkill -f "python.*main.py"` |

---

## ⚠️ 常见问题

**Q: 提示"ModuleNotFoundError"**
```bash
# 确保已激活虚拟环境
source venv/bin/activate

# 重新安装依赖
pip install -r requirements.txt
```

**Q: TA-Lib安装失败**
```bash
# Ubuntu/Debian
sudo apt install ta-lib

# 或使用ta库（已在requirements.txt中）
# 系统会自动使用ta库作为替代
```

**Q: Redis连接失败**
```bash
# 安装Redis（可选）
sudo apt install redis-server

# 或在配置中禁用Redis
# 系统会自动降级运行
```

**Q: 币安API报错401 Unauthorized**
- 检查API Key和Secret是否正确
- 确认API权限已开启"读取"
- 检查系统时间是否同步

---

## 🎓 下一步学习

完成快速开始后，建议按以下顺序深入学习：

1. 📖 阅读 [README.md](README.md) - 了解完整功能
2. 🔧 查看 [INSTALL.md](INSTALL.md) - 详细安装指南
3. 💡 学习 [EXAMPLES.md](EXAMPLES.md) - 20+个实用示例
4. 📊 研究 [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) - 技术架构

---

## 💬 获取帮助

- 📖 查看文档: README.md
- 🐛 报告问题: GitHub Issues
- 💡 查看示例: EXAMPLES.md
- 📧 联系作者: your.email@example.com

---

**祝你使用愉快！** 🚀

如果觉得有帮助，别忘了给项目点个Star ⭐

