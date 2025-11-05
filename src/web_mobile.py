"""
简洁移动端网页（Flask）

功能：定期扫描市场（现货USDT + UM永续），展示Top机会列表

启动：
  python src/web_mobile.py
访问：
  http://0.0.0.0:8080/
"""

import asyncio
import threading
import time
from datetime import datetime
from typing import Dict, List

from flask import Flask, render_template
import yaml
import logging

from smart_analyzer import SmartAnalyzer


app = Flask(__name__, template_folder="../templates", static_folder="../static")

analyzer: SmartAnalyzer | None = None
latest_results: Dict | None = None
lock = threading.Lock()


def bg_scan_loop(cfg_path: str, interval: int = 60):
    global analyzer, latest_results
    analyzer = SmartAnalyzer(cfg_path)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    while True:
        try:
            res = loop.run_until_complete(analyzer.scan_all_markets())
            with lock:
                latest_results = res
        except Exception as e:
            logging.error(f"扫描失败: {e}")
        time.sleep(interval)


@app.route("/")
def index():
    with open('config/config.yaml', 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    title = cfg.get('dashboard', {}).get('title', '币安行情分析 - 移动版')
    updated_at = None
    top = []
    overview = {}
    with lock:
        if latest_results:
            top = latest_results.get('top_opportunities', [])
            overview = latest_results.get('market_overview', {})
            updated_at = latest_results.get('timestamp')
    return render_template(
        'mobile.html',
        title=title,
        updated_at=updated_at.strftime('%Y-%m-%d %H:%M:%S') if updated_at else '加载中',
        overview=overview,
        items=top
    )


def main():
    # 后台线程启动扫描
    t = threading.Thread(target=bg_scan_loop, args=('config/config.yaml',), daemon=True)
    t.start()
    app.run(host='0.0.0.0', port=8080)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()

