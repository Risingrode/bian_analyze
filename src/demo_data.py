"""
演示数据生成器
用于在无法连接币安API时提供模拟数据测试Web界面
"""

import random
import time
from datetime import datetime
from typing import List, Dict, Any

# 常见的加密货币符号
DEMO_SYMBOLS = [
    'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT',
    'ADAUSDT', 'DOGEUSDT', 'DOTUSDT', 'AVAXUSDT', 'MATICUSDT',
    'LINKUSDT', 'ATOMUSDT', 'LTCUSDT', 'UNIUSDT', 'NEARUSDT',
    'ICPUSDT', 'FILUSDT', 'APTUSDT', 'ARBUSDT', 'OPUSDT',
    'SUIUSDT', 'SEIUSDT', 'TIAUSDT', 'INJUSDT', 'FETUSDT',
    'RENDERUSDT', 'AGIXUSDT', 'OCEANUSDT', 'GRTUSDT', 'SANDUSDT',
    'MANAUSDT', 'AXSUSDT', 'GALAUSDT', 'APEUSDT', 'IMXUSDT',
    'RUNEUSDT', 'AAVEUSDT', 'MKRUSDT', 'SNXUSDT', 'COMPUSDT',
    'CRVUSDT', 'LDOUSDT', 'RPLETHUSDT', 'SUSHIUSDT', 'YFIUSDT',
    'PEPEUSDT', 'SHIBUSDT', 'FLOKIUSDT', 'BONKUSDT', 'WIFUSDT'
]

# 基准价格（近似真实价格）
BASE_PRICES = {
    'BTCUSDT': 67000, 'ETHUSDT': 3500, 'BNBUSDT': 600, 'SOLUSDT': 180,
    'XRPUSDT': 0.62, 'ADAUSDT': 0.45, 'DOGEUSDT': 0.15, 'DOTUSDT': 7.5,
    'AVAXUSDT': 38, 'MATICUSDT': 0.58, 'LINKUSDT': 15, 'ATOMUSDT': 9,
    'LTCUSDT': 85, 'UNIUSDT': 11, 'NEARUSDT': 7.2, 'ICPUSDT': 13,
    'FILUSDT': 6, 'APTUSDT': 9.5, 'ARBUSDT': 1.2, 'OPUSDT': 2.8,
    'SUIUSDT': 1.1, 'SEIUSDT': 0.55, 'TIAUSDT': 11, 'INJUSDT': 28,
    'FETUSDT': 2.3, 'RENDERUSDT': 10, 'AGIXUSDT': 0.85, 'OCEANUSDT': 0.95,
    'GRTUSDT': 0.28, 'SANDUSDT': 0.45, 'MANAUSDT': 0.42, 'AXSUSDT': 8,
    'GALAUSDT': 0.045, 'APEUSDT': 1.3, 'IMXUSDT': 2.2, 'RUNEUSDT': 5.5,
    'AAVEUSDT': 95, 'MKRUSDT': 3000, 'SNXUSDT': 3.2, 'COMPUSDT': 58,
    'CRVUSDT': 0.45, 'LDOUSDT': 2.1, 'RPLETHUSDT': 25, 'SUSHIUSDT': 1.1,
    'YFIUSDT': 7500, 'PEPEUSDT': 0.000015, 'SHIBUSDT': 0.000025,
    'FLOKIUSDT': 0.00018, 'BONKUSDT': 0.000028, 'WIFUSDT': 2.8
}


def generate_demo_ranking(top_n: int = 50) -> List[Dict[str, Any]]:
    """生成演示排行榜数据"""
    results = []
    
    symbols = DEMO_SYMBOLS[:min(top_n, len(DEMO_SYMBOLS))]
    
    for i, symbol in enumerate(symbols):
        base_price = BASE_PRICES.get(symbol, random.uniform(0.1, 100))
        
        # 随机波动 -10% 到 +15%
        price_change = random.uniform(-10, 15)
        current_price = base_price * (1 + price_change / 100)
        
        # 生成技术指标
        rsi = random.uniform(25, 75)
        macd = random.uniform(-2, 2)
        
        # 计算潜力评分（0-100）
        potential_score = min(100, max(0, 
            50 + price_change * 2 + (50 - abs(rsi - 50)) * 0.5 + random.uniform(-10, 10)
        ))
        
        # 计算风险评分（0-100）
        risk_score = min(100, max(0,
            30 + abs(price_change) * 1.5 + random.uniform(-15, 15)
        ))
        
        # 生成交易量
        volume_24h = random.uniform(1e6, 5e9)
        
        # 分类
        if symbol in ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT']:
            category = 'SPOT'
        elif symbol.endswith('PERP'):
            category = 'FUTURES'
        elif symbol in ['SUIUSDT', 'SEIUSDT', 'TIAUSDT', 'WIFUSDT', 'BONKUSDT']:
            category = 'INNOVATION'
        else:
            category = 'SPOT'
        
        # 生成推荐等级
        if potential_score >= 75 and risk_score < 40:
            recommendation = '强烈买入'
            confidence = random.uniform(75, 95)
        elif potential_score >= 60 and risk_score < 50:
            recommendation = '买入'
            confidence = random.uniform(60, 80)
        elif potential_score >= 40:
            recommendation = '持有'
            confidence = random.uniform(50, 70)
        elif potential_score >= 25:
            recommendation = '观望'
            confidence = random.uniform(40, 60)
        else:
            recommendation = '卖出'
            confidence = random.uniform(55, 75)
        
        coin_data = {
            'rank': i + 1,
            'symbol': symbol,
            'name': symbol.replace('USDT', ''),
            'price': round(current_price, 8 if current_price < 0.01 else 2),
            'price_change_24h': round(price_change, 2),
            'change_24h': round(price_change, 2),  # 别名
            'volume_24h': volume_24h,
            'volume_24h_formatted': _format_volume(volume_24h),
            'market_cap': volume_24h * random.uniform(5, 20),
            'rsi': round(rsi, 2),
            'macd': round(macd, 4),
            'macd_signal': round(macd + random.uniform(-0.5, 0.5), 4),
            'potential_score': round(potential_score, 1),
            'risk_score': round(risk_score, 1),
            'recommendation': recommendation,
            'confidence': round(confidence, 1),
            'category': category,
            'signals': _generate_signals(rsi, macd, price_change),
            'trend': 'UP' if price_change > 2 else ('DOWN' if price_change < -2 else 'SIDEWAYS'),
            'ma_7': round(current_price * random.uniform(0.98, 1.02), 8 if current_price < 0.01 else 2),
            'ma_25': round(current_price * random.uniform(0.95, 1.05), 8 if current_price < 0.01 else 2),
            'ma_99': round(current_price * random.uniform(0.90, 1.10), 8 if current_price < 0.01 else 2),
            'bb_upper': round(current_price * 1.05, 8 if current_price < 0.01 else 2),
            'bb_lower': round(current_price * 0.95, 8 if current_price < 0.01 else 2),
            'atr': round(current_price * 0.02, 8 if current_price < 0.01 else 4),
            'support': round(current_price * 0.95, 8 if current_price < 0.01 else 2),
            'resistance': round(current_price * 1.05, 8 if current_price < 0.01 else 2),
            'updated_at': datetime.now().isoformat(),
            # 额外字段以保持兼容性
            'score': round(potential_score, 1),
            'volume_change': random.uniform(-20, 50),
            'volatility': random.uniform(1, 10),
        }
        
        results.append(coin_data)
    
    # 按潜力评分排序
    results.sort(key=lambda x: x['potential_score'], reverse=True)
    
    # 更新排名
    for i, coin in enumerate(results):
        coin['rank'] = i + 1
    
    return results


def generate_demo_announcements(limit: int = 10) -> List[Dict[str, Any]]:
    """生成演示公告数据"""
    announcements = [
        {'title': '关于支持SUI网络升级的公告', 'time': '2024-01-15 10:00', 'type': 'NETWORK'},
        {'title': '币安将上线BONK/USDT交易对', 'time': '2024-01-14 18:00', 'type': 'NEW_LISTING'},
        {'title': '关于调整部分交易对杠杆和保证金阶梯的公告', 'time': '2024-01-14 12:00', 'type': 'MARGIN'},
        {'title': 'BTC期权新合约上线公告', 'time': '2024-01-13 15:00', 'type': 'FUTURES'},
        {'title': '关于ETH网络升级的公告', 'time': '2024-01-12 09:00', 'type': 'NETWORK'},
        {'title': '币安Launchpool新项目公告', 'time': '2024-01-11 20:00', 'type': 'LAUNCHPOOL'},
        {'title': '关于下架部分交易对的公告', 'time': '2024-01-10 14:00', 'type': 'DELIST'},
        {'title': '系统升级维护公告', 'time': '2024-01-09 08:00', 'type': 'SYSTEM'},
        {'title': '关于支持ARB空投的公告', 'time': '2024-01-08 16:00', 'type': 'AIRDROP'},
        {'title': '币安合约交易大赛公告', 'time': '2024-01-07 12:00', 'type': 'EVENT'},
    ]
    return announcements[:limit]


def _format_volume(volume: float) -> str:
    """格式化交易量"""
    if volume >= 1e9:
        return f"{volume/1e9:.2f}B"
    elif volume >= 1e6:
        return f"{volume/1e6:.2f}M"
    elif volume >= 1e3:
        return f"{volume/1e3:.2f}K"
    else:
        return f"{volume:.2f}"


def _generate_signals(rsi: float, macd: float, price_change: float) -> List[str]:
    """生成交易信号"""
    signals = []
    
    if rsi < 30:
        signals.append('RSI超卖')
    elif rsi > 70:
        signals.append('RSI超买')
    
    if macd > 0.5:
        signals.append('MACD金叉')
    elif macd < -0.5:
        signals.append('MACD死叉')
    
    if price_change > 5:
        signals.append('强势上涨')
    elif price_change < -5:
        signals.append('大幅下跌')
    
    if abs(price_change) > 10:
        signals.append('异常波动')
    
    return signals if signals else ['无明显信号']


class DemoEngine:
    """演示模式引擎"""
    
    def __init__(self):
        self.client = DemoClient()
        self.logger = None
    
    def scan_and_rank(self, top_n: int = 50) -> List[Dict]:
        """扫描并排名"""
        return generate_demo_ranking(top_n)
    
    def scan_and_rank_concurrent(self, top_n: int = 50) -> List[Dict]:
        """并发扫描"""
        return generate_demo_ranking(top_n)
    
    def scan_and_rank_by_category(self, limit_per_category: int = 30) -> Dict[str, List[Dict]]:
        """按分类扫描"""
        all_data = generate_demo_ranking(limit_per_category * 3)
        
        result = {
            'spot': [d for d in all_data if d['category'] == 'SPOT'][:limit_per_category],
            'futures': [d for d in all_data if d['category'] == 'FUTURES'][:limit_per_category],
            'innovation': [d for d in all_data if d['category'] == 'INNOVATION'][:limit_per_category]
        }
        
        return result
    
    def get_coin_detail(self, symbol: str) -> Dict:
        """获取币种详情"""
        data = generate_demo_ranking(1)[0]
        data['symbol'] = symbol
        data['name'] = symbol.replace('USDT', '')
        return data


class DemoClient:
    """演示模式客户端"""
    
    def get_binance_announcements(self, limit: int = 10) -> List[Dict]:
        """获取公告"""
        return generate_demo_announcements(limit)
    
    def get_ticker(self, symbol: str) -> Dict:
        """获取行情"""
        base_price = BASE_PRICES.get(symbol, 10)
        return {
            'symbol': symbol,
            'lastPrice': str(base_price * random.uniform(0.95, 1.05)),
            'priceChangePercent': str(random.uniform(-5, 5)),
            'volume': str(random.uniform(1e6, 1e9))
        }


# 检测是否为演示模式
DEMO_MODE = False

def enable_demo_mode():
    """启用演示模式"""
    global DEMO_MODE
    DEMO_MODE = True

def is_demo_mode() -> bool:
    """检查是否为演示模式"""
    return DEMO_MODE
