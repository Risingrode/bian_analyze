"""
现货排行榜引擎 - 优化版
采用并发处理、智能缓存、进度监控等优化技术
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from binance_client import BinanceDataCollector
from technical_analyzer import TechnicalAnalyzer
from advanced_scoring import AdvancedScoringEngine
from error_handler import retry_on_failure, safe_execute, error_handler
from data_validator import data_validator


class OptimizedSpotRankingEngine:
    """优化的现货排行榜分析引擎"""
    
    def __init__(self, binance_client: BinanceDataCollector, max_workers: int = 10):
        self.client = binance_client
        self.analyzer = TechnicalAnalyzer()
        self.advanced_scorer = AdvancedScoringEngine()  # 高级评分引擎
        self.logger = logging.getLogger(__name__)
        self.max_workers = max_workers  # 并发工作线程数
        
        # 缓存机制
        self._symbol_cache = None
        self._symbol_cache_time = None
        self._kline_cache = {}  # {symbol: {interval: (data, timestamp)}}
        self._cache_ttl = 300  # K线缓存5分钟
        self._symbol_cache_ttl = 3600  # Symbol缓存1小时
        self._cache_lock = Lock()
        
        # 进度追踪
        self.scan_progress = {
            'total': 0,
            'completed': 0,
            'failed': 0,
            'current': '',
            'start_time': None,
            'status': 'idle'
        }
        self._progress_lock = Lock()
        
        # 重试配置
        self.max_retries = 3
        self.retry_delay = 1
        
        # 性能统计
        self.stats = {
            'total_api_calls': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'average_analysis_time': 0
        }
    
    def update_progress(self, **kwargs):
        """更新扫描进度"""
        with self._progress_lock:
            self.scan_progress.update(kwargs)
    
    def get_progress(self) -> Dict:
        """获取当前进度"""
        with self._progress_lock:
            progress = self.scan_progress.copy()
            if progress['total'] > 0:
                progress['percentage'] = (progress['completed'] / progress['total']) * 100
            else:
                progress['percentage'] = 0
            
            # 计算预估剩余时间
            if progress['start_time'] and progress['completed'] > 0:
                elapsed = time.time() - progress['start_time']
                rate = progress['completed'] / elapsed
                remaining = (progress['total'] - progress['completed']) / rate if rate > 0 else 0
                progress['eta_seconds'] = int(remaining)
            else:
                progress['eta_seconds'] = 0
            
            return progress
    
    def get_cached_kline(self, symbol: str, interval: str) -> Optional[pd.DataFrame]:
        """从缓存获取K线数据"""
        with self._cache_lock:
            if symbol in self._kline_cache and interval in self._kline_cache[symbol]:
                data, timestamp = self._kline_cache[symbol][interval]
                age = time.time() - timestamp
                if age < self._cache_ttl:
                    self.stats['cache_hits'] += 1
                    self.logger.debug(f"缓存命中: {symbol} {interval} (age: {age:.0f}s)")
                    return data.copy()
        
        self.stats['cache_misses'] += 1
        return None
    
    def set_cached_kline(self, symbol: str, interval: str, data: pd.DataFrame):
        """缓存K线数据"""
        with self._cache_lock:
            if symbol not in self._kline_cache:
                self._kline_cache[symbol] = {}
            self._kline_cache[symbol][interval] = (data, time.time())
    
    def clear_old_cache(self):
        """清理过期缓存"""
        with self._cache_lock:
            current_time = time.time()
            symbols_to_remove = []
            
            for symbol, intervals in self._kline_cache.items():
                intervals_to_remove = []
                for interval, (data, timestamp) in intervals.items():
                    if current_time - timestamp > self._cache_ttl:
                        intervals_to_remove.append(interval)
                
                for interval in intervals_to_remove:
                    del intervals[interval]
                
                if not intervals:
                    symbols_to_remove.append(symbol)
            
            for symbol in symbols_to_remove:
                del self._kline_cache[symbol]
    
    def analyze_single_coin_cached(self, symbol: str) -> Optional[Dict]:
        """
        分析单个币种（使用缓存优化）
        """
        if not symbol or not isinstance(symbol, str):
            return None
        
        analysis_start = time.time()
        
        try:
            # 获取24小时数据
            ticker_24h = None
            for attempt in range(self.max_retries):
                try:
                    ticker_24h = self.client.get_ticker_24h(symbol)
                    self.stats['total_api_calls'] += 1
                    if ticker_24h:
                        break
                except Exception as e:
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay * (attempt + 1))  # 指数退避
                    else:
                        raise
            
            if not ticker_24h:
                return None
            
            # 获取K线数据（优先使用缓存）
            intervals = {'1h': 168, '4h': 168, '1d': 90}
            klines = {}
            
            for interval, limit in intervals.items():
                # 尝试从缓存获取
                cached_data = self.get_cached_kline(symbol, interval)
                if cached_data is not None and not cached_data.empty:
                    klines[interval] = cached_data
                else:
                    # 缓存未命中，从API获取
                    try:
                        data = self.client.get_klines(symbol, interval, limit)
                        self.stats['total_api_calls'] += 1
                        if not data.empty:
                            klines[interval] = data
                            self.set_cached_kline(symbol, interval, data)
                    except Exception as e:
                        self.logger.warning(f"{symbol}: 获取{interval} K线失败: {e}")
                        return None
            
            # 验证数据完整性
            if len(klines) != len(intervals):
                return None
            
            for interval, data in klines.items():
                min_length = {'1h': 50, '4h': 50, '1d': 30}
                if len(data) < min_length.get(interval, 30):
                    self.logger.warning(f"{symbol}: {interval}数据量不足")
                    return None
            
            # 基础数据
            try:
                current_price = float(ticker_24h.get('lastPrice', 0))
                price_change_24h = float(ticker_24h.get('priceChangePercent', 0))
                volume_24h = float(ticker_24h.get('quoteVolume', 0))
                high_24h = float(ticker_24h.get('highPrice', current_price))
                low_24h = float(ticker_24h.get('lowPrice', current_price))
                
                if current_price <= 0 or volume_24h < 0:
                    return None
            except (ValueError, TypeError, KeyError) as e:
                self.logger.warning(f"{symbol}: 数据解析失败: {e}")
                return None
            
            # 技术分析（带验证）
            try:
                tech_1h = self.analyzer.comprehensive_analysis(klines['1h'])
                tech_4h = self.analyzer.comprehensive_analysis(klines['4h'])
                tech_1d = self.analyzer.comprehensive_analysis(klines['1d'])
                
                # 验证技术分析结果
                for tech, period in [(tech_1h, '1h'), (tech_4h, '4h'), (tech_1d, '1d')]:
                    if not tech:
                        return None
                    is_valid, error_msg = data_validator.validate_technical_indicators(tech)
                    if not is_valid:
                        self.logger.debug(f"{symbol} {period} 技术分析无效: {error_msg}")
                        return None
                        
            except Exception as e:
                self.logger.warning(f"{symbol}: 技术分析失败: {e}")
                return None
            
            # 使用高级评分系统计算
            try:
                scoring_result = self.advanced_scorer.calculate_comprehensive_score(
                    symbol=symbol,
                    klines_1h=klines['1h'],
                    klines_4h=klines['4h'],
                    klines_1d=klines['1d'],
                    tech_1h=tech_1h,
                    tech_4h=tech_4h,
                    tech_1d=tech_1d,
                    ticker_24h=ticker_24h
                )
                
                potential_score = scoring_result['potential_score']
                risk_score = scoring_result['risk_score']
                confidence = scoring_result['confidence']
                breakdown = scoring_result['breakdown']
                recommendation = scoring_result['recommendation']
                
                # 趋势判断（保留原有逻辑作为补充）
                trend = self._determine_trend(tech_1h, tech_4h, tech_1d)
                
                # 获取K线形态详情
                pattern_details = self.advanced_scorer.get_pattern_details(klines['1d'])
                
            except Exception as e:
                self.logger.warning(f"{symbol}: 高级评分失败，使用简化评分: {e}")
                # 降级到简化评分
                potential_score = self._calculate_potential_score(
                    tech_1h, tech_4h, tech_1d, ticker_24h
                )
                risk_score = self._calculate_risk_score(
                    tech_1h, tech_4h, tech_1d, ticker_24h
                )
                trend = self._determine_trend(tech_1h, tech_4h, tech_1d)
                confidence = 50.0
                breakdown = {}
                recommendation = "观望"
                pattern_details = {'patterns': [], 'summary': {}}
            
            # 组装结果（安全提取指标值）
            rsi_1h_info = tech_1h.get('rsi', {})
            rsi_1h_val = data_validator.sanitize_score(
                float(rsi_1h_info.get('value', 50) if isinstance(rsi_1h_info, dict) else 50),
                0, 100
            )
            
            rsi_1d_info = tech_1d.get('rsi', {})
            rsi_1d_val = data_validator.sanitize_score(
                float(rsi_1d_info.get('value', 50) if isinstance(rsi_1d_info, dict) else 50),
                0, 100
            )
            
            macd_info = tech_1d.get('macd', {})
            macd_sig = macd_info.get('signal', 'neutral') if isinstance(macd_info, dict) else 'neutral'
            
            vol_info = tech_1d.get('volume', {})
            vol_trend = vol_info.get('trend', 'normal') if isinstance(vol_info, dict) else 'normal'
            
            # 清理评分数据
            potential_score = data_validator.sanitize_score(potential_score, 0, 100)
            risk_score = data_validator.sanitize_score(risk_score, 0, 100)
            confidence = data_validator.sanitize_score(confidence, 0, 100)
            breakdown = data_validator.sanitize_dict(breakdown, 50.0)
            
            # 计算支撑位和阻力位
            support = low_24h
            resistance = high_24h
            
            # 提取更多技术指标
            ma_info = tech_1d.get('ma', {})
            ma_position = ma_info.get('position', '未知') if isinstance(ma_info, dict) else '未知'
            
            # 生成交易信号
            signals = []
            if rsi_1d_val < 30:
                signals.append('RSI超卖')
            elif rsi_1d_val > 70:
                signals.append('RSI超买')
            
            if macd_sig == 'bullish':
                signals.append('MACD金叉')
            elif macd_sig == 'bearish':
                signals.append('MACD死叉')
            
            if vol_trend == 'increasing':
                signals.append('成交量放大')
            
            # 动量判断
            if price_change_24h > 10:
                momentum = '强'
            elif price_change_24h > 3:
                momentum = '中'
            elif price_change_24h < -10:
                momentum = '弱'
            else:
                momentum = '中'
            
            result = {
                'symbol': symbol,
                'price': current_price,  # 详情页需要的字段名
                'current_price': current_price,
                'change_24h': price_change_24h,
                'volume_24h': volume_24h,
                'high_24h': high_24h,
                'low_24h': low_24h,
                'potential_score': potential_score,
                'risk_score': risk_score,
                'confidence': confidence,  # 新增：信号置信度
                'trend': trend,
                'momentum': momentum,
                'recommendation': recommendation,  # 新增：交易建议
                'rsi': rsi_1d_val,  # 详情页需要的字段名
                'rsi_1h': rsi_1h_val,
                'rsi_1d': rsi_1d_val,
                'macd_signal': macd_sig,
                'ma_position': ma_position,
                'volume_trend': vol_trend,
                'support': support,
                'resistance': resistance,
                'signals': signals,
                'score_breakdown': breakdown,  # 新增：评分明细
                'candlestick_patterns': pattern_details['patterns'],  # 新增：K线形态
                'pattern_summary': pattern_details['summary'],  # 新增：形态摘要
                'analysis_time': time.time() - analysis_start
            }
            
            return result
            
        except Exception as e:
            self.logger.error(f"{symbol}: 分析失败: {e}")
            return None
    
    def _calculate_potential_score(self, tech_1h, tech_4h, tech_1d, ticker_24h) -> float:
        """计算上涨潜力评分（简化版）"""
        score = 50.0
        
        try:
            # RSI评分
            rsi_info = tech_1d.get('rsi', {})
            rsi_1d = float(rsi_info.get('value', 50) if isinstance(rsi_info, dict) else 50)
            if 30 <= rsi_1d <= 45:
                score += 15
            elif 20 <= rsi_1d < 30:
                score += 20
            elif rsi_1d > 70:
                score -= 10
            
            # MACD评分
            macd_info = tech_1d.get('macd', {})
            macd_signal = macd_info.get('signal', 'neutral') if isinstance(macd_info, dict) else 'neutral'
            if macd_signal == 'bullish':
                score += 15
            elif macd_signal == 'bearish':
                score -= 10
            
            # 成交量评分
            volume_info = tech_1d.get('volume', {})
            volume_trend = volume_info.get('trend', 'normal') if isinstance(volume_info, dict) else 'normal'
            if volume_trend == 'increasing':
                score += 10
            
            # 24小时涨幅评分
            change_24h = float(ticker_24h.get('priceChangePercent', 0))
            if 0 < change_24h < 5:
                score += 10
            elif change_24h >= 5:
                score += 5
        except (ValueError, TypeError, AttributeError) as e:
            self.logger.debug(f"评分计算异常（使用默认值）: {e}")
        
        return max(0, min(100, score))
    
    def _calculate_risk_score(self, tech_1h, tech_4h, tech_1d, ticker_24h) -> float:
        """计算风险评分"""
        score = 50.0
        
        try:
            # 波动性评分
            volatility_info = tech_1d.get('volatility', {})
            volatility = float(volatility_info.get('value', 0) if isinstance(volatility_info, dict) else 0)
            if volatility > 5:
                score += 20
            elif volatility > 3:
                score += 10
            
            # RSI极端值风险
            rsi_info = tech_1d.get('rsi', {})
            rsi_1d = float(rsi_info.get('value', 50) if isinstance(rsi_info, dict) else 50)
            if rsi_1d > 80:
                score += 20
            elif rsi_1d < 20:
                score += 15
        except (ValueError, TypeError, AttributeError) as e:
            self.logger.debug(f"风险评分异常（使用默认值）: {e}")
        
        return max(0, min(100, score))
    
    def _determine_trend(self, tech_1h, tech_4h, tech_1d) -> str:
        """判断趋势"""
        try:
            macd_info = tech_1d.get('macd', {})
            macd_signal = macd_info.get('signal', 'neutral') if isinstance(macd_info, dict) else 'neutral'
            
            rsi_info = tech_1d.get('rsi', {})
            rsi_1d = float(rsi_info.get('value', 50) if isinstance(rsi_info, dict) else 50)
            
            if macd_signal == 'bullish' and rsi_1d > 50:
                return '强势上涨'
            elif macd_signal == 'bullish':
                return '温和上涨'
            elif macd_signal == 'bearish' and rsi_1d < 50:
                return '强势下跌'
            elif macd_signal == 'bearish':
                return '温和下跌'
            else:
                return '震荡'
        except (ValueError, TypeError, AttributeError) as e:
            self.logger.debug(f"趋势判断异常: {e}")
            return '震荡'
    
    def scan_and_rank_concurrent(self, top_n: int = 50) -> List[Dict]:
        """
        并发扫描并生成排行榜
        """
        self.logger.info("=" * 80)
        self.logger.info(f"🚀 开始并发扫描现货市场 (Top {top_n} 热门币种, {self.max_workers}线程)")
        
        # 更新进度
        self.update_progress(
            total=top_n,
            completed=0,
            failed=0,
            current='初始化中...',
            start_time=time.time(),
            status='running'
        )
        
        # 清理过期缓存
        self.clear_old_cache()
        
        # 获取热门币种
        self.logger.info(f"📊 获取Top {top_n}热门币种...")
        hot_symbols = self.client.get_top_volume_symbols(limit=top_n, symbol_type='SPOT')
        
        if not hot_symbols:
            self.logger.error("获取热门币种失败")
            self.update_progress(status='failed')
            return []
        
        self.logger.info(f"✓ 获取到 {len(hot_symbols)} 个币种")
        self.update_progress(total=len(hot_symbols))
        
        # 并发分析
        results = []
        failed_count = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有任务
            future_to_symbol = {
                executor.submit(self.analyze_single_coin_cached, symbol): symbol 
                for symbol in hot_symbols
            }
            
            # 处理完成的任务
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    result = future.result(timeout=30)  # 30秒超时
                    if result:
                        results.append(result)
                        self.logger.info(f"✓ [{len(results)}/{len(hot_symbols)}] {symbol} 分析完成")
                    else:
                        failed_count += 1
                        self.logger.warning(f"✗ [{len(results)}/{len(hot_symbols)}] {symbol} 分析失败")
                except Exception as e:
                    failed_count += 1
                    self.logger.error(f"✗ {symbol} 异常: {e}")
                
                # 更新进度
                self.update_progress(
                    completed=len(results) + failed_count,
                    failed=failed_count,
                    current=symbol
                )
        
        # 按潜力评分排序
        results.sort(key=lambda x: x['potential_score'], reverse=True)
        
        # 统计信息
        total_time = time.time() - self.scan_progress['start_time']
        avg_time = total_time / len(hot_symbols) if hot_symbols else 0
        
        self.logger.info("=" * 80)
        self.logger.info(f"✅ 扫描完成！")
        self.logger.info(f"   成功: {len(results)} 个")
        self.logger.info(f"   失败: {failed_count} 个")
        self.logger.info(f"   总耗时: {total_time:.1f}秒")
        self.logger.info(f"   平均耗时: {avg_time:.2f}秒/币种")
        self.logger.info(f"   API调用: {self.stats['total_api_calls']} 次")
        self.logger.info(f"   缓存命中率: {self.stats['cache_hits']/(self.stats['cache_hits']+self.stats['cache_misses'])*100:.1f}%" if (self.stats['cache_hits']+self.stats['cache_misses']) > 0 else "N/A")
        self.logger.info("=" * 80)
        
        self.update_progress(status='completed')
        
        return results
    
    def scan_and_rank_by_category(self, limit_per_category: int = 30) -> Dict[str, List[Dict]]:
        """
        按分类扫描（兼容方法）
        优化版引擎主要使用并发扫描，这个方法提供向后兼容
        """
        self.logger.info("使用优化引擎的分类扫描...")
        
        # 使用并发扫描获取所有结果
        all_results = self.scan_and_rank_concurrent(top_n=limit_per_category)
        
        # 为了兼容性，返回分类格式
        return {
            'spot': all_results,
            'futures': [],
            'innovation': []
        }

