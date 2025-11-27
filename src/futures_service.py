"""
合约数据服务

提供币安永续合约数据获取和分析功能
支持资金费率、持仓量、多空比等合约专属数据
"""

import logging
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import requests


class FuturesService:
    """合约数据服务"""
    
    # 币安合约API基础URL
    FUTURES_BASE_URL = "https://fapi.binance.com"
    
    # 资金费率异常阈值 (±0.1%)
    FUNDING_RATE_ABNORMAL_THRESHOLD = 0.001
    
    def __init__(self, cache_ttl: int = 60):
        """
        初始化合约数据服务
        
        Args:
            cache_ttl: 缓存过期时间（秒）
        """
        self.logger = logging.getLogger(__name__)
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, Dict] = {}
        self._cache_timestamps: Dict[str, float] = {}
        
        # 请求超时设置
        self.timeout = 10
        
        # 请求头
        self.headers = {
            'User-Agent': 'FuturesService/1.0'
        }
    
    def _get_cached(self, key: str) -> Optional[Any]:
        """获取缓存数据"""
        if key in self._cache:
            if time.time() - self._cache_timestamps.get(key, 0) < self.cache_ttl:
                return self._cache[key]
            else:
                # 缓存过期，删除
                del self._cache[key]
                del self._cache_timestamps[key]
        return None
    
    def _set_cache(self, key: str, value: Any):
        """设置缓存数据"""
        self._cache[key] = value
        self._cache_timestamps[key] = time.time()
    
    def _make_request(self, endpoint: str, params: Optional[Dict] = None) -> Optional[Dict]:
        """
        发送API请求
        
        Args:
            endpoint: API端点
            params: 请求参数
            
        Returns:
            响应数据或None
        """
        url = f"{self.FUTURES_BASE_URL}{endpoint}"
        
        try:
            response = requests.get(
                url, 
                params=params, 
                headers=self.headers, 
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                self.logger.error(f"API请求失败: {url}, 状态码: {response.status_code}")
                return None
                
        except requests.exceptions.Timeout:
            self.logger.error(f"API请求超时: {url}")
            return None
        except requests.exceptions.RequestException as e:
            self.logger.error(f"API请求异常: {url}, 错误: {e}")
            return None

    def get_funding_rate(self, symbol: str) -> Dict:
        """
        获取资金费率数据
        
        Args:
            symbol: 交易对符号，如 BTCUSDT
            
        Returns:
            资金费率数据字典
        """
        symbol = symbol.upper()
        cache_key = f"funding_rate:{symbol}"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取当前资金费率
        data = self._make_request("/fapi/v1/premiumIndex", {"symbol": symbol})
        
        if not data:
            return {}
        
        try:
            funding_rate = float(data.get('lastFundingRate', 0))
            funding_rate_percent = funding_rate * 100
            
            # 判断是否异常
            is_abnormal = abs(funding_rate) > self.FUNDING_RATE_ABNORMAL_THRESHOLD
            
            result = {
                'symbol': symbol,
                'funding_rate': funding_rate,
                'funding_rate_percent': funding_rate_percent,
                'mark_price': float(data.get('markPrice', 0)),
                'index_price': float(data.get('indexPrice', 0)),
                'next_funding_time': data.get('nextFundingTime'),
                'is_abnormal': is_abnormal,
                'abnormal_direction': 'high' if funding_rate > self.FUNDING_RATE_ABNORMAL_THRESHOLD else 
                                     ('low' if funding_rate < -self.FUNDING_RATE_ABNORMAL_THRESHOLD else None),
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析资金费率数据失败: {e}")
            return {}
    
    def get_open_interest(self, symbol: str) -> Dict:
        """
        获取持仓量数据
        
        Args:
            symbol: 交易对符号
            
        Returns:
            持仓量数据字典
        """
        symbol = symbol.upper()
        cache_key = f"open_interest:{symbol}"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取当前持仓量
        data = self._make_request("/fapi/v1/openInterest", {"symbol": symbol})
        
        if not data:
            return {}
        
        try:
            open_interest = float(data.get('openInterest', 0))
            
            # 获取24小时前的持仓量用于计算变化率
            hist_data = self._make_request("/futures/data/openInterestHist", {
                "symbol": symbol,
                "period": "1h",
                "limit": 24
            })
            
            open_interest_change_24h = 0.0
            if hist_data and len(hist_data) > 0:
                # 获取24小时前的持仓量
                oldest_oi = float(hist_data[0].get('sumOpenInterest', open_interest))
                if oldest_oi > 0:
                    open_interest_change_24h = ((open_interest - oldest_oi) / oldest_oi) * 100
            
            result = {
                'symbol': symbol,
                'open_interest': open_interest,
                'open_interest_value': open_interest * float(data.get('openInterest', 0)),
                'open_interest_change_24h': round(open_interest_change_24h, 2),
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析持仓量数据失败: {e}")
            return {}
    
    def get_long_short_ratio(self, symbol: str) -> Dict:
        """
        获取多空比数据
        
        Args:
            symbol: 交易对符号
            
        Returns:
            多空比数据字典
        """
        symbol = symbol.upper()
        cache_key = f"long_short_ratio:{symbol}"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取大户多空比
        data = self._make_request("/futures/data/topLongShortAccountRatio", {
            "symbol": symbol,
            "period": "1h",
            "limit": 1
        })
        
        if not data or len(data) == 0:
            return {}
        
        try:
            latest = data[0]
            long_ratio = float(latest.get('longAccount', 0))
            short_ratio = float(latest.get('shortAccount', 0))
            long_short_ratio = float(latest.get('longShortRatio', 1))
            
            result = {
                'symbol': symbol,
                'long_ratio': long_ratio,
                'short_ratio': short_ratio,
                'long_short_ratio': long_short_ratio,
                'timestamp': latest.get('timestamp'),
                'bias': 'long' if long_short_ratio > 1.1 else ('short' if long_short_ratio < 0.9 else 'neutral')
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析多空比数据失败: {e}")
            return {}

    def get_futures_data(self, symbol: str) -> Dict:
        """
        获取合约综合数据
        
        Args:
            symbol: 交易对符号
            
        Returns:
            包含资金费率、持仓量、多空比的综合数据
        """
        symbol = symbol.upper()
        cache_key = f"futures_data:{symbol}"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取24小时ticker数据
        ticker_data = self._make_request("/fapi/v1/ticker/24hr", {"symbol": symbol})
        
        if not ticker_data:
            return {}
        
        try:
            # 获取各项数据
            funding_data = self.get_funding_rate(symbol)
            oi_data = self.get_open_interest(symbol)
            ls_data = self.get_long_short_ratio(symbol)
            
            result = {
                'symbol': symbol,
                'price': float(ticker_data.get('lastPrice', 0)),
                'price_change_24h': float(ticker_data.get('priceChangePercent', 0)),
                'volume_24h': float(ticker_data.get('quoteVolume', 0)),
                'high_24h': float(ticker_data.get('highPrice', 0)),
                'low_24h': float(ticker_data.get('lowPrice', 0)),
                
                # 资金费率数据
                'funding_rate': funding_data.get('funding_rate', 0),
                'funding_rate_percent': funding_data.get('funding_rate_percent', 0),
                'funding_rate_abnormal': funding_data.get('is_abnormal', False),
                'next_funding_time': funding_data.get('next_funding_time'),
                
                # 持仓量数据
                'open_interest': oi_data.get('open_interest', 0),
                'open_interest_change_24h': oi_data.get('open_interest_change_24h', 0),
                
                # 多空比数据
                'long_short_ratio': ls_data.get('long_short_ratio', 1),
                'long_ratio': ls_data.get('long_ratio', 0.5),
                'short_ratio': ls_data.get('short_ratio', 0.5),
                
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析合约数据失败: {e}")
            return {}
    
    def get_all_futures_symbols(self) -> List[str]:
        """
        获取所有USDT永续合约交易对
        
        Returns:
            交易对符号列表
        """
        cache_key = "all_futures_symbols"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        data = self._make_request("/fapi/v1/exchangeInfo")
        
        if not data:
            return []
        
        try:
            symbols = []
            for symbol_info in data.get('symbols', []):
                symbol = symbol_info.get('symbol', '')
                # 只获取USDT永续合约
                if (symbol.endswith('USDT') and 
                    symbol_info.get('contractType') == 'PERPETUAL' and
                    symbol_info.get('status') == 'TRADING'):
                    symbols.append(symbol)
            
            self._set_cache(cache_key, symbols)
            return symbols
            
        except Exception as e:
            self.logger.error(f"获取合约交易对列表失败: {e}")
            return []
    
    def get_futures_ticker_24h(self) -> List[Dict]:
        """
        获取所有合约24小时行情数据
        
        Returns:
            所有合约的24小时行情列表
        """
        cache_key = "futures_ticker_24h"
        
        # 检查缓存
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        data = self._make_request("/fapi/v1/ticker/24hr")
        
        if not data:
            return []
        
        try:
            result = []
            for ticker in data:
                symbol = ticker.get('symbol', '')
                if symbol.endswith('USDT'):
                    result.append({
                        'symbol': symbol,
                        'price': float(ticker.get('lastPrice', 0)),
                        'price_change_24h': float(ticker.get('priceChangePercent', 0)),
                        'volume_24h': float(ticker.get('quoteVolume', 0)),
                        'high_24h': float(ticker.get('highPrice', 0)),
                        'low_24h': float(ticker.get('lowPrice', 0)),
                    })
            
            self._set_cache(cache_key, result)
            return result
            
        except Exception as e:
            self.logger.error(f"获取合约行情数据失败: {e}")
            return []

    def check_funding_rate_abnormal(self, symbol: str) -> Dict:
        """
        检测资金费率是否异常
        
        资金费率超过±0.1%标记为异常
        
        Args:
            symbol: 交易对符号
            
        Returns:
            异常检测结果
        """
        funding_data = self.get_funding_rate(symbol)
        
        if not funding_data:
            return {
                'symbol': symbol,
                'is_abnormal': False,
                'error': '无法获取资金费率数据'
            }
        
        funding_rate = funding_data.get('funding_rate', 0)
        is_abnormal = abs(funding_rate) > self.FUNDING_RATE_ABNORMAL_THRESHOLD
        
        result = {
            'symbol': symbol,
            'funding_rate': funding_rate,
            'funding_rate_percent': funding_data.get('funding_rate_percent', 0),
            'is_abnormal': is_abnormal,
            'threshold': self.FUNDING_RATE_ABNORMAL_THRESHOLD,
            'threshold_percent': self.FUNDING_RATE_ABNORMAL_THRESHOLD * 100
        }
        
        if is_abnormal:
            if funding_rate > 0:
                result['abnormal_type'] = 'high_positive'
                result['message'] = f'资金费率过高 ({funding_data.get("funding_rate_percent", 0):.4f}%)，多头支付空头'
            else:
                result['abnormal_type'] = 'high_negative'
                result['message'] = f'资金费率过低 ({funding_data.get("funding_rate_percent", 0):.4f}%)，空头支付多头'
        else:
            result['abnormal_type'] = None
            result['message'] = '资金费率正常'
        
        return result
    
    def calculate_open_interest_change(self, symbol: str, hours: int = 24) -> Dict:
        """
        计算持仓量变化率
        
        Args:
            symbol: 交易对符号
            hours: 计算时间范围（小时）
            
        Returns:
            持仓量变化数据
        """
        symbol = symbol.upper()
        
        # 获取历史持仓量数据
        hist_data = self._make_request("/futures/data/openInterestHist", {
            "symbol": symbol,
            "period": "1h",
            "limit": hours
        })
        
        if not hist_data or len(hist_data) < 2:
            return {
                'symbol': symbol,
                'change_rate': 0,
                'error': '历史数据不足'
            }
        
        try:
            # 最新持仓量
            latest_oi = float(hist_data[-1].get('sumOpenInterest', 0))
            # 起始持仓量
            oldest_oi = float(hist_data[0].get('sumOpenInterest', 0))
            
            if oldest_oi == 0:
                change_rate = 0
            else:
                change_rate = ((latest_oi - oldest_oi) / oldest_oi) * 100
            
            # 计算趋势
            if change_rate > 5:
                trend = 'increasing'
                trend_label = '持仓量显著增加'
            elif change_rate > 0:
                trend = 'slightly_increasing'
                trend_label = '持仓量小幅增加'
            elif change_rate > -5:
                trend = 'slightly_decreasing'
                trend_label = '持仓量小幅减少'
            else:
                trend = 'decreasing'
                trend_label = '持仓量显著减少'
            
            return {
                'symbol': symbol,
                'current_open_interest': latest_oi,
                'previous_open_interest': oldest_oi,
                'change_amount': latest_oi - oldest_oi,
                'change_rate': round(change_rate, 2),
                'hours': hours,
                'trend': trend,
                'trend_label': trend_label,
                'timestamp': datetime.now().isoformat()
            }
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"计算持仓量变化失败: {e}")
            return {
                'symbol': symbol,
                'change_rate': 0,
                'error': str(e)
            }

    def generate_trade_suggestion(self, symbol: str) -> Dict:
        """
        生成合约交易建议
        
        综合资金费率和多空比生成做多/做空/中性建议
        
        Args:
            symbol: 交易对符号
            
        Returns:
            交易建议数据
        """
        symbol = symbol.upper()
        
        # 获取综合数据
        futures_data = self.get_futures_data(symbol)
        
        if not futures_data:
            return {
                'symbol': symbol,
                'suggestion': 'neutral',
                'reason': '无法获取合约数据',
                'confidence': 0
            }
        
        funding_rate = futures_data.get('funding_rate', 0)
        long_short_ratio = futures_data.get('long_short_ratio', 1)
        oi_change = futures_data.get('open_interest_change_24h', 0)
        
        # 评分系统
        long_score = 0
        short_score = 0
        reasons = []
        
        # 资金费率分析
        # 正资金费率 -> 多头支付空头 -> 可能做空更有利
        # 负资金费率 -> 空头支付多头 -> 可能做多更有利
        if funding_rate > 0.0005:  # 0.05%
            short_score += 2
            reasons.append(f'资金费率较高({funding_rate*100:.4f}%)，多头成本高')
        elif funding_rate > 0.0001:  # 0.01%
            short_score += 1
            reasons.append(f'资金费率为正({funding_rate*100:.4f}%)')
        elif funding_rate < -0.0005:  # -0.05%
            long_score += 2
            reasons.append(f'资金费率较低({funding_rate*100:.4f}%)，空头成本高')
        elif funding_rate < -0.0001:  # -0.01%
            long_score += 1
            reasons.append(f'资金费率为负({funding_rate*100:.4f}%)')
        
        # 多空比分析
        # 多空比 > 1 表示多头占优，可能存在多头拥挤
        # 多空比 < 1 表示空头占优，可能存在空头拥挤
        if long_short_ratio > 1.5:
            short_score += 2
            reasons.append(f'多空比偏高({long_short_ratio:.2f})，多头拥挤')
        elif long_short_ratio > 1.2:
            short_score += 1
            reasons.append(f'多空比略高({long_short_ratio:.2f})')
        elif long_short_ratio < 0.67:
            long_score += 2
            reasons.append(f'多空比偏低({long_short_ratio:.2f})，空头拥挤')
        elif long_short_ratio < 0.83:
            long_score += 1
            reasons.append(f'多空比略低({long_short_ratio:.2f})')
        
        # 持仓量变化分析
        if oi_change > 10:
            # 持仓量大幅增加，市场活跃
            reasons.append(f'持仓量增加{oi_change:.1f}%，市场活跃')
        elif oi_change < -10:
            # 持仓量大幅减少，可能趋势结束
            reasons.append(f'持仓量减少{abs(oi_change):.1f}%，注意趋势变化')
        
        # 生成建议
        score_diff = long_score - short_score
        
        if score_diff >= 2:
            suggestion = 'long'
            suggestion_label = '建议做多'
            confidence = min(90, 50 + score_diff * 10)
        elif score_diff <= -2:
            suggestion = 'short'
            suggestion_label = '建议做空'
            confidence = min(90, 50 + abs(score_diff) * 10)
        elif score_diff > 0:
            suggestion = 'slight_long'
            suggestion_label = '轻微偏多'
            confidence = 40 + score_diff * 10
        elif score_diff < 0:
            suggestion = 'slight_short'
            suggestion_label = '轻微偏空'
            confidence = 40 + abs(score_diff) * 10
        else:
            suggestion = 'neutral'
            suggestion_label = '中性观望'
            confidence = 30
        
        return {
            'symbol': symbol,
            'suggestion': suggestion,
            'suggestion_label': suggestion_label,
            'reason': '；'.join(reasons) if reasons else '市场信号不明确',
            'confidence': confidence,
            'analysis': {
                'funding_rate': funding_rate,
                'funding_rate_percent': funding_rate * 100,
                'long_short_ratio': long_short_ratio,
                'open_interest_change_24h': oi_change,
                'long_score': long_score,
                'short_score': short_score
            },
            'timestamp': datetime.now().isoformat()
        }
    
    def filter_futures_coins(self, conditions: Dict[str, Any], 
                             data_source: Optional[List[Dict]] = None) -> List[Dict]:
        """
        筛选合约币种
        
        支持按资金费率、持仓量、多空比等条件筛选
        
        Args:
            conditions: 筛选条件
            data_source: 可选的数据源
            
        Returns:
            符合条件的合约币种列表
        """
        # 如果没有提供数据源，获取所有合约数据
        if data_source is None:
            symbols = self.get_all_futures_symbols()
            data_source = []
            for symbol in symbols[:50]:  # 限制数量避免请求过多
                futures_data = self.get_futures_data(symbol)
                if futures_data:
                    data_source.append(futures_data)
        
        if not data_source:
            return []
        
        result = []
        
        for coin in data_source:
            if self._matches_futures_conditions(coin, conditions):
                result.append(coin)
        
        return result
    
    def _matches_futures_conditions(self, coin: Dict, conditions: Dict[str, Any]) -> bool:
        """
        检查合约币种是否满足筛选条件
        
        Args:
            coin: 合约币种数据
            conditions: 筛选条件
            
        Returns:
            是否满足所有条件
        """
        for key, value in conditions.items():
            if value is None:
                continue
            
            # 资金费率条件
            if key == 'funding_rate_min':
                if coin.get('funding_rate', 0) < float(value):
                    return False
            elif key == 'funding_rate_max':
                if coin.get('funding_rate', 0) > float(value):
                    return False
            
            # 持仓量条件
            elif key == 'open_interest_min':
                if coin.get('open_interest', 0) < float(value):
                    return False
            elif key == 'open_interest_max':
                if coin.get('open_interest', 0) > float(value):
                    return False
            
            # 多空比条件
            elif key == 'long_short_ratio_min':
                if coin.get('long_short_ratio', 1) < float(value):
                    return False
            elif key == 'long_short_ratio_max':
                if coin.get('long_short_ratio', 1) > float(value):
                    return False
            
            # 持仓量变化条件
            elif key == 'open_interest_change_min':
                if coin.get('open_interest_change_24h', 0) < float(value):
                    return False
            elif key == 'open_interest_change_max':
                if coin.get('open_interest_change_24h', 0) > float(value):
                    return False
            
            # 价格变化条件
            elif key == 'price_change_min':
                if coin.get('price_change_24h', 0) < float(value):
                    return False
            elif key == 'price_change_max':
                if coin.get('price_change_24h', 0) > float(value):
                    return False
            
            # 成交量条件
            elif key == 'volume_min':
                if coin.get('volume_24h', 0) < float(value):
                    return False
            
            # 资金费率异常筛选
            elif key == 'funding_rate_abnormal':
                if bool(value) != coin.get('funding_rate_abnormal', False):
                    return False
        
        return True
    
    def get_abnormal_funding_rates(self, limit: int = 20) -> List[Dict]:
        """
        获取资金费率异常的合约
        
        Args:
            limit: 返回数量限制
            
        Returns:
            资金费率异常的合约列表
        """
        symbols = self.get_all_futures_symbols()
        abnormal_list = []
        
        for symbol in symbols:
            check_result = self.check_funding_rate_abnormal(symbol)
            if check_result.get('is_abnormal'):
                abnormal_list.append(check_result)
                
                if len(abnormal_list) >= limit:
                    break
        
        # 按资金费率绝对值排序
        abnormal_list.sort(key=lambda x: abs(x.get('funding_rate', 0)), reverse=True)
        
        return abnormal_list
    
    def clear_cache(self):
        """清空缓存"""
        self._cache.clear()
        self._cache_timestamps.clear()
        self.logger.info("合约数据缓存已清空")
