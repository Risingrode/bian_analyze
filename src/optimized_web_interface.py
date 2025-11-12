"""
优化的Web界面
集成所有性能优化，提供极速的用户体验
"""

import asyncio
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from flask import Flask, render_template, jsonify, Response, request, g
from flask_caching import Cache
import redis
from concurrent.futures import ThreadPoolExecutor
import threading
import hashlib
import gzip
import pickle
from functools import wraps

# 导入优化组件
from optimized_spot_ranking_engine import UltraFastSpotRankingEngine
from enhanced_error_handler import EnhancedErrorHandler, SmartRetryDecorator, ErrorCategory
from performance_monitor import PerformanceMonitor, create_system_metrics_collector
from memory_optimizer import MemoryOptimizer
from optimized_database import OptimizedDatabaseManager


class OptimizedWebInterface:
    """优化的Web界面"""
    
    def __init__(self):
        self.app = Flask(__name__, template_folder="../templates", static_folder="../static")
        self.logger = logging.getLogger(__name__)
        
        # 配置优化
        self._configure_app()
        
        # 组件初始化
        self.ranking_engine = None
        self.error_handler = EnhancedErrorHandler()
        self.performance_monitor = PerformanceMonitor(collection_interval=5)
        self.memory_optimizer = MemoryOptimizer(max_memory_mb=1024)
        self.database_manager = OptimizedDatabaseManager("data/web_cache.db", max_connections=20)
        
        # 缓存配置
        self.cache = Cache(self.app, config={
            'CACHE_TYPE': 'redis',
            'CACHE_REDIS_URL': 'redis://localhost:6379/1',
            'CACHE_DEFAULT_TIMEOUT': 300,
            'CACHE_KEY_PREFIX': 'ranking_web_'
        })
        
        # 线程池
        self.executor = ThreadPoolExecutor(max_workers=8)
        
        # 实时数据缓存
        self.real_time_cache = {}
        self.cache_lock = threading.Lock()
        
        # 性能统计
        self.request_stats = {
            'total_requests': 0,
            'avg_response_time': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'active_connections': 0
        }
        
        # 初始化组件
        self._initialize_components()
        
        # 注册路由
        self._register_routes()
        
        # 启动后台任务
        self._start_background_tasks()
        
        self.logger.info("✓ 优化的Web界面初始化完成")
    
    def _configure_app(self):
        """配置Flask应用"""
        # 性能优化配置
        self.app.config['JSONIFY_PRETTYPRINT_REGULAR'] = False  # 禁用JSON美化
        self.app.config['JSON_SORT_KEYS'] = False  # 禁用JSON排序
        self.app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 86400  # 静态文件缓存1天
        
        # 压缩配置
        self.app.config['COMPRESS_ALGORITHM'] = 'gzip'
        self.app.config['COMPRESS_LEVEL'] = 6
        self.app.config['COMPRESS_MIN_SIZE'] = 500
        
        # JSON编码优化
        self.app.json_encoder = self._create_optimized_json_encoder()
    
    def _create_optimized_json_encoder(self):
        """创建优化的JSON编码器"""
        from flask.json import JSONEncoder
        
        class OptimizedJSONEncoder(JSONEncoder):
            def default(self, obj):
                if isinstance(obj, datetime):
                    return obj.isoformat()
                elif isinstance(obj, timedelta):
                    return obj.total_seconds()
                elif hasattr(obj, 'to_dict'):
                    return obj.to_dict()
                return super().default(obj)
        
        return OptimizedJSONEncoder
    
    def _initialize_components(self):
        """初始化各个组件"""
        try:
            # 初始化排行榜引擎
            self.ranking_engine = UltraFastSpotRankingEngine(
                max_workers=16,
                enable_async=True,
                performance_monitor=self.performance_monitor
            )
            
            # 注册错误恢复策略
            self.error_handler.register_recovery_strategy(
                ErrorCategory.NETWORK, 
                self._network_recovery_strategy
            )
            
            # 注册性能监控收集器
            self.performance_monitor.register_collector(
                "web_interface", 
                self._create_web_metrics_collector()
            )
            
            # 启动性能监控
            self.performance_monitor.start_monitoring()
            
            # 启动内存监控
            self.memory_optimizer.start_monitoring()
            
            self.logger.info("✓ 所有组件初始化完成")
            
        except Exception as e:
            self.logger.error(f"组件初始化失败: {e}")
            raise
    
    def _create_web_metrics_collector(self):
        """创建Web界面指标收集器"""
        def collector():
            return {
                'active_connections': self.request_stats['active_connections'],
                'request_rate': self.request_stats['total_requests'] / max(1, (datetime.now() - self.start_time).total_seconds()),
                'avg_response_time': self.request_stats['avg_response_time'],
                'cache_hit_rate': (self.request_stats['cache_hits'] / max(1, self.request_stats['cache_hits'] + self.request_stats['cache_misses'])) * 100
            }
        return collector
    
    def _network_recovery_strategy(self, error_context):
        """网络错误恢复策略"""
        self.logger.info(f"执行网络恢复策略: {error_context.context_id}")
        time.sleep(2)  # 等待2秒后重试
        return True
    
    def _register_routes(self):
        """注册路由"""
        # 主要页面路由
        self.app.route('/')(self._index)
        self.app.route('/api/ranking')(self._api_ranking)
        self.app.route('/api/progress')(self._api_progress)
        self.app.route('/api/stats')(self._api_stats)
        self.app.route('/api/status')(self._api_status)
        self.app.route('/api/performance')(self._api_performance)
        
        # 实时数据流
        self.app.route('/api/ranking/stream')(self._api_ranking_stream)
        self.app.route('/api/progress/stream')(self._api_progress_stream)
        
        # 管理接口
        self.app.route('/api/admin/optimize', methods=['POST'])(self._admin_optimize)
        self.app.route('/api/admin/cache/clear', methods=['POST'])(self._admin_clear_cache)
        self.app.route('/api/admin/memory/cleanup', methods=['POST'])(self._admin_memory_cleanup)
    
    def _start_background_tasks(self):
        """启动后台任务"""
        # 定期更新排行榜数据
        def update_rankings():
            while True:
                try:
                    self._update_rankings_data()
                    time.sleep(60)  # 每分钟更新一次
                except Exception as e:
                    self.logger.error(f"排行榜更新失败: {e}")
                    time.sleep(30)  # 出错后30秒重试
        
        update_thread = threading.Thread(target=update_rankings, daemon=True)
        update_thread.start()
        
        # 定期清理缓存
        def cleanup_cache():
            while True:
                try:
                    time.sleep(300)  # 每5分钟清理一次
                    self._cleanup_expired_cache()
                except Exception as e:
                    self.logger.error(f"缓存清理失败: {e}")
        
        cleanup_thread = threading.Thread(target=cleanup_cache, daemon=True)
        cleanup_thread.start()
        
        self.start_time = datetime.now()
    
    def _before_request(self):
        """请求前处理"""
        g.start_time = time.time()
        g.request_id = hashlib.md5(f"{time.time()}{random.random()}".encode()).hexdigest()[:12]
        
        with self.cache_lock:
            self.request_stats['total_requests'] += 1
            self.request_stats['active_connections'] += 1
    
    def _after_request(self, response):
        """请求后处理"""
        if hasattr(g, 'start_time'):
            response_time = time.time() - g.start_time
            
            # 更新平均响应时间
            total_requests = self.request_stats['total_requests']
            current_avg = self.request_stats['avg_response_time']
            self.request_stats['avg_response_time'] = (
                (current_avg * (total_requests - 1) + response_time) / total_requests
            )
            
            with self.cache_lock:
                self.request_stats['active_connections'] -= 1
            
            # 添加响应头
            response.headers['X-Response-Time'] = f"{response_time:.3f}s"
            response.headers['X-Request-ID'] = g.request_id
            
            # 压缩大数据
            if response.content_length and response.content_length > 1024:
                response.data = gzip.compress(response.data)
                response.headers['Content-Encoding'] = 'gzip'
        
        return response
    
    def _optimize_response(self, data: Any) -> str:
        """优化响应数据"""
        # 使用优化的JSON序列化
        return json.dumps(data, separators=(',', ':'), ensure_ascii=False)
    
    def _get_cache_key(self, prefix: str, *args) -> str:
        """生成缓存键"""
        key_data = ":".join(str(arg) for arg in args)
        key_hash = hashlib.md5(key_data.encode()).hexdigest()[:16]
        return f"{prefix}:{key_hash}"
    
    def _index(self):
        """主页"""
        return render_template('ranking_new.html', 
                             title='币安现货排行榜',
                             version='2.0')
    
    @SmartRetryDecorator(error_handler=None, max_attempts=2, base_delay=0.1)
    def _api_ranking(self):
        """API: 获取排行榜数据"""
        try:
            # 检查缓存
            cache_key = self._get_cache_key('ranking', 'all', request.args.get('limit', 50))
            cached_data = self.cache.get(cache_key)
            
            if cached_data:
                self.request_stats['cache_hits'] += 1
                return jsonify(cached_data)
            
            self.request_stats['cache_misses'] += 1
            
            # 异步获取排行榜数据
            limit = min(int(request.args.get('limit', 50)), 200)
            
            # 使用线程池执行异步操作
            future = self.executor.submit(self._get_ranking_data_sync, limit)
            ranking_data = future.result(timeout=30)
            
            # 缓存结果
            self.cache.set(cache_key, ranking_data, timeout=60)  # 缓存1分钟
            
            return jsonify(ranking_data)
            
        except Exception as e:
            self.logger.error(f"获取排行榜数据失败: {e}")
            return jsonify({'error': '获取数据失败', 'details': str(e)}), 500
    
    def _get_ranking_data_sync(self, limit: int) -> List[Dict]:
        """同步获取排行榜数据"""
        # 创建新的事件循环用于同步执行异步函数
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            # 初始化引擎（如果还没初始化）
            if not self.ranking_engine.async_collector:
                loop.run_until_complete(self.ranking_engine.initialize())
            
            # 获取排行榜数据
            results = loop.run_until_complete(
                self.ranking_engine.scan_rankings_optimized(limit=limit)
            )
            
            return results
            
        finally:
            loop.close()
    
    def _api_progress(self):
        """API: 获取扫描进度"""
        try:
            progress = self.ranking_engine.get_progress()
            return jsonify(progress)
        except Exception as e:
            self.logger.error(f"获取进度失败: {e}")
            return jsonify({'error': '获取进度失败'}), 500
    
    def _api_stats(self):
        """API: 获取性能统计"""
        try:
            stats = self.ranking_engine.get_performance_stats()
            
            # 添加Web界面统计
            stats['web_interface'] = {
                'total_requests': self.request_stats['total_requests'],
                'avg_response_time': self.request_stats['avg_response_time'],
                'cache_hit_rate': (self.request_stats['cache_hits'] / 
                                 max(1, self.request_stats['cache_hits'] + self.request_stats['cache_misses'])) * 100,
                'active_connections': self.request_stats['active_connections'],
                'uptime_seconds': (datetime.now() - self.start_time).total_seconds()
            }
            
            return jsonify(stats)
        except Exception as e:
            self.logger.error(f"获取统计失败: {e}")
            return jsonify({'error': '获取统计失败'}), 500
    
    def _api_status(self):
        """API: 获取系统状态"""
        try:
            system_status = self.ranking_engine.get_system_status()
            
            # 添加Web界面状态
            system_status['web_interface'] = {
                'status': 'running',
                'uptime': (datetime.now() - self.start_time).total_seconds(),
                'memory_usage': self.memory_optimizer.get_memory_usage()['rss_mb'],
                'cache_status': 'connected' if self.cache else 'disconnected'
            }
            
            return jsonify(system_status)
        except Exception as e:
            self.logger.error(f"获取系统状态失败: {e}")
            return jsonify({'error': '获取系统状态失败'}), 500
    
    def _api_performance(self):
        """API: 获取性能监控数据"""
        try:
            performance_data = self.performance_monitor.get_performance_summary(minutes=5)
            return jsonify(performance_data)
        except Exception as e:
            self.logger.error(f"获取性能数据失败: {e}")
            return jsonify({'error': '获取性能数据失败'}), 500
    
    def _api_ranking_stream(self):
        """SSE: 排行榜实时数据流"""
        def generate():
            try:
                last_data = None
                
                while True:
                    # 获取最新数据
                    current_data = self._get_real_time_ranking_data()
                    
                    if current_data != last_data:
                        yield f"data: {self._optimize_response(current_data)}\n\n"
                        last_data = current_data
                    
                    time.sleep(2)  # 每2秒更新一次
                    
            except GeneratorExit:
                pass
            except Exception as e:
                self.logger.error(f"实时数据流错误: {e}")
                yield f"data: {{'error': '{str(e)}'}}\n\n"
        
        return Response(generate(), mimetype='text/event-stream')
    
    def _api_progress_stream(self):
        """SSE: 进度实时数据流"""
        def generate():
            try:
                last_progress = None
                
                while True:
                    progress = self.ranking_engine.get_progress()
                    
                    if progress != last_progress:
                        yield f"data: {self._optimize_response(progress)}\n\n"
                        last_progress = progress
                    
                    time.sleep(1)  # 每秒更新一次
                    
            except GeneratorExit:
                pass
            except Exception as e:
                self.logger.error(f"进度数据流错误: {e}")
                yield f"data: {{'error': '{str(e)}'}}\n\n"
        
        return Response(generate(), mimetype='text/event-stream')
    
    def _get_real_time_ranking_data(self) -> Dict:
        """获取实时排行榜数据"""
        with self.cache_lock:
            cache_key = 'real_time_ranking'
            cached_data = self.real_time_cache.get(cache_key)
            
            if cached_data and (time.time() - cached_data['timestamp']) < 5:  # 5秒内有效
                return cached_data['data']
            
            # 获取最新数据
            try:
                future = self.executor.submit(self._get_ranking_data_sync, 20)
                ranking_data = future.result(timeout=10)
                
                result = {
                    'ranking': ranking_data,
                    'timestamp': time.time()
                }
                
                self.real_time_cache[cache_key] = {
                    'data': result,
                    'timestamp': time.time()
                }
                
                return result
                
            except Exception as e:
                self.logger.error(f"获取实时排行榜数据失败: {e}")
                return {'ranking': [], 'timestamp': time.time(), 'error': str(e)}
    
    def _update_rankings_data(self):
        """更新排行榜数据（后台任务）"""
        try:
            self.logger.info("开始更新排行榜数据...")
            
            # 异步更新
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                if not self.ranking_engine.async_collector:
                    loop.run_until_complete(self.ranking_engine.initialize())
                
                results = loop.run_until_complete(
                    self.ranking_engine.scan_rankings_optimized(limit=100)
                )
                
                # 缓存结果
                cache_data = {
                    'data': results,
                    'timestamp': time.time(),
                    'count': len(results)
                }
                
                self.cache.set('latest_ranking', cache_data, timeout=120)  # 缓存2分钟
                self.logger.info(f"✓ 排行榜数据更新完成，共 {len(results)} 个币种")
                
            finally:
                loop.close()
                
        except Exception as e:
            self.logger.error(f"排行榜数据更新失败: {e}")
    
    def _cleanup_expired_cache(self):
        """清理过期缓存（后台任务）"""
        try:
            # 清理内存缓存
            current_time = time.time()
            expired_keys = []
            
            for key, data in self.real_time_cache.items():
                if (current_time - data['timestamp']) > 300:  # 5分钟过期
                    expired_keys.append(key)
            
            for key in expired_keys:
                del self.real_time_cache[key]
            
            if expired_keys:
                self.logger.info(f"清理了 {len(expired_keys)} 个过期缓存项")
                
        except Exception as e:
            self.logger.error(f"缓存清理失败: {e}")
    
    # 管理接口
    def _admin_optimize(self):
        """管理接口：手动优化"""
        try:
            # 执行内存清理
            freed_memory = self.memory_optimizer._perform_memory_cleanup()
            
            # 清理数据库连接池
            self.database_manager.cleanup_old_data(days_to_keep=7)
            
            # 强制垃圾回收
            gc_result = self.memory_optimizer.force_garbage_collect()
            
            return jsonify({
                'status': 'success',
                'freed_memory_mb': freed_memory + gc_result['freed_memory_mb'],
                'gc_collections': gc_result
            })
            
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    def _admin_clear_cache(self):
        """管理接口：清理缓存"""
        try:
            # 清理Redis缓存
            self.cache.clear()
            
            # 清理内存缓存
            self.real_time_cache.clear()
            
            # 清理技术缓存
            if hasattr(self.ranking_engine, 'technical_analyzer'):
                self.ranking_engine.technical_analyzer.clear_cache()
            
            return jsonify({'status': 'success', 'message': '所有缓存已清理'})
            
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    def _admin_memory_cleanup(self):
        """管理接口：内存清理"""
        try:
            result = self.memory_optimizer.force_garbage_collect()
            return jsonify(result)
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    def run(self, host='0.0.0.0', port=8080, debug=False):
        """运行Web服务"""
        # 注册请求前后处理
        self.app.before_request(self._before_request)
        self.app.after_request(self._after_request)
        
        self.logger.info(f"🚀 启动优化的Web服务: {host}:{port}")
        
        try:
            self.app.run(host=host, port=port, debug=debug, threaded=True)
        except KeyboardInterrupt:
            self.logger.info("正在关闭服务...")
            self._shutdown()
        except Exception as e:
            self.logger.error(f"服务运行错误: {e}")
            raise
    
    def _shutdown(self):
        """优雅关闭"""
        self.logger.info("正在执行优雅关闭...")
        
        # 停止监控
        self.performance_monitor.stop_monitoring()
        self.memory_optimizer.stop_monitoring()
        
        # 关闭线程池
        self.executor.shutdown(wait=True)
        
        # 关闭数据库连接
        self.database_manager.close()
        
        # 关闭排行榜引擎
        if self.ranking_engine:
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.ranking_engine.cleanup())
            loop.close()
        
        self.logger.info("✓ 服务已优雅关闭")


# 使用示例和测试
def test_optimized_web_interface():
    """测试优化的Web界面"""
    import logging
    import requests
    import time
    
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    print("🌐 优化的Web界面测试开始...")
    
    # 创建Web界面实例
    web_interface = OptimizedWebInterface()
    
    try:
        # 测试1: 本地API调用
        print("\n1. 测试API接口...")
        
        # 启动服务（在后台线程中）
        import threading
        server_thread = threading.Thread(
            target=web_interface.run, 
            kwargs={'host': '127.0.0.1', 'port': 8081, 'debug': False},
            daemon=True
        )
        server_thread.start()
        
        # 等待服务启动
        time.sleep(3)
        
        base_url = "http://127.0.0.1:8081"
        
        # 测试主页
        try:
            response = requests.get(base_url, timeout=5)
            print(f"主页响应状态: {response.status_code}")
            print(f"主页响应大小: {len(response.content)} bytes")
        except Exception as e:
            print(f"主页测试失败: {e}")
        
        # 测试API接口
        apis_to_test = [
            '/api/status',
            '/api/stats',
            '/api/performance'
        ]
        
        for api_path in apis_to_test:
            try:
                start_time = time.time()
                response = requests.get(base_url + api_path, timeout=10)
                elapsed = time.time() - start_time
                
                print(f"{api_path}: 状态码={response.status_code}, 耗时={elapsed:.3f}s, 大小={len(response.content)} bytes")
                
                if response.status_code == 200:
                    data = response.json()
                    print(f"  数据键: {list(data.keys())}")
                    
            except Exception as e:
                print(f"{api_path}: 失败 - {e}")
        
        # 测试排行榜API
        print("\n2. 测试排行榜API...")
        
        try:
            start_time = time.time()
            response = requests.get(base_url + '/api/ranking', params={'limit': 10}, timeout=30)
            elapsed = time.time() - start_time
            
            print(f"排行榜API: 状态码={response.status_code}, 耗时={elapsed:.3f}s")
            
            if response.status_code == 200:
                data = response.json()
                print(f"返回币种数量: {len(data)}")
                if data:
                    print(f"第一个币种: {data[0].get('symbol', 'N/A')} (评分: {data[0].get('score', 0)})")
            
        except Exception as e:
            print(f"排行榜API测试失败: {e}")
        
        # 测试管理接口
        print("\n3. 测试管理接口...")
        
        admin_apis = [
            '/api/admin/memory/cleanup',
            '/api/admin/cache/clear'
        ]
        
        for api_path in admin_apis:
            try:
                response = requests.post(base_url + api_path, timeout=10)
                print(f"{api_path}: 状态码={response.status_code}")
                
                if response.status_code == 200:
                    result = response.json()
                    print(f"  结果: {result}")
                    
            except Exception as e:
                print(f"{api_path}: 失败 - {e}")
        
        # 测试性能
        print("\n4. 测试性能...")
        
        # 并发请求测试
        import concurrent.futures
        
        def make_request(i):
            try:
                start = time.time()
                resp = requests.get(base_url + '/api/status', timeout=5)
                elapsed = time.time() - start
                return elapsed, resp.status_code
            except Exception as e:
                return None, str(e)
        
        print("执行并发请求测试...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(make_request, i) for i in range(10)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]
        
        successful_results = [r for r in results if r[0] is not None and r[1] == 200]
        if successful_results:
            avg_time = sum(r[0] for r in successful_results) / len(successful_results)
            print(f"平均响应时间: {avg_time:.3f}s (成功 {len(successful_results)}/10 请求)")
        
        # 获取最终统计
        print("\n5. 获取最终统计...")
        
        try:
            response = requests.get(base_url + '/api/stats', timeout=10)
            if response.status_code == 200:
                stats = response.json()
                print(f"总请求数: {stats.get('web_interface', {}).get('total_requests', 0)}")
                print(f"平均响应时间: {stats.get('web_interface', {}).get('avg_response_time', 0):.3f}s")
                print(f"缓存命中率: {stats.get('web_interface', {}).get('cache_hit_rate', 0):.1f}%")
        except Exception as e:
            print(f"获取统计失败: {e}")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # 优雅关闭
        print("\n正在关闭服务...")
        web_interface._shutdown()
        time.sleep(2)


if __name__ == "__main__":
    # 运行测试
    test_optimized_web_interface()
