# 设计文档

## 概述

本设计文档详细说明币安监控平台的功能增强方案，重点支持合约交易场景，包括智能自选列表、智能筛选、灵活报警、数据可视化、实时数据推送、潜力币发现优化、合约数据监控和大盘情况栏目等功能模块。

## 架构

### 系统架构图

```mermaid
graph TB
    subgraph Frontend["前端层"]
        Dashboard[仪表盘]
        Ranking[排行榜]
        Watchlist[自选列表]
        MarketOverview[大盘情况]
        AlertPanel[报警面板]
    end
    
    subgraph API["API层"]
        FlaskAPI[Flask REST API]
        WebSocketServer[WebSocket服务]
    end
    
    subgraph Core["核心业务层"]
        WatchlistService[自选列表服务]
        FilterService[智能筛选服务]
        AlertService[报警服务]
        FuturesService[合约数据服务]
        MarketService[大盘监控服务]
        ScoringEngine[评分引擎]
    end
    
    subgraph Data["数据层"]
        BinanceAPI[币安API]
        BinanceWS[币安WebSocket]
        SQLite[SQLite数据库]
        Cache[内存缓存]
    end
    
    Frontend --> API
    API --> Core
    Core --> Data
    BinanceWS --> WebSocketServer
```

### 数据流架构

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant Core
    participant Binance
    
    User->>Frontend: 访问平台
    Frontend->>API: 建立WebSocket连接
    API->>Binance: 订阅实时数据
    Binance-->>API: 推送价格更新
    API-->>Frontend: 转发实时数据
    Frontend-->>User: 更新界面
    
    User->>Frontend: 添加自选
    Frontend->>API: POST /api/watchlist
    API->>Core: 保存自选
    Core->>SQLite: 持久化
    API-->>Frontend: 返回成功
```

## 组件和接口

### 1. 自选列表服务 (WatchlistService)

**文件**: `src/watchlist_service.py`

```python
class WatchlistService:
    def add_symbol(self, symbol: str) -> bool
    def remove_symbol(self, symbol: str) -> bool
    def get_watchlist(self) -> List[Dict]
    def is_in_watchlist(self, symbol: str) -> bool
    def get_watchlist_with_data(self) -> List[Dict]
```

**API端点**:
- `GET /api/watchlist` - 获取自选列表
- `POST /api/watchlist` - 添加自选
- `DELETE /api/watchlist/<symbol>` - 删除自选

### 2. 智能筛选服务 (FilterService)

**文件**: `src/filter_service.py`

```python
class FilterService:
    def filter_coins(self, conditions: Dict) -> List[Dict]
    def save_preset(self, name: str, conditions: Dict) -> bool
    def load_preset(self, name: str) -> Dict
    def get_presets(self) -> List[Dict]
    def delete_preset(self, name: str) -> bool
```

**支持的筛选条件**:
- `potential_score_min/max`: 潜力评分范围
- `risk_score_min/max`: 风险评分范围
- `change_24h_min/max`: 24h涨跌幅范围
- `volume_min`: 最小成交量
- `rsi_min/max`: RSI范围
- `funding_rate_min/max`: 资金费率范围（合约）
- `open_interest_min`: 最小持仓量（合约）

### 3. 报警服务增强 (AlertServiceEnhanced)

**文件**: `src/alert_service_enhanced.py`

```python
class AlertRule:
    id: str
    name: str
    symbol: Optional[str]  # None表示全局规则
    condition_type: str  # price, change, rsi, funding_rate等
    threshold: float
    direction: str  # above, below, any
    cooldown_seconds: int
    enabled: bool

class AlertServiceEnhanced:
    def create_rule(self, rule: AlertRule) -> str
    def update_rule(self, rule_id: str, updates: Dict) -> bool
    def delete_rule(self, rule_id: str) -> bool
    def get_rules(self) -> List[AlertRule]
    def check_alerts(self, market_data: Dict) -> List[Dict]
    def get_alert_history(self, limit: int = 100) -> List[Dict]
    def is_in_cooldown(self, rule_id: str, symbol: str) -> bool
```

### 4. 合约数据服务 (FuturesService)

**文件**: `src/futures_service.py`

```python
class FuturesService:
    def get_futures_data(self, symbol: str) -> Dict
    def get_funding_rate(self, symbol: str) -> Dict
    def get_open_interest(self, symbol: str) -> Dict
    def get_long_short_ratio(self, symbol: str) -> Dict
    def get_all_futures_symbols(self) -> List[str]
    def analyze_futures_opportunity(self, symbol: str) -> Dict
    def generate_trade_suggestion(self, symbol: str) -> Dict
```

**返回数据结构**:
```python
{
    'symbol': 'BTCUSDT',
    'price': 50000.0,
    'funding_rate': 0.0001,
    'funding_rate_percent': 0.01,
    'next_funding_time': '2024-01-01T08:00:00Z',
    'open_interest': 100000.0,
    'open_interest_value': 5000000000.0,
    'open_interest_change_24h': 5.2,
    'long_short_ratio': 1.2,
    'suggestion': 'long',  # long, short, neutral
    'suggestion_reason': '资金费率为正但较低，多空比偏多头'
}
```

### 5. 大盘监控服务 (MarketOverviewService)

**文件**: `src/market_overview_service.py`

```python
class MarketOverviewService:
    def get_overview(self) -> Dict
    def get_btc_status(self) -> Dict
    def get_eth_status(self) -> Dict
    def get_market_sentiment(self) -> Dict
    def get_market_stats(self) -> Dict
    def get_futures_market_stats(self) -> Dict
    def check_market_volatility(self) -> Dict
```

**大盘数据结构**:
```python
{
    'btc': {
        'price': 50000.0,
        'change_24h': 2.5,
        'trend': '上涨',
        'funding_rate': 0.0001,
        'next_funding_rate_prediction': 0.00012
    },
    'eth': {
        'price': 3000.0,
        'change_24h': 3.2,
        'trend': '上涨'
    },
    'sentiment': {
        'score': 65,
        'label': '贪婪',
        'fear_greed_index': 72
    },
    'market_stats': {
        'total_coins': 500,
        'gainers': 320,
        'losers': 180,
        'gainers_percent': 64.0
    },
    'futures_stats': {
        'total_open_interest': 50000000000,
        'open_interest_change_24h': 3.5,
        'avg_funding_rate': 0.00008
    },
    'volatility_warning': None  # 或 {'level': 'high', 'message': 'BTC剧烈波动'}
}
```

### 6. WebSocket实时数据服务

**文件**: `src/ws/realtime_service.py`

```python
class RealtimeService:
    def connect(self) -> bool
    def disconnect(self) -> None
    def subscribe(self, symbols: List[str]) -> bool
    def unsubscribe(self, symbols: List[str]) -> bool
    def on_price_update(self, callback: Callable) -> None
    def on_kline_update(self, callback: Callable) -> None
    def get_connection_status(self) -> str
```

### 7. 数据导出服务 (ExportService)

**文件**: `src/export_service.py`

```python
class ExportService:
    def export_ranking(self, format: str = 'csv') -> bytes
    def export_alerts(self, format: str = 'csv', limit: int = 100) -> bytes
    def export_watchlist(self, format: str = 'csv') -> bytes
```

## 数据模型

### 自选列表模型

```python
class WatchlistItem:
    symbol: str
    added_at: datetime
    notes: Optional[str]
    alert_priority: int  # 1-高优先级, 2-普通
```

### 筛选预设模型

```python
class FilterPreset:
    id: str
    name: str
    conditions: Dict
    created_at: datetime
    updated_at: datetime
```

### 报警规则模型

```python
class AlertRule:
    id: str
    name: str
    symbol: Optional[str]
    condition_type: str
    operator: str  # gt, lt, eq, gte, lte
    threshold: float
    cooldown_seconds: int
    enabled: bool
    created_at: datetime
```

### 报警历史模型

```python
class AlertHistory:
    id: str
    rule_id: str
    symbol: str
    triggered_at: datetime
    condition_value: float
    threshold: float
    message: str
    notified: bool
```

## 正确性属性

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: 自选列表添加删除一致性
*For any* 币种符号，添加到自选列表后查询应包含该币种，删除后查询应不包含该币种
**Validates: Requirements 1.1, 1.4**

### Property 2: 自选列表数据完整性
*For any* 自选列表查询结果，每个币种记录应包含symbol、price、change_24h、potential_score字段
**Validates: Requirements 1.2**

### Property 3: 自选币种报警优先级
*For any* 同时触发报警的自选币种和非自选币种，自选币种的报警应排在前面
**Validates: Requirements 1.3**

### Property 4: 筛选条件正确过滤
*For any* 筛选条件和币种数据集，返回的结果中每个币种都应满足所有筛选条件
**Validates: Requirements 2.1**

### Property 5: 筛选预设往返一致性
*For any* 筛选预设，保存后加载应得到相同的条件配置
**Validates: Requirements 2.3, 2.4**

### Property 6: 报警规则条件支持
*For any* 报警规则创建请求，系统应支持price、change、rsi、funding_rate等条件类型
**Validates: Requirements 3.1**

### Property 7: 报警冷却机制
*For any* 已触发的报警规则，在冷却期内相同规则和币种不应再次触发报警
**Validates: Requirements 3.3**

### Property 8: 报警历史记录完整性
*For any* 报警历史查询，返回记录应包含时间、类型、触发条件、币种详情字段
**Validates: Requirements 3.4**

### Property 9: WebSocket重连机制
*For any* WebSocket连接断开事件，系统应在30秒内尝试重连
**Validates: Requirements 5.3**

### Property 10: 订阅过滤正确性
*For any* 订阅的币种列表，收到的数据更新应仅包含已订阅的币种
**Validates: Requirements 5.4**

### Property 11: 潜力评分多维度
*For any* 潜力评分计算结果，应包含technical、momentum、volume、trend等维度分数
**Validates: Requirements 6.1**

### Property 12: 交易建议完整性
*For any* 高潜力币种的交易建议，应包含entry_points、stop_loss、target_price字段
**Validates: Requirements 6.2**

### Property 13: 支撑阻力位识别
*For any* 币种分析结果，应包含support_levels和resistance_levels数组
**Validates: Requirements 6.3**

### Property 14: 风险评估完整性
*For any* 风险评估结果，应包含max_drawdown和volatility_risk字段
**Validates: Requirements 6.4**

### Property 15: 数据导出格式正确性
*For any* CSV格式导出请求，返回的数据应是有效的CSV格式
*For any* JSON格式导出请求，返回的数据应是有效的JSON格式
**Validates: Requirements 8.1**

### Property 16: 导出数据完整性
*For any* 排行榜导出数据，每条记录应包含所有评分维度和技术指标字段
**Validates: Requirements 8.2, 8.3**

### Property 17: 合约数据完整性
*For any* 合约币种数据查询，应包含funding_rate、open_interest、long_short_ratio字段
**Validates: Requirements 9.1**

### Property 18: 资金费率异常检测
*For any* 资金费率绝对值超过0.1%的币种，应被标记为异常
**Validates: Requirements 9.2**

### Property 19: 持仓量变化计算
*For any* 持仓量数据，应计算并返回open_interest_change_24h变化率
**Validates: Requirements 9.3**

### Property 20: 合约筛选条件支持
*For any* 合约筛选请求，应支持funding_rate、open_interest、long_short_ratio条件
**Validates: Requirements 9.4**

### Property 21: 合约交易建议生成
*For any* 合约币种分析，应生成包含suggestion(long/short/neutral)和reason的建议
**Validates: Requirements 9.5**

### Property 22: 大盘BTC/ETH数据
*For any* 大盘数据查询，应包含btc和eth的price、change_24h、trend字段
**Validates: Requirements 10.1**

### Property 23: 市场情绪数据
*For any* 大盘数据查询，应包含sentiment的score、label字段
**Validates: Requirements 10.2**

### Property 24: 市场统计数据
*For any* 大盘数据查询，应包含gainers、losers数量和比例
**Validates: Requirements 10.3**

### Property 25: 合约市场统计
*For any* 大盘数据查询，应包含total_open_interest和open_interest_change_24h
**Validates: Requirements 10.4**

### Property 26: BTC资金费率数据
*For any* 大盘数据查询，btc对象应包含funding_rate字段
**Validates: Requirements 10.5**

### Property 27: 大盘波动警示
*For any* BTC 24h涨跌幅超过10%的情况，大盘数据应包含volatility_warning警示
**Validates: Requirements 10.6**

## 错误处理

### API错误处理

1. **币安API限流**: 实现请求队列和指数退避重试
2. **WebSocket断连**: 自动重连机制，最多重试5次
3. **数据库错误**: 事务回滚，返回友好错误信息
4. **无效参数**: 参数校验，返回400错误码和详细说明

### 降级策略

1. **实时数据不可用**: 降级为REST API轮询
2. **评分计算失败**: 返回默认评分并标记数据不完整
3. **报警发送失败**: 记录到本地日志，下次重试

## 测试策略

### 单元测试

- 使用 pytest 框架
- 覆盖所有服务类的核心方法
- Mock 外部API调用

### 属性测试

- 使用 hypothesis 库进行属性测试
- 每个属性测试运行至少100次迭代
- 测试文件命名: `test_<module>_properties.py`

### 集成测试

- 测试API端点的完整流程
- 测试WebSocket连接和数据推送
- 测试数据库持久化

### 测试覆盖范围

- 自选列表服务: 添加、删除、查询、优先级
- 筛选服务: 条件筛选、预设保存加载
- 报警服务: 规则创建、触发检测、冷却机制
- 合约服务: 数据获取、建议生成
- 大盘服务: 数据聚合、波动检测
- 导出服务: CSV/JSON格式导出
