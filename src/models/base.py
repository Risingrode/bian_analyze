"""
SQLAlchemy基础配置

提供数据库连接管理、连接池配置和性能优化
"""

import logging
import os
from typing import Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool

logger = logging.getLogger(__name__)

# 数据库路径（支持环境变量覆盖）
DB_PATH = os.environ.get(
    'DATABASE_PATH',
    os.path.join(os.path.dirname(__file__), '../../data/market.db')
)

# 创建基类
Base = declarative_base()

# 全局引擎和会话工厂
_engine: Optional[Engine] = None
_SessionFactory: Optional[sessionmaker] = None


# 连接池配置（可通过环境变量覆盖）
POOL_CONFIG = {
    'pool_size': int(os.environ.get('DB_POOL_SIZE', 5)),
    'max_overflow': int(os.environ.get('DB_MAX_OVERFLOW', 10)),
    'pool_timeout': int(os.environ.get('DB_POOL_TIMEOUT', 30)),
    'pool_recycle': int(os.environ.get('DB_POOL_RECYCLE', 3600)),  # 1小时
    'pool_pre_ping': True,  # 连接健康检查
}


def _setup_sqlite_connection(dbapi_connection, connection_record):
    """SQLite连接初始化优化"""
    # 启用WAL模式提升并发性能
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA cache_size=-200000")  # 200MB缓存
    cursor.execute("PRAGMA temp_store=MEMORY")
    cursor.execute("PRAGMA mmap_size=268435456")  # 256MB内存映射
    cursor.close()


def get_engine() -> Engine:
    """
    获取数据库引擎（单例模式）
    
    Returns:
        SQLAlchemy Engine实例
    
    特性:
        - 连接池管理
        - 自动重连
        - SQLite性能优化
    """
    global _engine
    if _engine is None:
        # 确保数据目录存在
        db_dir = os.path.dirname(DB_PATH)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        
        # 判断数据库类型
        is_sqlite = DB_PATH.endswith('.db') or 'sqlite' in DB_PATH.lower()
        
        if is_sqlite:
            # SQLite特定配置
            _engine = create_engine(
                f'sqlite:///{DB_PATH}',
                echo=False,
                connect_args={'check_same_thread': False},
                pool_pre_ping=True,
            )
            # 注册连接初始化事件
            event.listen(_engine, 'connect', _setup_sqlite_connection)
        else:
            # 其他数据库（MySQL/PostgreSQL等）使用连接池
            _engine = create_engine(
                DB_PATH,
                echo=False,
                poolclass=QueuePool,
                **POOL_CONFIG
            )
        
        logger.info(f"数据库引擎已初始化 | path={DB_PATH}")
    
    return _engine


def get_session_factory() -> sessionmaker:
    """获取会话工厂"""
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,  # 提交后不过期对象，减少查询
        )
    return _SessionFactory


def get_session() -> Session:
    """获取新的数据库会话"""
    return get_session_factory()()


def init_db() -> Engine:
    """
    初始化数据库（创建所有表）
    
    Returns:
        Engine实例
    """
    engine = get_engine()
    Base.metadata.create_all(engine)
    logger.info("数据库表已初始化")
    return engine


def check_db_health() -> dict:
    """
    检查数据库健康状态
    
    Returns:
        健康状态信息字典
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            # 执行简单查询测试连接
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
        
        # 获取连接池状态
        pool = engine.pool
        status = {
            'healthy': True,
            'database': DB_PATH,
            'pool_size': getattr(pool, 'size', lambda: 0)() if callable(getattr(pool, 'size', None)) else 0,
            'checked_in': pool.checkedin() if hasattr(pool, 'checkedin') else 0,
            'checked_out': pool.checkedout() if hasattr(pool, 'checkedout') else 0,
            'overflow': pool.overflow() if hasattr(pool, 'overflow') else 0,
        }
        return status
    except Exception as e:
        logger.error(f"数据库健康检查失败: {e}")
        return {
            'healthy': False,
            'error': str(e),
            'database': DB_PATH,
        }


def close_db():
    """关闭数据库连接（用于优雅关闭）"""
    global _engine, _SessionFactory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _SessionFactory = None
        logger.info("数据库连接已关闭")

