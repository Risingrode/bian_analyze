"""
币安行情分析系统
"""

from importlib import import_module
from typing import Any, Dict, Tuple

__version__ = "1.0.0"
__author__ = "Your Name"

_EXPORTS: Dict[str, Tuple[str, str]] = {
    'BinanceDataCollector': ('binance_client', 'BinanceDataCollector'),
    'TechnicalAnalyzer': ('technical_analyzer', 'TechnicalAnalyzer'),
    'AlertSystem': ('alert_system', 'AlertSystem'),
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name: str) -> Any:
    """Lazy-load heavy modules only when requested."""
    if name in _EXPORTS:
        module_name, attr_name = _EXPORTS[name]
        module = import_module(f"{__name__}.{module_name}")
        value = getattr(module, attr_name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
