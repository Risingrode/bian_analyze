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

import json
import random
import threading
import time
import logging
import traceback
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

import yaml
from flask import Flask, render_template, jsonify, Response, stream_with_context

from binance_client import BinanceDataCollector
from spot_ranking_engine import SpotRankingEngine
# 尝试导入优化版引擎
try:
    from spot_ranking_engine_optimized import OptimizedSpotRankingEngine
    OPTIMIZED_ENGINE_AVAILABLE = True
except ImportError:
    OPTIMIZED_ENGINE_AVAILABLE = False
from light_alerts import LightAlertEngine


# Flask应用
app = Flask(__name__, template_folder="../templates", static_folder="../static")

# 全局变量
engine = None
light_alert_engine = LightAlertEngine()
ranking_data = []
ranking_data_by_category = {'spot': [], 'futures': [], 'innovation': []}  # 分类数据
announcements = []  # 币安公告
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

SSE_REFRESH_INTERVAL = 2.0  # seconds
ALERT_WINDOW_SECONDS = 300  # seconds

recent_alert_events = deque(maxlen=500)
recent_alert_tokens: Dict[str, datetime] = {}

DEFAULT_ALERT_RULES = [
    {'id': '1', 'name': 'RSI超买预警', 'condition': 'RSI > 70', 'enabled': True},
    {'id': '2', 'name': 'RSI超卖提醒', 'condition': 'RSI < 30', 'enabled': True},
    {'id': '3', 'name': '价格突破', 'condition': '突破阻力位', 'enabled': False},
    {'id': '4', 'name': '成交量异常', 'condition': '成交量 > 3倍均值', 'enabled': True},
    {'id': '5', 'name': '高潜力机会', 'condition': '潜力 ≥ 75 且 风险 ≤ 35', 'enabled': True},
]


CATEGORY_CONFIG = {
    'all': {'ttl': 3.0, 'concurrency': 1},
    'spot': {'ttl': 5.0, 'concurrency': 2},
    'futures': {'ttl': 15.0, 'concurrency': 1},
    'innovation': {'ttl': 30.0, 'concurrency': 1}
}


class CategoryCall:
    def __init__(self):
        self.event = threading.Event()
        self.result = None
        self.error: Optional[Exception] = None


class CategorySingleFlight:
    def __init__(self):
        self.lock = threading.Lock()
        self.calls: Dict[str, CategoryCall] = {}

    def do(self, key: str, fn: Callable) -> Any:
        with self.lock:
            if key in self.calls:
                call = self.calls[key]
                owner = False
            else:
                call = CategoryCall()
                self.calls[key] = call
                owner = True
        if owner:
            try:
                call.result = fn()
                return call.result
            except Exception as exc:
                call.error = exc
                raise
            finally:
                call.event.set()
                with self.lock:
                    self.calls.pop(key, None)
        call.event.wait()
        if call.error:
            raise call.error
        return call.result


@dataclass
class CategoryState:
    ttl: float
    concurrency: int
    semaphore: threading.Semaphore = field(init=False)
    singleflight: CategorySingleFlight = field(init=False)
    lock: threading.Lock = field(default_factory=threading.Lock)
    data: Optional[List[Dict]] = None
    last_updated: float = 0.0
    hits: int = 0
    misses: int = 0
    throttle_count: int = 0
    is_throttled: bool = False

    def __post_init__(self):
        self.semaphore = threading.Semaphore(self.concurrency)
        self.singleflight = CategorySingleFlight()

    def get_cached(self) -> Tuple[Optional[List[Dict]], bool]:
        now = time.time()
        with self.lock:
            if self.data is not None and (now - self.last_updated) < self.ttl:
                self.hits += 1
                return self.data, True
        return None, False

    def update_cache(self, new_data: List[Dict]):
        with self.lock:
            self.data = new_data
            self.last_updated = time.time()
            self.misses += 1
            self.is_throttled = False

    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def metadata(self, from_cache: bool) -> Dict:
        now = time.time()
        age = round(now - self.last_updated, 2) if self.last_updated else None
        return {
            'ttl_seconds': self.ttl,
            'cache_age_seconds': age,
            'hit_rate': round(self.hit_rate(), 4),
            'from_cache': from_cache,
            'is_throttled': self.is_throttled,
            'throttle_count': self.throttle_count,
            'last_refresh': datetime.utcfromtimestamp(self.last_updated).isoformat() if self.last_updated else None
        }


category_states: Dict[str, CategoryState] = {}


def _get_category_state(category: str) -> Optional[CategoryState]:
    cfg = CATEGORY_CONFIG.get(category)
    if not cfg:
        return None
    state = category_states.get(category)
    if not state:
        state = CategoryState(ttl=cfg['ttl'], concurrency=cfg['concurrency'])
        category_states[category] = state
    return state


def category_singleflight(func):
    def wrapper(category: str, *args, **kwargs):
        state = _get_category_state(category)
        if not state:
            return func(category, *args, **kwargs)

        def protected():
            if not state.semaphore.acquire(blocking=False):
                state.throttle_count += 1
                state.is_throttled = True
                raise RuntimeError("category concurrency limit reached")
            try:
                return func(category, *args, **kwargs)
            finally:
                state.semaphore.release()

        return state.singleflight.do(category, protected)

    return wrapper


def _snapshot_category_data(category: str) -> List[Dict]:
    with data_lock:
        if category == 'all':
            return [dict(coin) for coin in ranking_data]
        data = ranking_data_by_category.get(category, [])
        return [dict(coin) for coin in data]


@category_singleflight
def _compute_category_rows(category: str) -> List[Dict]:
    return _snapshot_category_data(category)


def _default_alert_rules() -> List[Dict]:
    return [rule.copy() for rule in DEFAULT_ALERT_RULES]


def _prune_alert_events(window_seconds: int = ALERT_WINDOW_SECONDS):
    cutoff = datetime.utcnow() - timedelta(seconds=window_seconds)
    while recent_alert_events and recent_alert_events[0][0] < cutoff:
        _, token = recent_alert_events.popleft()
        last_seen = recent_alert_tokens.get(token)
        if last_seen and last_seen < cutoff:
            recent_alert_tokens.pop(token, None)


def record_alert_events(alerts: List[Dict]):
    if not alerts:
        return
    now = datetime.utcnow()
    for alert in alerts:
        token = f"{alert.get('type')}|{alert.get('symbol')}|{alert.get('title')}"
        last_seen = recent_alert_tokens.get(token)
        if not last_seen or (now - last_seen).total_seconds() > 60:
            recent_alert_events.append((now, token))
            recent_alert_tokens[token] = now
    _prune_alert_events()


def count_recent_alerts(window_seconds: int = ALERT_WINDOW_SECONDS) -> int:
    _prune_alert_events(window_seconds)
    return len(recent_alert_events)


def _generate_alerts_snapshot(max_coins: int = 30) -> Tuple[List[Dict], Dict[str, int]]:
    alerts_list: List[Dict] = []
    alert_stats = {
        'critical': 0,
        'warning': 0,
        'info': 0,
        'opportunity': 0
    }

    with data_lock:
        coins = ranking_data[:max_coins]

    for coin in coins:
        # 紧急预警：RSI极度超买或超卖
        if coin.get('rsi', 50) > 80:
            alerts_list.append({
                'type': 'critical',
                'icon': '🚨',
                'symbol': coin['symbol'].replace('USDT', ''),
                'title': 'RSI严重超买警告',
                'message': f"RSI指标高达{coin.get('rsi', 0):.0f}，远超80超买线，存在回调风险",
                'price': f"{coin.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change': coin.get('change_24h', 0),
                'trigger_value': f"RSI: {coin.get('rsi', 0):.0f}",
                'time': '刚刚',
                'priority': 'high',
                'priority_text': '高'
            })
            alert_stats['critical'] += 1
        elif coin.get('rsi', 50) < 20:
            alerts_list.append({
                'type': 'opportunity',
                'icon': '✅',
                'symbol': coin['symbol'].replace('USDT', ''),
                'title': 'RSI极度超卖机会',
                'message': f"RSI指标低至{coin.get('rsi', 0):.0f}，远低于30超卖线，可能存在反弹机会",
                'price': f"{coin.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change': coin.get('change_24h', 0),
                'trigger_value': f"RSI: {coin.get('rsi', 0):.0f}",
                'time': '1分钟前',
                'priority': 'high',
                'priority_text': '高'
            })
            alert_stats['opportunity'] += 1

        # 警告：高风险币种
        if coin.get('risk_score', 0) > 80:
            alerts_list.append({
                'type': 'warning',
                'icon': '⚠️',
                'symbol': coin['symbol'].replace('USDT', ''),
                'title': '高风险警告',
                'message': f"风险评分{coin.get('risk_score', 0):.0f}分，波动率过大，建议谨慎操作",
                'price': f"{coin.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change': coin.get('change_24h', 0),
                'trigger_value': f"风险: {coin.get('risk_score', 0):.0f}/100",
                'time': '3分钟前',
                'priority': 'medium',
                'priority_text': '中'
            })
            alert_stats['warning'] += 1

        # 机会：高潜力低风险
        if coin.get('potential_score', 0) >= 75 and coin.get('risk_score', 0) <= 35:
            alerts_list.append({
                'type': 'opportunity',
                'icon': '💎',
                'symbol': coin['symbol'].replace('USDT', ''),
                'title': '优质投资机会',
                'message': f"潜力评分{coin.get('potential_score', 0):.0f}分，风险评分仅{coin.get('risk_score', 0):.0f}分，高潜力低风险组合",
                'price': f"{coin.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change': coin.get('change_24h', 0),
                'trigger_value': f"潜力: {coin.get('potential_score', 0):.0f}",
                'time': '5分钟前',
                'priority': 'high',
                'priority_text': '高'
            })
            alert_stats['opportunity'] += 1

        # 信息：强势突破
        if coin.get('change_24h', 0) > 15 and '上涨' in coin.get('trend', ''):
            alerts_list.append({
                'type': 'info',
                'icon': '📈',
                'symbol': coin['symbol'].replace('USDT', ''),
                'title': '强势上涨信号',
                'message': f"24小时涨幅{coin.get('change_24h', 0):.2f}%，趋势{coin.get('trend', '未知')}，动量强劲",
                'price': f"{coin.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change': coin.get('change_24h', 0),
                'trigger_value': None,
                'time': '10分钟前',
                'priority': 'low',
                'priority_text': '低'
            })
            alert_stats['info'] += 1

    return alerts_list, alert_stats


def _get_rate_limit_metrics() -> Dict[str, float]:
    metrics = {
        'ws_subscriptions': 0,
        'rest_calls_per_minute': 0,
        'cache_hit_rate': 0.0,
        'used_weight_1s': 0,
        'used_weight_1m': 0,
        'recent_alert_count': count_recent_alerts()
    }

    if engine and getattr(engine, 'client', None) and hasattr(engine.client, 'get_rate_metrics'):
        rate_metrics = engine.client.get_rate_metrics()
        metrics['ws_subscriptions'] = rate_metrics.get('ws_subscriptions', 0)
        metrics['rest_calls_per_minute'] = rate_metrics.get('rest_calls_last_minute', 0)
        metrics['used_weight_1s'] = rate_metrics.get('used_weight_1s', 0)
        metrics['used_weight_1m'] = rate_metrics.get('used_weight_1m', 0)

    if engine and hasattr(engine, 'stats'):
        hits = engine.stats.get('cache_hits', 0)
        misses = engine.stats.get('cache_misses', 0)
        total = hits + misses
        if total > 0:
            metrics['cache_hit_rate'] = round(hits / total, 4)

    return metrics


def _build_progress_payload(include_alerts: bool = False) -> Dict:
    metrics = _get_rate_limit_metrics()
    progress = {}
    try:
        if engine and hasattr(engine, 'get_progress'):
            progress = engine.get_progress()
        else:
            with data_lock:
                progress = {
                    'status': 'scanning' if is_scanning else 'idle',
                    'total': len(ranking_data),
                    'completed': len(ranking_data),
                    'failed': 0,
                    'percentage': 100 if not is_scanning else 0,
                    'current': ranking_data[0].get('symbol') if ranking_data else None,
                    'eta_seconds': 0
                }
    except Exception as exc:
        logger.error(f"构建进度信息失败: {exc}")
        progress = {
            'status': 'idle',
            'percentage': 0,
            'total': 0,
            'completed': 0,
            'failed': 0,
            'eta_seconds': 0
        }

    progress.setdefault('status', 'idle')
    progress['metrics'] = metrics
    progress['recent_alerts'] = metrics['recent_alert_count']

    if include_alerts:
        alerts_list, alert_stats = _generate_alerts_snapshot()
        record_alert_events(alerts_list)
        progress['alerts'] = {
            'count': len(alerts_list),
            'stats': alert_stats
        }

    return progress


def _build_stats_snapshot() -> Dict:
    with data_lock:
        coins_tracked = len(ranking_data)

    stats = {
        'system': {
            'uptime_seconds': (datetime.now() - system_status['start_time']).total_seconds(),
            'total_scans': system_status['total_scans'],
            'successful_scans': system_status['successful_scans'],
            'failed_scans': system_status['failed_scans'],
            'last_scan_duration': system_status['last_scan_duration'],
            'coins_tracked': coins_tracked
        },
        'engine': {
            'type': 'optimized' if hasattr(engine, 'scan_and_rank_concurrent') else 'standard'
        }
    }

    if engine and hasattr(engine, 'stats'):
        engine_stats = engine.stats.copy()
        total_cache_access = engine_stats.get('cache_hits', 0) + engine_stats.get('cache_misses', 0)
        if total_cache_access > 0:
            engine_stats['cache_hit_rate'] = round(
                (engine_stats.get('cache_hits', 0) / total_cache_access) * 100, 2
            )
        else:
            engine_stats['cache_hit_rate'] = 0
        stats['engine'].update(engine_stats)

    metrics = _get_rate_limit_metrics()
    stats['engine']['metrics'] = metrics
    stats['system']['recent_alerts'] = metrics['recent_alert_count']

    return stats


def _json_default(obj):
    if isinstance(obj, (datetime,)):
        return obj.isoformat()
    return str(obj)


@app.route('/api/alerts')
def api_alerts():
    """轻量告警API - 基于 recommendation / risk_score / confidence 的实时评估"""
    try:
        with data_lock:
            rows = list(ranking_data)
        payload = light_alert_engine.evaluate_batch(rows)
        return jsonify(payload)
    except Exception as e:
        logger.error(f"生成告警失败: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


def background_scan_loop(config_path: str, scan_interval: int = 300):
    """
    后台扫描循环 - 支持分类和渐进式加载
    增强了错误处理和恢复机制
    """
    global engine, ranking_data, ranking_data_by_category, announcements, last_update, is_scanning, scan_error_count, last_error, system_status
    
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
        
        # 优先使用优化版引擎
        if OPTIMIZED_ENGINE_AVAILABLE:
            engine = OptimizedSpotRankingEngine(collector, max_workers=10)
            logger.info("🚀 使用优化版引擎（并发处理 + 智能缓存）")
        else:
            engine = SpotRankingEngine(collector)
            logger.info("📊 使用标准引擎")
        
        logger.info("=" * 80)
        logger.info("🚀 现货排行榜引擎启动成功")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ 引擎初始化失败: {e}", exc_info=True)
        return
    
    consecutive_errors = 0
    max_consecutive_errors = 5
    is_first_scan = True  # 首次扫描标志
    
    while True:
        scan_start_time = time.time()
        
        try:
            with data_lock:
                is_scanning = True
                system_status['total_scans'] += 1
            
            logger.info(f"\n{'=' * 80}")
            logger.info(f"⏰ 开始扫描 #{system_status['total_scans']} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            if is_first_scan:
                logger.info("🎯 首次启动 - 将分批加载数据")
            logger.info(f"{'=' * 80}\n")
            
            # 获取币安公告
            try:
                logger.info("📢 获取币安公告...")
                announcements_data = engine.client.get_binance_announcements(limit=10)
                with data_lock:
                    announcements = announcements_data
                logger.info(f"✓ 获取到 {len(announcements_data)} 条公告")
            except Exception as e:
                logger.warning(f"获取公告失败: {e}")
            
            # 新策略：使用分类扫描方法
            if is_first_scan:
                # 首次：快速扫描现货前20个
                logger.info("⚡ 快速扫描现货前20个币种...")
                # 如果是优化版引擎，使用并发方法
                if hasattr(engine, 'scan_and_rank_concurrent'):
                    quick_results = engine.scan_and_rank_concurrent(top_n=20)
                else:
                    quick_results = engine.scan_and_rank(top_n=20)
                
                if quick_results and isinstance(quick_results, list):
                    with data_lock:
                        ranking_data = quick_results
                        # 标记为现货分类
                        for coin in ranking_data:
                            if 'category' not in coin:
                                coin['category'] = 'SPOT'
                        last_update = datetime.now()
                    logger.info(f"✅ 快速加载完成！已显示 {len(quick_results)} 个币种")
                
                # 然后使用分类扫描
                logger.info("📊 开始分类扫描...")
                category_results = engine.scan_and_rank_by_category(limit_per_category=30)
                
                with data_lock:
                    ranking_data_by_category = category_results
                    # 合并所有分类
                    all_coins = []
                    all_coins.extend(category_results.get('spot', []))
                    all_coins.extend(category_results.get('futures', []))
                    all_coins.extend(category_results.get('innovation', []))
                    ranking_data = all_coins
                    last_update = datetime.now()
                
                results = all_coins
                is_first_scan = False
            else:
                # 正常扫描：使用优化的并发扫描
                if hasattr(engine, 'scan_and_rank_concurrent'):
                    logger.info("📊 开始并发扫描...")
                    all_results = engine.scan_and_rank_concurrent(top_n=50)
                    # 为了兼容性，构造分类结果
                    category_results = {
                        'spot': all_results,
                        'futures': [],
                        'innovation': []
                    }
                else:
                    # 标准扫描：分类扫描
                    logger.info("📊 开始分类扫描...")
                    category_results = engine.scan_and_rank_by_category(limit_per_category=30)
                
                with data_lock:
                    ranking_data_by_category = category_results
                    # 合并所有分类
                    all_coins = []
                    all_coins.extend(category_results.get('spot', []))
                    all_coins.extend(category_results.get('futures', []))
                    all_coins.extend(category_results.get('innovation', []))
                    ranking_data = all_coins
                
                results = all_coins
            
            # 排序
            if results:
                results.sort(key=lambda x: x.get('potential_score', 0), reverse=True)
            
            # 验证结果（空列表也是有效的）
            if not isinstance(results, list):
                raise ValueError("扫描结果无效：结果不是列表类型")
            
            if len(results) == 0:
                logger.warning("⚠️ 扫描结果为空，可能所有币种分析都失败了")
            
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
    """重定向到仪表盘"""
    from flask import redirect
    return redirect('/dashboard')


@app.route('/dashboard')
def dashboard():
    """仪表盘页面"""
    try:
        # 读取配置
        try:
            with open('config/config.yaml', 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            title = config.get('dashboard', {}).get('title', '币安现货排行榜')
        except Exception as e:
            logger.warning(f"读取配置失败: {e}")
            title = '币安现货排行榜'
        
        # 获取币安公告
        announcements = []
        try:
            if engine and engine.client:
                announcements = engine.client.get_binance_announcements(limit=5)
                logger.debug(f"获取到 {len(announcements)} 条公告")
        except Exception as e:
            logger.warning(f"获取公告失败: {e}")
        
        with data_lock:
            # 统计数据
            stats = {
                'total_coins': len(ranking_data),
                'new_coins_24h': 0,  # TODO: 实现新增币种统计
                'high_potential': len([c for c in ranking_data if c.get('potential_score', 0) >= 70]),
                'high_risk': len([c for c in ranking_data if c.get('risk_score', 0) >= 70]),
                'total_volume': f"{sum(c.get('volume_24h', 0) for c in ranking_data) / 1_000_000_000:.2f}B",
                'volume_change_24h': 0  # TODO: 实现成交量变化统计
            }
            
            # Top涨幅榜
            top_gainers = sorted(ranking_data[:50], key=lambda x: x.get('change_24h', 0), reverse=True)[:10]
            top_gainers = [{
                'symbol': c['symbol'].replace('USDT', ''),
                'price': f"{c.get('price', 0):.8f}".rstrip('0').rstrip('.'),
                'change_24h': c.get('change_24h', 0),
                'potential_score': c.get('potential_score', 0)
            } for c in top_gainers]
            
            # 最佳机会
            opportunities = [
                {
                    'symbol': c['symbol'].replace('USDT', ''),
                    'score': c.get('potential_score', 0),
                    'reason': f"潜力{c.get('potential_score', 0):.0f}分，风险{c.get('risk_score', 0):.0f}分，{c.get('trend', '未知')}",
                    'tags': c.get('signals', [])[:3]
                }
                for c in ranking_data[:5] if c.get('potential_score', 0) >= 70
            ]
            
            # 市场情绪
            bullish_count = len([c for c in ranking_data if c.get('change_24h', 0) > 0])
            total = len(ranking_data) or 1
            sentiment_score = int((bullish_count / total) * 100)
            
            sentiment = {
                'score': sentiment_score,
                'label': '极度贪婪' if sentiment_score > 75 else '贪婪' if sentiment_score > 60 else '中性' if sentiment_score > 40 else '恐惧' if sentiment_score > 25 else '极度恐惧',
                'color': 'linear-gradient(90deg, #ff1744, #ffd600, #00c853)',
                'bullish': int((bullish_count / total) * 100),
                'neutral': 0,
                'bearish': 100 - int((bullish_count / total) * 100)
            }
            
            # 趋势数据（模拟）
            import random
            trend_data = {
                'labels': [f"{i}h" for i in range(24)],
                'potential': [55 + random.randint(-5, 5) for _ in range(24)],
                'risk': [45 + random.randint(-5, 5) for _ in range(24)]
            }
            
            # 分布数据
            distribution_data = {
                'values': [stats['high_potential'], len([c for c in ranking_data if 50 <= c.get('potential_score', 0) < 70]), len([c for c in ranking_data if c.get('potential_score', 0) < 50])]
            }
            
            # 实时动态
            activities = [
                {'icon': '🚀', 'text': f"{top_gainers[0]['symbol']} 涨幅达 {top_gainers[0]['change_24h']:.2f}%", 'time': '刚刚', 'type': 'success'} if top_gainers else {'icon': '📊', 'text': '等待数据更新', 'time': '刚刚', 'type': 'info'},
                {'icon': '⚠️', 'text': f"发现 {stats['high_risk']} 个高风险币种", 'time': '5分钟前', 'type': 'warning'},
                {'icon': '💡', 'text': f"新增 {len(opportunities)} 个投资机会", 'time': '10分钟前', 'type': 'info'},
            ]
            
            update_time = last_update.strftime('%Y-%m-%d %H:%M:%S') if last_update else '未更新'
            scanning = is_scanning
        
        # 获取公告数据
        with data_lock:
            announcements_data = announcements if announcements else []
        
        return render_template(
            'dashboard.html',
            title=title,
            stats=stats,
            top_gainers=top_gainers,
            opportunities=opportunities,
            sentiment=sentiment,
            trend_data=trend_data,
            distribution_data=distribution_data,
            activities=activities,
            announcements=announcements_data,  # 添加公告数据
            update_time=update_time,
            is_scanning=scanning
        )
    
    except Exception as e:
        logger.error(f"渲染仪表盘失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/ranking')
def ranking():
    """排行榜页面 - 增强错误处理"""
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
            
            # 计算平均值
            avg_potential = sum(c.get('potential_score', 0) for c in ranking_data) / max(len(ranking_data), 1)
            avg_risk = sum(c.get('risk_score', 0) for c in ranking_data) / max(len(ranking_data), 1)
        
        return render_template(
            'ranking_new.html',
            title=title,
            coins=formatted_data,
            update_time=update_time,
            is_scanning=scanning,
            total_count=total,
            avg_potential=avg_potential,
            avg_risk=avg_risk
        )
    
    except Exception as e:
        logger.error(f"渲染排行榜失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/coin/<symbol>')
def coin_detail(symbol):
    """币种详情页面"""
    try:
        with data_lock:
            # 查找币种
            coin_data = None
            for coin in ranking_data:
                if coin['symbol'].replace('USDT', '') == symbol or coin['symbol'] == symbol:
                    coin_data = coin
                    break
            
            if not coin_data:
                return f"币种 {symbol} 未找到", 404
            
            # 格式化数据
            price = coin_data.get('price', 0)
            if price > 1:
                price_display = f"{price:.4f}".rstrip('0').rstrip('.')
            elif price > 0.01:
                price_display = f"{price:.6f}".rstrip('0').rstrip('.')
            elif price > 0:
                price_display = f"{price:.8f}".rstrip('0').rstrip('.')
            else:
                price_display = 'N/A'
            
            formatted_coin = {
                'symbol': coin_data['symbol'].replace('USDT', ''),
                'price': price_display,
                'price_raw': price,
                'change_24h': coin_data.get('change_24h', 0),
                'volume_24h': f"{coin_data.get('volume_24h', 0) / 1_000_000:.2f}M",
                'potential_score': coin_data.get('potential_score', 0),
                'risk_score': coin_data.get('risk_score', 0),
                'trend': coin_data.get('trend', '未知'),
                'momentum': coin_data.get('momentum', '中'),
                'rsi': coin_data.get('rsi', 50),
                'macd_signal': coin_data.get('macd_signal', '中性'),
                'ma_position': coin_data.get('ma_position', ''),
                'signals': coin_data.get('signals', []),
                'recommendation': coin_data.get('recommendation', '观望'),
                'support': f"{coin_data.get('support', 0):.8f}".rstrip('0').rstrip('.'),
                'support_raw': coin_data.get('support', 0),
                'resistance': f"{coin_data.get('resistance', 0):.8f}".rstrip('0').rstrip('.'),
                'resistance_raw': coin_data.get('resistance', 0),
                'rank': next((i for i, c in enumerate(ranking_data, 1) if c['symbol'] == coin_data['symbol']), 0)
            }
        
        return render_template('coin_detail.html', coin=formatted_coin)
    
    except Exception as e:
        logger.error(f"渲染币种详情失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/market')
def market_analysis():
    """市场分析页面"""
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
            total = len(ranking_data) or 1
            
            # 市场统计（处理空数据情况）
            if not ranking_data:
                market_stats = {
                    'bullish_count': 0,
                    'neutral_count': 0,
                    'bearish_count': 0,
                    'bullish_percent': 0.0,
                    'neutral_percent': 0.0,
                    'bearish_percent': 0.0,
                    'sentiment_score': 50,
                    'sentiment_label': '中性'
                }
                top_coins = []
                distribution_data = {'values': [0, 0, 0, 0, 0]}
                volume_data = {'labels': [], 'values': []}
                potential_data = {'values': [0, 0, 0]}
                risk_data = {'values': [0, 0, 0]}
                correlation_coins = []
                correlation_matrix = []
                trend_stats = {
                    'strong_up': 0,
                    'slight_up': 0,
                    'neutral': 0,
                    'slight_down': 0,
                    'strong_down': 0
                }
            else:
                # 市场统计
                market_stats = {
                    'bullish_count': len([c for c in ranking_data if c.get('change_24h', 0) > 2]),
                    'neutral_count': len([c for c in ranking_data if -2 <= c.get('change_24h', 0) <= 2]),
                    'bearish_count': len([c for c in ranking_data if c.get('change_24h', 0) < -2]),
                    'bullish_percent': (len([c for c in ranking_data if c.get('change_24h', 0) > 2]) / total) * 100,
                    'neutral_percent': (len([c for c in ranking_data if -2 <= c.get('change_24h', 0) <= 2]) / total) * 100,
                    'bearish_percent': (len([c for c in ranking_data if c.get('change_24h', 0) < -2]) / total) * 100,
                    'sentiment_score': int((len([c for c in ranking_data if c.get('change_24h', 0) > 0]) / total) * 100),
                    'sentiment_label': '贪婪' if len([c for c in ranking_data if c.get('change_24h', 0) > 0]) / total > 0.6 else '中性'
                }
                
                # Top币种（用于热图）
                top_coins = ranking_data[:30]
                
                # 涨跌分布
                distribution_data = {
                    'values': [
                        len([c for c in ranking_data if c.get('change_24h', 0) < -5]),
                        len([c for c in ranking_data if -5 <= c.get('change_24h', 0) < -2]),
                        len([c for c in ranking_data if -2 <= c.get('change_24h', 0) <= 2]),
                        len([c for c in ranking_data if 2 < c.get('change_24h', 0) <= 5]),
                        len([c for c in ranking_data if c.get('change_24h', 0) > 5])
                    ]
                }
                
                # 成交量TOP10
                top_volume = sorted(ranking_data[:50], key=lambda x: x.get('volume_24h', 0), reverse=True)[:10]
                volume_data = {
                    'labels': [c['symbol'].replace('USDT', '') for c in top_volume] if top_volume else [],
                    'values': [c.get('volume_24h', 0) / 1_000_000 for c in top_volume] if top_volume else []
                }
                
                # 潜力分析
                potential_data = {
                    'values': [
                        len([c for c in ranking_data if c.get('potential_score', 0) >= 70]),
                        len([c for c in ranking_data if 50 <= c.get('potential_score', 0) < 70]),
                        len([c for c in ranking_data if c.get('potential_score', 0) < 50])
                    ]
                }
                
                # 风险分析
                risk_data = {
                    'values': [
                        len([c for c in ranking_data if c.get('risk_score', 0) <= 40]),
                        len([c for c in ranking_data if 40 < c.get('risk_score', 0) <= 60]),
                        len([c for c in ranking_data if c.get('risk_score', 0) > 60])
                    ]
                }
                
                # 相关性矩阵（模拟）
                import random
                correlation_coins = [c['symbol'].replace('USDT', '') for c in ranking_data[:10]]
                matrix_size = len(correlation_coins) if correlation_coins else 10
                correlation_matrix = [[random.uniform(-1, 1) for _ in range(matrix_size)] for _ in range(matrix_size)]
                for i in range(matrix_size):
                    correlation_matrix[i][i] = 1.0
                
                # 趋势统计
                trend_stats = {
                    'strong_up': len([c for c in ranking_data if '强势上涨' in c.get('trend', '')]),
                    'slight_up': len([c for c in ranking_data if '温和上涨' in c.get('trend', '')]),
                    'neutral': len([c for c in ranking_data if '震荡' in c.get('trend', '')]),
                    'slight_down': len([c for c in ranking_data if '温和下跌' in c.get('trend', '')]),
                    'strong_down': len([c for c in ranking_data if '强势下跌' in c.get('trend', '')])
                }
            
            update_time = last_update.strftime('%Y-%m-%d %H:%M:%S') if last_update else '未更新'
            scanning = is_scanning
        
        return render_template(
            'market_analysis.html',
            title=title,
            market_stats=market_stats,
            top_coins=top_coins,
            distribution_data=distribution_data,
            volume_data=volume_data,
            potential_data=potential_data,
            risk_data=risk_data,
            correlation_coins=correlation_coins,
            correlation_matrix=correlation_matrix,
            trend_stats=trend_stats,
            update_time=update_time,
            is_scanning=scanning
        )
    
    except Exception as e:
        logger.error(f"渲染市场分析失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/alerts')
def alerts():
    """智能预警页面"""
    try:
        # 读取配置
        try:
            with open('config/config.yaml', 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            title = config.get('dashboard', {}).get('title', '币安现货排行榜')
        except Exception as e:
            logger.warning(f"读取配置失败: {e}")
            title = '币安现货排行榜'
        alerts_list, alert_stats = _generate_alerts_snapshot()
        record_alert_events(alerts_list)
        alert_rules = _default_alert_rules()

        # 预警历史（示例数据保持不变）
        alert_history = []
        with data_lock:
            sample_symbols = [c['symbol'].replace('USDT', '') for c in ranking_data[:20]]
            update_time = last_update.strftime('%Y-%m-%d %H:%M:%S') if last_update else '未更新'
            scanning = is_scanning

        import random
        for i in range(50):
            minutes_ago = random.randint(0, 1440)
            time_str = f"{minutes_ago}分钟前" if minutes_ago < 60 else f"{minutes_ago//60}小时前"
            alert_history.append({
                'time': time_str,
                'symbol': random.choice(sample_symbols) if sample_symbols else 'N/A',
                'title': random.choice(['RSI超买警告', 'RSI超卖机会', '强势上涨', '高潜力机会']),
                'type': random.choice(['critical', 'warning', 'info', 'opportunity'])
            })
        
        return render_template(
            'alerts.html',
            title=title,
            alerts=alerts_list[:20],  # 显示前20条
            alert_stats=alert_stats,
            alert_rules=alert_rules,
            alert_history=alert_history,
            update_time=update_time,
            is_scanning=scanning
        )
    
    except Exception as e:
        logger.error(f"渲染预警页面失败: {e}", exc_info=True)
        return f"系统错误: {str(e)}", 500


@app.route('/progress')
def progress_page():
    """扫描进度监控页面"""
    return render_template('scan_progress.html')


@app.route('/settings')
def settings():
    """设置页面"""
    try:
        # 读取配置
        try:
            with open('config/config.yaml', 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            title = config.get('dashboard', {}).get('title', '币安现货排行榜')
        except Exception as e:
            logger.warning(f"读取配置失败: {e}")
            title = '币安现货排行榜'
            config = {}
        
        # 系统配置
        system_config = {
            'title': title,
            'api_key': config.get('binance', {}).get('api_key', ''),
            'top_n': config.get('monitoring', {}).get('top_n_by_volume', 200),
            'scan_interval': config.get('monitoring', {}).get('update_interval', 300)
        }
        
        # 系统统计
        with data_lock:
            uptime_seconds = (datetime.now() - system_status['start_time']).total_seconds()
            hours = int(uptime_seconds // 3600)
            minutes = int((uptime_seconds % 3600) // 60)
            
            system_stats = {
                'uptime': f"{hours}小时{minutes}分钟",
                'total_scans': system_status['total_scans'],
                'success_rate': f"{system_status['successful_scans']/max(1, system_status['total_scans'])*100:.1f}%",
                'scanning': is_scanning
            }
        
        return render_template(
            'settings.html',
            title=title,
            config=system_config,
            system_stats=system_stats,
            is_scanning=is_scanning
        )
    
    except Exception as e:
        logger.error(f"渲染设置页面失败: {e}", exc_info=True)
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


@app.route('/api/announcements')
def api_announcements():
    """获取币安公告"""
    try:
        with data_lock:
            return jsonify({
                'success': True,
                'announcements': announcements,
                'count': len(announcements)
            })
    except Exception as e:
        logger.error(f"获取公告失败: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/category/<category>')
def api_category(category: str):
    """获取指定分类的币种数据（含分类级限流与缓存）"""
    normalized = category.lower()
    if normalized not in CATEGORY_CONFIG:
        return jsonify({'success': False, 'message': f'未知分类: {category}'}), 404

    state = _get_category_state(normalized)
    if not state:
        return jsonify({'success': False, 'message': 'category state unavailable'}), 500

    data, from_cache = state.get_cached()
    try:
        if data is None:
            data = _compute_category_rows(normalized)
            state.update_cache(data)

        metadata = state.metadata(from_cache)
        return jsonify({
            'success': True,
            'category': normalized,
            'data': data,
            'count': len(data),
            'category_metrics': metadata
        })
    except RuntimeError as exc:
        return jsonify({
            'success': False,
            'error': str(exc),
            'throttle': True,
            'retry_after': 2
        }), 429
    except Exception as e:
        logger.error(f"获取分类数据失败: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/progress')
def api_progress():
    """API接口 - 返回扫描进度（实时）"""
    global engine
    
    try:
        progress = _build_progress_payload()
        return jsonify({
            'success': True,
            'progress': progress
        })
    except Exception as e:
        logger.error(f"获取进度失败: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/progress/stream')
def progress_stream():
    """
    Server-Sent Events 推送实时扫描进度。
    ⚠️ 请勿在 Flask 内置开发服务器上用于高并发，生产推荐 gevent/gthread 或 Uvicorn Worker。
    """

    def event_stream():
        while True:
            payload = {
                'progress': _build_progress_payload(include_alerts=True),
                'stats': _build_stats_snapshot()
            }
            yield f"data: {json.dumps(payload, default=_json_default, ensure_ascii=False)}\n\n"
            time.sleep(SSE_REFRESH_INTERVAL)

    return Response(stream_with_context(event_stream()), mimetype='text/event-stream')


@app.route('/api/stats')
def api_stats():
    """API接口 - 返回性能统计"""
    global engine, system_status
    
    try:
        stats = _build_stats_snapshot()
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        logger.error(f"获取统计失败: {e}")
        return jsonify({
            'success': False,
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
    logger.info(f"⚡ 渐进式加载: 启用（先加载50个币种，边加载边显示）")
    logger.info("=" * 80)
    
    # 启动后台扫描线程
    scan_thread = threading.Thread(
        target=background_scan_loop,
        args=('config/config.yaml', scan_interval),
        daemon=True
    )
    scan_thread.start()
    
    # 快速等待，让引擎初始化完成
    logger.info("⏳ 初始化引擎（1秒）...")
    time.sleep(1)
    
    # 启动Flask服务（数据将在后台加载，边加载边显示）
    logger.info("🚀 启动Web服务器...")
    logger.info("💡 系统已就绪！数据正在后台加载，请访问页面查看")
    logger.info("💡 前50个币种将在几秒内显示，完整数据稍后加载")
    logger.info("=" * 80)
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == '__main__':
    main()
