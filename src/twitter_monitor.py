"""
推特监控模块
监控币圈重要账号的推文，发现市场信号
"""

import asyncio
import logging
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import aiohttp


class TwitterMonitor:
    """推特监控器 - 监控币圈重要KOL"""
    
    # 币圈重要账号列表
    CRYPTO_ACCOUNTS = [
        "elonmusk",          # 马斯克
        "cz_binance",        # CZ (Binance CEO)
        "VitalikButerin",    # Vitalik (以太坊创始人)
        "SBF_FTX",          # SBF
        "justinsuntron",     # 孙宇晨
        "aantonop",          # Andreas Antonopoulos
        "APompliano",        # Anthony Pompliano
        "CryptoCobain",      # Crypto Cobain
        "100trillionUSD",    # PlanB
        "woonomic",          # Willy Woo
    ]
    
    # 关键词列表
    KEYWORDS = [
        "bitcoin", "btc", "ethereum", "eth", "crypto", "cryptocurrency",
        "bull", "bear", "pump", "dump", "moon", "crash", "rally",
        "binance", "coinbase", "trading", "投资", "加密货币", "比特币"
    ]
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None):
        """
        初始化推特监控器
        
        Args:
            api_key: Twitter API Key (可选)
            api_secret: Twitter API Secret (可选)
        """
        self.logger = logging.getLogger(__name__)
        self.api_key = api_key
        self.api_secret = api_secret
        self.enabled = bool(api_key and api_secret)
        
        if not self.enabled:
            self.logger.warning("Twitter API未配置，推特监控功能将被禁用")
        else:
            self.logger.info("Twitter监控已启用")
        
        # 缓存最近的推文，避免重复
        self.recent_tweets = []
    
    async def fetch_tweets(self, username: str, count: int = 10) -> List[Dict]:
        """
        获取指定用户的最新推文
        
        Args:
            username: 推特用户名
            count: 获取数量
            
        Returns:
            推文列表
        """
        if not self.enabled:
            return []
        
        try:
            # 注意：这里需要实际的Twitter API调用
            # 由于Twitter API需要认证，这里提供一个框架
            # 实际使用时需要用tweepy或其他库
            
            # 使用Twitter API v2
            url = f"https://api.twitter.com/2/users/by/username/{username}"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            async with aiohttp.ClientSession() as session:
                # 获取用户ID
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        self.logger.error(f"获取用户{username}失败: {resp.status}")
                        return []
                    
                    user_data = await resp.json()
                    user_id = user_data.get('data', {}).get('id')
                    
                    if not user_id:
                        return []
                
                # 获取推文
                tweets_url = f"https://api.twitter.com/2/users/{user_id}/tweets"
                params = {
                    "max_results": count,
                    "tweet.fields": "created_at,public_metrics,entities"
                }
                
                async with session.get(tweets_url, headers=headers, params=params) as resp:
                    if resp.status != 200:
                        self.logger.error(f"获取推文失败: {resp.status}")
                        return []
                    
                    data = await resp.json()
                    tweets = data.get('data', [])
                    
                    return tweets
        
        except Exception as e:
            self.logger.error(f"获取推文时出错: {e}")
            return []
    
    def analyze_sentiment(self, text: str) -> str:
        """
        简单的情绪分析
        
        Args:
            text: 推文文本
            
        Returns:
            情绪：bullish/bearish/neutral
        """
        text_lower = text.lower()
        
        # 看涨关键词
        bullish_keywords = ["bull", "bullish", "moon", "rally", "pump", "up", "rise", "surge", "买入", "看涨"]
        # 看跌关键词
        bearish_keywords = ["bear", "bearish", "crash", "dump", "down", "fall", "drop", "卖出", "看跌"]
        
        bullish_count = sum(1 for kw in bullish_keywords if kw in text_lower)
        bearish_count = sum(1 for kw in bearish_keywords if kw in text_lower)
        
        if bullish_count > bearish_count:
            return "bullish"
        elif bearish_count > bullish_count:
            return "bearish"
        else:
            return "neutral"
    
    def extract_symbols(self, text: str) -> List[str]:
        """
        从推文中提取币种符号
        
        Args:
            text: 推文文本
            
        Returns:
            币种列表
        """
        # 匹配$符号后的大写字母（如$BTC, $ETH）
        pattern = r'\$([A-Z]{2,10})'
        symbols = re.findall(pattern, text)
        
        # 也匹配常见币种名称
        common_coins = ["bitcoin", "btc", "ethereum", "eth", "bnb", "sol", "ada", "xrp"]
        for coin in common_coins:
            if coin.lower() in text.lower():
                symbols.append(coin.upper())
        
        return list(set(symbols))
    
    def is_crypto_related(self, text: str) -> bool:
        """
        判断推文是否与加密货币相关
        
        Args:
            text: 推文文本
            
        Returns:
            是否相关
        """
        text_lower = text.lower()
        return any(kw in text_lower for kw in self.KEYWORDS)
    
    async def monitor_accounts(self, accounts: Optional[List[str]] = None) -> List[Dict]:
        """
        监控指定账号的推文
        
        Args:
            accounts: 账号列表，默认使用预设列表
            
        Returns:
            重要推文列表
        """
        if not self.enabled:
            self.logger.info("推特监控未启用")
            return []
        
        if accounts is None:
            accounts = self.CRYPTO_ACCOUNTS
        
        important_tweets = []
        
        for account in accounts:
            try:
                tweets = await self.fetch_tweets(account)
                
                for tweet in tweets:
                    text = tweet.get('text', '')
                    
                    # 只关注加密货币相关推文
                    if not self.is_crypto_related(text):
                        continue
                    
                    # 分析情绪
                    sentiment = self.analyze_sentiment(text)
                    
                    # 提取币种
                    symbols = self.extract_symbols(text)
                    
                    # 获取互动数据
                    metrics = tweet.get('public_metrics', {})
                    
                    important_tweets.append({
                        'account': account,
                        'text': text,
                        'sentiment': sentiment,
                        'symbols': symbols,
                        'created_at': tweet.get('created_at'),
                        'likes': metrics.get('like_count', 0),
                        'retweets': metrics.get('retweet_count', 0),
                        'replies': metrics.get('reply_count', 0)
                    })
                
                # 避免API限制
                await asyncio.sleep(1)
                
            except Exception as e:
                self.logger.error(f"监控账号{account}时出错: {e}")
        
        # 按互动量排序
        important_tweets.sort(
            key=lambda x: x['likes'] + x['retweets'] * 2,
            reverse=True
        )
        
        self.logger.info(f"发现{len(important_tweets)}条相关推文")
        
        return important_tweets
    
    def get_market_signals(self, tweets: List[Dict]) -> Dict:
        """
        从推文中提取市场信号
        
        Args:
            tweets: 推文列表
            
        Returns:
            市场信号摘要
        """
        if not tweets:
            return {
                'overall_sentiment': 'neutral',
                'bullish_count': 0,
                'bearish_count': 0,
                'mentioned_symbols': {},
                'hot_topics': []
            }
        
        bullish_count = sum(1 for t in tweets if t['sentiment'] == 'bullish')
        bearish_count = sum(1 for t in tweets if t['sentiment'] == 'bearish')
        
        # 统计提及的币种
        symbol_mentions = {}
        for tweet in tweets:
            for symbol in tweet['symbols']:
                symbol_mentions[symbol] = symbol_mentions.get(symbol, 0) + 1
        
        # 整体情绪
        if bullish_count > bearish_count * 1.5:
            overall_sentiment = 'bullish'
        elif bearish_count > bullish_count * 1.5:
            overall_sentiment = 'bearish'
        else:
            overall_sentiment = 'neutral'
        
        # 热门话题（按提及次数排序）
        hot_symbols = sorted(symbol_mentions.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            'overall_sentiment': overall_sentiment,
            'bullish_count': bullish_count,
            'bearish_count': bearish_count,
            'neutral_count': len(tweets) - bullish_count - bearish_count,
            'mentioned_symbols': dict(hot_symbols),
            'total_tweets': len(tweets),
            'sentiment_score': (bullish_count - bearish_count) / len(tweets) if tweets else 0
        }


# 简化版：不需要API的推特监控（使用公开数据）
class SimpleTwitterMonitor:
    """
    简化版推特监控
    不需要API，通过公开方式获取信息
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.logger.info("使用简化版推特监控（无需API）")
    
    async def get_crypto_sentiment(self) -> Dict:
        """
        获取加密货币整体情绪（模拟）
        实际可以通过爬虫或第三方API获取
        """
        # 这里返回模拟数据
        # 实际应用中可以使用：
        # 1. Alternative.me的Fear & Greed Index
        # 2. 社交媒体情绪API
        # 3. 新闻情绪分析
        
        return {
            'overall_sentiment': 'neutral',
            'fear_greed_index': 50,
            'social_volume': 'moderate',
            'trend': 'stable'
        }

