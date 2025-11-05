"""
交易对管理与自动发现

功能：
- 自动发现现货 USDT 交易对（TRADING）
- 自动发现USDT本位永续（UM）合约交易对（PERPETUAL）
"""

from typing import List, Tuple
from binance.client import Client
from binance.um_futures import UMFutures
import logging


logger = logging.getLogger(__name__)


def list_spot_usdt_symbols(client: Client, limit_top_by_volume: int | None = None) -> List[str]:
    """
    列出现货市场所有USDT交易对（状态为TRADING）
    可选：按24h成交额排序取前N个
    """
    try:
        info = client.get_exchange_info()
        symbols = [
            s['symbol'] for s in info.get('symbols', [])
            if s.get('status') == 'TRADING'
            and s.get('quoteAsset') == 'USDT'
            and s.get('isSpotTradingAllowed', True)
        ]

        if limit_top_by_volume:
            # 用24h成交额排序
            tickers = client.get_ticker()
            vol_map = {t['symbol']: float(t.get('quoteVolume', 0.0)) for t in tickers}
            symbols.sort(key=lambda x: vol_map.get(x, 0.0), reverse=True)
            return symbols[:limit_top_by_volume]
        return symbols
    except Exception as e:
        logger.error(f"获取现货交易对失败: {e}")
        return []


def list_um_perpetual_symbols(api_key: str, api_secret: str, limit_top_by_volume: int | None = None) -> List[str]:
    """
    列出USDT本位永续合约交易对（UM Futures, PERPETUAL）
    可选：按24h成交额排序取前N个
    """
    try:
        um = UMFutures(key=api_key, secret=api_secret)
        info = um.exchange_info()
        # exchange_info返回的symbols中包含contractType
        symbols = [
            s['symbol'] for s in info.get('symbols', [])
            if s.get('status') == 'TRADING'
            and s.get('quoteAsset') == 'USDT'
            and s.get('contractType') == 'PERPETUAL'
        ]
        if limit_top_by_volume:
            tickers = um.ticker_24hr_price_change()
            vol_map = {t['symbol']: float(t.get('quoteVolume', 0.0)) for t in tickers}
            symbols.sort(key=lambda x: vol_map.get(x, 0.0), reverse=True)
            return symbols[:limit_top_by_volume]
        return symbols
    except Exception as e:
        logger.error(f"获取UM永续合约交易对失败: {e}")
        return []

