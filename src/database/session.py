"""
数据库会话管理

提供事务性会话和上下文管理
"""

import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy.orm import Session

# 导入增强的数据库模块
try:
    from models.base import get_session_factory, get_session as _get_session
except ImportError:
    from src.models.base import get_session_factory, get_session as _get_session

logger = logging.getLogger(__name__)


def get_session() -> Session:
    """获取新的数据库会话"""
    return _get_session()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """
    提供事务性会话上下文
    
    使用方法：
        with session_scope() as session:
            session.add(obj)
            # 自动commit或rollback
    
    特性:
        - 自动提交成功的事务
        - 异常时自动回滚
        - 确保会话正确关闭
    """
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"数据库事务回滚: {e}")
        raise
    finally:
        session.close()


@contextmanager
def read_only_session() -> Generator[Session, None, None]:
    """
    提供只读会话上下文（不提交事务）
    
    使用方法:
        with read_only_session() as session:
            results = session.query(Model).all()
    """
    session = get_session()
    try:
        yield session
    finally:
        session.rollback()  # 确保没有意外的写入
        session.close()


class SessionManager:
    """
    会话管理器类，支持更复杂的会话管理场景
    """
    
    def __init__(self):
        self._session: Session = None
    
    def __enter__(self) -> Session:
        self._session = get_session()
        return self._session
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._session is None:
            return
        
        if exc_type is not None:
            self._session.rollback()
            logger.error(f"会话异常回滚: {exc_val}")
        else:
            try:
                self._session.commit()
            except Exception as e:
                self._session.rollback()
                logger.error(f"提交失败，已回滚: {e}")
                raise
        
        self._session.close()
        self._session = None

