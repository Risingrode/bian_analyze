"""
简洁移动端网页（Flask）- 暗黑模式版本

功能：
- 定期扫描市场（现货USDT + UM永续 + Alpha新币）
- 分类展示：现货、永续合约、Alpha机会
- 暗黑模式界面，精致简洁
- 专注数据分析，无K线图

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

from flask import Flask, render_template, jsonify
import logging

from config_manager import ConfigManagerError, get_config_manager
from smart_analyzer import SmartAnalyzer


app = Flask(__name__, template_folder="../templates", static_folder="../static")

analyzer: SmartAnalyzer | None = None
latest_results: Dict | None = None
lock = threading.Lock()
CONFIG_MANAGER = get_config_manager()


def _get_cached_config() -> Dict:
    try:
        return CONFIG_MANAGER.get_config()
    except ConfigManagerError as exc:
        logging.warning(f"读取配置失败: {exc}")
        return {}


def bg_scan_loop(cfg_path: str, interval: int = 60):
    """后台扫描循环"""
    global analyzer, latest_results
    analyzer = SmartAnalyzer(cfg_path)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    while True:
        try:
            res = loop.run_until_complete(analyzer.scan_all_markets())
            with lock:
                latest_results = res
            logging.info(f"扫描完成: {res.get('timestamp')}")
        except Exception as e:
            logging.error(f"扫描失败: {e}")
        time.sleep(interval)


@app.route("/")
def index():
    """主页 - 显示分类的市场分析"""
    cfg = _get_cached_config()
    title = cfg.get('dashboard', {}).get('title', '币安行情分析 - 暗黑版')
    
    # 获取数据
    updated_at = None
    spot_items = []
    futures_items = []
    alpha_items = []
    overview = {}
    
    with lock:
        if latest_results:
            # 分类数据
            spot_items = latest_results.get('spot', [])[:10]
            futures_items = latest_results.get('futures', [])[:10]
            alpha_items = latest_results.get('alpha', [])[:10]
            overview = latest_results.get('market_overview', {})
            updated_at = latest_results.get('timestamp')
    
    return render_template(
        'mobile_dark.html',
        title=title,
        updated_at=updated_at.strftime('%Y-%m-%d %H:%M:%S') if updated_at else '加载中...',
        overview=overview,
        spot_items=spot_items,
        futures_items=futures_items,
        alpha_items=alpha_items
    )


@app.route("/api/data")
def api_data():
    """API接口 - 返回JSON数据"""
    with lock:
        if latest_results:
            return jsonify({
                'success': True,
                'data': {
                    'spot': latest_results.get('spot', [])[:10],
                    'futures': latest_results.get('futures', [])[:10],
                    'alpha': latest_results.get('alpha', [])[:10],
                    'overview': latest_results.get('market_overview', {}),
                    'timestamp': latest_results.get('timestamp').isoformat() if latest_results.get('timestamp') else None
                }
            })
        else:
            return jsonify({
                'success': False,
                'message': '数据加载中...'
            })


def main():
    """启动应用"""
    # 后台线程启动扫描
    t = threading.Thread(target=bg_scan_loop, args=('config/config.yaml',), daemon=True)
    t.start()
    
    # 等待初始数据加载
    logging.info("等待初始数据加载...")
    time.sleep(5)
    
    # 启动Flask
    app.run(host='0.0.0.0', port=8080, debug=False)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    main()
