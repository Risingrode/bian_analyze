# 🚀 币安智能分析系统 - 暗黑版 v2.0 🌙

一个功能强大的加密货币市场分析系统，集成了技术分析、机器学习预测、量化策略、风险管理等多种专业分析工具。

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Status](https://img.shields.io/badge/Status-Production-success.svg)

---

## 🆕 v2.0 重大升级

### ✨ 新增功能

1. **缠论技术分析** 📈
   - 自动识别分型（顶分型/底分型）
   - 计算笔和线段
   - 识别中枢区间
   - 趋势判断与突破分析

2. **暴涨暴跌预警** 🚨
   - 实时监控15%以上涨跌幅
   - QQ邮箱即时通知
   - 智能冷却机制
   - 成交量确认

3. **推特情绪监控** 🐦
   - 监控币圈重要KOL
   - 自动提取币种符号
   - 情绪分析（看涨/看跌/中性）
   - 市场信号汇总

4. **Grok AI分析** 🤖
   - 集成xAI的Grok模型
   - 深度市场解读
   - 智能交易建议
   - 支持多AI模型切换

5. **暗黑模式界面** 🌙
   - 全新精美UI设计
   - 完美适配移动端
   - 专业交易体验
   - 无K线图，专注数据

6. **分类管理** 📂
   - 现货市场独立展示
   - 永续合约独立展示
   - Alpha新币独立展示
   - 一目了然的数据结构

### 📖 使用文档

- [升级说明](UPGRADE_NOTES.md) - 详细的新功能介绍
- [使用指南](使用指南.md) - 完整的使用教程
- [配置示例](config/config.example.yaml) - 快速配置模板

### 🚀 快速开始

```bash
# 1. 复制配置文件
cp config/config.example.yaml config/config.yaml

# 2. 编辑配置（填入API密钥）
vim config/config.yaml

# 3. 启动Web界面
./start_web.sh

# 4. 访问界面
# 浏览器打开: http://localhost:8080
```

---

## ✨ 核心功能

### 📊 技术分析模块

#### 1. **K线形态识别** (`pattern_recognition.py`)
- **单K线形态**：锤子线、射击之星、十字星、纺锤线、光头光脚等
- **双K线形态**：看涨/看跌吞没、刺透形态、乌云盖顶、孕线等
- **三K线形态**：早晨之星、黄昏之星、三白兵、三黑鸦等
- **多K线形态**：上升/下降三法等趋势持续形态
- 自动识别并给出交易建议和置信度评分

#### 2. **波浪理论分析** (`wave_analysis.py`)
- **艾略特波浪**：自动识别5浪推动和3浪调整结构
- **斐波那契分析**：
  - 回调位计算（23.6%, 38.2%, 50%, 61.8%, 78.6%）
  - 扩展位计算（127.2%, 141.4%, 161.8%, 200%, 261.8%）
  - 自动识别关键支撑/阻力位
- 波浪预测和目标价计算

#### 3. **传统技术指标** (`technical_analyzer.py`)
- 移动平均线（MA/EMA）
- 相对强弱指数（RSI）
- MACD（Moving Average Convergence Divergence）
- 布林带（Bollinger Bands）
- KDJ指标
- ATR（Average True Range）
- OBV（On-Balance Volume）
- VWAP（Volume Weighted Average Price）
- 支撑/阻力位检测
- 综合信号生成

### 🧠 机器学习预测 (`ml_predictor.py`)

#### 价格预测模型
- **随机森林回归**
- **梯度提升回归**
- **线性回归**
- **支持向量机回归**

#### 趋势分类模型
- **随机森林分类器**
- **梯度提升分类器**
- **支持向量机分类器**

#### 特征工程
- 自动生成60+特征：
  - 价格变化率（多个周期）
  - 移动平均比率
  - 波动率指标
  - 技术指标（RSI, MACD, 布林带等）
  - 成交量特征
  - 滞后特征
  - 时间特征

#### 集成预测
- 多模型加权平均
- 置信度评估
- 方向准确率计算

### 💹 量化策略 (`quant_strategies.py`)

#### 1. **网格交易策略**
- 自动网格价格计算
- 动态买卖订单管理
- 双边套利（低买高卖）
- 适用于震荡市场

#### 2. **马丁格尔策略**
- 倍投加仓机制
- 风险可控的最大轮次限制
- 成本平摊优化

#### 3. **趋势跟踪策略**
- 双均线金叉/死叉
- 自动止损止盈
- 顺势而为

#### 4. **均值回归策略**
- Z-score计算
- 超买超卖判断
- 回归均值交易

### 🎯 回测系统 (`backtest_engine.py`)

#### 功能特性
- **完整的回测引擎**：逐K线回测
- **滑点和手续费**：真实交易成本模拟
- **绩效指标**：
  - 总收益率 / 年化收益率
  - 最大回撤 / 回撤持续时间
  - 夏普比率 / 索提诺比率 / 卡玛比率
  - 胜率 / 盈亏比
  - 最大连续盈亏
  - 平均持仓时间
- **参数优化**：网格搜索最优参数
- **权益曲线**：完整的资金变化追踪

### 🛡️ 风险管理 (`risk_management.py`)

#### 风险评估
- **VaR计算**：95%和99%置信度
- **CVaR**：条件风险价值
- **最大回撤分析**
- **夏普比率**
- **Beta系数**（与市场相关性）
- **风险等级评定**

#### 仓位管理
- **基于风险的仓位计算**
- **凯利公式**最优仓位
- **固定比例**
- **波动率调整**
- **等风险分配**

#### 止损止盈管理
- **固定百分比止损**
- **ATR止损**（基于波动率）
- **支撑/阻力止损**
- **移动止损**（Trailing Stop）
- **多级止盈**
- **风险回报比优化**

#### 投资组合管理
- **组合VaR**
- **集中度风险检查**
- **再平衡建议**

### 📈 市场情绪分析 (`sentiment_analyzer.py`)

#### 恐惧贪婪指数
- **综合评分**（0-100）
- **多维度分析**：
  - 价格动量（25%）
  - 波动率（25%）
  - 交易量（25%）
  - 市场宽度（15%）
  - RSI情绪（10%）
- **五级情绪**：极度恐惧、恐惧、中性、贪婪、极度贪婪

#### 资金流向分析
- **MFI**（资金流量指数）
- **OBV**（能量潮）
- **CMF**（蔡金资金流）
- **大单资金估算**
- **综合流向评分**

#### 多空比分析
- 实时多空比例
- 情绪极值检测
- 反转概率评估

### 🔗 相关性与配对交易 (`correlation_analyzer.py`)

#### 相关性分析
- **相关性矩阵**（Pearson/Spearman/Kendall）
- **滚动相关性**
- **Beta系数计算**
- **高相关币对识别**

#### 配对交易策略
- **协整检验**（Cointegration Test）
- **价差计算**
- **Z-score交易信号**
- **对冲比率优化**
- **配对套利回测**

#### 统计套利
- **跨交易所套利检测**
- **三角套利分析**

### 🎨 数据可视化 (`visualizer.py`)

#### 图表类型
1. **K线图**（Matplotlib & Plotly）
   - 交互式K线
   - 技术指标叠加
   - 成交量子图

2. **技术指标图**
   - 多指标组合
   - RSI超买超卖区域
   - MACD柱状图

3. **回测结果图**
   - 权益曲线
   - 回撤曲线
   - 交易标记

4. **情绪仪表盘**
   - 极坐标仪表盘
   - 颜色分级显示

5. **风险收益散点图**
   - 夏普比率颜色映射
   - 多币种对比

6. **形态识别图**
   - K线形态标注
   - 交易信号可视化

7. **相关性热力图**
8. **价格分布图**
9. **成交量分析图**

### 🌐 实时监控

#### 多市场监控 (`market_monitor.py`)
- **现货市场**：价格、成交量、买卖价差
- **合约市场**：资金费率、持仓量、多空比
- **Alpha机会**：新上线币种、热门币种

#### 投资机会发现 (`opportunity_finder.py`)
- **突破机会**
- **超卖反弹**
- **趋势反转**
- **放量突破**
- **动能增强**
- **机会评分**（0-100）
- **风险等级**

#### 智能报警 (`alert_system.py` & `opportunity_alerter.py`)
- **价格报警**
- **指标报警**
- **机会报警**
- **邮件通知**
- **市场总结报告**

### 💻 Web界面

#### Dashboard (`dashboard.py`)
- **实时行情面板**
- **技术分析图表**
- **投资机会列表**
- **风险指标展示**
- **策略回测工具**

#### 移动端适配 (`web_mobile.py`)
- 响应式设计
- 触控优化

## 🚀 快速开始

### 安装依赖

```bash
# 克隆项目
git clone <your-repo-url>
cd bian_analyze

# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 可选：安装TA-Lib（需要系统级库）
# Ubuntu/Debian:
# sudo apt-get install ta-lib
# Mac:
# brew install ta-lib
# Windows: 下载预编译包

bash install_ta_lib.sh  # 自动安装脚本
```

### 配置

编辑 `config/config.yaml`：

```yaml
# 币安API配置
binance:
  api_key: "your_api_key_here"
  api_secret: "your_api_secret_here"

# 监控配置
monitoring:
  auto_spot: true           # 自动发现现货USDT交易对
  auto_futures: true        # 自动发现永续合约
  top_n_by_volume: 50       # 按交易量选择前N个
  intervals: ['1h', '4h']   # K线周期
  update_interval: 60       # 更新间隔（秒）

# 数据库配置
database:
  enabled: true
  engine: sqlite
  path: data/market.db

# Redis配置（可选）
redis:
  host: localhost
  port: 6379
  db: 0

# 邮件通知配置（可选）
email:
  enabled: false
  smtp_server: smtp.gmail.com
  smtp_port: 587
  use_ssl: true
  username: your_email@gmail.com
  password: your_password
  to_addrs:
    - recipient@example.com

# Dashboard配置
dashboard:
  enabled: true
  host: 0.0.0.0
  port: 8050
  debug: false

# 日志配置
logging:
  level: INFO
  file: logs/binance_analyzer.log
  max_bytes: 10485760  # 10MB
  backup_count: 5
```

### 运行

#### 1. 启动Web Dashboard

```bash
python src/main.py --mode dashboard
```

访问：http://localhost:8050

#### 2. 实时监控模式

```bash
python src/main.py --mode monitor
```

#### 3. 单次分析

```bash
python src/main.py --mode analyze
```

#### 4. 生成报告

```bash
python src/main.py --mode report --symbol BTCUSDT
```

#### 5. 智能分析（投资机会）

```bash
# 单次扫描
python src/smart_analyzer.py --mode scan

# 持续监控
python src/smart_analyzer.py --mode monitor

# 分析特定币种
python src/smart_analyzer.py --mode symbol --symbol ETHUSDT --market SPOT
```

## 📖 使用示例

### 示例1：技术分析

```python
from src.binance_client import BinanceDataCollector
from src.technical_analyzer import TechnicalAnalyzer

# 初始化
client = BinanceDataCollector(api_key='your_key', api_secret='your_secret')
analyzer = TechnicalAnalyzer()

# 获取K线数据
klines = client.get_klines('BTCUSDT', '1h', limit=200)

# 综合分析
analysis = analyzer.comprehensive_analysis(klines)

print(f"当前价格: ${analysis['current_price']:,.2f}")
print(f"趋势: {analysis['trend']}")
print(f"RSI: {analysis['rsi']:.2f}")
print(f"建议: {analysis['suggestion']}")
```

### 示例2：K线形态识别

```python
from src.pattern_recognition import CandlestickPatternRecognizer

recognizer = CandlestickPatternRecognizer()

# 识别形态
patterns = recognizer.recognize_patterns(klines)

# 获取最近形态
recent_patterns = recognizer.get_recent_patterns(klines, n=5)

for pattern in recent_patterns:
    print(f"形态: {pattern.type.value}")
    print(f"信号: {pattern.signal.value}")
    print(f"置信度: {pattern.confidence:.0%}")
    print(f"建议: {pattern.recommendation}")
    print("---")
```

### 示例3：机器学习预测

```python
from src.ml_predictor import PricePredictor, TrendClassifier

# 价格预测
predictor = PricePredictor(model_type='random_forest')
train_result = predictor.train(klines, horizon=1)

if train_result['success']:
    prediction = predictor.predict(klines)
    print(f"预测价格: ${prediction['predicted_price']:,.2f}")
    print(f"预测变化: {prediction['predicted_change_percent']:+.2f}%")
    print(f"置信度: {prediction['confidence']:.0%}")

# 趋势分类
classifier = TrendClassifier()
classifier.train(klines)
trend_pred = classifier.predict(klines)

print(f"趋势预测: {trend_pred['direction']}")
print(f"概率: {trend_pred['probability']:.0%}")
```

### 示例4：量化策略回测

```python
from src.backtest_engine import BacktestEngine, BacktestConfig
from src.quant_strategies import TrendFollowingStrategy

# 配置回测
config = BacktestConfig(
    initial_capital=10000,
    commission_rate=0.001,
    slippage=0.0005
)

# 创建策略
strategy = TrendFollowingStrategy(
    symbol='BTCUSDT',
    initial_capital=10000,
    fast_period=10,
    slow_period=30
)

# 运行回测
engine = BacktestEngine(config)

def strategy_func(data, index, positions):
    return strategy.generate_signal(data)

result = engine.run(klines, strategy_func)
result.print_summary()
```

### 示例5：风险管理

```python
from src.risk_management import RiskManager, StopLossManager

risk_manager = RiskManager()

# 风险评估
risk_metrics = risk_manager.assess_risk(klines)
print(f"风险等级: {risk_metrics.risk_level.value}")
print(f"波动率: {risk_metrics.volatility:.2%}")
print(f"夏普比率: {risk_metrics.sharpe_ratio:.2f}")

# 仓位计算
entry_price = klines['close'].iloc[-1]
stop_loss = entry_price * 0.95  # 5%止损

position_size = risk_manager.calculate_position_size(
    capital=10000,
    entry_price=entry_price,
    stop_loss_price=stop_loss,
    risk_per_trade=0.02  # 2%风险
)

print(f"建议数量: {position_size['quantity']:.6f}")
print(f"仓位价值: ${position_size['position_value']:,.2f}")
print(f"风险金额: ${position_size['risk_amount']:,.2f}")
```

### 示例6：市场情绪分析

```python
from src.sentiment_analyzer import comprehensive_sentiment_analysis

# 综合情绪分析
sentiment = comprehensive_sentiment_analysis(klines)

fgi = sentiment['fear_greed_index']
print(f"恐惧贪婪指数: {fgi['index']:.1f}")
print(f"情绪等级: {fgi['level']}")
print(f"解释: {fgi['interpretation']}")

money_flow = sentiment['money_flow']
print(f"资金流向: {money_flow['overall_flow']['direction']}")
print(f"强度: {money_flow['overall_flow']['strength']}")
```

### 示例7：配对交易

```python
from src.correlation_analyzer import PairTradingStrategy

# 获取两个币种的数据
btc_data = client.get_klines('BTCUSDT', '1h', 500)['close']
eth_data = client.get_klines('ETHUSDT', '1h', 500)['close']

# 配对交易
pair_strategy = PairTradingStrategy(lookback_period=60, z_threshold=2.0)

# 获取最新信号
signal = pair_strategy.get_latest_signal(
    btc_data, eth_data, 'BTCUSDT', 'ETHUSDT'
)

if signal:
    print(f"配对: {signal.pair}")
    print(f"Z-score: {signal.z_score:.2f}")
    print(f"信号: {signal.signal}")
    print(f"置信度: {signal.confidence:.0%}")
```

## 📊 项目结构

```
bian_analyze/
├── config/
│   ├── config.yaml              # 主配置文件
│   └── config.yaml.template     # 配置模板
├── src/
│   ├── __init__.py
│   ├── main.py                  # 主程序入口
│   ├── smart_analyzer.py        # 智能分析主程序
│   ├── binance_client.py        # 币安API客户端
│   ├── technical_analyzer.py    # 技术分析
│   ├── pattern_recognition.py   # K线形态识别
│   ├── wave_analysis.py         # 波浪理论分析
│   ├── sentiment_analyzer.py    # 市场情绪分析
│   ├── ml_predictor.py          # 机器学习预测
│   ├── quant_strategies.py      # 量化策略
│   ├── backtest_engine.py       # 回测引擎
│   ├── risk_management.py       # 风险管理
│   ├── correlation_analyzer.py  # 相关性分析
│   ├── market_monitor.py        # 市场监控
│   ├── opportunity_finder.py    # 机会发现
│   ├── opportunity_alerter.py   # 机会报警
│   ├── alert_system.py          # 报警系统
│   ├── visualizer.py            # 数据可视化
│   ├── dashboard.py             # Web仪表盘
│   ├── web_mobile.py            # 移动端
│   ├── llm_client.py            # LLM集成
│   ├── symbols.py               # 交易对管理
│   ├── storage/
│   │   └── db.py                # 数据库操作
│   ├── notifiers/
│   │   ├── __init__.py
│   │   └── email_notifier.py   # 邮件通知
│   └── ws/
│       └── spot_ws.py           # WebSocket
├── data/                        # 数据目录
├── logs/                        # 日志目录
├── static/                      # 静态资源
├── templates/                   # HTML模板
├── tests/                       # 测试文件
├── requirements.txt             # Python依赖
├── install_ta_lib.sh            # TA-Lib安装脚本
├── run.sh                       # 运行脚本
└── README.md                    # 本文件
```

## 🔧 高级配置

### 数据库选择

系统支持多种数据库：

```yaml
database:
  enabled: true
  engine: sqlite  # sqlite, mongodb, postgresql
  
  # SQLite
  path: data/market.db
  
  # MongoDB
  # host: localhost
  # port: 27017
  # database: binance_data
  
  # PostgreSQL
  # host: localhost
  # port: 5432
  # database: binance_data
  # user: postgres
  # password: password
```

### Redis缓存

启用Redis可以提高性能：

```yaml
redis:
  host: localhost
  port: 6379
  db: 0
  password: null  # 如果有密码
```

### LLM集成

支持OpenAI和通义千问：

```yaml
llm:
  enabled: true
  provider: openai  # openai, dashscope
  
  # OpenAI
  openai_api_key: your_openai_key
  openai_model: gpt-4
  
  # 通义千问
  # dashscope_api_key: your_dashscope_key
  # dashscope_model: qwen-max
```

## 📈 性能优化

### 1. 数据缓存
- 使用Redis缓存热门数据
- SQLite本地存储历史数据
- 减少API调用次数

### 2. 并发处理
- 异步IO处理多个交易对
- 多线程数据采集
- 批量数据库操作

### 3. 策略优化
- 向量化计算
- NumPy加速
- Pandas优化

## 🧪 测试

```bash
# 运行所有测试
python -m pytest tests/

# 测试特定模块
python test_run.py
python test_ws_data.py
python test_rest_api.py

# 检查依赖
python check_dependencies.py

# 检查安装
python check_setup.py
```

## 📝 注意事项

### ⚠️ 风险提示

1. **本系统仅用于学习和研究目的**
2. 加密货币交易具有高风险
3. 历史数据不代表未来表现
4. 建议在模拟环境中充分测试
5. 请根据自身风险承受能力谨慎决策

### 🔐 安全建议

1. 不要在代码中硬编码API密钥
2. 使用环境变量或配置文件
3. 限制API权限（只读权限用于分析）
4. 定期更换API密钥
5. 不要分享包含敏感信息的配置文件

### 💡 最佳实践

1. **回测验证**：任何策略上线前务必回测
2. **风险控制**：始终设置止损
3. **仓位管理**：不要全仓操作
4. **分散投资**：不要把所有资金投入单一币种
5. **持续学习**：市场在变化，策略需要迭代

## 🤝 贡献

欢迎提交Issue和Pull Request！

## 📄 许可证

MIT License

## 📮 联系方式

如有问题或建议，请通过Issue联系。

## 🎯 路线图

### 已完成 ✅
- [x] K线形态识别
- [x] 波浪理论分析
- [x] 市场情绪分析
- [x] 机器学习预测
- [x] 量化策略
- [x] 回测系统
- [x] 风险管理
- [x] 相关性分析
- [x] 增强可视化

### 计划中 📋
- [ ] 深度学习模型（LSTM/GRU）
- [ ] 强化学习交易策略
- [ ] 多交易所支持
- [ ] 自动交易执行
- [ ] Telegram Bot通知
- [ ] 移动端App
- [ ] 云端部署方案
- [ ] 实时新闻情绪分析

## 🙏 致谢

感谢以下开源项目：
- python-binance
- pandas
- numpy
- scikit-learn
- plotly
- dash
- ta (Technical Analysis Library)

---

**免责声明**：本项目仅供学习研究使用，不构成任何投资建议。使用本系统进行交易的任何盈亏后果由使用者自行承担。

**⭐ 如果这个项目对你有帮助，请给个Star支持一下！**

