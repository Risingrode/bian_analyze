"""
统一日志配置模块

提供结构化日志、统一格式和级别控制
支持控制台输出和文件轮转
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# 默认日志格式
DEFAULT_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# JSON格式（用于生产环境）
JSON_FORMAT = '{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","line":%(lineno)d,"message":"%(message)s"}'

# 日志级别映射
LOG_LEVELS = {
    'debug': logging.DEBUG,
    'info': logging.INFO,
    'warning': logging.WARNING,
    'error': logging.ERROR,
    'critical': logging.CRITICAL,
}


class ColoredFormatter(logging.Formatter):
    """彩色日志格式化器（用于控制台）"""
    
    COLORS = {
        'DEBUG': '\033[36m',      # 青色
        'INFO': '\033[32m',       # 绿色
        'WARNING': '\033[33m',    # 黄色
        'ERROR': '\033[31m',      # 红色
        'CRITICAL': '\033[35m',   # 紫色
    }
    RESET = '\033[0m'
    
    def __init__(self, fmt: str = None, datefmt: str = None, use_colors: bool = True):
        super().__init__(fmt or DEFAULT_FORMAT, datefmt or DEFAULT_DATE_FORMAT)
        self.use_colors = use_colors and sys.stdout.isatty()
    
    def format(self, record: logging.LogRecord) -> str:
        if self.use_colors:
            color = self.COLORS.get(record.levelname, '')
            record.levelname = f"{color}{record.levelname}{self.RESET}"
        return super().format(record)


class StructuredLogger:
    """结构化日志记录器，支持额外上下文"""
    
    def __init__(self, logger: logging.Logger):
        self._logger = logger
        self._context: dict = {}
    
    def with_context(self, **kwargs) -> 'StructuredLogger':
        """添加上下文信息"""
        new_logger = StructuredLogger(self._logger)
        new_logger._context = {**self._context, **kwargs}
        return new_logger
    
    def _format_message(self, message: str, **kwargs) -> str:
        """格式化消息，包含上下文"""
        context = {**self._context, **kwargs}
        if context:
            context_str = ' | '.join(f"{k}={v}" for k, v in context.items())
            return f"{message} | {context_str}"
        return message
    
    def debug(self, message: str, **kwargs):
        self._logger.debug(self._format_message(message, **kwargs))
    
    def info(self, message: str, **kwargs):
        self._logger.info(self._format_message(message, **kwargs))
    
    def warning(self, message: str, **kwargs):
        self._logger.warning(self._format_message(message, **kwargs))
    
    def error(self, message: str, exc_info: bool = False, **kwargs):
        self._logger.error(self._format_message(message, **kwargs), exc_info=exc_info)
    
    def critical(self, message: str, exc_info: bool = False, **kwargs):
        self._logger.critical(self._format_message(message, **kwargs), exc_info=exc_info)
    
    def exception(self, message: str, **kwargs):
        self._logger.exception(self._format_message(message, **kwargs))


def setup_logging(
    level: str = 'info',
    log_file: Optional[str] = None,
    log_dir: str = 'logs',
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    use_json: bool = False,
    use_colors: bool = True,
) -> None:
    """
    配置全局日志设置
    
    Args:
        level: 日志级别 (debug/info/warning/error/critical)
        log_file: 日志文件名（可选）
        log_dir: 日志目录
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的备份文件数
        use_json: 是否使用JSON格式
        use_colors: 是否使用彩色输出
    
    环境变量覆盖:
        - LOG_LEVEL: 覆盖日志级别
        - LOG_FILE: 覆盖日志文件路径
        - LOG_FORMAT: 设置为 'json' 启用JSON格式
    """
    # 环境变量覆盖
    level = os.environ.get('LOG_LEVEL', level).lower()
    log_file = os.environ.get('LOG_FILE', log_file)
    if os.environ.get('LOG_FORMAT', '').lower() == 'json':
        use_json = True
    
    # 获取根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(LOG_LEVELS.get(level, logging.INFO))
    
    # 清除现有处理器
    root_logger.handlers.clear()
    
    # 选择格式
    fmt = JSON_FORMAT if use_json else DEFAULT_FORMAT
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(LOG_LEVELS.get(level, logging.INFO))
    
    if use_json:
        console_handler.setFormatter(logging.Formatter(fmt, DEFAULT_DATE_FORMAT))
    else:
        console_handler.setFormatter(ColoredFormatter(fmt, use_colors=use_colors))
    
    root_logger.addHandler(console_handler)
    
    # 文件处理器（可选）
    if log_file:
        # 确保日志目录存在
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
        
        file_path = log_path / log_file
        file_handler = logging.handlers.RotatingFileHandler(
            file_path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8',
        )
        file_handler.setLevel(LOG_LEVELS.get(level, logging.INFO))
        file_handler.setFormatter(logging.Formatter(fmt, DEFAULT_DATE_FORMAT))
        root_logger.addHandler(file_handler)
    
    # 设置第三方库的日志级别
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('websockets').setLevel(logging.WARNING)


def get_logger(name: str, structured: bool = False) -> logging.Logger | StructuredLogger:
    """
    获取日志记录器
    
    Args:
        name: 日志记录器名称（通常使用 __name__）
        structured: 是否返回结构化日志记录器
    
    Returns:
        日志记录器实例
    """
    logger = logging.getLogger(name)
    
    if structured:
        return StructuredLogger(logger)
    
    return logger


# 便捷函数：快速获取模块日志记录器
def module_logger(module_name: str = None) -> logging.Logger:
    """获取模块级别的日志记录器"""
    if module_name is None:
        # 尝试从调用栈获取模块名
        import inspect
        frame = inspect.currentframe()
        if frame and frame.f_back:
            module_name = frame.f_back.f_globals.get('__name__', 'unknown')
    return logging.getLogger(module_name)
