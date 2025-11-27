"""
服务容器与依赖注入

提供:
- 依赖注入容器
- 服务注册与发现
- 生命周期管理
- 单例/工厂模式支持
"""

from __future__ import annotations

import inspect
import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Generic, List, Optional, Type, TypeVar, Union

logger = logging.getLogger(__name__)

T = TypeVar('T')


class ServiceLifetime(Enum):
    """服务生命周期"""
    SINGLETON = "singleton"     # 单例：整个应用生命周期
    SCOPED = "scoped"          # 作用域：每个请求/会话一个实例
    TRANSIENT = "transient"    # 瞬态：每次请求创建新实例


@dataclass
class ServiceDescriptor:
    """服务描述符"""
    service_type: Type
    implementation: Union[Type, Callable, object]
    lifetime: ServiceLifetime
    factory: Optional[Callable] = None
    instance: Optional[object] = None
    tags: List[str] = field(default_factory=list)


class ServiceNotFoundError(Exception):
    """服务未找到异常"""
    pass


class CircularDependencyError(Exception):
    """循环依赖异常"""
    pass


class ServiceContainer:
    """
    依赖注入容器
    
    支持:
    - 单例、作用域、瞬态生命周期
    - 自动依赖解析
    - 工厂模式
    - 标签查询
    
    Example:
        container = ServiceContainer()
        
        # 注册服务
        container.register(DatabaseService, lifetime=ServiceLifetime.SINGLETON)
        container.register(CacheService, RedisCacheService)
        container.register_factory(ConfigService, lambda c: ConfigService(c.resolve(DatabaseService)))
        
        # 解析服务
        db = container.resolve(DatabaseService)
        cache = container.resolve(CacheService)
    """
    
    def __init__(self):
        self._services: Dict[Type, ServiceDescriptor] = {}
        self._lock = threading.RLock()
        self._resolving: set = set()  # 用于检测循环依赖
        self._scoped_instances: Dict[str, Dict[Type, object]] = {}
    
    def register(
        self,
        service_type: Type[T],
        implementation: Union[Type[T], T] = None,
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
        tags: List[str] = None,
    ) -> 'ServiceContainer':
        """
        注册服务
        
        Args:
            service_type: 服务类型/接口
            implementation: 实现类或实例
            lifetime: 生命周期
            tags: 标签列表
        
        Returns:
            self，支持链式调用
        """
        impl = implementation or service_type
        
        # 如果传入的是实例，则直接作为单例
        if not isinstance(impl, type) and not callable(impl):
            descriptor = ServiceDescriptor(
                service_type=service_type,
                implementation=type(impl),
                lifetime=ServiceLifetime.SINGLETON,
                instance=impl,
                tags=tags or [],
            )
        else:
            descriptor = ServiceDescriptor(
                service_type=service_type,
                implementation=impl,
                lifetime=lifetime,
                tags=tags or [],
            )
        
        with self._lock:
            self._services[service_type] = descriptor
        
        logger.debug(f"服务已注册: {service_type.__name__} -> {lifetime.value}")
        return self
    
    def register_factory(
        self,
        service_type: Type[T],
        factory: Callable[['ServiceContainer'], T],
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
        tags: List[str] = None,
    ) -> 'ServiceContainer':
        """
        使用工厂函数注册服务
        
        Args:
            service_type: 服务类型
            factory: 工厂函数，接收容器作为参数
            lifetime: 生命周期
            tags: 标签列表
        """
        descriptor = ServiceDescriptor(
            service_type=service_type,
            implementation=None,
            lifetime=lifetime,
            factory=factory,
            tags=tags or [],
        )
        
        with self._lock:
            self._services[service_type] = descriptor
        
        logger.debug(f"工厂服务已注册: {service_type.__name__}")
        return self
    
    def register_instance(
        self,
        service_type: Type[T],
        instance: T,
        tags: List[str] = None,
    ) -> 'ServiceContainer':
        """注册已有实例（单例）"""
        return self.register(service_type, instance, ServiceLifetime.SINGLETON, tags)
    
    def resolve(self, service_type: Type[T], scope_id: str = None) -> T:
        """
        解析服务
        
        Args:
            service_type: 服务类型
            scope_id: 作用域ID（用于SCOPED生命周期）
        
        Returns:
            服务实例
        
        Raises:
            ServiceNotFoundError: 服务未注册
            CircularDependencyError: 检测到循环依赖
        """
        with self._lock:
            if service_type not in self._services:
                raise ServiceNotFoundError(f"服务未注册: {service_type.__name__}")
            
            descriptor = self._services[service_type]
            
            # 检测循环依赖
            if service_type in self._resolving:
                raise CircularDependencyError(
                    f"检测到循环依赖: {service_type.__name__}"
                )
            
            # 单例：返回已有实例
            if descriptor.lifetime == ServiceLifetime.SINGLETON and descriptor.instance is not None:
                return descriptor.instance
            
            # 作用域：从作用域缓存获取
            if descriptor.lifetime == ServiceLifetime.SCOPED and scope_id:
                if scope_id in self._scoped_instances:
                    if service_type in self._scoped_instances[scope_id]:
                        return self._scoped_instances[scope_id][service_type]
            
            # 创建新实例
            self._resolving.add(service_type)
            try:
                instance = self._create_instance(descriptor, scope_id)
            finally:
                self._resolving.discard(service_type)
            
            # 缓存实例
            if descriptor.lifetime == ServiceLifetime.SINGLETON:
                descriptor.instance = instance
            elif descriptor.lifetime == ServiceLifetime.SCOPED and scope_id:
                if scope_id not in self._scoped_instances:
                    self._scoped_instances[scope_id] = {}
                self._scoped_instances[scope_id][service_type] = instance
            
            return instance
    
    def _create_instance(self, descriptor: ServiceDescriptor, scope_id: str = None) -> object:
        """创建服务实例"""
        # 使用工厂函数
        if descriptor.factory:
            return descriptor.factory(self)
        
        impl = descriptor.implementation
        
        # 获取构造函数参数
        try:
            sig = inspect.signature(impl.__init__)
            params = sig.parameters
        except (ValueError, TypeError):
            return impl()
        
        # 自动解析依赖
        kwargs = {}
        for name, param in params.items():
            if name == 'self':
                continue
            
            # 跳过有默认值且类型注解不是已注册服务的参数
            if param.annotation != inspect.Parameter.empty:
                if param.annotation in self._services:
                    kwargs[name] = self.resolve(param.annotation, scope_id)
                elif param.default != inspect.Parameter.empty:
                    continue
                else:
                    # 无法解析的必需参数
                    if param.default == inspect.Parameter.empty:
                        logger.warning(f"无法解析参数 {name} (类型: {param.annotation})")
        
        return impl(**kwargs)
    
    def resolve_all(self, tag: str = None) -> List[object]:
        """
        解析所有服务（可按标签过滤）
        
        Args:
            tag: 标签过滤
        
        Returns:
            服务实例列表
        """
        instances = []
        with self._lock:
            for service_type, descriptor in self._services.items():
                if tag is None or tag in descriptor.tags:
                    try:
                        instances.append(self.resolve(service_type))
                    except Exception as e:
                        logger.error(f"解析服务失败 {service_type.__name__}: {e}")
        return instances
    
    def has(self, service_type: Type) -> bool:
        """检查服务是否已注册"""
        return service_type in self._services
    
    def remove(self, service_type: Type) -> bool:
        """移除服务注册"""
        with self._lock:
            if service_type in self._services:
                del self._services[service_type]
                return True
            return False
    
    def clear_scope(self, scope_id: str):
        """清除作用域实例"""
        with self._lock:
            if scope_id in self._scoped_instances:
                del self._scoped_instances[scope_id]
    
    def get_service_info(self) -> List[Dict]:
        """获取所有注册的服务信息"""
        info = []
        with self._lock:
            for service_type, descriptor in self._services.items():
                info.append({
                    'type': service_type.__name__,
                    'implementation': descriptor.implementation.__name__ if descriptor.implementation else 'factory',
                    'lifetime': descriptor.lifetime.value,
                    'has_instance': descriptor.instance is not None,
                    'tags': descriptor.tags,
                })
        return info


# ============== 服务基类 ==============

class ServiceBase(ABC):
    """服务基类，提供生命周期钩子"""
    
    def on_start(self):
        """服务启动时调用"""
        pass
    
    def on_stop(self):
        """服务停止时调用"""
        pass
    
    def health_check(self) -> Dict[str, Any]:
        """
        健康检查
        
        Returns:
            {'healthy': bool, 'details': ...}
        """
        return {'healthy': True}


# ============== 全局容器 ==============

_container: Optional[ServiceContainer] = None
_container_lock = threading.Lock()


def get_container() -> ServiceContainer:
    """获取全局服务容器"""
    global _container
    if _container is None:
        with _container_lock:
            if _container is None:
                _container = ServiceContainer()
    return _container


def configure_services(configurator: Callable[[ServiceContainer], None]):
    """
    配置服务
    
    Args:
        configurator: 配置函数，接收容器作为参数
    
    Example:
        def configure(container):
            container.register(DatabaseService)
            container.register(CacheService, RedisCacheService)
        
        configure_services(configure)
    """
    configurator(get_container())


def inject(service_type: Type[T]) -> T:
    """
    便捷函数：从全局容器解析服务
    
    Example:
        db = inject(DatabaseService)
    """
    return get_container().resolve(service_type)


# ============== 装饰器 ==============

def injectable(
    lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
    tags: List[str] = None,
):
    """
    装饰器：将类标记为可注入服务
    
    Example:
        @injectable(lifetime=ServiceLifetime.SINGLETON)
        class MyService:
            pass
    """
    def decorator(cls: Type[T]) -> Type[T]:
        get_container().register(cls, lifetime=lifetime, tags=tags)
        return cls
    return decorator


def auto_inject(func: Callable) -> Callable:
    """
    装饰器：自动注入函数参数
    
    Example:
        @auto_inject
        def my_function(db: DatabaseService, cache: CacheService):
            ...
    """
    import functools
    
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        container = get_container()
        sig = inspect.signature(func)
        
        # 解析未提供的参数
        for name, param in sig.parameters.items():
            if name not in kwargs and param.annotation in container._services:
                kwargs[name] = container.resolve(param.annotation)
        
        return func(*args, **kwargs)
    
    return wrapper
