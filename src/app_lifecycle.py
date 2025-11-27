"""
应用生命周期管理

提供:
- 应用启动/关闭钩子
- 优雅关闭处理
- 健康检查端点
- 服务就绪检查
"""

from __future__ import annotations

import atexit
import logging
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class AppState(Enum):
    """应用状态"""
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass
class HealthStatus:
    """健康状态"""
    healthy: bool
    checks: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        return {
            'healthy': self.healthy,
            'checks': self.checks,
            'timestamp': self.timestamp.isoformat(),
        }


@dataclass  
class ReadinessStatus:
    """就绪状态"""
    ready: bool
    reason: Optional[str] = None
    checks: Dict[str, bool] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            'ready': self.ready,
            'reason': self.reason,
            'checks': self.checks,
        }


class AppLifecycle:
    """
    应用生命周期管理器
    
    功能:
    - 启动/关闭钩子管理
    - 信号处理（SIGTERM, SIGINT）
    - 健康检查
    - 就绪检查
    - 优雅关闭
    """
    
    def __init__(
        self,
        app_name: str = "bian_analyze",
        shutdown_timeout: float = 30.0,
    ):
        self.app_name = app_name
        self.shutdown_timeout = shutdown_timeout
        
        self._state = AppState.STOPPED
        self._state_lock = threading.Lock()
        
        # 钩子列表
        self._startup_hooks: List[Callable] = []
        self._shutdown_hooks: List[Callable] = []
        
        # 健康检查
        self._health_checks: Dict[str, Callable[[], Dict]] = {}
        
        # 就绪检查
        self._readiness_checks: Dict[str, Callable[[], bool]] = {}
        
        # 统计
        self._start_time: Optional[datetime] = None
        self._shutdown_requested = threading.Event()
    
    @property
    def state(self) -> AppState:
        return self._state
    
    @property
    def uptime(self) -> Optional[float]:
        """运行时间（秒）"""
        if self._start_time:
            return (datetime.now() - self._start_time).total_seconds()
        return None
    
    def on_startup(self, func: Callable) -> Callable:
        """
        装饰器：注册启动钩子
        
        Example:
            @lifecycle.on_startup
            def init_database():
                ...
        """
        self._startup_hooks.append(func)
        return func
    
    def on_shutdown(self, func: Callable) -> Callable:
        """
        装饰器：注册关闭钩子
        
        Example:
            @lifecycle.on_shutdown
            def cleanup_resources():
                ...
        """
        self._shutdown_hooks.append(func)
        return func
    
    def add_health_check(self, name: str, check: Callable[[], Dict]):
        """
        添加健康检查
        
        Args:
            name: 检查名称
            check: 检查函数，返回 {'healthy': bool, ...}
        """
        self._health_checks[name] = check
        logger.debug(f"添加健康检查: {name}")
    
    def add_readiness_check(self, name: str, check: Callable[[], bool]):
        """
        添加就绪检查
        
        Args:
            name: 检查名称  
            check: 检查函数，返回 True/False
        """
        self._readiness_checks[name] = check
        logger.debug(f"添加就绪检查: {name}")
    
    def check_health(self) -> HealthStatus:
        """执行健康检查"""
        checks = {}
        all_healthy = True
        
        for name, check_func in self._health_checks.items():
            try:
                result = check_func()
                checks[name] = result
                if not result.get('healthy', False):
                    all_healthy = False
            except Exception as e:
                checks[name] = {'healthy': False, 'error': str(e)}
                all_healthy = False
                logger.error(f"健康检查失败 {name}: {e}")
        
        return HealthStatus(healthy=all_healthy, checks=checks)
    
    def check_readiness(self) -> ReadinessStatus:
        """执行就绪检查"""
        checks = {}
        all_ready = True
        reason = None
        
        # 基础检查：应用状态
        if self._state != AppState.RUNNING:
            return ReadinessStatus(
                ready=False,
                reason=f"应用状态: {self._state.value}",
                checks={'app_state': False},
            )
        
        for name, check_func in self._readiness_checks.items():
            try:
                is_ready = check_func()
                checks[name] = is_ready
                if not is_ready:
                    all_ready = False
                    reason = f"{name} 未就绪"
            except Exception as e:
                checks[name] = False
                all_ready = False
                reason = f"{name} 检查失败: {e}"
                logger.error(f"就绪检查失败 {name}: {e}")
        
        return ReadinessStatus(ready=all_ready, reason=reason, checks=checks)
    
    def start(self):
        """启动应用"""
        with self._state_lock:
            if self._state != AppState.STOPPED:
                logger.warning(f"应用已在运行中: {self._state.value}")
                return
            
            self._state = AppState.STARTING
        
        logger.info(f"🚀 启动应用: {self.app_name}")
        self._start_time = datetime.now()
        
        # 注册信号处理
        self._setup_signal_handlers()
        
        # 执行启动钩子
        for hook in self._startup_hooks:
            try:
                logger.debug(f"执行启动钩子: {hook.__name__}")
                hook()
            except Exception as e:
                logger.error(f"启动钩子失败 {hook.__name__}: {e}")
                self._state = AppState.STOPPED
                raise
        
        with self._state_lock:
            self._state = AppState.RUNNING
        
        logger.info(f"✅ 应用已启动: {self.app_name}")
    
    def stop(self, reason: str = "manual"):
        """
        停止应用
        
        Args:
            reason: 停止原因
        """
        with self._state_lock:
            if self._state in (AppState.STOPPING, AppState.STOPPED):
                return
            
            self._state = AppState.STOPPING
        
        logger.info(f"🛑 停止应用: {self.app_name} (原因: {reason})")
        
        # 设置关闭标志
        self._shutdown_requested.set()
        
        # 执行关闭钩子（逆序）
        for hook in reversed(self._shutdown_hooks):
            try:
                logger.debug(f"执行关闭钩子: {hook.__name__}")
                hook()
            except Exception as e:
                logger.error(f"关闭钩子失败 {hook.__name__}: {e}")
        
        with self._state_lock:
            self._state = AppState.STOPPED
        
        uptime = self.uptime
        logger.info(f"✅ 应用已停止: {self.app_name} (运行时长: {uptime:.1f}s)")
    
    def _setup_signal_handlers(self):
        """设置信号处理器"""
        def signal_handler(signum, frame):
            sig_name = signal.Signals(signum).name
            logger.info(f"收到信号: {sig_name}")
            self.stop(reason=f"signal:{sig_name}")
        
        # 只在主线程中设置信号处理
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, signal_handler)
            signal.signal(signal.SIGINT, signal_handler)
            logger.debug("信号处理器已设置")
        
        # 注册退出处理
        atexit.register(lambda: self.stop(reason="atexit"))
    
    def wait_for_shutdown(self, timeout: float = None) -> bool:
        """
        等待关闭信号
        
        Args:
            timeout: 超时时间（秒）
        
        Returns:
            是否收到关闭信号
        """
        return self._shutdown_requested.wait(timeout)
    
    def get_info(self) -> Dict:
        """获取应用信息"""
        return {
            'app_name': self.app_name,
            'state': self._state.value,
            'start_time': self._start_time.isoformat() if self._start_time else None,
            'uptime_seconds': self.uptime,
            'health_checks': list(self._health_checks.keys()),
            'readiness_checks': list(self._readiness_checks.keys()),
            'startup_hooks': [h.__name__ for h in self._startup_hooks],
            'shutdown_hooks': [h.__name__ for h in self._shutdown_hooks],
        }


# ============== Flask 集成 ==============

def create_health_blueprint(lifecycle: AppLifecycle):
    """
    创建健康检查蓝图
    
    Args:
        lifecycle: 应用生命周期管理器
    
    Returns:
        Flask Blueprint
    """
    from flask import Blueprint, jsonify
    
    health_bp = Blueprint('health', __name__)
    
    @health_bp.route('/health')
    def health():
        """健康检查端点"""
        status = lifecycle.check_health()
        code = 200 if status.healthy else 503
        return jsonify(status.to_dict()), code
    
    @health_bp.route('/ready')
    def ready():
        """就绪检查端点"""
        status = lifecycle.check_readiness()
        code = 200 if status.ready else 503
        return jsonify(status.to_dict()), code
    
    @health_bp.route('/live')
    def live():
        """存活检查端点（简单响应）"""
        return jsonify({'status': 'alive', 'app': lifecycle.app_name}), 200
    
    @health_bp.route('/info')
    def info():
        """应用信息端点"""
        return jsonify(lifecycle.get_info()), 200
    
    return health_bp


# ============== 全局生命周期管理器 ==============

_lifecycle: Optional[AppLifecycle] = None


def get_lifecycle(app_name: str = "bian_analyze") -> AppLifecycle:
    """获取全局生命周期管理器"""
    global _lifecycle
    if _lifecycle is None:
        _lifecycle = AppLifecycle(app_name)
    return _lifecycle


def on_startup(func: Callable) -> Callable:
    """便捷装饰器：注册启动钩子"""
    return get_lifecycle().on_startup(func)


def on_shutdown(func: Callable) -> Callable:
    """便捷装饰器：注册关闭钩子"""
    return get_lifecycle().on_shutdown(func)
