"""
现货排行榜引擎
专注于发现上涨潜力最大的现货币种
采用多维度评分系统，数据准确可靠

增强特性：
- 完善的异常处理和重试机制
- 数据验证和边界检查
- 性能优化和缓存
- 详细的日志记录
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta
import logging
import time
from binance_client import BinanceDataCollector
from technical_analyzer import TechnicalAnalyzer


class SpotRankingEngine:
    """现货排行榜分析引擎"""
    
    def __init__(self, binance_client: BinanceDataCollector):
        self.client = binance_client
        self.analyzer = TechnicalAnalyzer()
        self.logger = logging.getLogger(__name__)
        
        # 缓存
        self._symbol_cache = None
        self._symbol_cache_time = None
        self._cache_ttl = 3600  # 1小时缓存
        
        # 重试配置
        self.max_retries = 3
        self.retry_delay = 2  # 秒
        
    def get_all_spot_symbols(self, use_cache: bool = True) -> List[str]:
        """
        获取所有USDT现货交易对
        
        Args:
            use_cache: 是否使用缓存
            
        Returns:
            交易对列表
        """
        # 检查缓存
        if use_cache and self._symbol_cache:
            if self._symbol_cache_time:
                cache_age = (datetime.now() - self._symbol_cache_time).total_seconds()
                if cache_age < self._cache_ttl:
                    self.logger.debug(f"使用缓存的交易对列表 (缓存{cache_age:.0f}秒)")
                    return self._symbol_cache
        
        # 重试获取
        for attempt in range(self.max_retries):
            try:
                exchange_info = self.client.get_exchange_info()
                
                if not exchange_info or 'symbols' not in exchange_info:
                    raise ValueError("交易所信息为空或格式错误")
                
                symbols = []
                for s in exchange_info.get('symbols', []):
                    try:
                        if (s.get('symbol', '').endswith('USDT') and 
                            s.get('status') == 'TRADING' and 
                            s.get('quoteAsset') == 'USDT' and
                            not any(x in s.get('symbol', '') for x in ['DOWN', 'UP', 'BULL', 'BEAR'])):
                            symbols.append(s['symbol'])
                    except (KeyError, TypeError) as e:
                        self.logger.debug(f"跳过异常交易对: {e}")
                        continue
                
                if not symbols:
                    raise ValueError("未找到有效的USDT交易对")
                
                # 更新缓存
                self._symbol_cache = sorted(symbols)
                self._symbol_cache_time = datetime.now()
                
                self.logger.info(f"获取到 {len(symbols)} 个USDT现货交易对")
                return self._symbol_cache
                
            except Exception as e:
                self.logger.warning(f"获取交易对失败 (尝试 {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                else:
                    self.logger.error("获取交易对失败，已达最大重试次数")
                    # 返回缓存数据（如果有）
                    if self._symbol_cache:
                        self.logger.warning("返回缓存的交易对列表")
                        return self._symbol_cache
                    return []
    
    def get_top_by_volume(self, symbols: List[str], top_n: int = 200) -> List[Tuple[str, float]]:
        """
        按24小时成交量筛选Top N
        
        Args:
            symbols: 交易对列表
            top_n: 返回前N个
            
        Returns:
            (交易对, 成交量)元组列表
        """
        if not symbols:
            self.logger.warning("交易对列表为空")
            return []
        
        top_n = max(1, min(top_n, len(symbols)))  # 边界检查
        
        for attempt in range(self.max_retries):
            try:
                # 批量获取24h数据
                all_tickers = self.client.client.get_ticker()
                
                if not all_tickers:
                    raise ValueError("未获取到ticker数据")
                
                # 创建symbol集合加速查找
                symbol_set = set(symbols)
                volume_data = []
                
                for ticker in all_tickers:
                    try:
                        symbol = ticker.get('symbol', '')
                        if symbol in symbol_set:
                            # 使用USDT成交额
                            quote_volume = float(ticker.get('quoteVolume', 0))
                            if quote_volume > 0:  # 过滤无效数据
                                volume_data.append((symbol, quote_volume))
                    except (ValueError, TypeError, KeyError) as e:
                        self.logger.debug(f"跳过ticker数据错误: {symbol} - {e}")
                        continue
                
                if not volume_data:
                    raise ValueError("未找到有效的成交量数据")
                
                # 按成交额降序排序
                volume_data.sort(key=lambda x: x[1], reverse=True)
                top_symbols = volume_data[:top_n]
                
                self.logger.info(f"按成交量筛选Top {top_n}个币种 (总计 {len(volume_data)} 个有效数据)")
                return top_symbols
                
            except Exception as e:
                self.logger.warning(f"获取成交量数据失败 (尝试 {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                else:
                    self.logger.error("获取成交量数据失败，返回默认列表")
                    return [(s, 0) for s in symbols[:top_n]]
    
    def analyze_single_coin(self, symbol: str) -> Optional[Dict]:
        """
        分析单个币种的上涨潜力
        
        Args:
            symbol: 交易对
            
        Returns:
            分析结果字典，失败返回None
        """
        if not symbol or not isinstance(symbol, str):
            self.logger.warning(f"无效的symbol: {symbol}")
            return None
        
        try:
            # 获取24小时数据 - 添加重试
            ticker_24h = None
            for attempt in range(self.max_retries):
                try:
                    ticker_24h = self.client.get_ticker_24h(symbol)
                    if ticker_24h:
                        break
                except Exception as e:
                    if attempt < self.max_retries - 1:
                        self.logger.debug(f"{symbol} 获取ticker重试 {attempt + 1}/{self.max_retries}")
                        time.sleep(0.5)
                    else:
                        raise
            
            if not ticker_24h:
                self.logger.warning(f"{symbol}: 无法获取24h数据")
                return None
            
            # 获取多周期K线数据 - 添加错误处理
            klines_1h = pd.DataFrame()
            klines_4h = pd.DataFrame()
            klines_1d = pd.DataFrame()
            
            try:
                klines_1h = self.client.get_klines(symbol, '1h', 168)  # 7天
            except Exception as e:
                self.logger.warning(f"{symbol}: 获取1h K线失败: {e}")
            
            try:
                klines_4h = self.client.get_klines(symbol, '4h', 168)  # 28天
            except Exception as e:
                self.logger.warning(f"{symbol}: 获取4h K线失败: {e}")
            
            try:
                klines_1d = self.client.get_klines(symbol, '1d', 90)   # 90天
            except Exception as e:
                self.logger.warning(f"{symbol}: 获取1d K线失败: {e}")
            
            # 验证数据有效性
            if klines_1h.empty or klines_4h.empty or klines_1d.empty:
                self.logger.warning(f"{symbol}: K线数据不完整")
                return None
            
            # 数据量检查
            if len(klines_1h) < 50 or len(klines_4h) < 50 or len(klines_1d) < 30:
                self.logger.warning(f"{symbol}: K线数据量不足")
                return None
            
            # 基础数据 - 添加数据验证
            try:
                current_price = float(ticker_24h.get('lastPrice', 0))
                price_change_24h = float(ticker_24h.get('priceChangePercent', 0))
                volume_24h = float(ticker_24h.get('quoteVolume', 0))
                high_24h = float(ticker_24h.get('highPrice', current_price))
                low_24h = float(ticker_24h.get('lowPrice', current_price))
                
                # 数据有效性检查
                if current_price <= 0 or volume_24h < 0:
                    self.logger.warning(f"{symbol}: 价格或成交量数据异常")
                    return None
                
            except (ValueError, TypeError, KeyError) as e:
                self.logger.warning(f"{symbol}: 基础数据解析失败: {e}")
                return None
            
            # 技术分析 - 添加异常处理
            try:
                tech_1h = self.analyzer.comprehensive_analysis(klines_1h)
                tech_4h = self.analyzer.comprehensive_analysis(klines_4h)
                tech_1d = self.analyzer.comprehensive_analysis(klines_1d)
                
                # 验证分析结果
                if not tech_1h or not tech_4h or not tech_1d:
                    self.logger.warning(f"{symbol}: 技术分析结果为空")
                    return None
                    
            except Exception as e:
                self.logger.warning(f"{symbol}: 技术分析失败: {e}")
                return None
            
            # 计算上涨潜力评分
            potential_score = self._calculate_potential_score(
                symbol, current_price, price_change_24h, volume_24h,
                ticker_24h, klines_1h, klines_4h, klines_1d,
                tech_1h, tech_4h, tech_1d
            )
            
            # 计算风险等级
            risk_score = self._calculate_risk_score(
                klines_1h, klines_1d, tech_1h, tech_1d
            )
            
            # 趋势判断
            trend = self._determine_trend(tech_1h, tech_4h, tech_1d)
            
            # 关键价位
            support_resistance = self._calculate_key_levels(
                klines_1d, current_price
            )
            
            # 成交量分析
            volume_analysis = self._analyze_volume(
                klines_1h, klines_1d, volume_24h
            )
            
            # 动量分析
            momentum = self._analyze_momentum(tech_1h, tech_4h, tech_1d)
            
            # 生成信号
            signals = self._generate_signals(
                potential_score, risk_score, trend, momentum,
                tech_1h, tech_4h, tech_1d
            )
            
            result = {
                'symbol': symbol,
                'price': current_price,
                'change_24h': price_change_24h,
                'volume_24h': volume_24h,
                'high_24h': high_24h,
                'low_24h': low_24h,
                
                # 核心指标
                'potential_score': potential_score,  # 上涨潜力评分 (0-100)
                'risk_score': risk_score,            # 风险评分 (0-100)
                'trend': trend,                      # 趋势：上涨/下跌/震荡
                'momentum': momentum,                # 动量：强/中/弱
                
                # 技术指标
                'rsi': tech_1h.get('rsi'),
                'macd_signal': tech_1h.get('macd_signal'),
                'ma_position': self._get_ma_position(tech_1d),
                
                # 价位分析
                'support': support_resistance['support'],
                'resistance': support_resistance['resistance'],
                'distance_to_support': support_resistance['distance_to_support'],
                'distance_to_resistance': support_resistance['distance_to_resistance'],
                
                # 成交量
                'volume_ratio': volume_analysis['volume_ratio'],
                'volume_trend': volume_analysis['trend'],
                
                # 信号
                'signals': signals,
                'recommendation': self._get_recommendation(potential_score, risk_score, trend),
                
                # 时间戳
                'timestamp': datetime.now(),
            }
            
            return result
            
        except Exception as e:
            self.logger.error(f"分析 {symbol} 失败: {e}")
            return None
    
    def _calculate_potential_score(self, symbol: str, price: float, 
                                   change_24h: float, volume_24h: float,
                                   ticker_24h: Dict, 
                                   klines_1h: pd.DataFrame, 
                                   klines_4h: pd.DataFrame,
                                   klines_1d: pd.DataFrame,
                                   tech_1h: Dict, tech_4h: Dict, tech_1d: Dict) -> float:
        """
        计算上涨潜力评分 (0-100)
        综合多个维度：技术指标、趋势、成交量、动量等
        """
        score = 0.0
        
        # 1. 趋势评分 (30分)
        # 多周期趋势一致性
        trend_score = 0
        if tech_1d.get('trend') == '上涨':
            trend_score += 15
        if tech_4h.get('trend') == '上涨':
            trend_score += 10
        if tech_1h.get('trend') == '上涨':
            trend_score += 5
        score += trend_score
        
        # 2. RSI评分 (15分)
        # RSI在30-70之间最佳，超卖反弹机会
        rsi = tech_1h.get('rsi', 50)
        if 30 <= rsi <= 45:
            score += 15  # 超卖反弹区
        elif 45 < rsi <= 60:
            score += 10  # 健康上涨区
        elif 60 < rsi <= 70:
            score += 5   # 强势区
        
        # 3. MACD评分 (15分)
        macd_signal = tech_1h.get('macd_signal', '中性')
        if macd_signal == '金叉':
            score += 15
        elif macd_signal == '多头':
            score += 10
        
        # 4. 均线评分 (15分)
        # 价格在所有均线之上
        ma_above_count = 0
        close = klines_1d['close'].iloc[-1]
        for period in [7, 25, 99]:
            ma_col = f'MA{period}'
            if ma_col in tech_1d and close > tech_1d[ma_col]:
                ma_above_count += 1
        score += (ma_above_count / 3) * 15
        
        # 5. 成交量评分 (10分)
        # 成交量放大是上涨的关键
        avg_volume = klines_1d['volume'].tail(20).mean()
        current_volume = klines_1d['volume'].iloc[-1]
        if current_volume > avg_volume * 1.5:
            score += 10
        elif current_volume > avg_volume * 1.2:
            score += 7
        elif current_volume > avg_volume:
            score += 5
        
        # 6. 动量评分 (10分)
        # 近期价格动量
        returns_7d = ((klines_1d['close'].iloc[-1] / klines_1d['close'].iloc[-7]) - 1) * 100
        if returns_7d > 10:
            score += 10
        elif returns_7d > 5:
            score += 7
        elif returns_7d > 0:
            score += 5
        
        # 7. 布林带评分 (5分)
        # 价格位置
        bb_pband = tech_1h.get('bb_pband', 0.5)
        if 0.2 <= bb_pband <= 0.5:
            score += 5  # 下轨反弹区
        elif 0.5 < bb_pband <= 0.8:
            score += 3  # 中轨向上
        
        return min(100, max(0, score))
    
    def _calculate_risk_score(self, klines_1h: pd.DataFrame, 
                             klines_1d: pd.DataFrame,
                             tech_1h: Dict, tech_1d: Dict) -> float:
        """
        计算风险评分 (0-100)
        分数越高风险越大
        """
        risk = 0.0
        
        # 1. 波动率风险 (30分)
        atr_percent = tech_1d.get('atr_percent', 0)
        if atr_percent > 10:
            risk += 30
        elif atr_percent > 7:
            risk += 20
        elif atr_percent > 5:
            risk += 10
        
        # 2. RSI超买风险 (25分)
        rsi = tech_1h.get('rsi', 50)
        if rsi > 80:
            risk += 25
        elif rsi > 70:
            risk += 15
        elif rsi > 60:
            risk += 5
        
        # 3. 价格偏离风险 (20分)
        # 价格偏离均线程度
        close = klines_1d['close'].iloc[-1]
        ma99 = tech_1d.get('MA99', close)
        deviation = ((close - ma99) / ma99) * 100
        if abs(deviation) > 30:
            risk += 20
        elif abs(deviation) > 20:
            risk += 10
        
        # 4. 连涨风险 (15分)
        # 连续上涨天数
        consecutive_up = 0
        for i in range(len(klines_1d) - 1, max(0, len(klines_1d) - 8), -1):
            if klines_1d['close'].iloc[i] > klines_1d['close'].iloc[i - 1]:
                consecutive_up += 1
            else:
                break
        if consecutive_up >= 7:
            risk += 15
        elif consecutive_up >= 5:
            risk += 10
        elif consecutive_up >= 3:
            risk += 5
        
        # 5. 成交量萎缩风险 (10分)
        avg_volume = klines_1d['volume'].tail(20).mean()
        current_volume = klines_1d['volume'].iloc[-1]
        if current_volume < avg_volume * 0.5:
            risk += 10
        elif current_volume < avg_volume * 0.7:
            risk += 5
        
        return min(100, max(0, risk))
    
    def _determine_trend(self, tech_1h: Dict, tech_4h: Dict, tech_1d: Dict) -> str:
        """判断整体趋势"""
        trends = []
        for tech in [tech_1h, tech_4h, tech_1d]:
            trends.append(tech.get('trend', '震荡'))
        
        up_count = trends.count('上涨')
        down_count = trends.count('下跌')
        
        if up_count >= 2:
            return '强势上涨' if up_count == 3 else '上涨'
        elif down_count >= 2:
            return '下跌'
        else:
            return '震荡'
    
    def _calculate_key_levels(self, klines: pd.DataFrame, current_price: float) -> Dict:
        """计算关键支撑位和阻力位"""
        try:
            recent_data = klines.tail(60)
            
            # 找近期高点和低点
            highs = recent_data['high'].nlargest(5).mean()
            lows = recent_data['low'].nsmallest(5).mean()
            
            # 判断支撑和阻力
            if current_price > highs:
                resistance = current_price * 1.05
                support = highs
            elif current_price < lows:
                resistance = lows
                support = current_price * 0.95
            else:
                resistance = highs
                support = lows
            
            distance_to_support = ((current_price - support) / current_price) * 100
            distance_to_resistance = ((resistance - current_price) / current_price) * 100
            
            return {
                'support': support,
                'resistance': resistance,
                'distance_to_support': distance_to_support,
                'distance_to_resistance': distance_to_resistance
            }
        except:
            return {
                'support': current_price * 0.95,
                'resistance': current_price * 1.05,
                'distance_to_support': 5.0,
                'distance_to_resistance': 5.0
            }
    
    def _analyze_volume(self, klines_1h: pd.DataFrame, 
                       klines_1d: pd.DataFrame, volume_24h: float) -> Dict:
        """成交量分析"""
        try:
            avg_volume_7d = klines_1d['volume'].tail(7).mean()
            avg_volume_30d = klines_1d['volume'].tail(30).mean()
            
            current_volume = klines_1d['volume'].iloc[-1]
            
            volume_ratio = current_volume / avg_volume_7d if avg_volume_7d > 0 else 1.0
            
            # 判断成交量趋势
            if volume_ratio > 1.5:
                trend = '放量'
            elif volume_ratio > 1.2:
                trend = '温和放量'
            elif volume_ratio < 0.7:
                trend = '缩量'
            else:
                trend = '平稳'
            
            return {
                'volume_ratio': volume_ratio,
                'trend': trend,
                'avg_7d': avg_volume_7d,
                'avg_30d': avg_volume_30d
            }
        except:
            return {
                'volume_ratio': 1.0,
                'trend': '平稳',
                'avg_7d': volume_24h,
                'avg_30d': volume_24h
            }
    
    def _analyze_momentum(self, tech_1h: Dict, tech_4h: Dict, tech_1d: Dict) -> str:
        """分析动量强度"""
        score = 0
        
        # MACD动量
        for tech in [tech_1h, tech_4h, tech_1d]:
            if tech.get('macd_signal') in ['金叉', '多头']:
                score += 1
        
        # RSI动量
        rsi_1h = tech_1h.get('rsi', 50)
        if 40 <= rsi_1h <= 70:
            score += 1
        
        # 趋势一致性
        if tech_1d.get('trend') == '上涨' and tech_4h.get('trend') == '上涨':
            score += 1
        
        if score >= 4:
            return '强'
        elif score >= 2:
            return '中'
        else:
            return '弱'
    
    def _get_ma_position(self, tech: Dict) -> str:
        """获取均线位置"""
        # 简化判断
        if tech.get('trend') == '上涨':
            return '多头排列'
        elif tech.get('trend') == '下跌':
            return '空头排列'
        else:
            return '交织'
    
    def _generate_signals(self, potential_score: float, risk_score: float,
                         trend: str, momentum: str, 
                         tech_1h: Dict, tech_4h: Dict, tech_1d: Dict) -> List[str]:
        """生成交易信号"""
        signals = []
        
        # 强势信号
        if potential_score >= 80 and risk_score <= 40:
            signals.append('🚀 强势买入信号')
        elif potential_score >= 70 and risk_score <= 50:
            signals.append('📈 买入信号')
        elif potential_score >= 60 and risk_score <= 60:
            signals.append('👀 关注信号')
        
        # 趋势信号
        if trend == '强势上涨':
            signals.append('🔥 多周期共振上涨')
        
        # 动量信号
        if momentum == '强':
            signals.append('💪 动量强劲')
        
        # 技术信号
        if tech_1h.get('macd_signal') == '金叉':
            signals.append('✨ MACD金叉')
        
        rsi = tech_1h.get('rsi', 50)
        if 30 <= rsi <= 40:
            signals.append('🎯 超卖反弹区')
        
        # 风险警告
        if risk_score >= 70:
            signals.append('⚠️ 高风险警告')
        elif risk_score >= 50:
            signals.append('⚡ 注意风险')
        
        return signals if signals else ['📊 观望']
    
    def _get_recommendation(self, potential_score: float, 
                           risk_score: float, trend: str) -> str:
        """生成操作建议"""
        if potential_score >= 80 and risk_score <= 30:
            return '强烈推荐'
        elif potential_score >= 70 and risk_score <= 40:
            return '推荐'
        elif potential_score >= 60 and risk_score <= 50:
            return '适度关注'
        elif risk_score >= 70:
            return '风险过高'
        elif potential_score < 40:
            return '观望'
        else:
            return '谨慎'
    
    def scan_and_rank_by_category(self, limit_per_category: int = 30) -> Dict[str, List[Dict]]:
        """
        按分类扫描和排名（现货/合约/创新区）
        
        Args:
            limit_per_category: 每个分类的币种数量
            
        Returns:
            分类结果字典 {'spot': [...], 'futures': [...], 'innovation': [...]}
        """
        results = {
            'spot': [],
            'futures': [],
            'innovation': []
        }
        
        try:
            self.logger.info("=" * 80)
            self.logger.info("🎯 开始分类扫描热门币种")
            self.logger.info("=" * 80)
            
            # 1. 获取现货热门币种
            self.logger.info(f"\n📊 [1/3] 获取现货热门币种 (Top {limit_per_category})...")
            spot_symbols = self.client.get_top_volume_symbols(limit=limit_per_category, symbol_type='SPOT')
            if spot_symbols:
                self.logger.info(f"✓ 获取到 {len(spot_symbols)} 个现货币种")
                for symbol in spot_symbols:
                    analysis = self.analyze_single_coin(symbol)
                    if analysis:
                        analysis['category'] = 'SPOT'
                        results['spot'].append(analysis)
            
            # 2. 获取合约热门币种
            self.logger.info(f"\n📈 [2/3] 获取U本位合约热门币种 (Top {limit_per_category})...")
            futures_symbols = self.client.get_futures_top_volume(limit=limit_per_category)
            if futures_symbols:
                self.logger.info(f"✓ 获取到 {len(futures_symbols)} 个合约币种")
                for symbol in futures_symbols:
                    analysis = self.analyze_single_coin(symbol)
                    if analysis:
                        analysis['category'] = 'FUTURES'
                        results['futures'].append(analysis)
            
            # 3. 创新区（从现货中选择近期上线的）
            self.logger.info(f"\n🌟 [3/3] 获取创新区币种 (Top {limit_per_category})...")
            innovation_symbols = self.client.get_top_volume_symbols(limit=limit_per_category, symbol_type='INNOVATION')
            if innovation_symbols:
                self.logger.info(f"✓ 获取到 {len(innovation_symbols)} 个创新区币种")
                for symbol in innovation_symbols:
                    analysis = self.analyze_single_coin(symbol)
                    if analysis:
                        analysis['category'] = 'INNOVATION'
                        results['innovation'].append(analysis)
            
            self.logger.info("\n" + "=" * 80)
            self.logger.info(f"✅ 分类扫描完成！现货:{len(results['spot'])} 合约:{len(results['futures'])} 创新:{len(results['innovation'])}")
            self.logger.info("=" * 80)
            
            return results
            
        except Exception as e:
            self.logger.error(f"分类扫描失败: {e}", exc_info=True)
            return results
    
    def scan_and_rank(self, top_n: int = 30) -> List[Dict]:
        """
        扫描并生成排行榜（简化版 - 只扫描热门币种）
        
        Args:
            top_n: 分析的币种数量
            
        Returns:
            按上涨潜力评分排序的币种列表
        """
        self.logger.info("=" * 60)
        self.logger.info(f"开始扫描现货市场 (Top {top_n} 热门币种)...")
        
        # 1. 直接获取按成交量排序的热门币种
        self.logger.info(f"获取Top {top_n}热门币种...")
        hot_symbols = self.client.get_top_volume_symbols(limit=top_n, symbol_type='SPOT')
        
        if not hot_symbols:
            self.logger.error("获取热门币种失败")
            return []
        
        # 2. 使用热门币种列表
        top_volume_symbols = [(symbol, 0) for symbol in hot_symbols]
        symbols_to_analyze = hot_symbols
        
        self.logger.info(f"准备分析 {len(symbols_to_analyze)} 个币种")
        
        # 3. 逐个分析
        results = []
        for i, symbol in enumerate(symbols_to_analyze, 1):
            self.logger.info(f"[{i}/{len(symbols_to_analyze)}] 分析 {symbol}...")
            
            result = self.analyze_single_coin(symbol)
            if result:
                results.append(result)
            
            # 控制频率，避免API限制
            if i % 10 == 0:
                import time
                time.sleep(1)
        
        # 4. 按上涨潜力评分排序
        results.sort(key=lambda x: x['potential_score'], reverse=True)
        
        self.logger.info(f"扫描完成！成功分析 {len(results)} 个币种")
        self.logger.info("=" * 60)
        
        return results

