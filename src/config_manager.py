"""
Centralized configuration loader with caching and auto-reload support.
Reduces redundant disk I/O and provides helpful error messages when the
configuration file is missing or malformed.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


class ConfigManagerError(RuntimeError):
    """Base exception for configuration related issues."""


class ConfigNotFoundError(ConfigManagerError):
    """Raised when the configuration file does not exist."""


class ConfigManager:
    """
    Thread-safe configuration loader with caching and optional auto-reload.

    Args:
        path: Path to the YAML configuration file.
        auto_reload: Whether to auto reload when file mtime changes.
        reload_interval: Minimum seconds between reload checks.
    """

    def __init__(
        self,
        path: str | Path = "config/config.yaml",
        *,
        auto_reload: bool = True,
        reload_interval: float = 5.0,
    ):
        self._path = Path(path)
        self._auto_reload = auto_reload
        self._reload_interval = reload_interval
        self._lock = threading.RLock()
        self._cached_config: Optional[Dict[str, Any]] = None
        self._last_load_ts: float = 0.0
        self._last_mtime: float = 0.0
        self._last_check_ts: float = 0.0

    @property
    def path(self) -> Path:
        return self._path

    def get_config(self, *, force_reload: bool = False) -> Dict[str, Any]:
        """
        Return the parsed configuration dictionary.

        Args:
            force_reload: Bypass the cache and reload from disk.
        """
        with self._lock:
            if not force_reload and self._cached_config is not None:
                if not self._should_reload():
                    return self._cached_config

            self._cached_config = self._load_from_disk()
            self._last_load_ts = time.time()
            self._last_check_ts = self._last_load_ts
            return self._cached_config

    def invalidate(self):
        """Clear the cached config forcing the next call to reload."""
        with self._lock:
            self._cached_config = None

    def _should_reload(self) -> bool:
        if not self._auto_reload:
            return False

        now = time.time()
        if (now - self._last_check_ts) < self._reload_interval:
            return False

        self._last_check_ts = now
        try:
            current_mtime = self._path.stat().st_mtime
        except FileNotFoundError as exc:
            raise ConfigNotFoundError(f"配置文件不存在: {self._path}") from exc

        if current_mtime > self._last_mtime:
            return True
        return False

    def _load_from_disk(self) -> Dict[str, Any]:
        try:
            with self._path.open("r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        except FileNotFoundError as exc:
            raise ConfigNotFoundError(f"配置文件不存在: {self._path}") from exc
        except yaml.YAMLError as exc:
            raise ConfigManagerError(f"配置文件解析失败: {self._path}") from exc

        self._last_mtime = self._path.stat().st_mtime
        return data


_MANAGER_CACHE: Dict[Path, ConfigManager] = {}
_MANAGER_LOCK = threading.Lock()


def get_config_manager(path: str | Path = "config/config.yaml") -> ConfigManager:
    """
    Return a cached ConfigManager instance for the given path.
    """
    normalized = Path(path).resolve()
    with _MANAGER_LOCK:
        manager = _MANAGER_CACHE.get(normalized)
        if manager is None:
            manager = ConfigManager(normalized)
            _MANAGER_CACHE[normalized] = manager
        return manager


def load_config(path: str | Path = "config/config.yaml", *, force_reload: bool = False) -> Dict[str, Any]:
    """
    Convenience helper to fetch a configuration dict directly.
    """
    return get_config_manager(path).get_config(force_reload=force_reload)


def invalidate_config(path: str | Path = "config/config.yaml"):
    """Invalidate the cached configuration for the given path."""
    get_config_manager(path).invalidate()
