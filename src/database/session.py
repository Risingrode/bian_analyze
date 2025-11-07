"""
数据库会话管理
"""

from contextlib import contextmanager
from sqlalchemy.orm import Session
from models.base import get_session_factory


def get_session() -> Session:
    """获取新的数据库会话"""
    SessionFactory = get_session_factory()
    return SessionFactory()


@contextmanager
def session_scope():
    """
    提供事务性会话上下文
    
    使用方法：
        with session_scope() as session:
            session.add(obj)
            # 自动commit或rollback
    """
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

