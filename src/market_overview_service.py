"""
大盘监控服务

提供整体市场状态监控功能
包括BTC/ETH状态、市场情绪、涨跌统计、合约市场数据等
"""

import logging
import time
import requests
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from enum import Enum


class MarketTrend(Enum):
    """市场趋势枚举"""
    STRONG_BULLISH = "strong_bullish"  # 强势上涨
    BULLISH = "bullish"                # 上涨
    NEUTRAL = "neutral"                # 震荡
    BEARISH = "bearish"                # 下跌
    STRONG_BEARISH = "strong_bearish"  # 强势下跌


class MarketSentimentLevel(Enum):
    """市场情绪等级枚举"""
    EXTREME_FEAR = "extreme_fear"      # 极度恐惧
    FEAR = "fear"                       # 恐惧
    NEUTRAL = "neutral"                 # 中性
    GREED = "greed"                     # 贪婪
    EXTREME_GREED = "extreme_greed"    # 极度贪婪


class MarketOverviewService:
    """大盘监控服务"""
    
    # 币安API基础URL
    SPOT_BASE_URL = "https://api.binance.com"
    FUTURES_BASE_URL = "https://fapi.binance.com"
    
    # 大盘波动警示阈值（BTC涨跌幅超过此值触发警示）
    VOLATILITY_ALERT_THRESHOLD = 10.0
    
    # 主要币种
    MAJOR_COINS = ['BTCUSDT', 'ETHUSDT']
    
    def __init__(self, cache_ttl: int = 30, futures_service=None):
        """
        初始化大盘监控服务
        
        Args:
            cache_ttl: 缓存过期时间（秒）
            futures_service: FuturesService实例（可选），用于获取合约数据
        """
        self.logger = logging.getLogger(__name__)
        self.cache_ttl = cache_ttl
        self.futures_service = futures_service
        
        # 缓存
        self._cache: Dict[str, Any] = {}
        self._cache_timestamps: Dict[str, float] = {}
        
        # 请求设置
        self.timeout = 10
        self.headers = {
            'User-Agent': 'MarketOverviewService/1.0'
        }
    
    def _get_cached(self, key: str) -> Optional[Any]:
        """获取缓存数据"""
        if key in self._cache:
            if time.time() - self._cache_timestamps.get(key, 0) < self.cache_ttl:
                return self._cache[key]
            else:
                del self._cache[key]
                del self._cache_timestamps[key]
        return None
    
    def _set_cache(self, key: str, value: Any):
        """设置缓存数据"""
        self._cache[key] = value
        self._cache_timestamps[key] = time.time()
    
    def _make_request(self, url: str, params: Optional[Dict] = None) -> Optional[Any]:
        """
        发送API请求
        
        Args:
            url: 完整URL
            params: 请求参数
            
        Returns:
            响应数据或None
        """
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

    # ==================== BTC/ETH 状态 ====================
    
    def get_btc_status(self) -> Dict:
        """
        获取BTC状态数据
        
        Returns:
            BTC价格、涨跌幅、趋势、资金费率等数据
        """
        return self._get_coin_status('BTCUSDT')
    
    def get_eth_status(self) -> Dict:
        """
        获取ETH状态数据
        
        Returns:
            ETH价格、涨跌幅、趋势等数据
        """
        return self._get_coin_status('ETHUSDT')
    
    def _get_coin_status(self, symbol: str) -> Dict:
        """
        获取指定币种状态
        
        Args:
            symbol: 交易对符号
            
        Returns:
            币种状态数据
        """
        cache_key = f"coin_status:{symbol}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取24小时ticker数据
        spot_url = f"{self.SPOT_BASE_URL}/api/v3/ticker/24hr"
        ticker_data = self._make_request(spot_url, {"symbol": symbol})
        
        if not ticker_data:
            return {}
        
        try:
            price = float(ticker_data.get('lastPrice', 0))
            price_change_24h = float(ticker_data.get('priceChangePercent', 0))
            high_24h = float(ticker_data.get('highPrice', 0))
            low_24h = float(ticker_data.get('lowPrice', 0))
            volume_24h = float(ticker_data.get('quoteVolume', 0))
            
            # 判断趋势
            trend = self._calculate_trend(price_change_24h, price, high_24h, low_24h)
            
            result = {
                'symbol': symbol,
                'coin': symbol.replace('USDT', ''),
                'price': price,
                'price_formatted': self._format_price(price),
                'price_change_24h': round(price_change_24h, 2),
                'price_change_amount': float(ticker_data.get('priceChange', 0)),
                'high_24h': high_24h,
                'low_24h': low_24h,
                'volume_24h': volume_24h,
                'volume_24h_formatted': self._format_volume(volume_24h),
                'trend': trend.value,
                'trend_label': self._get_trend_label(trend),
                'timestamp': datetime.now().isoformat()
            }
            
            # 如果是BTC，获取资金费率数据
            if symbol == 'BTCUSDT':
                funding_data = self._get_btc_funding_rate()
                result.update(funding_data)
            
            self._set_cache(cache_key, result)
            return result
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析{symbol}数据失败: {e}")
            return {}
    
    def _calculate_trend(self, price_change: float, price: float, 
                        high: float, low: float) -> MarketTrend:
        """
        计算市场趋势
        
        Args:
            price_change: 24小时涨跌幅
            price: 当前价格
            high: 24小时最高价
            low: 24小时最低价
            
        Returns:
            市场趋势枚举
        """
        # 基于涨跌幅判断
        if price_change >= 5:
            return MarketTrend.STRONG_BULLISH
        elif price_change >= 2:
            return MarketTrend.BULLISH
        elif price_change <= -5:
            return MarketTrend.STRONG_BEARISH
        elif price_change <= -2:
            return MarketTrend.BEARISH
        else:
            return MarketTrend.NEUTRAL
    
    def _get_trend_label(self, trend: MarketTrend) -> str:
        """获取趋势标签"""
        labels = {
            MarketTrend.STRONG_BULLISH: "强势上涨",
            MarketTrend.BULLISH: "上涨",
            MarketTrend.NEUTRAL: "震荡",
            MarketTrend.BEARISH: "下跌",
            MarketTrend.STRONG_BEARISH: "强势下跌"
        }
        return labels.get(trend, "未知")
    
    def _get_btc_funding_rate(self) -> Dict:
        """
        获取BTC资金费率数据
        
        Returns:
            资金费率数据
        """
        url = f"{self.FUTURES_BASE_URL}/fapi/v1/premiumIndex"
        data = self._make_request(url, {"symbol": "BTCUSDT"})
        
        if not data:
            return {
                'funding_rate': 0,
                'funding_rate_percent': 0,
                'next_funding_time': None,
                'predicted_funding_rate': 0
            }
        
        try:
            funding_rate = float(data.get('lastFundingRate', 0))
            next_funding_time = data.get('nextFundingTime')
            
            # 预测下期资金费率（简化版：使用当前费率作为预测）
            # 实际可以使用更复杂的模型
            predicted_rate = funding_rate
            
            return {
                'funding_rate': funding_rate,
                'funding_rate_percent': round(funding_rate * 100, 4),
                'next_funding_time': next_funding_time,
                'next_funding_time_formatted': self._format_funding_time(next_funding_time),
                'predicted_funding_rate': predicted_rate,
                'predicted_funding_rate_percent': round(predicted_rate * 100, 4),
                'funding_status': self._get_funding_status(funding_rate)
            }
            
        except (ValueError, TypeError) as e:
            self.logger.error(f"解析BTC资金费率数据失败: {e}")
            return {
                'funding_rate': 0,
                'funding_rate_percent': 0,
                'next_funding_time': None,
                'predicted_funding_rate': 0
            }
    
    def _format_funding_time(self, timestamp: Optional[int]) -> str:
        """格式化资金费率结算时间"""
        if not timestamp:
            return "未知"
        try:
            dt = datetime.fromtimestamp(timestamp / 1000)
            now = datetime.now()
            diff = dt - now
            
            if diff.total_seconds() < 0:
                return "已结算"
            
            hours = int(diff.total_seconds() // 3600)
            minutes = int((diff.total_seconds() % 3600) // 60)
            
            if hours > 0:
                return f"{hours}小时{minutes}分钟后"
            else:
                return f"{minutes}分钟后"
        except:
            return "未知"
    
    def _get_funding_status(self, funding_rate: float) -> str:
        """获取资金费率状态"""
        rate_percent = funding_rate * 100
        if rate_percent >= 0.1:
            return "高正费率，多头成本高"
        elif rate_percent >= 0.05:
            return "正常正费率"
        elif rate_percent > 0:
            return "低正费率"
        elif rate_percent > -0.05:
            return "低负费率"
        elif rate_percent > -0.1:
            return "正常负费率"
        else:
            return "高负费率，空头成本高"

    # ==================== 市场情绪 ====================
    
    def get_market_sentiment(self) -> Dict:
        """
        获取市场情绪数据
        
        计算恐惧贪婪指数和情绪标签
        
        Returns:
            市场情绪数据
        """
        cache_key = "market_sentiment"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        try:
            # 获取市场统计数据用于计算情绪
            stats = self.get_market_stats()
            btc_status = self.get_btc_status()
            
            if not stats or not btc_status:
                return self._get_default_sentiment()
            
            # 计算恐惧贪婪指数 (0-100)
            fear_greed_index = self._calculate_fear_greed_index(stats, btc_status)
            
            # 获取情绪等级
            sentiment_level = self._get_sentiment_level(fear_greed_index)
            
            result = {
                'fear_greed_index': fear_greed_index,
                'fear_greed_label': self._get_fear_greed_label(fear_greed_index),
                'sentiment_level': sentiment_level.value,
                'sentiment_label': self._get_sentiment_label(sentiment_level),
                'sentiment_description': self._get_sentiment_description(sentiment_level),
                'factors': self._get_sentiment_factors(stats, btc_status),
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except Exception as e:
            self.logger.error(f"获取市场情绪失败: {e}")
            return self._get_default_sentiment()
    
    def _calculate_fear_greed_index(self, stats: Dict, btc_status: Dict) -> int:
        """
        计算恐惧贪婪指数
        
        基于以下因素：
        - 涨跌比例
        - BTC涨跌幅
        - 市场波动
        
        Args:
            stats: 市场统计数据
            btc_status: BTC状态数据
            
        Returns:
            0-100的指数值
        """
        index = 50  # 基础值
        
        # 因素1: 涨跌比例 (权重30%)
        up_ratio = stats.get('up_ratio', 0.5)
        # 涨跌比例转换为 -15 到 +15 的调整
        ratio_adjustment = (up_ratio - 0.5) * 30
        index += ratio_adjustment
        
        # 因素2: BTC涨跌幅 (权重40%)
        btc_change = btc_status.get('price_change_24h', 0)
        # BTC涨跌幅转换为 -20 到 +20 的调整
        btc_adjustment = min(max(btc_change * 4, -20), 20)
        index += btc_adjustment
        
        # 因素3: 强势币种比例 (权重30%)
        strong_up_count = stats.get('strong_up_count', 0)
        strong_down_count = stats.get('strong_down_count', 0)
        total = stats.get('total_count', 1)
        
        strong_up_ratio = strong_up_count / max(total, 1)
        strong_down_ratio = strong_down_count / max(total, 1)
        strong_adjustment = (strong_up_ratio - strong_down_ratio) * 30
        index += strong_adjustment
        
        # 限制在 0-100 范围内
        index = max(0, min(100, int(index)))
        
        return index
    
    def _get_sentiment_level(self, index: int) -> MarketSentimentLevel:
        """根据指数获取情绪等级"""
        if index <= 20:
            return MarketSentimentLevel.EXTREME_FEAR
        elif index <= 40:
            return MarketSentimentLevel.FEAR
        elif index <= 60:
            return MarketSentimentLevel.NEUTRAL
        elif index <= 80:
            return MarketSentimentLevel.GREED
        else:
            return MarketSentimentLevel.EXTREME_GREED
    
    def _get_fear_greed_label(self, index: int) -> str:
        """获取恐惧贪婪指数标签"""
        if index <= 20:
            return "极度恐惧"
        elif index <= 40:
            return "恐惧"
        elif index <= 60:
            return "中性"
        elif index <= 80:
            return "贪婪"
        else:
            return "极度贪婪"
    
    def _get_sentiment_label(self, level: MarketSentimentLevel) -> str:
        """获取情绪等级标签"""
        labels = {
            MarketSentimentLevel.EXTREME_FEAR: "极度恐惧",
            MarketSentimentLevel.FEAR: "恐惧",
            MarketSentimentLevel.NEUTRAL: "中性",
            MarketSentimentLevel.GREED: "贪婪",
            MarketSentimentLevel.EXTREME_GREED: "极度贪婪"
        }
        return labels.get(level, "未知")
    
    def _get_sentiment_description(self, level: MarketSentimentLevel) -> str:
        """获取情绪描述"""
        descriptions = {
            MarketSentimentLevel.EXTREME_FEAR: "市场情绪极度低迷，可能存在抄底机会",
            MarketSentimentLevel.FEAR: "市场情绪偏向恐惧，投资者普遍谨慎",
            MarketSentimentLevel.NEUTRAL: "市场情绪中性，观望情绪浓厚",
            MarketSentimentLevel.GREED: "市场情绪偏向贪婪，投资者积极入场",
            MarketSentimentLevel.EXTREME_GREED: "市场情绪极度贪婪，注意风险控制"
        }
        return descriptions.get(level, "")
    
    def _get_sentiment_factors(self, stats: Dict, btc_status: Dict) -> List[Dict]:
        """获取影响情绪的因素"""
        factors = []
        
        # BTC涨跌幅因素
        btc_change = btc_status.get('price_change_24h', 0)
        factors.append({
            'name': 'BTC涨跌幅',
            'value': f"{btc_change:+.2f}%",
            'impact': 'positive' if btc_change > 0 else ('negative' if btc_change < 0 else 'neutral'),
            'weight': '40%'
        })
        
        # 涨跌比例因素
        up_ratio = stats.get('up_ratio', 0.5)
        factors.append({
            'name': '上涨币种比例',
            'value': f"{up_ratio * 100:.1f}%",
            'impact': 'positive' if up_ratio > 0.55 else ('negative' if up_ratio < 0.45 else 'neutral'),
            'weight': '30%'
        })
        
        # 强势币种因素
        strong_up = stats.get('strong_up_count', 0)
        strong_down = stats.get('strong_down_count', 0)
        factors.append({
            'name': '强势币种',
            'value': f"涨{strong_up}/跌{strong_down}",
            'impact': 'positive' if strong_up > strong_down else ('negative' if strong_up < strong_down else 'neutral'),
            'weight': '30%'
        })
        
        return factors
    
    def _get_default_sentiment(self) -> Dict:
        """获取默认情绪数据"""
        return {
            'fear_greed_index': 50,
            'fear_greed_label': "中性",
            'sentiment_level': MarketSentimentLevel.NEUTRAL.value,
            'sentiment_label': "中性",
            'sentiment_description': "无法获取市场数据",
            'factors': [],
            'timestamp': datetime.now().isoformat()
        }

    # ==================== 市场统计 ====================
    
    def get_market_stats(self) -> Dict:
        """
        获取市场统计数据
        
        统计上涨下跌币种数量和比例
        
        Returns:
            市场统计数据
        """
        cache_key = "market_stats"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # 获取所有USDT交易对的24小时数据
        url = f"{self.SPOT_BASE_URL}/api/v3/ticker/24hr"
        tickers = self._make_request(url)
        
        if not tickers:
            return {}
        
        try:
            # 统计数据
            up_count = 0          # 上涨数量
            down_count = 0        # 下跌数量
            unchanged_count = 0   # 持平数量
            strong_up_count = 0   # 强势上涨（>5%）
            strong_down_count = 0 # 强势下跌（<-5%）
            total_volume = 0.0    # 总成交量
            
            usdt_coins = []       # USDT交易对列表
            
            for ticker in tickers:
                symbol = ticker.get('symbol', '')
                
                # 只统计USDT交易对
                if not symbol.endswith('USDT'):
                    continue
                
                # 排除杠杆代币和稳定币
                if any(x in symbol for x in ['DOWN', 'UP', 'BULL', 'BEAR', 'BUSD', 'TUSD', 'DAI']):
                    continue
                
                try:
                    change = float(ticker.get('priceChangePercent', 0))
                    volume = float(ticker.get('quoteVolume', 0))
                    
                    usdt_coins.append({
                        'symbol': symbol,
                        'change': change,
                        'volume': volume
                    })
                    
                    total_volume += volume
                    
                    if change > 0.1:
                        up_count += 1
                        if change >= 5:
                            strong_up_count += 1
                    elif change < -0.1:
                        down_count += 1
                        if change <= -5:
                            strong_down_count += 1
                    else:
                        unchanged_count += 1
                        
                except (ValueError, TypeError):
                    continue
            
            total_count = up_count + down_count + unchanged_count
            
            # 计算涨跌比例
            up_ratio = up_count / max(total_count, 1)
            down_ratio = down_count / max(total_count, 1)
            
            # 获取涨幅/跌幅排行榜
            top_gainers = sorted(usdt_coins, key=lambda x: x['change'], reverse=True)[:10]
            top_losers = sorted(usdt_coins, key=lambda x: x['change'])[:10]
            
            result = {
                'total_count': total_count,
                'up_count': up_count,
                'down_count': down_count,
                'unchanged_count': unchanged_count,
                'strong_up_count': strong_up_count,
                'strong_down_count': strong_down_count,
                'up_ratio': round(up_ratio, 4),
                'down_ratio': round(down_ratio, 4),
                'up_percent': round(up_ratio * 100, 2),
                'down_percent': round(down_ratio * 100, 2),
                'total_volume_24h': total_volume,
                'total_volume_formatted': self._format_volume(total_volume),
                'top_gainers': top_gainers,
                'top_losers': top_losers,
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except Exception as e:
            self.logger.error(f"统计市场数据失败: {e}")
            return {}

    # ==================== 合约市场统计 ====================
    
    def get_futures_market_stats(self) -> Dict:
        """
        获取合约市场统计数据
        
        统计总持仓量和24小时变化
        
        Returns:
            合约市场统计数据
        """
        cache_key = "futures_market_stats"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        try:
            # 获取所有合约持仓量数据
            url = f"{self.FUTURES_BASE_URL}/fapi/v1/openInterest"
            
            # 获取主要合约的持仓量
            total_open_interest_value = 0.0
            contracts_data = []
            
            # 获取ticker数据来获取价格和计算持仓价值
            ticker_url = f"{self.FUTURES_BASE_URL}/fapi/v1/ticker/24hr"
            tickers = self._make_request(ticker_url)
            
            if not tickers:
                return {}
            
            ticker_map = {t['symbol']: t for t in tickers if t.get('symbol', '').endswith('USDT')}
            
            # 获取主要合约的持仓量
            for symbol in ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'XRPUSDT', 'SOLUSDT']:
                oi_data = self._make_request(f"{self.FUTURES_BASE_URL}/fapi/v1/openInterest", {"symbol": symbol})
                
                if oi_data:
                    try:
                        oi = float(oi_data.get('openInterest', 0))
                        price = float(ticker_map.get(symbol, {}).get('lastPrice', 0))
                        oi_value = oi * price
                        
                        total_open_interest_value += oi_value
                        contracts_data.append({
                            'symbol': symbol,
                            'open_interest': oi,
                            'open_interest_value': oi_value,
                            'price': price
                        })
                    except (ValueError, TypeError):
                        continue
            
            # 获取BTC历史持仓量用于计算变化率
            hist_url = f"{self.FUTURES_BASE_URL}/futures/data/openInterestHist"
            hist_data = self._make_request(hist_url, {
                "symbol": "BTCUSDT",
                "period": "1h",
                "limit": 24
            })
            
            oi_change_24h = 0.0
            if hist_data and len(hist_data) > 0:
                try:
                    current_oi = contracts_data[0]['open_interest'] if contracts_data else 0
                    old_oi = float(hist_data[0].get('sumOpenInterest', current_oi))
                    if old_oi > 0:
                        oi_change_24h = ((current_oi - old_oi) / old_oi) * 100
                except (ValueError, TypeError, IndexError):
                    pass
            
            # 合约成交量统计
            total_futures_volume = sum(
                float(t.get('quoteVolume', 0)) 
                for t in tickers 
                if t.get('symbol', '').endswith('USDT')
            )
            
            result = {
                'total_open_interest_value': total_open_interest_value,
                'total_open_interest_formatted': self._format_volume(total_open_interest_value),
                'open_interest_change_24h': round(oi_change_24h, 2),
                'open_interest_trend': 'up' if oi_change_24h > 0 else ('down' if oi_change_24h < 0 else 'stable'),
                'total_futures_volume_24h': total_futures_volume,
                'total_futures_volume_formatted': self._format_volume(total_futures_volume),
                'top_contracts': contracts_data,
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except Exception as e:
            self.logger.error(f"获取合约市场统计失败: {e}")
            return {}

    # ==================== 大盘波动警示 ====================
    
    def check_market_volatility(self) -> Dict:
        """
        检查大盘波动情况
        
        BTC涨跌幅超过阈值时生成警示
        
        Returns:
            波动警示数据
        """
        btc_status = self.get_btc_status()
        
        if not btc_status:
            return {
                'has_alert': False,
                'message': '无法获取BTC数据'
            }
        
        btc_change = btc_status.get('price_change_24h', 0)
        
        has_alert = abs(btc_change) >= self.VOLATILITY_ALERT_THRESHOLD
        
        result = {
            'has_alert': has_alert,
            'btc_change': btc_change,
            'threshold': self.VOLATILITY_ALERT_THRESHOLD,
            'timestamp': datetime.now().isoformat()
        }
        
        if has_alert:
            if btc_change > 0:
                result['alert_type'] = 'surge'
                result['alert_level'] = 'high' if btc_change >= 15 else 'medium'
                result['message'] = f"⚠️ 大盘剧烈波动警告：BTC 24小时上涨 {btc_change:.2f}%"
                result['suggestion'] = "市场情绪亢奋，注意追高风险"
            else:
                result['alert_type'] = 'crash'
                result['alert_level'] = 'high' if btc_change <= -15 else 'medium'
                result['message'] = f"⚠️ 大盘剧烈波动警告：BTC 24小时下跌 {abs(btc_change):.2f}%"
                result['suggestion'] = "市场恐慌情绪蔓延，谨慎操作，控制仓位"
        else:
            result['message'] = "市场波动正常"
            result['alert_type'] = None
            result['alert_level'] = None
            result['suggestion'] = None
        
        return result

    # ==================== 大盘综合概览 ====================
    
    def get_overview(self) -> Dict:
        """
        获取大盘综合概览
        
        聚合所有大盘数据
        
        Returns:
            大盘综合数据
        """
        cache_key = "market_overview"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        try:
            # 获取各项数据
            btc_status = self.get_btc_status()
            eth_status = self.get_eth_status()
            market_sentiment = self.get_market_sentiment()
            market_stats = self.get_market_stats()
            futures_stats = self.get_futures_market_stats()
            volatility = self.check_market_volatility()
            
            result = {
                # BTC状态
                'btc': btc_status,
                
                # ETH状态
                'eth': eth_status,
                
                # 市场情绪
                'sentiment': market_sentiment,
                
                # 市场统计
                'stats': market_stats,
                
                # 合约市场统计
                'futures_stats': futures_stats,
                
                # 波动警示
                'volatility': volatility,
                
                # 概要信息
                'summary': self._generate_summary(
                    btc_status, eth_status, market_sentiment, 
                    market_stats, futures_stats, volatility
                ),
                
                'timestamp': datetime.now().isoformat()
            }
            
            self._set_cache(cache_key, result)
            return result
            
        except Exception as e:
            self.logger.error(f"获取大盘概览失败: {e}")
            return {}
    
    def _generate_summary(self, btc_status: Dict, eth_status: Dict,
                         sentiment: Dict, stats: Dict,
                         futures_stats: Dict, volatility: Dict) -> Dict:
        """
        生成大盘概要信息
        
        Args:
            各项数据字典
            
        Returns:
            概要信息
        """
        # 整体市场状态
        btc_change = btc_status.get('price_change_24h', 0)
        up_ratio = stats.get('up_ratio', 0.5)
        fear_greed = sentiment.get('fear_greed_index', 50)
        
        # 判断整体状态
        if btc_change >= 3 and up_ratio >= 0.6 and fear_greed >= 60:
            market_status = "bullish"
            status_label = "看涨"
            status_description = "市场整体走势强劲，多头占优"
        elif btc_change <= -3 and up_ratio <= 0.4 and fear_greed <= 40:
            market_status = "bearish"
            status_label = "看跌"
            status_description = "市场整体走势疲弱，空头占优"
        else:
            market_status = "neutral"
            status_label = "震荡"
            status_description = "市场整体处于震荡状态，方向不明"
        
        # 投资建议
        if volatility.get('has_alert'):
            advice = "市场波动剧烈，建议降低仓位，谨慎操作"
        elif market_status == "bullish":
            advice = "市场情绪乐观，可适当布局优质标的"
        elif market_status == "bearish":
            advice = "市场情绪悲观，建议观望或轻仓试探"
        else:
            advice = "市场震荡，建议高抛低吸，控制仓位"
        
        return {
            'market_status': market_status,
            'status_label': status_label,
            'status_description': status_description,
            'advice': advice,
            'key_metrics': {
                'btc_price': btc_status.get('price_formatted', 'N/A'),
                'btc_change': f"{btc_change:+.2f}%",
                'up_ratio': f"{up_ratio * 100:.1f}%",
                'fear_greed': fear_greed
            }
        }

    # ==================== 工具方法 ====================
    
    def _format_price(self, price: float) -> str:
        """格式化价格"""
        if price >= 1000:
            return f"${price:,.2f}"
        elif price >= 1:
            return f"${price:.4f}"
        else:
            return f"${price:.6f}"
    
    def _format_volume(self, volume: float) -> str:
        """格式化成交量"""
        if volume >= 1e12:
            return f"${volume/1e12:.2f}T"
        elif volume >= 1e9:
            return f"${volume/1e9:.2f}B"
        elif volume >= 1e6:
            return f"${volume/1e6:.2f}M"
        elif volume >= 1e3:
            return f"${volume/1e3:.2f}K"
        else:
            return f"${volume:.2f}"
    
    def clear_cache(self):
        """清空缓存"""
        self._cache.clear()
        self._cache_timestamps.clear()
        self.logger.info("大盘监控缓存已清空")
    
    def get_market_heatmap_data(self) -> List[Dict]:
        """
        获取市场热力图数据
        
        Returns:
            适合热力图展示的数据列表
        """
        stats = self.get_market_stats()
        
        if not stats:
            return []
        
        # 合并涨幅和跌幅榜
        all_coins = stats.get('top_gainers', []) + stats.get('top_losers', [])
        
        # 去重并格式化
        seen = set()
        heatmap_data = []
        
        for coin in all_coins:
            symbol = coin.get('symbol', '')
            if symbol in seen:
                continue
            seen.add(symbol)
            
            change = coin.get('change', 0)
            volume = coin.get('volume', 0)
            
            heatmap_data.append({
                'symbol': symbol,
                'name': symbol.replace('USDT', ''),
                'change': change,
                'volume': volume,
                'color': self._get_change_color(change),
                'size': self._normalize_volume(volume)
            })
        
        return heatmap_data
    
    def _get_change_color(self, change: float) -> str:
        """根据涨跌幅获取颜色"""
        if change >= 5:
            return "#00c853"  # 深绿
        elif change >= 2:
            return "#4caf50"  # 绿
        elif change >= 0:
            return "#81c784"  # 浅绿
        elif change >= -2:
            return "#ef5350"  # 浅红
        elif change >= -5:
            return "#f44336"  # 红
        else:
            return "#c62828"  # 深红
    
    def _normalize_volume(self, volume: float) -> float:
        """归一化成交量用于热力图显示"""
        # 简化版：将成交量归一化到 0.1-1 范围
        if volume >= 1e9:
            return 1.0
        elif volume >= 1e8:
            return 0.8
        elif volume >= 1e7:
            return 0.6
        elif volume >= 1e6:
            return 0.4
        else:
            return 0.2
