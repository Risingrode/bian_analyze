# 币安分析系统 - Copilot 指南

## 项目概览

这是一个实时加密货币分析平台，用于分析币安交易所的现货市场，提供多维度评分、技术指标分析和智能预警。

**核心架构**：
```
数据采集层 → 技术分析层 → 评分系统层 → Web展示层
binance_client.py → technical_analyzer.py → advanced_scoring.py → ranking_web.py
```

## 快速启动

```bash
# 首选：使用交互菜单（自动处理venv、依赖、配置）
./manage.sh

# 直接启动排行榜
./manage.sh 1

# 手动启动（确保已激活venv）
source venv/bin/activate
python src/ranking_web.py
```

访问地址：`http://localhost:8080`

## 关键模块与数据流

| 模块 | 职责 | 关键类/方法 |
|------|------|------------|
| `src/binance_client.py` | 交易所API封装，含速率限制和SingleFlight去重 | `BinanceDataCollector.get_klines()` |
| `src/technical_analyzer.py` | RSI/MACD/ATR/KDJ等指标计算，使用`ta`库 | `TechnicalAnalyzer.calculate_*()` |
| `src/candlestick_patterns.py` | 25种K线形态识别（锤子线、吞没等） | `CandlestickPatternRecognizer.recognize_patterns()` |
| `src/advanced_scoring.py` | 多维度评分引擎（技术30%+动量25%+成交量15%+趋势15%+波动10%+形态5%） | `AdvancedScoringEngine.calculate_comprehensive_score()` |
| `src/spot_ranking_engine_optimized.py` | 并发扫描引擎，含缓存和进度追踪 | `OptimizedSpotRankingEngine.scan_and_rank_concurrent()` |
| `src/ranking_web.py` | Flask主应用，后台扫描线程+SSE实时推送 | `main()`, `background_scan_loop()` |

## 编码约定

### Python风格
- **类型注解**：所有公开函数/方法必须有参数和返回值类型注解
- **文档字符串**：中文docstring，说明功能、参数和返回值
- **日志**：使用`colorlog`，模块级`logger = logging.getLogger(__name__)`
- **线程安全**：共享状态使用`threading.Lock`保护

### 错误处理模式
```python
# 使用项目装饰器（src/error_handler.py）
from error_handler import retry_on_failure, safe_execute, error_handler

@error_handler.retry_on_failure(max_retries=3, delay=1.0, backoff=2.0)
def api_call():
    ...

@error_handler.safe_execute(default_return={})
def analysis():
    ...
```

### 配置访问
```python
# 使用ConfigManager（支持YAML + 环境变量覆盖）
from config_manager import get_config_manager

config = get_config_manager().get_config()
# 环境变量格式：BIAN_BINANCE__API_KEY 覆盖 config['binance']['api_key']
```

### 缓存模式
```python
# K线数据缓存（src/data_cache.py）
from data_cache import DataCache

cache = DataCache(ttl=300, max_size=1000, redis_client=None)  # Redis可选
cache.get('BTCUSDT:1h') or cache.set('BTCUSDT:1h', klines)
```

## 数据库模型（SQLAlchemy ORM）

位于 `src/models/`，使用SQLite + WAL模式：
- `Kline` - K线数据
- `Coin` - 币种信息
- `CoinAnalysis` - 分析结果
- `AlertRule`/`AlertHistory` - 预警规则和历史

```python
from models import init_db, Kline, CoinAnalysis
engine = init_db()  # 自动创建表
```

## 测试

```bash
# 运行测试
./manage.sh 7

# 或直接pytest
source venv/bin/activate
pytest tests/test_scoring_consistency.py -v
```

测试示例见 `tests/test_scoring_consistency.py`，使用`make_fake_klines()`生成模拟数据。

## 新功能开发指南

1. **添加技术指标**：在`technical_analyzer.py`添加`calculate_xxx()`方法，使用`ta`库
2. **添加K线形态**：在`candlestick_patterns.py`的`PATTERNS`字典添加识别函数
3. **调整评分权重**：修改`advanced_scoring.py`中的`_score_*`方法和权重常量
4. **添加API端点**：在`ranking_web.py`添加Flask路由，使用`data_lock`保护共享数据
5. **添加预警规则**：参考`src/light_alerts.py`的`LightAlertEngine`

## 关键文件

- `config/config.yaml` - 主配置（API密钥、监控参数、预警规则）
- `manage.sh` - 统一管理脚本（启动/停止/测试）
- `PROJECT_STRUCTURE.txt` - 详细架构说明文档
