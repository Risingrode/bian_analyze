# 项目概况
- 目的：为币安现货市场提供实时排行榜、技术面和情绪分析，以及智能预警、移动端响应式界面和性能统计。
- 技术栈：Python 3.8+、Flask/Dash 为前端框架，pandas/numpy/ta 处理指标，python-binance 接入交易所，requests/colorlog 等工具增强，Redis/MongoDB/LLM 等配置可选。
- 配置：`config/config.yaml` 控制 API 密钥（可选）、监控（币对、周期、阈值）、报警、存储、日志、LLM/推特等模块；`dashboard` 配置页面端口/刷新/标题。
- 目录结构：`src/` 下分为数据采集（`binance_client/kline_collector/data_cache`）、分析指标（`technical_analyzer/candlestick_patterns/pattern_analyzer`）、评分引擎（`advanced_scoring/spot_ranking_engine_optimized`）、Flask Web（`ranking_web`, `templates/`, `static/`），管理脚本 `manage.sh` 封装常见操作。
- 可视化与 API：Web 端在 `localhost:8080` 提供排行榜、市场分析、进度、预警、设置；REST 接口如 `GET /api/ranking`, `/api/progress`, `/api/stats`, `/api/category/<c>` 等。
- 入口/运行：`./manage.sh` 提供交互菜单（选项 1 启动排行榜、2 启动移动页面、7 运行测试等）；也可直接运行 `src/ranking_web.py`（执行 `main` 将在后台启动扫描线程并运行 Flask）。