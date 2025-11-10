import numpy as np
import pandas as pd
import pytest

from advanced_scoring import AdvancedScoringEngine
from technical_analyzer import TechnicalAnalyzer


def make_fake_klines(seed: int = 42, rows: int = 240) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = np.linspace(100, 120, rows)
    noise = rng.normal(0, 0.8, rows).cumsum()
    close = base + noise
    high = close + rng.uniform(0.1, 1.0, rows)
    low = close - rng.uniform(0.1, 1.0, rows)
    volume = rng.integers(50_000, 120_000, rows)
    ts = pd.date_range("2023-01-01", periods=rows, freq="H")
    return pd.DataFrame(
        {
            'open': close,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        },
        index=ts
    )


def build_tech_snapshot(analyzer: TechnicalAnalyzer, klines: pd.DataFrame) -> dict:
    kdj = analyzer.calculate_kdj(klines['high'], klines['low'], klines['close'])
    bb = analyzer.calculate_bollinger_bands(klines['close'])
    atr = analyzer.calculate_atr(klines['high'], klines['low'], klines['close'])
    rsi = analyzer.calculate_rsi(klines['close'])
    macd = analyzer.calculate_macd(klines['close'])
    return {
        'rsi': {'value': float(rsi.iloc[-1])},
        'macd': {'signal': 'bullish' if macd['MACD_hist'].iloc[-1] > 0 else 'bearish'},
        'bollinger': {'pband': float(bb['BB_pband'].iloc[-1])},
        'kdj': {
            'k': float(kdj['K'].iloc[-1]),
            'd': float(kdj['D'].iloc[-1])
        },
        'atr': {'percent': float((atr.iloc[-1] / klines['close'].iloc[-1]) * 100)},
        'trend': '温和上涨'
    }


@pytest.mark.parametrize("seed", [7, 13, 42])
def test_comprehensive_score_is_deterministic(seed: int):
    klines = make_fake_klines(seed)
    analyzer = TechnicalAnalyzer()
    tech_snapshot = build_tech_snapshot(analyzer, klines)

    engine = AdvancedScoringEngine()
    kwargs = dict(
        symbol="TEST",
        klines_1h=klines.tail(120),
        klines_4h=klines.tail(120),
        klines_1d=klines,
        tech_1h=tech_snapshot,
        tech_4h=tech_snapshot,
        tech_1d=tech_snapshot,
        ticker_24h={'quoteVolume': 1e8}
    )

    score1 = engine.calculate_comprehensive_score(**kwargs)
    score2 = engine.calculate_comprehensive_score(**kwargs)

    assert score1 == score2
    assert 0 <= score1['potential_score'] <= 100
    assert set(score1['breakdown']).issuperset(
        {'technical', 'momentum', 'volume', 'trend', 'volatility', 'consistency', 'pattern'}
    )
    # 确认多周期指标快照已生成
    assert engine.last_indicator_snapshot['combined'], "indicator snapshot should not be empty"
