"""
SQLAlchemy基础配置
"""

from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(__file__), '../../data/market.db')

# 创建基类
Base = declarative_base()

# 全局引擎和会话工厂
_engine = None
_SessionFactory = None


def get_engine():
    """获取数据库引擎（单例）"""
    global _engine
    if _engine is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        _engine = create_engine(
            f'sqlite:///{DB_PATH}',
            echo=False,  # 设为True可以看到SQL语句
            pool_pre_ping=True,
            connect_args={'check_same_thread': False}
        )
        # SQLite优化（SQLAlchemy 2.0+需要使用text()包装SQL）
        with _engine.connect() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL"))
            conn.execute(text("PRAGMA synchronous=NORMAL"))
            conn.execute(text("PRAGMA cache_size=-200000"))
            conn.commit()
    return _engine


def get_session_factory():
    """获取会话工厂"""
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine())
    return _SessionFactory


def init_db():
    """初始化数据库（创建所有表）"""
    engine = get_engine()
    Base.metadata.create_all(engine)
    return engine

