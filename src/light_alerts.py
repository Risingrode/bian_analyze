"""
Lightweight alerting based on recommendation / risk_score / confidence.

Design goals:
- Per-symbol EWM baselines for level detection
- z-score (EWM-based) thresholds for multi-level alerts
- Debounce/cooldown per (symbol, rule)
- Watchlist priority: alerts for watchlist symbols are prioritized
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime, timedelta
import math


def _now() -> datetime:
    return datetime.utcnow()


# 报警级别优先级映射（数字越小优先级越高）
LEVEL_PRIORITY = {
    'critical': 1,
    'important': 2,
    'warning': 3,
    'info': 4
}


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
                 thresholds: Optional[Dict[str, float]] = None,
                 watchlist_service=None):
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
        self.watchlist_service = watchlist_service
        self._watchlist_cache: Set[str] = set()
        self._watchlist_cache_time: Optional[datetime] = None
        self._watchlist_cache_ttl = 60  # 缓存60秒

    def _state(self, symbol: str) -> SymbolState:
        if symbol not in self.state:
            self.state[symbol] = SymbolState()
        return self.state[symbol]
    
    def _refresh_watchlist_cache(self) -> None:
        """刷新自选列表缓存"""
        now = _now()
        if (self._watchlist_cache_time is None or 
            (now - self._watchlist_cache_time).total_seconds() > self._watchlist_cache_ttl):
            if self.watchlist_service:
                try:
                    symbols = self.watchlist_service.get_watchlist_symbols()
                    self._watchlist_cache = set(symbols)
                except Exception:
                    pass  # 保持旧缓存
            self._watchlist_cache_time = now
    
    def is_in_watchlist(self, symbol: str) -> bool:
        """检查币种是否在自选列表中"""
        self._refresh_watchlist_cache()
        return symbol.upper() in self._watchlist_cache
    
    def set_watchlist_service(self, watchlist_service) -> None:
        """设置自选列表服务"""
        self.watchlist_service = watchlist_service
        self._watchlist_cache.clear()
        self._watchlist_cache_time = None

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
        is_watchlist = self.is_in_watchlist(symbol)
        return {
            'ts': _now().isoformat(),
            'symbol': symbol,
            'type': atype,            # opportunity | risk | confidence
            'level': level,           # info | warning | important | critical
            'recommendation': recommendation,
            'is_watchlist': is_watchlist,  # 是否为自选币种
            'metrics': {
                'potential_score': round(potential, 2),
                'risk_score': round(risk, 2),
                'confidence': round(confidence, 2),
                'z': zmeta
            }
        }
    
    def prioritize_alerts(self, alerts: List[Dict]) -> List[Dict]:
        """
        对报警列表进行优先级排序
        
        排序规则：
        1. 自选币种优先
        2. 报警级别（critical > important > warning > info）
        3. 时间戳（最新的在前）
        
        Args:
            alerts: 报警列表
            
        Returns:
            排序后的报警列表
        """
        def sort_key(alert: Dict) -> Tuple[int, int, str]:
            # 自选币种优先级：自选=0，非自选=1
            watchlist_priority = 0 if alert.get('is_watchlist', False) else 1
            # 报警级别优先级
            level_priority = LEVEL_PRIORITY.get(alert.get('level', 'info'), 4)
            # 时间戳（倒序，所以取负）
            ts = alert.get('ts', '')
            return (watchlist_priority, level_priority, ts)
        
        # 按优先级排序（自选优先，级别高优先，时间新优先）
        return sorted(alerts, key=sort_key, reverse=False)

    def evaluate_batch(self, rows: List[Dict]) -> Dict:
        """
        批量评估报警
        
        Args:
            rows: 币种数据列表
            
        Returns:
            报警结果，自选币种报警优先排序
        """
        all_alerts: List[Dict] = []
        for row in rows:
            sym = row.get('symbol')
            if not sym:
                continue
            alerts = self.update_and_eval(sym, row)
            all_alerts.extend(alerts)
        
        # 按优先级排序：自选币种优先
        all_alerts = self.prioritize_alerts(all_alerts)
        
        # 统计自选币种报警数量
        watchlist_alerts = [a for a in all_alerts if a.get('is_watchlist', False)]

        summary = {
            'total': len(all_alerts),
            'watchlist_count': len(watchlist_alerts),  # 自选币种报警数量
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

