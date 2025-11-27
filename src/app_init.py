"""
应用初始化模块

整合所有服务配置和启动流程
提供统一的应用入口点
"""

from __future__ import annotations

import logging
import os
from typing import Optional

# 配置日志（尽早执行）
from logging_config import setup_logging

# 导入核心组件
from service_container import (
    ServiceContainer, ServiceLifetime, get_container, configure_services
)
from app_lifecycle import AppLifecycle, get_lifecycle, create_health_blueprint
from config_manager import load_config, ConfigNotFoundError

logger = logging.getLogger(__name__)


def configure_default_services(container: ServiceContainer):
    """
    配置默认服务
    
    注册所有核心服务到容器中
    """
    # 延迟导入，避免循环依赖
    try:
        from data_cache import DataCache
        from models.base import get_engine, check_db_health
        from rate_limiter import RateLimiter, get_rate_limiter
        from async_tasks import TaskQueue, get_task_queue
        from performance_monitor import PerformanceMonitor
        
        # 注册缓存服务
        container.register_factory(
            DataCache,
            lambda c: DataCache(
                ttl_map={
                    'ticker_24h': 5,
                    'mini_ticker': 2,
                    'book_ticker': 1,
                    'klines': 60,
                    'market_overview': 30,
                },
                maxsize=4096,
            ),
            lifetime=ServiceLifetime.SINGLETON,
            tags=['cache'],
        )
        
        # 注册限流器
        container.register_instance(
            RateLimiter,
            get_rate_limiter(),
            tags=['middleware'],
        )
        
        # 注册任务队列
        container.register_instance(
            TaskQueue,
            get_task_queue(),
            tags=['async'],
        )
        
        logger.info("✅ 默认服务已配置")
        
    except ImportError as e:
        logger.warning(f"部分服务配置跳过: {e}")


def setup_health_checks(lifecycle: AppLifecycle):
    """配置健康检查"""
    
    # 数据库健康检查
    def database_health():
        try:
            from models.base import check_db_health
            return check_db_health()
        except Exception as e:
            return {'healthy': False, 'error': str(e)}
    
    lifecycle.add_health_check('database', database_health)
    
    # 缓存健康检查
    def cache_health():
        try:
            container = get_container()
            from data_cache import DataCache
            if container.has(DataCache):
                cache = container.resolve(DataCache)
                stats = cache.get_stats()
                return {
                    'healthy': True,
                    'memory_size': stats.get('memory_size', 0),
                    'hit_rate': stats.get('hit_rate', 0),
                }
            return {'healthy': True, 'status': 'not_configured'}
        except Exception as e:
            return {'healthy': False, 'error': str(e)}
    
    lifecycle.add_health_check('cache', cache_health)
    
    # API 健康检查
    def api_health():
        try:
            import requests
            # 简单检查 Binance API 可达性
            resp = requests.get(
                'https://api.binance.com/api/v3/ping',
                timeout=5
            )
            return {
                'healthy': resp.status_code == 200,
                'status_code': resp.status_code,
            }
        except Exception as e:
            return {'healthy': False, 'error': str(e)}
    
    lifecycle.add_health_check('binance_api', api_health)
    
    logger.info("✅ 健康检查已配置")


def setup_readiness_checks(lifecycle: AppLifecycle):
    """配置就绪检查"""
    
    # 数据库就绪
    def database_ready():
        try:
            from models.base import check_db_health
            result = check_db_health()
            return result.get('healthy', False)
        except Exception:
            return False
    
    lifecycle.add_readiness_check('database', database_ready)
    
    # 配置就绪
    def config_ready():
        try:
            config = load_config()
            return config is not None
        except ConfigNotFoundError:
            return False
        except Exception:
            return False
    
    lifecycle.add_readiness_check('config', config_ready)
    
    logger.info("✅ 就绪检查已配置")


def create_app(
    config_path: str = "config/config.yaml",
    log_level: str = None,
    enable_monitoring: bool = True,
):
    """
    创建并配置 Flask 应用
    
    Args:
        config_path: 配置文件路径
        log_level: 日志级别（覆盖配置）
        enable_monitoring: 是否启用性能监控
    
    Returns:
        配置好的 Flask 应用实例
    """
    from flask import Flask
    
    # 1. 设置日志
    level = log_level or os.environ.get('LOG_LEVEL', 'info')
    setup_logging(level=level)
    logger.info("🚀 开始初始化应用...")
    
    # 2. 加载配置
    try:
        config = load_config(config_path)
        logger.info(f"✅ 配置已加载: {config_path}")
    except ConfigNotFoundError:
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
        config = {}
    
    # 3. 创建 Flask 应用
    app = Flask(
        __name__,
        template_folder='../templates',
        static_folder='../static',
    )
    
    # 从配置加载 Flask 设置
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY', config.get('secret_key', 'dev-secret-key')),
        DEBUG=config.get('debug', False),
        JSON_AS_ASCII=False,
    )
    
    # 4. 配置服务容器
    container = get_container()
    configure_default_services(container)
    
    # 5. 配置生命周期
    lifecycle = get_lifecycle("bian_analyze")
    setup_health_checks(lifecycle)
    setup_readiness_checks(lifecycle)
    
    # 6. 注册蓝图
    # 健康检查蓝图
    app.register_blueprint(create_health_blueprint(lifecycle))
    
    # 平台 API 蓝图
    try:
        from api.platform_api import api_bp
        app.register_blueprint(api_bp)
        logger.info("✅ 平台 API 已注册")
    except ImportError as e:
        logger.warning(f"平台 API 注册跳过: {e}")
    
    # 7. 初始化限流中间件
    try:
        from rate_limiter import init_rate_limiter
        init_rate_limiter(
            app,
            global_rate=config.get('rate_limit', {}).get('global_rate', 100),
            per_ip_rate=config.get('rate_limit', {}).get('per_ip_rate', 10),
        )
    except Exception as e:
        logger.warning(f"限流中间件初始化跳过: {e}")
    
    # 8. 初始化性能监控
    if enable_monitoring:
        try:
            from performance_monitor import PerformanceMonitor
            monitor = PerformanceMonitor()
            monitor.start_monitoring()
            
            # 注册到关闭钩子
            lifecycle.on_shutdown(monitor.stop_monitoring)
            logger.info("✅ 性能监控已启动")
        except Exception as e:
            logger.warning(f"性能监控初始化跳过: {e}")
    
    # 9. 初始化数据库
    try:
        from models.base import init_db
        init_db()
        logger.info("✅ 数据库已初始化")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
    
    # 10. 启动生命周期
    lifecycle.start()
    
    logger.info("✅ 应用初始化完成")
    return app


def run_app(
    host: str = "0.0.0.0",
    port: int = 5000,
    debug: bool = False,
    **kwargs
):
    """
    运行应用
    
    Args:
        host: 监听地址
        port: 监听端口
        debug: 调试模式
        **kwargs: 传递给 create_app 的参数
    """
    app = create_app(**kwargs)
    
    logger.info(f"🌐 启动服务器: http://{host}:{port}")
    
    try:
        app.run(
            host=host,
            port=port,
            debug=debug,
            use_reloader=debug,
            threaded=True,
        )
    except KeyboardInterrupt:
        logger.info("收到中断信号")
    finally:
        lifecycle = get_lifecycle()
        lifecycle.stop(reason="server_shutdown")


if __name__ == '__main__':
    run_app(debug=True)
