"""
异步任务处理模块

提供后台任务队列、定时任务和异步执行支持
适用于耗时操作如数据同步、报表生成、批量分析等
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Union
from functools import wraps

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class TaskResult:
    """任务执行结果"""
    task_id: str
    status: TaskStatus
    result: Any = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    @property
    def duration(self) -> Optional[float]:
        """执行时长（秒）"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    def to_dict(self) -> Dict:
        return {
            'task_id': self.task_id,
            'status': self.status.value,
            'result': self.result,
            'error': self.error,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'duration': self.duration,
        }


@dataclass
class Task:
    """任务定义"""
    id: str
    func: Callable
    args: tuple = field(default_factory=tuple)
    kwargs: Dict = field(default_factory=dict)
    priority: int = 0  # 越大优先级越高
    created_at: datetime = field(default_factory=datetime.now)
    timeout: Optional[float] = None
    
    def __lt__(self, other):
        # 用于优先级队列排序（优先级高的排前面）
        return self.priority > other.priority


class TaskQueue:
    """
    线程安全的任务队列
    
    支持:
    - 优先级调度
    - 任务超时
    - 任务结果跟踪
    - 并发控制
    """
    
    def __init__(
        self,
        max_workers: int = 4,
        max_queue_size: int = 1000,
    ):
        self.max_workers = max_workers
        self._queue: queue.PriorityQueue = queue.PriorityQueue(maxsize=max_queue_size)
        self._results: Dict[str, TaskResult] = {}
        self._results_lock = threading.Lock()
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._running = False
        self._worker_thread: Optional[threading.Thread] = None
        self._task_counter = 0
        self._counter_lock = threading.Lock()
    
    def _generate_task_id(self) -> str:
        """生成唯一任务ID"""
        with self._counter_lock:
            self._task_counter += 1
            return f"task_{self._task_counter}_{int(time.time() * 1000)}"
    
    def start(self):
        """启动任务队列处理"""
        if self._running:
            return
        
        self._running = True
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers)
        self._worker_thread = threading.Thread(target=self._process_queue, daemon=True)
        self._worker_thread.start()
        logger.info(f"任务队列已启动 | workers={self.max_workers}")
    
    def stop(self, wait: bool = True):
        """停止任务队列"""
        self._running = False
        if self._executor:
            self._executor.shutdown(wait=wait)
            self._executor = None
        logger.info("任务队列已停止")
    
    def submit(
        self,
        func: Callable,
        *args,
        priority: int = 0,
        timeout: Optional[float] = None,
        **kwargs
    ) -> str:
        """
        提交任务到队列
        
        Args:
            func: 要执行的函数
            *args: 位置参数
            priority: 优先级（越大越优先）
            timeout: 超时时间（秒）
            **kwargs: 关键字参数
        
        Returns:
            任务ID
        """
        task_id = self._generate_task_id()
        task = Task(
            id=task_id,
            func=func,
            args=args,
            kwargs=kwargs,
            priority=priority,
            timeout=timeout,
        )
        
        # 初始化结果
        with self._results_lock:
            self._results[task_id] = TaskResult(
                task_id=task_id,
                status=TaskStatus.PENDING,
            )
        
        self._queue.put(task)
        logger.debug(f"任务已提交 | task_id={task_id} | priority={priority}")
        return task_id
    
    def get_result(self, task_id: str) -> Optional[TaskResult]:
        """获取任务结果"""
        with self._results_lock:
            return self._results.get(task_id)
    
    def get_status(self, task_id: str) -> Optional[TaskStatus]:
        """获取任务状态"""
        result = self.get_result(task_id)
        return result.status if result else None
    
    def wait_for_result(self, task_id: str, timeout: float = None) -> Optional[TaskResult]:
        """
        等待任务完成并返回结果
        
        Args:
            task_id: 任务ID
            timeout: 等待超时（秒）
        
        Returns:
            任务结果，超时返回None
        """
        start_time = time.time()
        while True:
            result = self.get_result(task_id)
            if result and result.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                return result
            
            if timeout and (time.time() - start_time) > timeout:
                return None
            
            time.sleep(0.1)
    
    def _process_queue(self):
        """队列处理循环"""
        while self._running:
            try:
                task = self._queue.get(timeout=1.0)
            except queue.Empty:
                continue
            
            if self._executor:
                future = self._executor.submit(self._execute_task, task)
    
    def _execute_task(self, task: Task):
        """执行单个任务"""
        task_id = task.id
        
        # 更新状态为运行中
        with self._results_lock:
            if task_id in self._results:
                self._results[task_id].status = TaskStatus.RUNNING
                self._results[task_id].started_at = datetime.now()
        
        try:
            # 带超时执行
            if task.timeout:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(task.func, *task.args, **task.kwargs)
                    result = future.result(timeout=task.timeout)
            else:
                result = task.func(*task.args, **task.kwargs)
            
            # 成功
            with self._results_lock:
                if task_id in self._results:
                    self._results[task_id].status = TaskStatus.COMPLETED
                    self._results[task_id].result = result
                    self._results[task_id].completed_at = datetime.now()
            
            logger.debug(f"任务完成 | task_id={task_id}")
            
        except concurrent.futures.TimeoutError:
            with self._results_lock:
                if task_id in self._results:
                    self._results[task_id].status = TaskStatus.FAILED
                    self._results[task_id].error = "任务执行超时"
                    self._results[task_id].completed_at = datetime.now()
            logger.warning(f"任务超时 | task_id={task_id}")
            
        except Exception as e:
            with self._results_lock:
                if task_id in self._results:
                    self._results[task_id].status = TaskStatus.FAILED
                    self._results[task_id].error = str(e)
                    self._results[task_id].completed_at = datetime.now()
            logger.error(f"任务失败 | task_id={task_id} | error={e}")
    
    def get_queue_stats(self) -> Dict:
        """获取队列统计信息"""
        with self._results_lock:
            status_counts = {}
            for result in self._results.values():
                status = result.status.value
                status_counts[status] = status_counts.get(status, 0) + 1
        
        return {
            'queue_size': self._queue.qsize(),
            'total_tasks': len(self._results),
            'status_counts': status_counts,
            'running': self._running,
        }
    
    def cleanup_old_results(self, max_age_seconds: float = 3600):
        """清理旧的任务结果"""
        now = datetime.now()
        to_remove = []
        
        with self._results_lock:
            for task_id, result in self._results.items():
                if result.completed_at:
                    age = (now - result.completed_at).total_seconds()
                    if age > max_age_seconds:
                        to_remove.append(task_id)
            
            for task_id in to_remove:
                del self._results[task_id]
        
        if to_remove:
            logger.debug(f"清理了 {len(to_remove)} 个旧任务结果")
        return len(to_remove)


# 全局任务队列
_task_queue: Optional[TaskQueue] = None


def get_task_queue() -> TaskQueue:
    """获取全局任务队列"""
    global _task_queue
    if _task_queue is None:
        _task_queue = TaskQueue()
        _task_queue.start()
    return _task_queue


def background_task(priority: int = 0, timeout: float = None):
    """
    装饰器：将函数标记为后台任务
    
    使用方式:
        @background_task(priority=1, timeout=60)
        def my_long_task(param):
            ...
        
        # 调用时返回task_id而不是直接执行
        task_id = my_long_task.submit(param)
        result = my_long_task.wait(task_id, timeout=30)
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 直接调用时同步执行
            return func(*args, **kwargs)
        
        def submit(*args, **kwargs) -> str:
            """提交为后台任务"""
            return get_task_queue().submit(func, *args, priority=priority, timeout=timeout, **kwargs)
        
        def wait(task_id: str, timeout: float = None) -> Optional[TaskResult]:
            """等待任务完成"""
            return get_task_queue().wait_for_result(task_id, timeout)
        
        wrapper.submit = submit
        wrapper.wait = wait
        wrapper.is_background_task = True
        return wrapper
    
    return decorator


# ============== 异步支持 ==============

class AsyncTaskRunner:
    """
    异步任务运行器
    
    用于在同步代码中运行异步函数
    """
    
    def __init__(self):
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
    
    def start(self):
        """启动异步事件循环"""
        if self._loop is not None:
            return
        
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
    
    def _run_loop(self):
        """在后台线程运行事件循环"""
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()
    
    def stop(self):
        """停止事件循环"""
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)
            self._loop = None
            self._thread = None
    
    def run(self, coro) -> Any:
        """
        运行异步协程
        
        Args:
            coro: 异步协程
        
        Returns:
            协程返回值
        """
        if self._loop is None:
            self.start()
        
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result()
    
    def run_many(self, coros: List, timeout: float = None) -> List[Any]:
        """
        并发运行多个协程
        
        Args:
            coros: 协程列表
            timeout: 超时时间
        
        Returns:
            结果列表
        """
        if self._loop is None:
            self.start()
        
        async def gather_all():
            return await asyncio.gather(*coros, return_exceptions=True)
        
        future = asyncio.run_coroutine_threadsafe(gather_all(), self._loop)
        return future.result(timeout=timeout)


# 全局异步运行器
_async_runner: Optional[AsyncTaskRunner] = None


def get_async_runner() -> AsyncTaskRunner:
    """获取全局异步运行器"""
    global _async_runner
    if _async_runner is None:
        _async_runner = AsyncTaskRunner()
        _async_runner.start()
    return _async_runner


def run_async(coro) -> Any:
    """便捷函数：运行异步协程"""
    return get_async_runner().run(coro)
