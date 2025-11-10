"""
Lightweight alerting based on recommendation / risk_score / confidence.

Design goals:
- Per-symbol EWM baselines for level detection
- z-score (EWM-based) thresholds for multi-level alerts
- Debounce/cooldown per (symbol, rule)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import math


def _now() -> datetime:
    return datetime.utcnow()


@dataclass
class EWMStat:
    mean: float = 0.0
    var: float = 0.0
    initialized: bool = False

    def update(self, x: float, alpha: float = 0.2) -> Tuple[float, float]:
        if not self.initialized:
            self.mean = x
            self.var = 1.0  # seed var to avoid div-by-zero
            self.initialized = True
            return self.mean, self.var
        # Update mean then var (variance of new data around new mean)
        new_mean = alpha * x + (1 - alpha) * self.mean
        # Use squared deviation from new mean
        dev2 = (x - new_mean) * (x - new_mean)
        new_var = alpha * dev2 + (1 - alpha) * self.var
        self.mean, self.var = new_mean, max(new_var, 1e-6)
        return self.mean, self.var

    def zscore(self, x: float) -> float:
        std = math.sqrt(max(self.var, 1e-6))
        return (x - self.mean) / std


@dataclass
class SymbolState:
    e_potential: EWMStat = field(default_factory=EWMStat)
    e_risk: EWMStat = field(default_factory=EWMStat)
    e_conf: EWMStat = field(default_factory=EWMStat)
    last_alerts: Dict[str, datetime] = field(default_factory=dict)


class LightAlertEngine:
    def __init__(self,
                 alpha: float = 0.2,
                 cooldowns: Optional[Dict[str, int]] = None,
                 thresholds: Optional[Dict[str, float]] = None):
        self.alpha = alpha
        self.cooldowns = cooldowns or {
            'opportunity': 900,  # 15m
            'risk': 1800,        # 30m
            'confidence': 1200   # 20m
        }
        # z-score thresholds
        self.thresholds = thresholds or {
            'warn': 1.2,
            'important': 1.8,
            'critical': 2.5,
            'conf_drop': -2.0
        }
        self.state: Dict[str, SymbolState] = {}

    def _state(self, symbol: str) -> SymbolState:
        if symbol not in self.state:
            self.state[symbol] = SymbolState()
        return self.state[symbol]

    def _cooldown_ok(self, st: SymbolState, rule: str, now: datetime) -> Tuple[bool, int]:
        cd = self.cooldowns.get(rule, 600)
        last = st.last_alerts.get(rule)
        if not last:
            return True, 0
        elapsed = (now - last).total_seconds()
        if elapsed >= cd:
            return True, 0
        return False, int(cd - elapsed)

    def update_and_eval(self, symbol: str, metrics: Dict) -> List[Dict]:
        """
        metrics expects keys: potential_score, risk_score, confidence, recommendation, change_24h(optional)
        """
        st = self._state(symbol)
        now = _now()
        alerts: List[Dict] = []

        p = float(metrics.get('potential_score', 50))
        r = float(metrics.get('risk_score', 50))
        c = float(metrics.get('confidence', 50))
        rec = str(metrics.get('recommendation', '观望'))
        chg = float(metrics.get('change_24h', 0))

        # Update EWM baselines
        mp, vp = st.e_potential.update(p, self.alpha)
        mr, vr = st.e_risk.update(r, self.alpha)
        mc, vc = st.e_conf.update(c, self.alpha)

        zp = st.e_potential.zscore(p)
        zr = st.e_risk.zscore(r)
        zc = st.e_conf.zscore(c)

        # Rules
        # 1) Opportunity: high potential, low risk, high confidence or positive momentum
        if (rec in ('强烈推荐', '推荐') or zp >= self.thresholds['warn']) and r <= 40 and (c >= 60 or chg >= 3):
            ok, remain = self._cooldown_ok(st, 'opportunity', now)
            if ok:
                level = self._level_from_z(zp)
                alerts.append(self._make_alert(symbol, 'opportunity', level, {
                    'reason': 'high_potential_low_risk',
                    'zp': round(zp, 2), 'zr': round(zr, 2), 'zc': round(zc, 2)
                }, rec, p, r, c))
                st.last_alerts['opportunity'] = now

        # 2) Risk spike: risk surge or high baseline risk
        if r >= 80 or zr >= self.thresholds['warn']:
            ok, remain = self._cooldown_ok(st, 'risk', now)
            if ok:
                level = self._level_from_z(max(zr, (r - 80) / 5.0))
                alerts.append(self._make_alert(symbol, 'risk', level, {
                    'reason': 'risk_spike',
                    'zp': round(zp, 2), 'zr': round(zr, 2), 'zc': round(zc, 2)
                }, rec, p, r, c))
                st.last_alerts['risk'] = now

        # 3) Confidence collapse
        if c <= 30 or zc <= self.thresholds['conf_drop']:
            ok, remain = self._cooldown_ok(st, 'confidence', now)
            if ok:
                # Invert z for level mapping when drop is negative
                level = self._level_from_z(abs(min(0.0, zc)))
                alerts.append(self._make_alert(symbol, 'confidence', level, {
                    'reason': 'confidence_drop',
                    'zp': round(zp, 2), 'zr': round(zr, 2), 'zc': round(zc, 2)
                }, rec, p, r, c))
                st.last_alerts['confidence'] = now

        return alerts

    def _level_from_z(self, z: float) -> str:
        if z >= self.thresholds['critical']:
            return 'critical'
        if z >= self.thresholds['important']:
            return 'important'
        if z >= self.thresholds['warn']:
            return 'warning'
        return 'info'

    def _make_alert(self, symbol: str, atype: str, level: str, zmeta: Dict,
                    recommendation: str, potential: float, risk: float, confidence: float) -> Dict:
        return {
            'ts': _now().isoformat(),
            'symbol': symbol,
            'type': atype,            # opportunity | risk | confidence
            'level': level,           # info | warning | important | critical
            'recommendation': recommendation,
            'metrics': {
                'potential_score': round(potential, 2),
                'risk_score': round(risk, 2),
                'confidence': round(confidence, 2),
                'z': zmeta
            }
        }

    def evaluate_batch(self, rows: List[Dict]) -> Dict:
        """rows: list of coin dictionaries from ranking_data."""
        all_alerts: List[Dict] = []
        for row in rows:
            sym = row.get('symbol')
            if not sym:
                continue
            alerts = self.update_and_eval(sym, row)
            all_alerts.extend(alerts)

        summary = {
            'total': len(all_alerts),
            'by_level': {
                'critical': len([a for a in all_alerts if a['level'] == 'critical']),
                'important': len([a for a in all_alerts if a['level'] == 'important']),
                'warning': len([a for a in all_alerts if a['level'] == 'warning']),
                'info': len([a for a in all_alerts if a['level'] == 'info'])
            },
            'by_type': {
                'opportunity': len([a for a in all_alerts if a['type'] == 'opportunity']),
                'risk': len([a for a in all_alerts if a['type'] == 'risk']),
                'confidence': len([a for a in all_alerts if a['type'] == 'confidence'])
            }
        }

        return {
            'success': True,
            'ts': _now().isoformat(),
            'summary': summary,
            'items': all_alerts
        }

