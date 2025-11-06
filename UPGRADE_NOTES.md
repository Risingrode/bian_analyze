# 币安分析系统 - 升级说明

## 🎉 新功能概览

本次升级针对您的需求进行了全面优化，主要包含以下7大改进：

### 1. ✨ 缠论指标分析

**文件**: `src/technical_analyzer.py`

新增完整的缠论（缠中说禅）技术分析功能：

- **分型识别**: `find_fractals()` - 自动识别顶分型和底分型
- **笔的计算**: `calculate_chan_strokes()` - 计算缠论中的"笔"
- **中枢识别**: `find_chan_pivots()` - 识别价格重叠的中枢区间
- **综合分析**: `analyze_chan_theory()` - 提供完整的缠论分析结果

**使用示例**:
```python
from technical_analyzer import TechnicalAnalyzer

analyzer = TechnicalAnalyzer()
klines = get_klines_data()  # 获取K线数据
chan_analysis = analyzer.analyze_chan_theory(klines)

print(f"当前趋势: {chan_analysis['current_trend']}")
print(f"中枢状态: {chan_analysis['pivot_strength']}")
print(f"笔数量: {chan_analysis['strokes_count']}")
```

### 2. 🚨 暴涨暴跌预警系统

**文件**: `src/alert_system.py`

新增 `ExtremeMoveRule` 类，专门监控极端行情：

- **暴涨预警**: 价格涨幅超过15%（可配置）
- **暴跌预警**: 价格跌幅超过-15%（可配置）
- **显著波动**: 价格波动超过7%（可配置）
- **QQ邮箱通知**: 自动发送预警邮件

**配置示例** (`config/config.yaml`):
```yaml
email:
  enabled: true
  smtp_server: "smtp.qq.com"
  smtp_port: 465
  use_ssl: true
  username: "your_qq@qq.com"
  password: "your_authorization_code"  # QQ邮箱授权码
  to_addrs: ["recipient@example.com"]

alerts:
  extreme_moves:
    enabled: true
    big_pump_threshold: 15.0    # 暴涨阈值
    big_dump_threshold: -15.0   # 暴跌阈值
    significant_move: 7.0       # 显著波动阈值
```

### 3. 🐦 推特监控功能

**文件**: `src/twitter_monitor.py`

监控币圈重要KOL的推文，提取市场信号：

**功能特点**:
- 监控预设的重要账号（马斯克、CZ、Vitalik等）
- 自动提取币种符号（$BTC, $ETH等）
- 情绪分析（看涨/看跌/中性）
- 市场信号摘要

**使用示例**:
```python
from twitter_monitor import TwitterMonitor

monitor = TwitterMonitor(api_key="your_key", api_secret="your_secret")
tweets = await monitor.monitor_accounts()
signals = monitor.get_market_signals(tweets)

print(f"整体情绪: {signals['overall_sentiment']}")
print(f"看涨推文: {signals['bullish_count']}")
print(f"热门币种: {signals['mentioned_symbols']}")
```

**配置** (`config/config.yaml`):
```yaml
twitter:
  enabled: true
  api_key: "your_twitter_api_key"
  api_secret: "your_twitter_api_secret"
  bearer_token: "your_bearer_token"
  monitor_accounts:
    - "elonmusk"
    - "cz_binance"
    - "VitalikButerin"
  check_interval: 300
```

### 4. 🤖 Grok AI 分析支持

**文件**: `src/llm_client.py`

集成xAI的Grok模型，提供更强大的AI分析：

**支持的LLM**:
1. **Grok** (xAI) - 优先使用
2. Qwen (通义千问)
3. DeepSeek

**配置示例** (`config/config.yaml`):
```yaml
llm:
  enabled: true
  provider_priority: ["grok", "qwen", "deepseek"]
  
  grok:
    api_key: "your_grok_api_key"  # 或设置环境变量 XAI_API_KEY
    base_url: "https://api.x.ai/v1"
    model: "grok-beta"
```

**使用**:
```python
from llm_client import LLMManager

llm = LLMManager(config)
analysis = llm.summarize(
    symbol="BTCUSDT",
    interval="1h",
    analysis=technical_data,
    overview=market_overview
)
print(analysis)  # 获得AI生成的分析报告
```

### 5. 🌙 暗黑模式Web界面

**文件**: 
- `templates/mobile_dark.html` (新)
- `src/web_mobile.py` (更新)

全新设计的暗黑模式界面：

**特点**:
- 🎨 精美的暗黑色调设计
- 📊 分类展示：现货、永续合约、Alpha机会
- 📱 完美适配移动端
- ⚡ 实时数据更新
- 🚫 无K线图，专注数据分析

**访问方式**:
```bash
python src/web_mobile.py
# 浏览器打开: http://localhost:8080
```

**界面分区**:
1. **市场概览**: BTC价格、24h涨跌、市场情绪
2. **现货市场**: 显示USDT现货交易对
3. **永续合约**: 显示UM永续合约
4. **Alpha机会**: 显示新币和高潜力机会

### 6. 📊 精确数据分析

**移除了**:
- K线图表显示
- 复杂的可视化组件

**专注于**:
- 文字化的精确分析
- 关键指标展示
- AI驱动的洞察
- 缠论等高级技术分析

**每个币种显示**:
- 评分（0-100）
- 风险等级
- 24h涨跌幅
- 技术趋势
- RSI指标
- 缠论分析
- AI推荐建议

### 7. 📂 数据分类管理

**现货、合约、Alpha完全分离**:

在 `smart_analyzer.py` 的扫描结果中：
```python
results = {
    'spot': [...],          # 现货数据
    'futures': [...],       # 永续合约数据
    'alpha': [...],         # Alpha新币数据
    'market_overview': {}, # 市场概览
    'top_opportunities': [] # TOP机会
}
```

在Web界面中：
- 三个独立的展示区域
- 分别统计数量
- 独立的卡片样式

## 🚀 快速开始

### 1. 更新依赖（如需要）

```bash
pip install -r requirements.txt
```

### 2. 配置文件

编辑 `config/config.yaml`:

```yaml
# 1. 配置币安API
binance:
  api_key: "your_binance_api_key"
  api_secret: "your_binance_api_secret"

# 2. 启用邮件预警
email:
  enabled: true
  username: "your_qq@qq.com"
  password: "your_qq_authorization_code"
  to_addrs: ["alert@example.com"]

# 3. 启用AI分析（可选）
llm:
  enabled: true
  provider_priority: ["grok"]
  grok:
    api_key: "your_grok_key"

# 4. 启用推特监控（可选）
twitter:
  enabled: true
  api_key: "your_twitter_key"
```

### 3. 启动应用

```bash
# 启动Web界面（推荐）
python src/web_mobile.py

# 或者运行命令行分析
python src/smart_analyzer.py --mode scan
```

## 📧 QQ邮箱配置说明

**获取QQ邮箱授权码**:

1. 登录QQ邮箱网页版
2. 设置 → 账户 → POP3/IMAP/SMTP
3. 开启 SMTP 服务
4. 生成授权码（不是QQ密码！）
5. 将授权码填入配置文件

**配置示例**:
```yaml
email:
  enabled: true
  smtp_server: "smtp.qq.com"
  smtp_port: 465
  use_ssl: true
  username: "123456789@qq.com"
  password: "abcdefghijklmnop"  # 16位授权码
  to_addrs: ["alert@example.com"]
```

## 🎯 使用场景

### 场景1: 暴涨暴跌实时预警

系统会自动监控所有配置的交易对，当检测到：
- 暴涨（>15%）
- 暴跌（<-15%）
- 显著波动（>7%）

立即发送QQ邮箱通知！

### 场景2: 查看市场机会

访问 http://localhost:8080，查看：
- 现货市场的TOP机会
- 永续合约的高分标的
- Alpha新币的潜力品种

### 场景3: 深度技术分析

每个币种都包含：
- 传统技术指标（RSI, MACD, 布林带等）
- **缠论分析**（笔、中枢、趋势）
- 支撑阻力位
- 成交量分析
- AI智能建议

### 场景4: 社交媒体情绪

启用推特监控后，可以：
- 跟踪KOL观点
- 发现热门币种
- 把握市场情绪

## 🔧 技术栈

- **后端**: Python 3.10+
- **Web框架**: Flask
- **数据分析**: pandas, numpy, ta
- **AI模型**: Grok, Qwen, DeepSeek
- **通知**: SMTP (QQ邮箱)
- **前端**: HTML5 + CSS3 (响应式暗黑主题)

## 📝 注意事项

1. **API密钥安全**: 请勿将API密钥提交到公开仓库
2. **邮件频率**: 系统设有冷却时间，避免频繁发送
3. **推特API**: 需要申请Twitter Developer账号
4. **Grok API**: 需要申请xAI的API访问权限
5. **数据准确性**: 所有数据仅供参考，不构成投资建议

## 🐛 问题排查

### 问题1: 邮件发送失败

```
检查：
1. 授权码是否正确（不是QQ密码）
2. SMTP服务是否开启
3. 网络是否正常
```

### 问题2: 缠论分析为空

```
原因：K线数据不足
解决：确保至少有50根以上K线数据
```

### 问题3: AI分析无响应

```
检查：
1. API Key是否配置
2. 网络是否可访问API地址
3. 检查日志中的错误信息
```

## 📚 参考文档

- [缠论基础](docs/chan_theory.md) (待补充)
- [API文档](docs/api.md) (待补充)
- [配置详解](docs/configuration.md) (待补充)

## 🎊 总结

本次升级让系统更加：
- ✅ **智能**: 缠论 + AI分析
- ✅ **及时**: 暴涨暴跌实时预警
- ✅ **全面**: 推特情绪 + 多维分析
- ✅ **美观**: 暗黑模式专业界面
- ✅ **清晰**: 分类管理，一目了然

祝您投资顺利！ 🚀📈

