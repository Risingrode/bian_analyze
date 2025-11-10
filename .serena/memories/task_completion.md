# 任务完成时的要点
1. 确认虚拟环境和依赖：`python3 -m venv venv`（或 `manage.sh` 的初始化流程会创建），`venv/bin/pip install -r requirements.txt`。
2. 运行自动化或手工测试：`./manage.sh 7`（测试模块导入、配置有效性、如果存在则执行 `src/test_ranking.py`）。
3. 启动或重启服务确认改动影响：通过 `./manage.sh 1` 启动排行榜、`./manage.sh 5` 启动采集器或直接执行 `python3 src/ranking_web.py` 来验证请求/性能，必要时访问 `http://localhost:8080`。
4. 查看日志和状态：`logs/binance_analyzer.log`（依照 `config/config.yaml` 中 `logging` 配置），或使用 `./manage.sh 3` 检查服务状态。
5. 记录/清理：确认临时文件无误，必要时在 `logs/` `data/` 中清理旧内容并确保配置文件（如 `config/config.yaml`）在版本库中保持空白密钥。
6. 如果遇到额外故障，可重新运行 `./manage.sh` 的初始化/检查步骤 (选项 1-4) 以确保环境一致。