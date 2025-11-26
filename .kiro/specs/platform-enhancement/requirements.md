# 需求文档

## 简介

对现有币安监控平台进行功能增强，重点支持合约交易场景，提升潜力币发现能力、优化报警系统、增强数据可视化，增加大盘情况监控，打造一个更智能、更实用的加密货币合约投资辅助平台。

## 术语表

- **System**: 币安监控平台系统
- **User**: 平台使用者/投资者
- **Potential_Coin**: 潜力币，指具有上涨潜力的加密货币
- **Alert**: 报警通知，包括价格异动、机会发现等通知
- **Watchlist**: 自选列表，用户关注的币种集合
- **Smart_Filter**: 智能筛选器，基于多条件筛选币种
- **Real_Time_Data**: 实时数据，通过WebSocket获取的即时行情
- **Futures**: 永续合约，币安USDT永续合约市场
- **Funding_Rate**: 资金费率，合约多空双方的费用结算比率
- **Open_Interest**: 持仓量，合约市场未平仓合约总量
- **Long_Short_Ratio**: 多空比，大户多头与空头持仓比例
- **Market_Overview**: 大盘情况，整体市场状态和关键指标

## 需求

### 需求 1

**用户故事:** 作为投资者，我希望有一个智能自选列表功能，以便快速跟踪我关注的币种

#### 验收标准

1. WHEN User 添加币种到自选列表时，THE System SHALL 保存该币种到用户的自选列表中
2. WHEN User 查看自选列表时，THE System SHALL 显示所有自选币种的实时价格、涨跌幅和评分
3. WHEN 自选列表中的币种触发报警条件时，THE System SHALL 优先推送该币种的报警通知
4. WHEN User 删除自选币种时，THE System SHALL 从自选列表中移除该币种并停止优先监控

### 需求 2

**用户故事:** 作为投资者，我希望有智能筛选功能，以便根据多种条件快速找到潜力币

#### 验收标准

1. WHEN User 设置筛选条件时，THE System SHALL 支持按潜力评分、风险评分、涨跌幅、成交量、RSI等指标筛选
2. WHEN User 执行筛选时，THE System SHALL 在3秒内返回符合条件的币种列表
3. WHEN User 保存筛选条件为预设时，THE System SHALL 存储该预设供后续快速使用
4. WHEN User 使用预设筛选时，THE System SHALL 加载预设条件并执行筛选

### 需求 3

**用户故事:** 作为投资者，我希望有更灵活的报警规则配置，以便及时获取重要的市场信号

#### 验收标准

1. WHEN User 创建报警规则时，THE System SHALL 支持价格阈值、涨跌幅阈值、技术指标阈值等多种条件
2. WHEN 币种满足报警条件时，THE System SHALL 在10秒内发送报警通知
3. WHEN User 设置报警冷却时间时，THE System SHALL 在冷却期内不重复发送相同类型的报警
4. WHEN User 查看报警历史时，THE System SHALL 显示最近100条报警记录及其触发详情

### 需求 4

**用户故事:** 作为投资者，我希望看到更直观的数据可视化，以便快速理解市场状况

#### 验收标准

1. WHEN User 查看币种详情时，THE System SHALL 显示K线图、技术指标图和评分雷达图
2. WHEN User 查看市场概览时，THE System SHALL 显示市场热力图和板块涨跌分布
3. WHEN 数据更新时，THE System SHALL 实时刷新图表而不需要用户手动刷新
4. WHEN User 切换时间周期时，THE System SHALL 在2秒内加载对应周期的图表数据

### 需求 5

**用户故事:** 作为投资者，我希望有实时数据推送功能，以便获取最新的市场行情

#### 验收标准

1. WHEN User 打开平台时，THE System SHALL 通过WebSocket建立实时数据连接
2. WHEN 价格发生变化时，THE System SHALL 在500毫秒内更新页面显示的价格
3. WHEN WebSocket连接断开时，THE System SHALL 自动尝试重连并在重连成功后恢复数据推送
4. WHEN User 订阅特定币种时，THE System SHALL 仅推送该币种的实时数据以节省带宽

### 需求 6

**用户故事:** 作为投资者，我希望有潜力币发现算法优化，以便更准确地找到投资机会

#### 验收标准

1. WHEN System 计算潜力评分时，THE System SHALL 综合考虑技术面、资金流向、市场情绪等多维度因素
2. WHEN System 发现高潜力币种时，THE System SHALL 生成包含入场点、止损点、目标价的交易建议
3. WHEN System 分析币种时，THE System SHALL 识别并标注关键支撑位和阻力位
4. WHEN System 评估风险时，THE System SHALL 计算最大回撤风险和波动率风险

### 需求 7

**用户故事:** 作为投资者，我希望有移动端适配的界面，以便在手机上也能方便使用

#### 验收标准

1. WHEN User 在移动设备上访问平台时，THE System SHALL 显示适配移动端的响应式界面
2. WHEN User 在移动端操作时，THE System SHALL 支持触摸滑动和手势操作
3. WHEN User 在移动端查看图表时，THE System SHALL 显示简化版图表以保证加载速度
4. WHEN User 在移动端接收报警时，THE System SHALL 支持浏览器推送通知

### 需求 8

**用户故事:** 作为投资者，我希望有数据导出功能，以便进行离线分析

#### 验收标准

1. WHEN User 请求导出数据时，THE System SHALL 支持导出CSV和JSON格式
2. WHEN User 导出排行榜数据时，THE System SHALL 包含所有评分维度和技术指标
3. WHEN User 导出报警历史时，THE System SHALL 包含报警时间、类型、触发条件和币种详情
4. WHEN 导出数据量超过1000条时，THE System SHALL 采用分页导出或后台生成下载链接

### 需求 9

**用户故事:** 作为合约交易者，我希望有专门的合约数据监控，以便更好地进行合约交易决策

#### 验收标准

1. WHEN User 查看合约币种时，THE System SHALL 显示资金费率、持仓量、多空比等合约专属数据
2. WHEN 资金费率超过正负0.1%时，THE System SHALL 标记为异常并触发报警
3. WHEN 持仓量发生显著变化时，THE System SHALL 计算持仓量变化率并显示趋势
4. WHEN User 筛选合约币种时，THE System SHALL 支持按资金费率、持仓量、多空比等条件筛选
5. WHEN System 分析合约币种时，THE System SHALL 综合资金费率和多空比生成做多或做空建议

### 需求 10

**用户故事:** 作为合约交易者，我希望有大盘情况监控栏目，以便快速了解整体市场状态

#### 验收标准

1. WHEN User 查看大盘情况时，THE System SHALL 显示BTC和ETH的实时价格、涨跌幅和趋势
2. WHEN User 查看大盘情况时，THE System SHALL 显示市场恐惧贪婪指数和市场情绪状态
3. WHEN User 查看大盘情况时，THE System SHALL 显示全市场上涨和下跌币种数量及比例
4. WHEN User 查看大盘情况时，THE System SHALL 显示合约市场总持仓量和24小时变化
5. WHEN User 查看大盘情况时，THE System SHALL 显示BTC资金费率和预测下期费率
6. WHEN 大盘出现剧烈波动时，THE System SHALL 在大盘栏目显示警示信息
7. WHEN User 点击大盘详情时，THE System SHALL 展开显示更多市场指标和历史趋势图

