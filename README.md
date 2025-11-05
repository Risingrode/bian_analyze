# 💰 币安智能投资机会分析系统

一个专注于**发现盈利机会**的币安交易所智能分析系统，通过技术分析、市场监控和智能报警，帮助您抓住投资机会。

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Focus](https://img.shields.io/badge/Focus-Investment_Opportunities-gold.svg)

## 🎯 系统定位

**不做自动交易，只做智能分析！**

本系统专注于：
- ✅ 发现高分投资机会
- ✅ 大涨大跌实时报警
- ✅ 潜力币智能挖掘
- ✅ 多市场全面监控（现货+合约+Alpha）
- ✅ 基于技术指标和市场情绪的专业分析

## ✨ 核心功能

### 📊 数据采集
- **实时数据流**: 通过WebSocket获取实时K线、交易和价格数据
- **历史数据**: 支持获取任意时间段的历史K线数据
- **多币种支持**: 同时监控多个交易对
- **数据缓存**: 使用Redis缓存提高性能

### 📈 技术分析
- **趋势指标**: MA、EMA、MACD、布林带
- **动量指标**: RSI、KDJ
- **成交量分析**: OBV、VWAP、成交量异常检测
- **支撑阻力**: 自动识别关键价格位
- **综合信号**: 多指标融合的交易建议

### 🔔 智能报警
- **价格报警**: 价格剧烈波动自动提醒
- **指标报警**: RSI超买超卖、MACD金叉死叉
- **成交量报警**: 异常放量提醒
- **异常波动**: ATR波动率异常提醒
- **邮件通知**: QQ邮箱发送，冷却去重

### 📉 数据可视化
- **交互式K线图**: 基于Plotly的动态图表
- **技术指标图**: 多指标叠加显示
- **Web仪表盘**: 实时更新的网页界面
- **移动简洁页**: 极简移动端Top机会列表（Flask）
- **报表导出**: 生成PNG格式的分析报告

## 🔧 系统架构

```
bian_analyze/
├── src/                      # 源代码目录
│   ├── binance_client.py    # 币安数据采集客户端
│   ├── technical_analyzer.py # 技术指标分析器
│   ├── alert_system.py      # 报警系统（邮件）
│   ├── notifiers/email_notifier.py # 邮件通知
│   ├── visualizer.py        # 数据可视化
│   ├── dashboard.py         # Web仪表盘
│   ├── web_mobile.py        # 移动端网页（Flask）
│   └── main.py              # 主程序入口
├── config/                   # 配置文件目录
│   └── config.yaml          # 主配置文件
├── data/                     # 数据存储目录
├── logs/                     # 日志目录
├── static/                   # 静态资源
├── templates/                # 模板文件
├── requirements.txt          # Python依赖
├── run.sh                    # 快速启动脚本
└── README.md                 # 项目说明
```

## 🚀 快速开始（3分钟）

### 1. 安装依赖
```bash
git clone https://github.com/yourusername/bian_analyze.git
cd bian_analyze
pip install -r requirements.txt
```

### 2. 配置API
编辑 `config/config.yaml`，填写币安API密钥与（可选）QQ邮箱：
```yaml
binance:
  api_key: "your_api_key"
  api_secret: "your_api_secret"

email:
  enabled: true
  smtp_server: smtp.qq.com
  smtp_port: 465
  use_ssl: true
  username: "你的QQ邮箱"
  password: "QQ邮箱授权码"
  from_addr: "你的QQ邮箱"
  to_addrs: ["接收邮箱"]

telegram:  # 可选，用于接收报警
  enabled: true
  bot_token: "your_bot_token"
  chat_ids: ["your_chat_id"]
```

### 3. 立即开始

**扫描当前市场机会**:
```bash
python src/smart_analyzer.py --mode scan
```

**启动持续监控**:
```bash
python src/smart_analyzer.py --mode monitor
```

**查看Web仪表盘**:
```bash
./run.sh  # 选择选项1
# 访问 http://localhost:8050

**移动端简洁页面**:
```bash
./run.sh  # 选择选项5
# 访问 http://localhost:8080
```
```

### 📖 完整文档

- 💡 **投资指南**: [INVESTMENT_GUIDE.md](INVESTMENT_GUIDE.md) - 必读！
- 📦 **详细安装**: [INSTALL.md](INSTALL.md)
- 📝 **使用示例**: [EXAMPLES.md](EXAMPLES.md)
- 🚀 **快速上手**: [QUICKSTART.md](QUICKSTART.md)

## 📖 使用说明

### 运行模式

系统支持4种运行模式：

#### 1. Web仪表盘模式（推荐）
```bash
python src/main.py --mode dashboard
```
- 启动Web服务器（默认端口8050）
- 访问 http://localhost:8050 查看实时数据
- 交互式图表和分析结果

#### 2. 实时监控模式
```bash
python src/main.py --mode monitor
```
- 实时监控所有配置的交易对
- 自动触发报警
- 适合后台运行

#### 3. 一次性分析模式
```bash
python src/main.py --mode analyze
```
- 对所有交易对进行一次分析
- 在终端输出结果
- 适合快速查看市场状况

#### 4. 报告生成模式
```bash
python src/main.py --mode report --symbol BTCUSDT
```
- 为指定交易对生成分析报告
- 输出PNG格式图表
- 保存到data目录

### 配置说明

#### 币安API配置
```yaml
binance:
  api_key: "your_api_key"      # 必填
  api_secret: "your_api_secret" # 必填
  testnet: false                # 是否使用测试网
```

#### 监控配置（“监控所有币种”）
```yaml
monitoring:
  auto_spot: true               # 自动发现所有USDT现货
  auto_futures: true            # 自动发现所有USDT本位永续
  top_n_by_volume: 200          # 按成交额取前N个用于前端
  intervals:                    # K线周期
    - "1m"
    - "1h"
  update_interval: 60           # 更新间隔（秒）
```

#### 报警配置
```yaml
alerts:
  price_change:
    enabled: true
    threshold_percent: 5.0      # 价格变动阈值
  rsi:
    enabled: true
    oversold: 30                # 超卖阈值
    overbought: 70              # 超买阈值
  volume:
    enabled: true
    spike_multiplier: 2.0
  volatility:
    enabled: true
    atr_percent_threshold: 5.0
```

已改为邮件（QQ邮箱）报警，不再依赖Telegram。

## 📊 技术指标说明

### 趋势指标
- **MA (移动平均线)**: 平滑价格波动，判断趋势方向
- **EMA (指数移动平均)**: 对近期价格赋予更高权重
- **MACD**: 趋势强度和方向的综合指标
- **布林带**: 价格波动范围和超买超卖

### 动量指标
- **RSI (相对强弱指标)**: 衡量价格变动速度
  - < 30: 超卖区域
  - > 70: 超买区域
- **KDJ**: 随机指标，判断超买超卖

### 成交量指标
- **OBV**: 累积能量线
- **VWAP**: 成交量加权平均价

## 🎯 报警规则

### 价格变动报警
当价格在指定时间窗口内变动超过阈值时触发

### RSI报警
- 超卖: RSI < 30
- 超买: RSI > 70

### MACD信号
- 金叉: MACD线上穿信号线
- 死叉: MACD线下穿信号线

### 成交量异常
当成交量超过平均值的N倍时触发

## 🔒 安全建议

1. **API权限**: 只开启读取权限，不要开启交易权限
2. **密钥保护**: 不要将API密钥提交到版本控制
3. **网络安全**: Web仪表盘建议只在本地访问或配置防火墙
4. **定期更新**: 及时更新依赖包修复安全漏洞

## 🛠️ 开发指南

### 添加新的技术指标
在 `technical_analyzer.py` 中添加新方法：
```python
def calculate_new_indicator(self, data: pd.Series) -> pd.Series:
    # 实现指标计算逻辑
    return result
```

### 添加新的报警规则
继承 `AlertRule` 类：
```python
class CustomRule(AlertRule):
    def check(self, data: Dict) -> Optional[Dict]:
        # 实现检查逻辑
        return alert_info
```

### 自定义可视化
在 `visualizer.py` 中添加新的绘图方法

## 📝 常见问题

**Q: 如何获取币安API密钥？**
A: 登录币安账户 -> API管理 -> 创建API密钥

**Q: 如何创建Telegram Bot？**
A: 在Telegram中搜索 @BotFather，按照指引创建机器人

**Q: Redis连接失败怎么办？**
A: 系统会自动降级，不影响核心功能。建议安装Redis以获得更好性能

**Q: TA-Lib安装失败？**
A: 需要先安装系统依赖，参考 https://github.com/mrjbq7/ta-lib

## 🤝 贡献

欢迎提交Issue和Pull Request！

## 📄 许可证

MIT License

## ⚠️ 免责声明

本软件仅供学习和研究使用，不构成任何投资建议。
加密货币交易存在高风险，请谨慎投资，自行承担投资风险。

## 📮 联系方式

- 提交Issue: [GitHub Issues](https://github.com/yourusername/bian_analyze/issues)
- Email: your.email@example.com

---

⭐ 如果这个项目对你有帮助，请给个Star！
- 🤖 AI 解读（可选）：
  - 支持 DeepSeek 与 Qwen(Max) 双提供方，自动优先级切换
  - 在 Dashboard 中点击“生成AI点评”即可获取简短要点
  - 配置位置：`config/config.yaml: llm.*`
