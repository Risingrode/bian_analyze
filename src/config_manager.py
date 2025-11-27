"""
Centralized configuration loader with caching and auto-reload support.
Reduces redundant disk I/O and provides helpful error messages when the
configuration file is missing or malformed.

Supports environment variable overrides with the following patterns:
- BIAN_<SECTION>__<KEY> for nested config (e.g., BIAN_BINANCE__API_KEY)
- Environment variables take priority over YAML config values
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


# Environment variable prefix for config overrides
ENV_PREFIX = "BIAN_"


class ConfigManagerError(RuntimeError):
    """Base exception for configuration related issues."""


class ConfigNotFoundError(ConfigManagerError):
    """Raised when the configuration file does not exist."""


def _apply_env_overrides(config: Dict[str, Any], prefix: str = ENV_PREFIX) -> Dict[str, Any]:
    """
    Apply environment variable overrides to the config dictionary.
    
    Environment variable format: BIAN_<SECTION>__<KEY>=<VALUE>
    - Double underscore (__) denotes nested keys
    - Single underscore in key names is preserved
    
    Examples:
        BIAN_BINANCE__API_KEY=xxx -> config['binance']['api_key'] = 'xxx'
        BIAN_REDIS__HOST=localhost -> config['redis']['host'] = 'localhost'
        BIAN_DEBUG=true -> config['debug'] = True
    """
    for key, value in os.environ.items():
        if not key.startswith(prefix):
            continue
        
        # Remove prefix and split by double underscore for nesting
        config_path = key[len(prefix):].lower().split('__')
        
        # Convert value types
        parsed_value = _parse_env_value(value)
        
        # Navigate/create nested structure
        current = config
        for i, part in enumerate(config_path[:-1]):
            if part not in current:
                current[part] = {}
            elif not isinstance(current[part], dict):
                # Can't nest into non-dict, skip this override
                break
            current = current[part]
        else:
            # Set the final value
            final_key = config_path[-1]
            current[final_key] = parsed_value
    
    return config


def _parse_env_value(value: str) -> Any:
    """
    Parse environment variable string to appropriate Python type.
    
    Supports: bool, int, float, lists (comma-separated), and strings
    """
    # Handle boolean
    if value.lower() in ('true', 'yes', '1', 'on'):
        return True
    if value.lower() in ('false', 'no', '0', 'off'):
        return False
    
    # Handle None/null
    if value.lower() in ('none', 'null', ''):
        return None
    
    # Handle numeric types
    try:
        if '.' in value:
            return float(value)
        return int(value)
    except ValueError:
        pass
    
    # Handle comma-separated lists
    if ',' in value and not value.startswith(('[', '{')):
        return [item.strip() for item in value.split(',')]
    
    # Return as string
    return value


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
        
        # Apply environment variable overrides (env vars take priority)
        data = _apply_env_overrides(data)
        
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
