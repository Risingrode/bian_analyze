"""
现货排行榜Web界面
专注展示上涨潜力最大的现货币种
实时更新，数据准确，界面简洁

增强特性：
- 完善的异常处理和恢复机制
- 线程安全的数据访问
- 自动重试和错误恢复
- 详细的状态监控
"""

import threading
import time
import logging
import traceback
from datetime import datetime
from typing import Dict, List, Optional
from flask import Flask, render_template, jsonify
import yaml

from binance_client import BinanceDataCollector
from spot_ranking_engine import SpotRankingEngine


# Flask应用
app = Flask(__name__, template_folder="../templates", static_folder="../static")

# 全局变量
engine = None
ranking_data = []
last_update = None
is_scanning = False
scan_error_count = 0
last_error = None
data_lock = threading.Lock()

# 系统状态
system_status = {
    'total_scans': 0,
    'successful_scans': 0,
    'failed_scans': 0,
    'last_scan_duration': 0,
    'start_time': datetime.now()
}

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def background_scan_loop(config_path: str, scan_interval: int = 300):
    """
    后台扫描循环
    增强了错误处理和恢复机制
    """
    global engine, ranking_data, last_update, is_scanning, scan_error_count, last_error, system_status
    
    # 初始化
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        api_key = config.get('binance', {}).get('api_key', '')
        api_secret = config.get('binance', {}).get('api_secret', '')
        
        if not api_key or not api_secret:
            logger.warning("⚠️  API密钥未配置，使用免费市场数据API（功能完整，无需密钥）")
            logger.info("💡 币安的市场数据（价格、K线、深度等）完全免费，无需API密钥")
        
        # 初始化数据收集器和排行榜引擎（市场数据不需要密钥）
        collector = BinanceDataCollector(api_key, api_secret)
        engine = SpotRankingEngine(collector)
        
        logger.info("=" * 80)
        logger.info("🚀 现货排行榜引擎启动成功")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ 引擎初始化失败: {e}", exc_info=True)
        return
    
    consecutive_errors = 0
    max_consecutive_errors = 5
    
    while True:
        scan_start_time = time.time()
        
        try:
            with data_lock:
                is_scanning = True
                system_status['total_scans'] += 1
            
            logger.info(f"\n{'=' * 80}")
            logger.info(f"⏰ 开始扫描 #{system_status['total_scans']} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            logger.info(f"{'=' * 80}\n")
            
            # 扫描市场并生成排行榜
            top_n = config.get('monitoring', {}).get('top_n_by_volume', 200)
            results = engine.scan_and_rank(top_n=top_n)
            
            # 验证结果
            if not results or not isinstance(results, list):
                raise ValueError("扫描结果无效")
            
            scan_duration = time.time() - scan_start_time
            
            with data_lock:
                ranking_data = results
                last_update = datetime.now()
                is_scanning = False
                scan_error_count = 0
                last_error = None
                system_status['successful_scans'] += 1
                system_status['last_scan_duration'] = scan_duration
            
            # 重置连续错误计数
            consecutive_errors = 0
            
            logger.info(f"\n{'=' * 80}")
            logger.info(f"✅ 扫描完成 - 发现 {len(results)} 个币种 (耗时 {scan_duration:.1f}秒)")
            logger.info(f"✅ 成功率: {system_status['successful_scans']}/{system_status['total_scans']} ({system_status['successful_scans']/system_status['total_scans']*100:.1f}%)")
            logger.info(f"{'=' * 80}\n")
            
            # 打印Top 10
            if results:
                logger.info("📊 Top 10 上涨潜力币种:")
                logger.info("-" * 80)
                for i, coin in enumerate(results[:10], 1):
                    logger.info(
                        f"{i:2d}. {coin['symbol']:12s} | "
                        f"潜力: {coin['potential_score']:5.1f} | "
                        f"风险: {coin['risk_score']:5.1f} | "
                        f"趋势: {coin['trend']:8s} | "
                        f"24h: {coin['change_24h']:+6.2f}%"
                    )
                logger.info("-" * 80)
            
            # 等待下次扫描
            logger.info(f"⏳ 下次扫描将在 {scan_interval} 秒后进行\n")
            time.sleep(scan_interval)
            
        except KeyboardInterrupt:
            logger.info("\n⚠️  收到中断信号，停止扫描")
            break
            
        except Exception as e:
            consecutive_errors += 1
            error_msg = f"{type(e).__name__}: {str(e)}"
            
            logger.error(f"❌ 扫描失败 (连续错误: {consecutive_errors}/{max_consecutive_errors}): {error_msg}")
            logger.debug(f"错误详情:\n{traceback.format_exc()}")
            
            with data_lock:
                is_scanning = False
                scan_error_count += 1
                last_error = error_msg
                system_status['failed_scans'] += 1
            
            # 连续错误过多，增加等待时间
            if consecutive_errors >= max_consecutive_errors:
                wait_time = 300  # 5分钟
                logger.error(f"⚠️  连续错误过多，等待{wait_time}秒后重试...")
                time.sleep(wait_time)
                consecutive_errors = 0  # 重置计数
            else:
                # 指数退避
                wait_time = min(60 * (2 ** (consecutive_errors - 1)), 300)
                logger.warning(f"⏳ 等待{wait_time}秒后重试...")
                time.sleep(wait_time)


@app.route('/')
def index():
    """主页 - 增强错误处理"""
    try:
        # 读取配置
        try:
            with open('config/config.yaml', 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            title = config.get('dashboard', {}).get('title', '币安现货排行榜')
        except Exception as e:
            logger.warning(f"读取配置失败: {e}")
            title = '币安现货排行榜'
        
        with data_lock:
            # 获取Top 50显示
            top_50 = ranking_data[:50] if ranking_data else []
            
            # 格式化数据 - 添加异常处理
            formatted_data = []
            for i, coin in enumerate(top_50, 1):
                try:
                    # 安全获取数据
                    symbol = coin.get('symbol', 'UNKNOWN')
                    price = coin.get('price', 0)
                    
                    # 格式化价格显示
                    if price > 1:
                        price_display = f"{price:.4f}".rstrip('0').rstrip('.')
                    elif price > 0.01:
                        price_display = f"{price:.6f}".rstrip('0').rstrip('.')
                    elif price > 0:
                        price_display = f"{price:.8f}".rstrip('0').rstrip('.')
                    else:
                        price_display = 'N/A'
                    
                    formatted_data.append({
                        'rank': i,
                        'symbol': symbol.replace('USDT', ''),
                        'price': price_display,
                        'price_raw': price,  # 用于排序
                        'change_24h': coin.get('change_24h', 0),
                        'volume_24h': f"{coin.get('volume_24h', 0) / 1_000_000:.2f}M",
                        'volume_raw': coin.get('volume_24h', 0) / 1_000_000,  # 用于排序
                        'potential_score': coin.get('potential_score', 0),
                        'risk_score': coin.get('risk_score', 0),
                        'trend': coin.get('trend', '未知'),
                        'momentum': coin.get('momentum', '中'),
                        'rsi': coin.get('rsi', 50),
                        'macd_signal': coin.get('macd_signal', '中性'),
                        'ma_position': coin.get('ma_position', ''),
                        'signals': coin.get('signals', []),
                        'recommendation': coin.get('recommendation', '观望'),
                        'support': f"{coin.get('support', 0):.8f}".rstrip('0').rstrip('.'),
                        'resistance': f"{coin.get('resistance', 0):.8f}".rstrip('0').rstrip('.'),
                        'volume_trend': coin.get('volume_trend', '平稳'),
                    })
                except Exception as e:
                    logger.warning(f"格式化币种数据失败 #{i}: {e}")
                    continue
            
            update_time = last_update.strftime('%Y-%m-%d %H:%M:%S') if last_update else '未更新'
            scanning = is_scanning
            total = len(ranking_data)
        
        return render_template(
            'ranking.html',
            title=title,
            coins=formatted_data,
            update_time=update_time,
            is_scanning=scanning,
            total_count=total
        )
    
    except Exception as e:
        logger.error(f"渲染主页失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/api/ranking')
def api_ranking():
    """API接口 - 返回排行榜数据"""
    with data_lock:
        return jsonify({
            'success': True,
            'data': ranking_data[:100],  # 返回Top 100
            'total': len(ranking_data),
            'update_time': last_update.isoformat() if last_update else None,
            'is_scanning': is_scanning
        })


@app.route('/api/detail/<symbol>')
def api_detail(symbol):
    """API接口 - 返回单个币种详情"""
    with data_lock:
        for coin in ranking_data:
            if coin['symbol'] == symbol:
                return jsonify({
                    'success': True,
                    'data': coin
                })
        
        return jsonify({
            'success': False,
            'message': '未找到该币种'
        }), 404


@app.route('/api/status')
def api_status():
    """系统状态 - 增强监控"""
    try:
        with data_lock:
            uptime = (datetime.now() - system_status['start_time']).total_seconds()
            
            return jsonify({
                'success': True,
                'status': {
                    'is_scanning': is_scanning,
                    'last_update': last_update.isoformat() if last_update else None,
                    'coin_count': len(ranking_data),
                    'scan_error_count': scan_error_count,
                    'last_error': last_error,
                    'top_3': [
                        {
                            'symbol': c.get('symbol', 'UNKNOWN'),
                            'potential_score': c.get('potential_score', 0),
                            'change_24h': c.get('change_24h', 0)
                        }
                        for c in ranking_data[:3]
                    ] if ranking_data else [],
                    'system': {
                        'uptime_seconds': uptime,
                        'total_scans': system_status['total_scans'],
                        'successful_scans': system_status['successful_scans'],
                        'failed_scans': system_status['failed_scans'],
                        'success_rate': f"{system_status['successful_scans']/max(1, system_status['total_scans'])*100:.1f}%",
                        'last_scan_duration': system_status['last_scan_duration']
                    }
                }
            })
    except Exception as e:
        logger.error(f"获取状态失败: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/health')
def api_health():
    """健康检查接口"""
    try:
        with data_lock:
            is_healthy = (
                engine is not None and
                (last_update is None or (datetime.now() - last_update).total_seconds() < 1800) and
                scan_error_count < 10
            )
            
            return jsonify({
                'healthy': is_healthy,
                'timestamp': datetime.now().isoformat(),
                'details': {
                    'engine_initialized': engine is not None,
                    'data_fresh': last_update is not None and (datetime.now() - last_update).total_seconds() < 1800,
                    'error_count': scan_error_count
                }
            }), 200 if is_healthy else 503
            
    except Exception as e:
        return jsonify({
            'healthy': False,
            'error': str(e)
        }), 500


def main():
    """启动应用"""
    # 读取配置
    with open('config/config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    # 获取配置
    host = config.get('dashboard', {}).get('host', '0.0.0.0')
    port = config.get('dashboard', {}).get('port', 8080)
    scan_interval = config.get('monitoring', {}).get('update_interval', 300)
    
    logger.info("=" * 80)
    logger.info("🌟 币安现货排行榜系统")
    logger.info("=" * 80)
    logger.info(f"📡 Web服务: http://{host}:{port}")
    logger.info(f"⏱️  扫描间隔: {scan_interval}秒")
    logger.info(f"🔄 自动更新: 启用")
    logger.info("=" * 80)
    
    # 启动后台扫描线程
    scan_thread = threading.Thread(
        target=background_scan_loop,
        args=('config/config.yaml', scan_interval),
        daemon=True
    )
    scan_thread.start()
    
    # 等待初始数据
    logger.info("⏳ 等待初始数据加载...")
    time.sleep(10)
    
    # 启动Flask服务
    logger.info("🚀 启动Web服务器...")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == '__main__':
    main()

