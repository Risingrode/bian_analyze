"""
社交情绪分析微服务
整合Twitter、Reddit、Telegram等社交媒体的情绪分析
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import redis.asyncio as redis
import numpy as np
import aiohttp
from collections import defaultdict, deque
from abc import ABC, abstractmethod
import uuid
import re

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class SocialPlatform(Enum):
    """社交平台"""
    TWITTER = "twitter"
    REDDIT = "reddit"
    TELEGRAM = "telegram"
    DISCORD = "discord"
    YOUTUBE = "youtube"
    MEDIUM = "medium"


class SentimentType(Enum):
    """情绪类型"""
    VERY_POSITIVE = "very_positive"
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    VERY_NEGATIVE = "very_negative"


class ContentType(Enum):
    """内容类型"""
    TWEET = "tweet"
    POST = "post"
    COMMENT = "comment"
    ARTICLE = "article"
    VIDEO = "video"


@dataclass
class SocialContent:
    """社交内容"""
    content_id: str
    platform: SocialPlatform
    content_type: ContentType
    author: str
    content: str
    timestamp: int
    likes: int
    shares: int
    comments: int
    sentiment_score: float
    sentiment_type: SentimentType
    entities: List[str]
    hashtags: List[str]
    mentions: List[str]
    language: str
    location: Optional[str]
    metadata: Dict[str, Any]


@dataclass
class SentimentAnalysis:
    """情绪分析结果"""
    analysis_id: str
    content_id: str
    overall_sentiment: float
    sentiment_type: SentimentType
    confidence: float
    emotion_breakdown: Dict[str, float]
    topic_sentiment: Dict[str, float]
    temporal_sentiment: Dict[str, float]
    influence_score: float
    bot_probability: float
    timestamp: int


@dataclass
class MarketSentiment:
    """市场情绪"""
    market_sentiment_id: str
    asset: str
    overall_sentiment: float
    sentiment_breakdown: Dict[str, float]
    platform_sentiment: Dict[str, float]
    time_series: List[Dict[str, Any]]
    influencing_factors: List[str]
    confidence: float
    timestamp: int


class SocialMediaAPI(ABC):
    """社交媒体API抽象基类"""
    
    def __init__(self, platform: SocialPlatform, config: Dict[str, Any]):
        self.platform = platform
        self.config = config
        self.logger = logging.getLogger(f"social_api_{platform.value}")
        self.session = None
        self.rate_limiter = None
    
    @abstractmethod
    async def connect(self) -> bool:
        """连接到API"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    async def search_content(self, query: str, limit: int = 100) -> List[SocialContent]:
        """搜索内容"""
        pass
    
    @abstractmethod
    async def get_user_content(self, user_id: str, limit: int = 100) -> List[SocialContent]:
        """获取用户内容"""
        pass
    
    @abstractmethod
    async def get_trending_topics(self, category: str = "crypto") -> List[str]:
        """获取热门话题"""
        pass


class TwitterAPI(SocialMediaAPI):
    """Twitter API"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(SocialPlatform.TWITTER, config)
        self.api_key = config.get('api_key')
        self.api_secret = config.get('api_secret')
        self.access_token = config.get('access_token')
        self.access_token_secret = config.get('access_token_secret')
        self.bearer_token = config.get('bearer_token')
        self.base_url = config.get('base_url', 'https://api.twitter.com/2')
    
    async def connect(self) -> bool:
        """连接到Twitter API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 测试连接
            headers = {'Authorization': f'Bearer {self.bearer_token}'}
            
            async with self.session.get(f"{self.base_url}/users/me", headers=headers) as response:
                if response.status == 200:
                    self.logger.info("✅ Twitter API连接成功")
                    return True
                else:
                    self.logger.error(f"Twitter API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"Twitter API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info("✅ Twitter API断开连接")
    
    async def search_content(self, query: str, limit: int = 100) -> List[SocialContent]:
        """搜索Twitter内容"""
        try:
            headers = {'Authorization': f'Bearer {self.bearer_token}'}
            
            # Twitter API v2搜索端点
            search_url = f"{self.base_url}/tweets/search/recent"
            
            params = {
                'query': query,
                'max_results': min(limit, 100),  # Twitter限制最大100
                'tweet.fields': 'created_at,author_id,public_metrics,lang,geo',
                'user.fields': 'username,location'
            }
            
            async with self.session.get(search_url, headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    content_list = []
                    
                    for tweet in data.get('data', []):
                        # 分析情绪
                        sentiment_score = await self._analyze_sentiment(tweet.get('text', ''))
                        sentiment_type = self._score_to_sentiment_type(sentiment_score)
                        
                        content = SocialContent(
                            content_id=tweet.get('id', ''),
                            platform=SocialPlatform.TWITTER,
                            content_type=ContentType.TWEET,
                            author=tweet.get('author_id', ''),
                            content=tweet.get('text', ''),
                            timestamp=int(datetime.fromisoformat(tweet.get('created_at', '').replace('Z', '+00:00')).timestamp() * 1000),
                            likes=tweet.get('public_metrics', {}).get('like_count', 0),
                            shares=tweet.get('public_metrics', {}).get('retweet_count', 0),
                            comments=tweet.get('public_metrics', {}).get('reply_count', 0),
                            sentiment_score=sentiment_score,
                            sentiment_type=sentiment_type,
                            entities=self._extract_entities(tweet.get('text', '')),
                            hashtags=self._extract_hashtags(tweet.get('text', '')),
                            mentions=self._extract_mentions(tweet.get('text', '')),
                            language=tweet.get('lang', 'en'),
                            location=None,  # 可以从用户信息获取
                            metadata={'raw_data': tweet}
                        )
                        
                        content_list.append(content)
                    
                    return content_list
                    
        except Exception as e:
            self.logger.error(f"搜索Twitter内容失败: {e}")
            
        return []
    
    async def get_user_content(self, user_id: str, limit: int = 100) -> List[SocialContent]:
        """获取用户Twitter内容"""
        try:
            headers = {'Authorization': f'Bearer {self.bearer_token}'}
            
            # 获取用户推文
            tweets_url = f"{self.base_url}/users/{user_id}/tweets"
            
            params = {
                'max_results': min(limit, 100),
                'tweet.fields': 'created_at,public_metrics,lang'
            }
            
            async with self.session.get(tweets_url, headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    content_list = []
                    
                    for tweet in data.get('data', []):
                        sentiment_score = await self._analyze_sentiment(tweet.get('text', ''))
                        sentiment_type = self._score_to_sentiment_type(sentiment_score)
                        
                        content = SocialContent(
                            content_id=tweet.get('id', ''),
                            platform=SocialPlatform.TWITTER,
                            content_type=ContentType.TWEET,
                            author=user_id,
                            content=tweet.get('text', ''),
                            timestamp=int(datetime.fromisoformat(tweet.get('created_at', '').replace('Z', '+00:00')).timestamp() * 1000),
                            likes=tweet.get('public_metrics', {}).get('like_count', 0),
                            shares=tweet.get('public_metrics', {}).get('retweet_count', 0),
                            comments=tweet.get('public_metrics', {}).get('reply_count', 0),
                            sentiment_score=sentiment_score,
                            sentiment_type=sentiment_type,
                            entities=self._extract_entities(tweet.get('text', '')),
                            hashtags=self._extract_hashtags(tweet.get('text', '')),
                            mentions=self._extract_mentions(tweet.get('text', '')),
                            language=tweet.get('lang', 'en'),
                            location=None,
                            metadata={'raw_data': tweet}
                        )
                        
                        content_list.append(content)
                    
                    return content_list
                    
        except Exception as e:
            self.logger.error(f"获取用户Twitter内容失败: {e}")
            
        return []
    
    async def get_trending_topics(self, category: str = "crypto") -> List[str]:
        """获取Twitter热门话题"""
        try:
            # 模拟热门话题
            crypto_topics = [
                "#Bitcoin", "#Ethereum", "#DeFi", "#NFT", "#Crypto",
                "#Blockchain", "#Altcoins", "#Trading", "#HODL", "#Web3"
            ]
            
            # 基于类别返回相关话题
            if category == "crypto":
                return crypto_topics[:5]  # 返回前5个
            else:
                return ["#Trending", "#Viral", "#BreakingNews"]
                
        except Exception as e:
            self.logger.error(f"获取Twitter热门话题失败: {e}")
            return []
    
    async def _analyze_sentiment(self, text: str) -> float:
        """分析文本情绪"""
        try:
            # 简化的情绪分析
            positive_words = ['good', 'great', 'excellent', 'bullish', 'moon', 'pump', 'buy', 'hodl', 'strong']
            negative_words = ['bad', 'terrible', 'bearish', 'dump', 'sell', 'weak', 'crash', 'scam']
            
            text_lower = text.lower()
            
            positive_count = sum(1 for word in positive_words if word in text_lower)
            negative_count = sum(1 for word in negative_words if word in text_lower)
            
            # 计算情绪分数 (-1 到 1)
            total_words = len(text.split())
            if total_words == 0:
                return 0
            
            sentiment_score = (positive_count - negative_count) / max(total_words, 1)
            
            # 归一化到 -1 到 1
            return max(-1, min(1, sentiment_score * 10))
            
        except Exception as e:
            self.logger.error(f"情绪分析失败: {e}")
            return 0
    
    def _score_to_sentiment_type(self, score: float) -> SentimentType:
        """将分数转换为情绪类型"""
        if score > 0.6:
            return SentimentType.VERY_POSITIVE
        elif score > 0.2:
            return SentimentType.POSITIVE
        elif score > -0.2:
            return SentimentType.NEUTRAL
        elif score > -0.6:
            return SentimentType.NEGATIVE
        else:
            return SentimentType.VERY_NEGATIVE
    
    def _extract_entities(self, text: str) -> List[str]:
        """提取实体"""
        # 简化的实体提取
        crypto_entities = ['bitcoin', 'ethereum', 'btc', 'eth', 'usdt', 'usdc', 'bnb', 'ada', 'xrp']
        
        text_lower = text.lower()
        entities = []
        
        for entity in crypto_entities:
            if entity in text_lower:
                entities.append(entity.upper())
        
        return entities
    
    def _extract_hashtags(self, text: str) -> List[str]:
        """提取话题标签"""
        return re.findall(r'#\w+', text)
    
    def _extract_mentions(self, text: str) -> List[str]:
        """提取提及"""
        return re.findall(r'@\w+', text)


class RedditAPI(SocialMediaAPI):
    """Reddit API"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(SocialPlatform.REDDIT, config)
        self.client_id = config.get('client_id')
        self.client_secret = config.get('client_secret')
        self.user_agent = config.get('user_agent', 'DeFiSentimentAnalyzer/1.0')
        self.username = config.get('username')
        self.password = config.get('password')
        self.base_url = config.get('base_url', 'https://oauth.reddit.com')
        self.access_token = None
    
    async def connect(self) -> bool:
        """连接到Reddit API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 获取访问令牌
            auth_data = {
                'grant_type': 'password',
                'username': self.username,
                'password': self.password
            }
            
            auth_headers = {
                'User-Agent': self.user_agent
            }
            
            # 使用基本认证
            auth = aiohttp.BasicAuth(self.client_id, self.client_secret)
            
            async with self.session.post(
                'https://www.reddit.com/api/v1/access_token',
                data=auth_data,
                headers=auth_headers,
                auth=auth
            ) as response:
                if response.status == 200:
                    token_data = await response.json()
                    self.access_token = token_data.get('access_token')
                    
                    self.logger.info("✅ Reddit API连接成功")
                    return True
                else:
                    self.logger.error(f"Reddit API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"Reddit API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info("✅ Reddit API断开连接")
    
    async def search_content(self, query: str, limit: int = 100) -> List[SocialContent]:
        """搜索Reddit内容"""
        try:
            if not self.access_token:
                return []
            
            headers = {
                'Authorization': f'Bearer {self.access_token}',
                'User-Agent': self.user_agent
            }
            
            # 搜索subreddit
            search_url = f"{self.base_url}/search"
            
            params = {
                'q': query,
                'limit': limit,
                'sort': 'hot',
                't': 'day'
            }
            
            async with self.session.get(search_url, headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    content_list = []
                    
                    for post in data.get('data', {}).get('children', []):
                        post_data = post.get('data', {})
                        
                        # 分析情绪
                        sentiment_score = await self._analyze_sentiment(post_data.get('title', '') + ' ' + post_data.get('selftext', ''))
                        sentiment_type = self._score_to_sentiment_type(sentiment_score)
                        
                        content = SocialContent(
                            content_id=post_data.get('id', ''),
                            platform=SocialPlatform.REDDIT,
                            content_type=ContentType.POST,
                            author=post_data.get('author', ''),
                            content=post_data.get('title', '') + ' ' + post_data.get('selftext', ''),
                            timestamp=int(post_data.get('created_utc', 0)) * 1000,
                            likes=post_data.get('ups', 0),
                            shares=0,  # Reddit没有直接的分享数
                            comments=post_data.get('num_comments', 0),
                            sentiment_score=sentiment_score,
                            sentiment_type=sentiment_type,
                            entities=self._extract_entities(post_data.get('title', '') + ' ' + post_data.get('selftext', '')),
                            hashtags=[],  # Reddit不使用话题标签
                            mentions=[],  # 可以提取用户提及
                            language='en',  # 可以检测语言
                            location=None,
                            metadata={'raw_data': post_data}
                        )
                        
                        content_list.append(content)
                    
                    return content_list
                    
        except Exception as e:
            self.logger.error(f"搜索Reddit内容失败: {e}")
            
        return []
    
    async def get_user_content(self, user_id: str, limit: int = 100) -> List[SocialContent]:
        """获取用户Reddit内容"""
        try:
            if not self.access_token:
                return []
            
            headers = {
                'Authorization': f'Bearer {self.access_token}',
                'User-Agent': self.user_agent
            }
            
            # 获取用户提交的内容
            user_url = f"{self.base_url}/user/{user_id}/submitted"
            
            params = {
                'limit': limit,
                'sort': 'new'
            }
            
            async with self.session.get(user_url, headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    content_list = []
                    
                    for post in data.get('data', {}).get('children', []):
                        post_data = post.get('data', {})
                        
                        sentiment_score = await self._analyze_sentiment(post_data.get('title', '') + ' ' + post_data.get('selftext', ''))
                        sentiment_type = self._score_to_sentiment_type(sentiment_score)
                        
                        content = SocialContent(
                            content_id=post_data.get('id', ''),
                            platform=SocialPlatform.REDDIT,
                            content_type=ContentType.POST,
                            author=user_id,
                            content=post_data.get('title', '') + ' ' + post_data.get('selftext', ''),
                            timestamp=int(post_data.get('created_utc', 0)) * 1000,
                            likes=post_data.get('ups', 0),
                            shares=0,
                            comments=post_data.get('num_comments', 0),
                            sentiment_score=sentiment_score,
                            sentiment_type=sentiment_type,
                            entities=self._extract_entities(post_data.get('title', '') + ' ' + post_data.get('selftext', '')),
                            hashtags=[],
                            mentions=[],
                            language='en',
                            location=None,
                            metadata={'raw_data': post_data}
                        )
                        
                        content_list.append(content)
                    
                    return content_list
                    
        except Exception as e:
            self.logger.error(f"获取用户Reddit内容失败: {e}")
            
        return []
    
    async def get_trending_topics(self, category: str = "crypto") -> List[str]:
        """获取Reddit热门话题"""
        try:
            # Reddit加密货币相关subreddit
            crypto_subreddits = [
                "r/CryptoCurrency", "r/Bitcoin", "r/Ethereum", "r/DeFi", "r/altcoin",
                "r/CryptoMarkets", "r/ethtrader", "r/cryptotrading"
            ]
            
            if category == "crypto":
                return crypto_subreddits[:5]
            else:
                return ["r/popular", "r/all", "r/trending"]
                
        except Exception as e:
            self.logger.error(f"获取Reddit热门话题失败: {e}")
            return []
    
    async def _analyze_sentiment(self, text: str) -> float:
        """分析Reddit文本情绪"""
        # 使用与Twitter相同的情绪分析逻辑
        return await TwitterAPI({})._analyze_sentiment(text)
    
    def _score_to_sentiment_type(self, score: float) -> SentimentType:
        """将分数转换为情绪类型"""
        return TwitterAPI({})._score_to_sentiment_type(score)
    
    def _extract_entities(self, text: str) -> List[str]:
        """提取实体"""
        return TwitterAPI({})._extract_entities(text)


class TelegramMonitor:
    """Telegram监控器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger("telegram_monitor")
        self.api_id = config.get('api_id')
        self.api_hash = config.get('api_hash')
        self.phone_number = config.get('phone_number')
        self.session_name = config.get('session_name', 'defi_sentiment_session')
        self.channels = config.get('channels', [])
        self.is_connected = False
    
    async def connect(self) -> bool:
        """连接到Telegram"""
        try:
            # 这里简化处理，实际应该使用Telethon库
            self.logger.info("连接Telegram监控器...")
            
            # 模拟连接成功
            self.is_connected = True
            self.logger.info("✅ Telegram监控器连接成功")
            return True
            
        except Exception as e:
            self.logger.error(f"Telegram监控器连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        self.is_connected = False
        self.logger.info("✅ Telegram监控器断开连接")
    
    async def get_channel_messages(self, channel_name: str, limit: int = 100) -> List[SocialContent]:
        """获取频道消息"""
        try:
            if not self.is_connected:
                return []
            
            # 模拟频道消息数据
            messages = []
            
            for i in range(limit):
                message_content = f"Crypto market update {i}: Bitcoin price movement and DeFi opportunities discussion"
                
                # 分析情绪
                sentiment_score = await TwitterAPI({})._analyze_sentiment(message_content)
                sentiment_type = TwitterAPI({})._score_to_sentiment_type(sentiment_score)
                
                content = SocialContent(
                    content_id=f"telegram_msg_{channel_name}_{i}",
                    platform=SocialPlatform.TELEGRAM,
                    content_type=ContentType.POST,
                    author=f"user_{i}",
                    content=message_content,
                    timestamp=int(time.time() * 1000) - i * 60000,  # 每分钟一条
                    likes=np.random.randint(0, 100),
                    shares=np.random.randint(0, 50),
                    comments=np.random.randint(0, 30),
                    sentiment_score=sentiment_score,
                    sentiment_type=sentiment_type,
                    entities=TwitterAPI({})._extract_entities(message_content),
                    hashtags=[],
                    mentions=[],
                    language='en',
                    location=None,
                    metadata={'channel': channel_name, 'message_type': 'text'}
                )
                
                messages.append(content)
            
            return messages
            
        except Exception as e:
            self.logger.error(f"获取Telegram频道消息失败: {e}")
            return []
    
    async def monitor_channels(self) -> List[SocialContent]:
        """监控配置的频道"""
        try:
            all_messages = []
            
            for channel in self.channels:
                messages = await self.get_channel_messages(channel, limit=50)
                all_messages.extend(messages)
            
            return all_messages
            
        except Exception as e:
            self.logger.error(f"监控Telegram频道失败: {e}")
            return []


class SentimentAnalyzer:
    """情绪分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.emotion_keywords = {
            'fear': ['fear', 'scared', 'worry', 'panic', 'dump', 'crash', 'bearish'],
            'greed': ['moon', 'pump', 'bullish', 'buy', 'fomo', 'rocket', 'lambo'],
            'hope': ['hope', 'believe', 'trust', 'confidence', 'optimistic'],
            'anger': ['angry', 'mad', 'frustrated', 'scam', 'rug', 'manipulation'],
            'surprise': ['wow', 'amazing', 'unexpected', 'surprise', 'shocking']
        }
    
    async def analyze_content_sentiment(self, content: SocialContent) -> SentimentAnalysis:
        """分析内容情绪"""
        try:
            # 基础情绪分析
            overall_sentiment = content.sentiment_score
            sentiment_type = content.sentiment_type
            
            # 情绪细分
            emotion_breakdown = await self._analyze_emotions(content.content)
            
            # 主题情绪分析
            topic_sentiment = await self._analyze_topic_sentiment(content)
            
            # 时间情绪分析（基于发布时间）
            temporal_sentiment = await self._analyze_temporal_sentiment(content.timestamp)
            
            # 影响力评分
            influence_score = await self._calculate_influence_score(content)
            
            # 机器人概率
            bot_probability = await self._detect_bot_probability(content)
            
            return SentimentAnalysis(
                analysis_id=str(uuid.uuid4()),
                content_id=content.content_id,
                overall_sentiment=overall_sentiment,
                sentiment_type=sentiment_type,
                confidence=0.8,  # 简化的置信度
                emotion_breakdown=emotion_breakdown,
                topic_sentiment=topic_sentiment,
                temporal_sentiment=temporal_sentiment,
                influence_score=influence_score,
                bot_probability=bot_probability,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.logger.error(f"分析内容情绪失败: {e}")
            
            # 返回默认分析结果
            return SentimentAnalysis(
                analysis_id=str(uuid.uuid4()),
                content_id=content.content_id,
                overall_sentiment=content.sentiment_score,
                sentiment_type=content.sentiment_type,
                confidence=0.5,
                emotion_breakdown={},
                topic_sentiment={},
                temporal_sentiment={},
                influence_score=0.5,
                bot_probability=0.5,
                timestamp=int(time.time() * 1000)
            )
    
    async def _analyze_emotions(self, text: str) -> Dict[str, float]:
        """分析情绪"""
        try:
            text_lower = text.lower()
            emotion_scores = {}
            
            for emotion, keywords in self.emotion_keywords.items():
                score = 0
                for keyword in keywords:
                    score += text_lower.count(keyword)
                
                # 归一化分数
                total_words = len(text.split())
                emotion_scores[emotion] = min(1.0, score / max(total_words, 1) * 10)
            
            return emotion_scores
            
        except Exception as e:
            self.logger.error(f"分析情绪失败: {e}")
            return {}
    
    async def _analyze_topic_sentiment(self, content: SocialContent) -> Dict[str, float]:
        """分析主题情绪"""
        try:
            topic_sentiment = {}
            
            # 基于实体分析主题情绪
            for entity in content.entities:
                # 简化的主题情绪计算
                topic_sentiment[entity] = content.sentiment_score
            
            # 基于话题标签分析
            for hashtag in content.hashtags:
                topic_sentiment[hashtag] = content.sentiment_score
            
            return topic_sentiment
            
        except Exception as e:
            self.logger.error(f"分析主题情绪失败: {e}")
            return {}
    
    async def _analyze_temporal_sentiment(self, timestamp: int) -> Dict[str, float]:
        """分析时间情绪"""
        try:
            # 基于发布时间分析情绪模式
            dt = datetime.fromtimestamp(timestamp / 1000)
            hour = dt.hour
            
            # 简化的时段情绪模型
            if 9 <= hour <= 17:  # 工作时间
                return {'business_hours': 0.1, 'after_hours': -0.1}
            elif 18 <= hour <= 23:  # 晚间
                return {'business_hours': -0.1, 'after_hours': 0.1}
            else:  # 深夜/凌晨
                return {'business_hours': -0.2, 'after_hours': 0.0}
            
        except Exception as e:
            self.logger.error(f"分析时间情绪失败: {e}")
            return {}
    
    async def _calculate_influence_score(self, content: SocialContent) -> float:
        """计算影响力评分"""
        try:
            # 基于参与度计算影响力
            total_engagement = content.likes + content.shares + content.comments
            
            # 平台特定的权重
            platform_weights = {
                SocialPlatform.TWITTER: 1.0,
                SocialPlatform.REDDIT: 0.8,
                SocialPlatform.TELEGRAM: 0.6
            }
            
            weight = platform_weights.get(content.platform, 0.5)
            
            # 归一化影响力分数
            influence_score = min(1.0, total_engagement / 1000 * weight)
            
            return influence_score
            
        except Exception as e:
            self.logger.error(f"计算影响力评分失败: {e}")
            return 0.5
    
    async def _detect_bot_probability(self, content: SocialContent) -> float:
        """检测机器人概率"""
        try:
            # 简化的机器人检测
            bot_indicators = 0
            
            # 检查发布频率（模拟）
            if content.likes == 0 and content.shares == 0 and content.comments == 0:
                bot_indicators += 1
            
            # 检查内容模式
            text = content.content.lower()
            if len(text) < 10:  # 内容过短
                bot_indicators += 1
            
            if text.count('#') > 5:  # 过多话题标签
                bot_indicators += 1
            
            if 'http' in text and len(text) < 50:  # 主要是链接
                bot_indicators += 1
            
            # 计算机器人概率
            bot_probability = min(1.0, bot_indicators / 4)
            
            return bot_probability
            
        except Exception as e:
            self.logger.error(f"检测机器人概率失败: {e}")
            return 0.5


class MarketSentimentAggregator:
    """市场情绪聚合器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def aggregate_market_sentiment(self, asset: str, 
                                       social_content: List[SocialContent],
                                       timeframe_hours: int = 24) -> MarketSentiment:
        """聚合市场情绪"""
        try:
            # 过滤指定时间范围内的内容
            current_time = int(time.time() * 1000)
            cutoff_time = current_time - (timeframe_hours * 3600 * 1000)
            
            filtered_content = [
                content for content in social_content 
                if content.timestamp >= cutoff_time
            ]
            
            if not filtered_content:
                return MarketSentiment(
                    market_sentiment_id=str(uuid.uuid4()),
                    asset=asset,
                    overall_sentiment=0.0,
                    sentiment_breakdown={},
                    platform_sentiment={},
                    time_series=[],
                    influencing_factors=[],
                    confidence=0.0,
                    timestamp=current_time
                )
            
            # 计算整体情绪
            overall_sentiment = np.mean([content.sentiment_score for content in filtered_content])
            
            # 情绪细分
            sentiment_breakdown = self._calculate_sentiment_breakdown(filtered_content)
            
            # 平台情绪分析
            platform_sentiment = self._calculate_platform_sentiment(filtered_content)
            
            # 时间序列分析
            time_series = self._generate_time_series(filtered_content, timeframe_hours)
            
            # 影响因素分析
            influencing_factors = self._identify_influencing_factors(filtered_content)
            
            # 置信度计算
            confidence = self._calculate_confidence(filtered_content)
            
            return MarketSentiment(
                market_sentiment_id=str(uuid.uuid4()),
                asset=asset,
                overall_sentiment=overall_sentiment,
                sentiment_breakdown=sentiment_breakdown,
                platform_sentiment=platform_sentiment,
                time_series=time_series,
                influencing_factors=influencing_factors,
                confidence=confidence,
                timestamp=current_time
            )
            
        except Exception as e:
            self.logger.error(f"聚合市场情绪失败: {e}")
            
            return MarketSentiment(
                market_sentiment_id=str(uuid.uuid4()),
                asset=asset,
                overall_sentiment=0.0,
                sentiment_breakdown={},
                platform_sentiment={},
                time_series=[],
                influencing_factors=[],
                confidence=0.0,
                timestamp=int(time.time() * 1000)
            )
    
    def _calculate_sentiment_breakdown(self, content_list: List[SocialContent]) -> Dict[str, float]:
        """计算情绪细分"""
        try:
            breakdown = defaultdict(list)
            
            for content in content_list:
                breakdown[content.sentiment_type.value].append(content.sentiment_score)
            
            # 计算每种情绪类型的平均分数和占比
            result = {}
            total_content = len(content_list)
            
            for sentiment_type, scores in breakdown.items():
                result[sentiment_type] = {
                    'average_score': np.mean(scores),
                    'percentage': len(scores) / total_content,
                    'count': len(scores)
                }
            
            # 确保所有情绪类型都有条目
            for sentiment in SentimentType:
                if sentiment.value not in result:
                    result[sentiment.value] = {
                        'average_score': 0.0,
                        'percentage': 0.0,
                        'count': 0
                    }
            
            return result
            
        except Exception as e:
            self.logger.error(f"计算情绪细分失败: {e}")
            return {}
    
    def _calculate_platform_sentiment(self, content_list: List[SocialContent]) -> Dict[str, float]:
        """计算平台情绪"""
        try:
            platform_scores = defaultdict(list)
            
            for content in content_list:
                platform_scores[content.platform.value].append(content.sentiment_score)
            
            # 计算每个平台的平均情绪
            result = {}
            for platform, scores in platform_scores.items():
                result[platform] = np.mean(scores) if scores else 0.0
            
            return result
            
        except Exception as e:
            self.logger.error(f"计算平台情绪失败: {e}")
            return {}
    
    def _generate_time_series(self, content_list: List[SocialContent], hours: int) -> List[Dict[str, Any]]:
        """生成时间序列"""
        try:
            # 按小时分组
            hourly_data = defaultdict(list)
            
            for content in content_list:
                hour = datetime.fromtimestamp(content.timestamp / 1000).hour
                hourly_data[hour].append(content.sentiment_score)
            
            # 生成时间序列数据
            time_series = []
            current_hour = datetime.now().hour
            
            for i in range(hours):
                hour = (current_hour - i) % 24
                scores = hourly_data.get(hour, [])
                
                time_series.append({
                    'hour': hour,
                    'sentiment': np.mean(scores) if scores else 0.0,
                    'volume': len(scores),
                    'confidence': min(1.0, len(scores) / 10)  # 基于数据量计算置信度
                })
            
            # 反转顺序，使最新的数据在前
            time_series.reverse()
            
            return time_series
            
        except Exception as e:
            self.logger.error(f"生成时间序列失败: {e}")
            return []
    
    def _identify_influencing_factors(self, content_list: List[SocialContent]) -> List[str]:
        """识别影响因素"""
        try:
            factors = []
            
            # 统计高频实体
            entity_counts = defaultdict(int)
            for content in content_list:
                for entity in content.entities:
                    entity_counts[entity] += 1
            
            # 找出最频繁的实体作为影响因素
            top_entities = sorted(entity_counts.items(), key=lambda x: x[1], reverse=True)[:5]
            
            for entity, count in top_entities:
                if count > len(content_list) * 0.1:  # 出现频率超过10%
                    factors.append(f"High mention of {entity}")
            
            # 分析情绪变化趋势
            if len(content_list) > 10:
                recent_content = content_list[-10:]
                older_content = content_list[:-10]
                
                recent_sentiment = np.mean([c.sentiment_score for c in recent_content])
                older_sentiment = np.mean([c.sentiment_score for c in older_content])
                
                if recent_sentiment > older_sentiment + 0.2:
                    factors.append("Recent positive sentiment shift")
                elif recent_sentiment < older_sentiment - 0.2:
                    factors.append("Recent negative sentiment shift")
            
            # 分析平台分布
            platform_counts = defaultdict(int)
            for content in content_list:
                platform_counts[content.platform.value] += 1
            
            dominant_platform = max(platform_counts.items(), key=lambda x: x[1])
            if dominant_platform[1] > len(content_list) * 0.6:
                factors.append(f"Dominant activity on {dominant_platform[0]}")
            
            return factors
            
        except Exception as e:
            self.logger.error(f"识别影响因素失败: {e}")
            return []
    
    def _calculate_confidence(self, content_list: List[SocialContent]) -> float:
        """计算置信度"""
        try:
            if not content_list:
                return 0.0
            
            # 基于数据量计算基础置信度
            volume_confidence = min(1.0, len(content_list) / 100)
            
            # 基于平台多样性计算置信度
            platforms = set(content.platform for content in content_list)
            diversity_confidence = len(platforms) / 5  # 假设最多5个平台
            
            # 基于时间分布计算置信度
            timestamps = [content.timestamp for content in content_list]
            time_span = max(timestamps) - min(timestamps)
            time_confidence = min(1.0, time_span / (3600 * 1000))  # 1小时跨度为满分
            
            # 综合置信度
            overall_confidence = (volume_confidence + diversity_confidence + time_confidence) / 3
            
            return min(1.0, overall_confidence)
            
        except Exception as e:
            self.logger.error(f"计算置信度失败: {e}")
            return 0.5


class SocialSentimentService(BaseMicroservice):
    """社交情绪分析微服务"""
    
    def __init__(self):
        service_id = f"social-sentiment-{uuid.uuid4().hex[:8]}"
        config = ServiceConfig(
            service_name="social-sentiment",
            service_id=service_id,
            host="localhost",
            port=8090,
            version="2.0.0",
            description="社交情绪分析微服务 - 整合多平台社交媒体情绪分析",
            dependencies=["redis", "ai_models"],
            tags={
                "type": "sentiment_analysis",
                "platforms": "twitter,reddit,telegram,discord,youtube",
                "analysis_types": "sentiment,emotion,influence,bot_detection",
                "real_time": "true"
            }
        )
        
        super().__init__(config)
        
        # 社交媒体API
        self.social_apis: Dict[str, SocialMediaAPI] = {}
        
        # Telegram监控器
        self.telegram_monitor = None
        
        # 情绪分析器
        self.sentiment_analyzer = SentimentAnalyzer()
        
        # 市场情绪聚合器
        self.market_sentiment_aggregator = MarketSentimentAggregator()
        
        # 社交数据缓存
        self.social_cache = SocialDataCache(self.redis_client)
        
        # 内容过滤器
        self.content_filter = ContentFilter()
        
        # 配置参数
        self.data_collection_interval = 300  # 5分钟
        self.sentiment_analysis_interval = 180  # 3分钟
        self.market_sentiment_interval = 600  # 10分钟
        self.cache_ttl = 1800  # 30分钟
    
    async def _initialize_components(self):
        """初始化社交情绪分析组件"""
        self.logger.info("初始化社交情绪分析组件...")
        
        # 初始化社交媒体API
        await self._initialize_social_apis()
        
        # 初始化Telegram监控器
        await self._initialize_telegram_monitor()
        
        # 初始化情绪分析器
        await self.sentiment_analyzer.initialize()
        
        # 初始化市场情绪聚合器
        await self.market_sentiment_aggregator.initialize()
        
        # 初始化社交数据缓存
        await self.social_cache.initialize()
        
        # 初始化内容过滤器
        await self.content_filter.initialize()
        
        self.logger.info("✅ 社交情绪分析组件初始化完成")
    
    async def _initialize_social_apis(self):
        """初始化社交媒体API"""
        # Twitter API配置
        twitter_config = {
            'api_key': 'YourTwitterApiKey',  # 需要配置真实的API密钥
            'api_secret': 'YourTwitterApiSecret',
            'access_token': 'YourTwitterAccessToken',
            'access_token_secret': 'YourTwitterAccessTokenSecret',
            'bearer_token': 'YourTwitterBearerToken',
            'base_url': 'https://api.twitter.com/2'
        }
        
        twitter_api = TwitterAPI(twitter_config)
        self.social_apis['twitter'] = twitter_api
        
        # Reddit API配置
        reddit_config = {
            'client_id': 'YourRedditClientId',
            'client_secret': 'YourRedditClientSecret',
            'username': 'YourRedditUsername',
            'password': 'YourRedditPassword',
            'user_agent': 'DeFiSentimentAnalyzer/1.0',
            'base_url': 'https://oauth.reddit.com'
        }
        
        reddit_api = RedditAPI(reddit_config)
        self.social_apis['reddit'] = reddit_api
        
        self.logger.info(f"✅ 初始化 {len(self.social_apis)} 个社交媒体API")
    
    async def _initialize_telegram_monitor(self):
        """初始化Telegram监控器"""
        telegram_config = {
            'api_id': 'YourTelegramApiId',
            'api_hash': 'YourTelegramApiHash',
            'phone_number': 'YourPhoneNumber',
            'session_name': 'defi_sentiment_session',
            'channels': ['cryptocurrency', 'defi_news', 'trading_signals']
        }
        
        self.telegram_monitor = TelegramMonitor(telegram_config)
        
        self.logger.info("✅ 初始化Telegram监控器")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动社交情绪分析业务逻辑...")
        
        # 连接所有社交媒体API
        for name, api in self.social_apis.items():
            success = await api.connect()
            if success:
                self.logger.info(f"✅ 社交媒体API {name} 连接成功")
            else:
                self.logger.error(f"❌ 社交媒体API {name} 连接失败")
        
        # 连接Telegram监控器
        if self.telegram_monitor:
            success = await self.telegram_monitor.connect()
            if success:
                self.logger.info("✅ Telegram监控器连接成功")
            else:
                self.logger.error("❌ Telegram监控器连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("社交情绪分析主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._data_collection_loop()),
            asyncio.create_task(self._sentiment_analysis_loop()),
            asyncio.create_task(self._market_sentiment_loop()),
            asyncio.create_task(self._influence_tracking_loop()),
            asyncio.create_task(self._bot_detection_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _data_collection_loop(self):
        """数据收集循环"""
        self.logger.info("社交数据收集循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟收集一次数据
                await asyncio.sleep(self.data_collection_interval)
                
                # 收集加密货币相关的内容
                crypto_keywords = ['bitcoin', 'ethereum', 'crypto', 'blockchain', 'defi', 'nft', 'altcoin']
                
                for platform_name, api in self.social_apis.items():
                    try:
                        for keyword in crypto_keywords:
                            # 搜索内容
                            content_list = await api.search_content(keyword, limit=20)
                            
                            # 过滤内容
                            filtered_content = await self.content_filter.filter_content(content_list)
                            
                            # 存储原始内容
                            for content in filtered_content:
                                await self._store_social_content(content)
                            
                            self.logger.info(f"收集社交数据: {platform_name} - {keyword} - {len(filtered_content)} 条内容")
                        
                    except Exception as e:
                        self.logger.error(f"收集 {platform_name} 社交数据失败: {e}")
                
                # 收集Telegram数据
                if self.telegram_monitor and self.telegram_monitor.is_connected:
                    try:
                        telegram_content = await self.telegram_monitor.monitor_channels()
                        
                        for content in telegram_content:
                            await self._store_social_content(content)
                        
                        self.logger.info(f"收集Telegram数据: {len(telegram_content)} 条内容")
                        
                    except Exception as e:
                        self.logger.error(f"收集Telegram数据失败: {e}")
                
            except Exception as e:
                self.logger.error(f"社交数据收集循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _sentiment_analysis_loop(self):
        """情绪分析循环"""
        self.logger.info("情绪分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每3分钟分析一次情绪
                await asyncio.sleep(self.sentiment_analysis_interval)
                
                # 获取未分析的内容
                unanalyzed_content = await self._get_unanalyzed_content(limit=50)
                
                for content in unanalyzed_content:
                    try:
                        # 进行深度情绪分析
                        sentiment_analysis = await self.sentiment_analyzer.analyze_content_sentiment(content)
                        
                        # 存储情绪分析结果
                        await self._store_sentiment_analysis(sentiment_analysis)
                        
                        self.logger.info(f"情绪分析完成: {content.content_id} - {sentiment_analysis.sentiment_type.value}")
                        
                    except Exception as e:
                        self.logger.error(f"分析内容 {content.content_id} 情绪失败: {e}")
                
            except Exception as e:
                self.logger.error(f"情绪分析循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _market_sentiment_loop(self):
        """市场情绪聚合循环"""
        self.logger.info("市场情绪聚合循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10分钟聚合一次市场情绪
                await asyncio.sleep(self.market_sentiment_interval)
                
                # 获取主要加密货币的市场情绪
                major_assets = ['BTC', 'ETH', 'BNB', 'ADA', 'SOL', 'DOT']
                
                for asset in major_assets:
                    try:
                        # 获取相关情绪数据
                        related_content = await self._get_asset_related_content(asset, hours=24)
                        
                        if related_content:
                            # 聚合市场情绪
                            market_sentiment = await self.market_sentiment_aggregator.aggregate_market_sentiment(
                                asset, related_content, timeframe_hours=24
                            )
                            
                            # 存储市场情绪结果
                            await self._store_market_sentiment(market_sentiment)
                            
                            self.logger.info(f"市场情绪聚合完成: {asset} - 整体情绪: {market_sentiment.overall_sentiment:.2f}")
                        
                    except Exception as e:
                        self.logger.error(f"聚合 {asset} 市场情绪失败: {e}")
                
            except Exception as e:
                self.logger.error(f"市场情绪聚合循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _influence_tracking_loop(self):
        """影响力追踪循环"""
        self.logger.info("影响力追踪循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每15分钟追踪一次影响力
                await asyncio.sleep(900)
                
                # 识别高影响力内容
                high_influence_content = await self._get_high_influence_content(limit=20)
                
                for content in high_influence_content:
                    try:
                        # 追踪影响力传播
                        influence_tracking = await self._track_influence_spread(content)
                        
                        # 存储影响力追踪结果
                        await self._store_influence_tracking(influence_tracking)
                        
                        self.logger.info(f"影响力追踪完成: {content.content_id} - 影响力分数: {influence_tracking.get('influence_score', 0):.2f}")
                        
                    except Exception as e:
                        self.logger.error(f"追踪内容 {content.content_id} 影响力失败: {e}")
                
            except Exception as e:
                self.logger.error(f"影响力追踪循环异常: {e}")
                await asyncio.sleep(120)
    
    async def _bot_detection_loop(self):
        """机器人检测循环"""
        self.logger.info("机器人检测循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每20分钟检测一次机器人
                await asyncio.sleep(1200)
                
                # 获取可疑内容
                suspicious_content = await self._get_suspicious_content(limit=30)
                
                for content in suspicious_content:
                    try:
                        # 深度机器人检测
                        bot_analysis = await self._perform_bot_analysis(content)
                        
                        if bot_analysis.get('is_bot', False):
                            self.logger.warning(f"检测到机器人内容: {content.content_id} - 概率: {bot_analysis.get('bot_probability', 0):.2f}")
                            
                            # 标记机器人内容
                            await self._flag_bot_content(content.content_id, bot_analysis)
                        
                    except Exception as e:
                        self.logger.error(f"检测内容 {content.content_id} 机器人失败: {e}")
                
            except Exception as e:
                self.logger.error(f"机器人检测循环异常: {e}")
                await asyncio.sleep(180)
    
    async def _store_social_content(self, content: SocialContent):
        """存储社交内容"""
        try:
            key = f"social_content:{content.platform.value}:{content.content_id}"
            value = json.dumps({
                'content_id': content.content_id,
                'platform': content.platform.value,
                'content_type': content.content_type.value,
                'author': content.author,
                'content': content.content,
                'timestamp': content.timestamp,
                'likes': content.likes,
                'shares': content.shares,
                'comments': content.comments,
                'sentiment_score': content.sentiment_score,
                'sentiment_type': content.sentiment_type.value,
                'entities': content.entities,
                'hashtags': content.hashtags,
                'mentions': content.mentions,
                'language': content.language,
                'location': content.location,
                'metadata': content.metadata
            })
            
            await self.redis.setex(key, self.cache_ttl, value)
            
            # 存储到平台索引
            platform_key = f"platform_content:{content.platform.value}:{content.timestamp}"
            await self.redis.zadd(platform_key, {key: content.timestamp})
            await self.redis.expire(platform_key, self.cache_ttl * 2)
            
        except Exception as e:
            self.logger.error(f"存储社交内容失败: {e}")
    
    async def _store_sentiment_analysis(self, analysis: SentimentAnalysis):
        """存储情绪分析结果"""
        try:
            key = f"sentiment_analysis:{analysis.content_id}:{analysis.timestamp}"
            value = json.dumps({
                'analysis_id': analysis.analysis_id,
                'content_id': analysis.content_id,
                'overall_sentiment': analysis.overall_sentiment,
                'sentiment_type': analysis.sentiment_type.value,
                'confidence': analysis.confidence,
                'emotion_breakdown': analysis.emotion_breakdown,
                'topic_sentiment': analysis.topic_sentiment,
                'temporal_sentiment': analysis.temporal_sentiment,
                'influence_score': analysis.influence_score,
                'bot_probability': analysis.bot_probability,
                'timestamp': analysis.timestamp
            })
            
            await self.redis.setex(key, self.cache_ttl * 2, value)
            
        except Exception as e:
            self.logger.error(f"存储情绪分析结果失败: {e}")
    
    async def _store_market_sentiment(self, market_sentiment: MarketSentiment):
        """存储市场情绪结果"""
        try:
            key = f"market_sentiment:{market_sentiment.asset}:{market_sentiment.timestamp}"
            value = json.dumps({
                'market_sentiment_id': market_sentiment.market_sentiment_id,
                'asset': market_sentiment.asset,
                'overall_sentiment': market_sentiment.overall_sentiment,
                'sentiment_breakdown': market_sentiment.sentiment_breakdown,
                'platform_sentiment': market_sentiment.platform_sentiment,
                'time_series': market_sentiment.time_series,
                'influencing_factors': market_sentiment.influencing_factors,
                'confidence': market_sentiment.confidence,
                'timestamp': market_sentiment.timestamp
            })
            
            await self.redis.setex(key, self.cache_ttl * 3, value)
            
            # 存储到资产索引
            asset_key = f"asset_sentiment:{market_sentiment.asset}"
            await self.redis.zadd(asset_key, {value: market_sentiment.timestamp})
            await self.redis.expire(asset_key, self.cache_ttl * 6)
            
        except Exception as e:
            self.logger.error(f"存储市场情绪结果失败: {e}")
    
    async def _get_unanalyzed_content(self, limit: int) -> List[SocialContent]:
        """获取未分析的内容"""
        # 简化实现，返回模拟数据
        return [
            SocialContent(
                content_id=f"test_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"user_{i}",
                content=f"Bitcoin price analysis {i}: The market looks bullish with strong momentum",
                timestamp=int(time.time() * 1000) - i * 60000,
                likes=np.random.randint(0, 100),
                shares=np.random.randint(0, 50),
                comments=np.random.randint(0, 30),
                sentiment_score=np.random.uniform(-0.5, 0.5),
                sentiment_type=SentimentType.NEUTRAL,
                entities=['BTC', 'Bitcoin'],
                hashtags=['#Bitcoin', '#Crypto'],
                mentions=[],
                language='en',
                location=None,
                metadata={'test': True}
            )
            for i in range(min(limit, 10))
        ]
    
    async def _get_asset_related_content(self, asset: str, hours: int) -> List[SocialContent]:
        """获取与资产相关的内容"""
        # 简化实现，返回模拟数据
        return [
            SocialContent(
                content_id=f"{asset}_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"trader_{i}",
                content=f"{asset} price prediction: Strong bullish momentum expected based on technical analysis",
                timestamp=int(time.time() * 1000) - i * 3600000,  # 每小时一条
                likes=np.random.randint(10, 200),
                shares=np.random.randint(5, 100),
                comments=np.random.randint(2, 50),
                sentiment_score=np.random.uniform(-0.8, 0.8),
                sentiment_type=SentimentType.POSITIVE,
                entities=[asset],
                hashtags=[f"#{asset}", "#Crypto"],
                mentions=[],
                language='en',
                location=None,
                metadata={'asset': asset, 'type': 'price_prediction'}
            )
            for i in range(24)  # 24小时的数据
        ]
    
    async def _get_high_influence_content(self, limit: int) -> List[SocialContent]:
        """获取高影响力内容"""
        # 简化实现
        return [
            SocialContent(
                content_id=f"influential_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"influencer_{i}",
                content="Major cryptocurrency announcement: Institutional adoption accelerating across major financial institutions",
                timestamp=int(time.time() * 1000),
                likes=1000 + i * 100,
                shares=500 + i * 50,
                comments=200 + i * 20,
                sentiment_score=0.8,
                sentiment_type=SentimentType.VERY_POSITIVE,
                entities=['Bitcoin', 'Institutional'],
                hashtags=['#Bitcoin', '#Institutional'],
                mentions=[],
                language='en',
                location=None,
                metadata={'influence_score': 0.9, 'verified': True}
            )
            for i in range(min(limit, 5))
        ]
    
    async def _get_suspicious_content(self, limit: int) -> List[SocialContent]:
        """获取可疑内容"""
        # 简化实现
        return [
            SocialContent(
                content_id=f"suspicious_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"bot_user_{i}",
                content="Buy now! Limited time offer! 1000x guaranteed! #Crypto #Bitcoin #Ethereum",
                timestamp=int(time.time() * 1000),
                likes=0,
                shares=0,
                comments=0,
                sentiment_score=0.9,
                sentiment_type=SentimentType.VERY_POSITIVE,
                entities=[],
                hashtags=['#Crypto', '#Bitcoin', '#Ethereum'],
                mentions=[],
                language='en',
                location=None,
                metadata={'suspicious': True, 'spam_score': 0.8}
            )
            for i in range(min(limit, 5))
        ]
    
    async def _track_influence_spread(self, content: SocialContent) -> Dict[str, Any]:
        """追踪影响力传播"""
        # 简化实现
        return {
            'content_id': content.content_id,
            'influence_score': content.likes * 0.3 + content.shares * 0.5 + content.comments * 0.2,
            'reach': content.likes + content.shares + content.comments,
            'engagement_rate': (content.likes + content.shares + content.comments) / max(content.likes, 1),
            'viral_potential': min(1.0, content.shares / max(content.likes, 1)),
            'timestamp': int(time.time() * 1000)
        }
    
    async def _store_influence_tracking(self, tracking_result: Dict):
        """存储影响力追踪结果"""
        try:
            key = f"influence_tracking:{tracking_result['content_id']}:{tracking_result['timestamp']}"
            await self.redis.setex(key, self.cache_ttl * 2, json.dumps(tracking_result))
            
        except Exception as e:
            self.logger.error(f"存储影响力追踪结果失败: {e}")
    
    async def _perform_bot_analysis(self, content: SocialContent) -> Dict[str, Any]:
        """执行机器人分析"""
        # 简化实现
        bot_probability = 0.7  # 高可疑度
        
        return {
            'content_id': content.content_id,
            'is_bot': bot_probability > 0.6,
            'bot_probability': bot_probability,
            'indicators': ['low_engagement', 'spam_keywords', 'repetitive_content'],
            'confidence': 0.8,
            'timestamp': int(time.time() * 1000)
        }
    
    async def _flag_bot_content(self, content_id: str, bot_analysis: Dict):
        """标记机器人内容"""
        try:
            key = f"bot_flagged:{content_id}"
            await self.redis.setex(key, 86400, json.dumps(bot_analysis))  # 保留24小时
            
            # 发布机器人检测事件
            event_data = {
                'content_id': content_id,
                'bot_probability': bot_analysis.get('bot_probability', 0),
                'timestamp': bot_analysis.get('timestamp', int(time.time() * 1000))
            }
            
            await self.redis.publish("social:bot_detected", json.dumps(event_data))
            
        except Exception as e:
            self.logger.error(f"标记机器人内容失败: {e}")


class ContentFilter:
    """内容过滤器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.spam_keywords = ['buy now', 'limited time', 'guaranteed', '1000x', 'get rich quick']
        self.min_content_length = 10
        self.max_content_length = 1000
    
    async def initialize(self):
        """初始化内容过滤器"""
        self.logger.info("初始化内容过滤器...")
    
    async def filter_content(self, content_list: List[SocialContent]) -> List[SocialContent]:
        """过滤内容"""
        try:
            filtered = []
            
            for content in content_list:
                # 检查内容长度
                if len(content.content) < self.min_content_length:
                    continue
                
                if len(content.content) > self.max_content_length:
                    continue
                
                # 检查垃圾关键词
                content_lower = content.content.lower()
                spam_score = sum(1 for keyword in self.spam_keywords if keyword in content_lower)
                
                if spam_score > 2:  # 包含过多垃圾关键词
                    continue
                
                # 检查机器人概率
                if content.metadata.get('bot_probability', 0) > 0.7:
                    continue
                
                filtered.append(content)
            
            return filtered
            
        except Exception as e:
            self.logger.error(f"过滤内容失败: {e}")
            return content_list


class SocialDataCache:
    """社交数据缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化社交数据缓存"""
        self.logger.info("初始化社交数据缓存...")
    
    async def cache_social_data(self, key: str, data: Dict, ttl: int = 1800) -> bool:
        """缓存社交数据"""
        try:
            value = json.dumps(data)
            await self.redis.setex(key, ttl, value)
            return True
            
        except Exception as e:
            self.logger.error(f"缓存社交数据失败: {e}")
            return False
    
    async def get_cached_social_data(self, key: str) -> Optional[Dict]:
        """获取缓存的社交数据"""
        try:
            cached_data = await self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data.decode())
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存社交数据失败: {e}")
            return None


# 使用示例和测试
async def test_social_sentiment_service():
    """测试社交情绪分析微服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("😊 启动社交情绪分析微服务测试...")
    
    # 创建服务
    service = SocialSentimentService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 社交情绪分析微服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试社交媒体API连接
        print("\n🔗 测试社交媒体API连接...")
        
        for platform_name, api in service.social_apis.items():
            if hasattr(api, 'session') and api.session:
                print(f"✅ {platform_name} API 已连接")
            else:
                print(f"❌ {platform_name} API 未连接")
        
        # 测试情绪分析
        print("\n🧠 测试情绪分析...")
        
        test_content = SocialContent(
            content_id="test_content_1",
            platform=SocialPlatform.TWITTER,
            content_type=ContentType.TWEET,
            author="test_user",
            content="Bitcoin is showing strong bullish momentum! The market looks very positive today.",
            timestamp=int(time.time() * 1000),
            likes=100,
            shares=50,
            comments=25,
            sentiment_score=0.0,  # 待分析
            sentiment_type=SentimentType.NEUTRAL,
            entities=['Bitcoin'],
            hashtags=['#Bitcoin', '#Crypto'],
            mentions=[],
            language='en',
            location=None,
            metadata={'test': True}
        )
        
        sentiment_analysis = await service.sentiment_analyzer.analyze_content_sentiment(test_content)
        
        print(f"情绪分析结果:")
        print(f"  整体情绪: {sentiment_analysis.overall_sentiment:.2f}")
        print(f"  情绪类型: {sentiment_analysis.sentiment_type.value}")
        print(f"  置信度: {sentiment_analysis.confidence:.2f}")
        print(f"  影响力分数: {sentiment_analysis.influence_score:.2f}")
        
        # 测试市场情绪聚合
        print("\n📊 测试市场情绪聚合...")
        
        test_content_list = [
            SocialContent(
                content_id=f"btc_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"trader_{i}",
                content=f"Bitcoin analysis {i}: Market sentiment is {'bullish' if i % 2 == 0 else 'bearish'} based on current trends",
                timestamp=int(time.time() * 1000) - i * 3600000,
                likes=np.random.randint(10, 200),
                shares=np.random.randint(5, 100),
                comments=np.random.randint(2, 50),
                sentiment_score=np.random.uniform(-0.8, 0.8),
                sentiment_type=SentimentType.POSITIVE if i % 2 == 0 else SentimentType.NEGATIVE,
                entities=['Bitcoin', 'BTC'],
                hashtags=['#Bitcoin', '#Crypto'],
                mentions=[],
                language='en',
                location=None,
                metadata={'asset': 'BTC'}
            )
            for i in range(10)
        ]
        
        market_sentiment = await service.market_sentiment_aggregator.aggregate_market_sentiment(
            "BTC", test_content_list, timeframe_hours=24
        )
        
        print(f"BTC市场情绪聚合:")
        print(f"  整体情绪: {market_sentiment.overall_sentiment:.2f}")
        print(f"  置信度: {market_sentiment.confidence:.2f}")
        print(f"  影响因素: {market_sentiment.influencing_factors}")
        
        # 测试内容过滤
        print("\n🔍 测试内容过滤...")
        
        test_content_list = [
            SocialContent(
                content_id=f"spam_content_{i}",
                platform=SocialPlatform.TWITTER,
                content_type=ContentType.TWEET,
                author=f"spam_user_{i}",
                content="Buy now! 1000x guaranteed! Limited time offer! Get rich quick! #Crypto #Bitcoin",
                timestamp=int(time.time() * 1000),
                likes=0,
                shares=0,
                comments=0,
                sentiment_score=0.9,
                sentiment_type=SentimentType.VERY_POSITIVE,
                entities=[],
                hashtags=['#Crypto', '#Bitcoin'],
                mentions=[],
                language='en',
                location=None,
                metadata={'spam_score': 0.8}
            )
            for i in range(5)
        ]
        
        filtered_content = await service.content_filter.filter_content(test_content_list)
        print(f"过滤前数量: {len(test_content_list)}")
        print(f"过滤后数量: {len(filtered_content)}")
        
        # 测试社交数据缓存
        print("\n💾 测试社交数据缓存...")
        
        cache_success = await service.social_cache.cache_social_data(
            "test:social:data", 
            {'test': 'data', 'timestamp': int(time.time() * 1000)}
        )
        if cache_success:
            print("✅ 社交数据缓存成功")
        
        cached_data = await service.social_cache.get_cached_social_data("test:social:data")
        if cached_data:
            print(f"✅ 获取缓存数据成功")
        
        # 运行更多时间让后台任务工作
        await asyncio.sleep(20)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        api_count = len(service.social_apis)
        
        print(f"社交媒体API数量: {api_count}")
        print(f"Telegram监控器状态: {'已连接' if service.telegram_monitor and service.telegram_monitor.is_connected else '未连接'}")
        print(f"情绪分析完成: {'是' if sentiment_analysis else '否'}")
        print(f"市场情绪聚合完成: {'是' if market_sentiment else '否'}")
        
        print("\n🛑 停止社交情绪分析微服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 社交情绪分析微服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_social_sentiment_service())