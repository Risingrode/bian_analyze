"""
情绪分析微服务
分析社交媒体、新闻和论坛数据，提取市场情绪指标
"""

import asyncio
import aiohttp
import json
import logging
import time
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import redis.asyncio as redis
import numpy as np
from collections import defaultdict, deque
import re
from textblob import TextBlob
from transformers import pipeline, AutoTokenizer, AutoModelForSequenceClassification
import torch
from abc import ABC, abstractmethod

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class SentimentSource(Enum):
    """情绪数据来源"""
    TWITTER = "twitter"
    REDDIT = "reddit"
    NEWS = "news"
    TELEGRAM = "telegram"
    FORUMS = "forums"
    YOUTUBE = "youtube"


class SentimentType(Enum):
    """情绪类型"""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    BULLISH = "bullish"
    BEARISH = "bearish"


@dataclass
class SentimentData:
    """情绪数据结构"""
    source: str
    content: str
    author: str
    timestamp: int
    symbols: List[str]
    sentiment_score: float
    sentiment_type: SentimentType
    confidence: float
    metadata: Dict[str, Any]


@dataclass
class SentimentResult:
    """情绪分析结果"""
    symbol: str
    overall_sentiment: float
    sentiment_breakdown: Dict[str, float]
    volume_score: float
    trend_score: float
    confidence: float
    sources: List[str]
    timestamp: int
    historical_data: List[Dict]


class SentimentExtractor(ABC):
    """情绪提取器抽象基类"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"sentiment_extractor_{name}")
    
    @abstractmethod
    async def extract_sentiment(self, text: str, context: Optional[Dict] = None) -> Tuple[float, SentimentType, float]:
        """提取文本情绪"""
        pass
    
    @abstractmethod
    async def extract_symbols(self, text: str) -> List[str]:
        """提取相关币种符号"""
        pass


class TextBlobSentimentExtractor(SentimentExtractor):
    """基于TextBlob的情绪提取器"""
    
    def __init__(self):
        super().__init__("textblob")
        # 币种符号映射
        self.symbol_mapping = {
            'bitcoin': 'BTC',
            'btc': 'BTC',
            'ethereum': 'ETH',
            'eth': 'ETH',
            'binance': 'BNB',
            'bnb': 'BNB',
            'cardano': 'ADA',
            'ada': 'ADA',
            'polkadot': 'DOT',
            'dot': 'DOT',
            'dogecoin': 'DOGE',
            'doge': 'DOGE',
            'ripple': 'XRP',
            'xrp': 'XRP',
            'litecoin': 'LTC',
            'ltc': 'LTC',
            'solana': 'SOL',
            'sol': 'SOL'
        }
    
    async def extract_sentiment(self, text: str, context: Optional[Dict] = None) -> Tuple[float, SentimentType, float]:
        """使用TextBlob提取情绪"""
        try:
            # 创建TextBlob对象
            blob = TextBlob(text)
            
            # 获取极性和主观性
            polarity = blob.sentiment.polarity  # -1到1
            subjectivity = blob.sentiment.subjectivity  # 0到1
            
            # 转换为我们的情绪分数（-1到1）
            sentiment_score = polarity
            
            # 确定情绪类型
            if sentiment_score > 0.1:
                sentiment_type = SentimentType.POSITIVE
            elif sentiment_score < -0.1:
                sentiment_type = SentimentType.NEGATIVE
            else:
                sentiment_type = SentimentType.NEUTRAL
            
            # 置信度基于主观性（越主观，置信度越低）
            confidence = 1.0 - subjectivity
            
            return sentiment_score, sentiment_type, confidence
            
        except Exception as e:
            self.logger.error(f"TextBlob情绪提取失败: {e}")
            return 0.0, SentimentType.NEUTRAL, 0.0
    
    async def extract_symbols(self, text: str) -> List[str]:
        """提取相关币种符号"""
        try:
            text_lower = text.lower()
            found_symbols = []
            
            # 查找币种关键词
            for keyword, symbol in self.symbol_mapping.items():
                if keyword in text_lower and symbol not in found_symbols:
                    found_symbols.append(symbol)
            
            return found_symbols
            
        except Exception as e:
            self.logger.error(f"符号提取失败: {e}")
            return []


class TransformersSentimentExtractor(SentimentExtractor):
    """基于Transformers的情绪提取器"""
    
    def __init__(self, model_name: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"):
        super().__init__("transformers")
        self.model_name = model_name
        
        # 初始化模型和分词器
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_name)
            self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
            self.sentiment_pipeline = pipeline(
                "sentiment-analysis",
                model=self.model,
                tokenizer=self.tokenizer,
                return_all_scores=True
            )
            
            self.logger.info(f"✅ 成功加载Transformers模型: {model_name}")
            
        except Exception as e:
            self.logger.error(f"加载Transformers模型失败: {e}，降级到TextBlob")
            # 降级到TextBlob
            self.fallback_extractor = TextBlobSentimentExtractor()
            self.sentiment_pipeline = None
        
        # 币种符号映射
        self.symbol_mapping = {
            'bitcoin': 'BTC',
            'btc': 'BTC',
            'ethereum': 'ETH',
            'eth': 'ETH',
            'binance': 'BNB',
            'bnb': 'BNB',
            'cardano': 'ADA',
            'ada': 'ADA',
            'polkadot': 'DOT',
            'dot': 'DOT',
            'dogecoin': 'DOGE',
            'doge': 'DOGE',
            'ripple': 'XRP',
            'xrp': 'XRP',
            'litecoin': 'LTC',
            'ltc': 'LTC',
            'solana': 'SOL',
            'sol': 'SOL'
        }
    
    async def extract_sentiment(self, text: str, context: Optional[Dict] = None) -> Tuple[float, SentimentType, float]:
        """使用Transformers模型提取情绪"""
        if self.sentiment_pipeline is None:
            # 使用降级方案
            return await self.fallback_extractor.extract_sentiment(text, context)
        
        try:
            # 使用模型进行情绪分析
            results = self.sentiment_pipeline(text[:512])  # 限制文本长度
            
            # 解析结果
            scores = results[0]
            
            # 计算加权情绪分数
            sentiment_score = 0.0
            total_weight = 0.0
            
            for score in scores:
                label = score['label'].lower()
                confidence = score['score']
                
                if 'positive' in label:
                    weight = confidence * 1.0
                elif 'negative' in label:
                    weight = confidence * -1.0
                else:  # neutral
                    weight = 0.0
                
                sentiment_score += weight
                total_weight += confidence
            
            # 归一化到-1到1
            if total_weight > 0:
                sentiment_score = sentiment_score / total_weight
            
            # 确定情绪类型
            if sentiment_score > 0.1:
                sentiment_type = SentimentType.POSITIVE
            elif sentiment_score < -0.1:
                sentiment_type = SentimentType.NEGATIVE
            else:
                sentiment_type = SentimentType.NEUTRAL
            
            # 置信度基于最大分数
            confidence = max(score['score'] for score in scores)
            
            return sentiment_score, sentiment_type, confidence
            
        except Exception as e:
            self.logger.error(f"Transformers情绪提取失败: {e}")
            # 使用降级方案
            if hasattr(self, 'fallback_extractor'):
                return await self.fallback_extractor.extract_sentiment(text, context)
            else:
                return 0.0, SentimentType.NEUTRAL, 0.0
    
    async def extract_symbols(self, text: str) -> List[str]:
        """提取相关币种符号"""
        try:
            text_lower = text.lower()
            found_symbols = []
            
            # 查找币种关键词
            for keyword, symbol in self.symbol_mapping.items():
                if keyword in text_lower and symbol not in found_symbols:
                    found_symbols.append(symbol)
            
            return found_symbols
            
        except Exception as e:
            self.logger.error(f"符号提取失败: {e}")
            return []


class CryptoSpecificSentimentExtractor(SentimentExtractor):
    """加密货币特定的情绪提取器"""
    
    def __init__(self):
        super().__init__("crypto_specific")
        
        # 加密特定术语的情绪权重
        self.crypto_sentiment_terms = {
            'bullish': 0.8,
            'bearish': -0.8,
            'moon': 0.9,
            'pump': 0.7,
            'dump': -0.7,
            'hodl': 0.5,
            'diamond hands': 0.6,
            'paper hands': -0.6,
            'buy the dip': 0.7,
            'fomo': 0.3,
            'fud': -0.8,
            'shill': -0.4,
            'whale': 0.2,
            'bag holder': -0.5,
            'rug pull': -0.9,
            'to the moon': 0.9,
            'lambo': 0.6,
            'when lambo': 0.4,
            'diamond hands': 0.7,
            'weak hands': -0.6,
            'panic sell': -0.8,
            'greed': 0.3,
            'fear': -0.6
        }
        
        # 币种符号映射
        self.symbol_mapping = {
            'bitcoin': 'BTC',
            'btc': 'BTC',
            'ethereum': 'ETH',
            'eth': 'ETH',
            'binance': 'BNB',
            'bnb': 'BNB',
            'cardano': 'ADA',
            'ada': 'ADA',
            'polkadot': 'DOT',
            'dot': 'DOT',
            'dogecoin': 'DOGE',
            'doge': 'DOGE',
            'ripple': 'XRP',
            'xrp': 'XRP',
            'litecoin': 'LTC',
            'ltc': 'LTC',
            'solana': 'SOL',
            'sol': 'SOL'
        }
    
    async def extract_sentiment(self, text: str, context: Optional[Dict] = None) -> Tuple[float, SentimentType, float]:
        """提取加密货币特定的情绪"""
        try:
            text_lower = text.lower()
            
            # 基础情绪分数
            base_score = 0.0
            term_count = 0
            total_weight = 0.0
            
            # 查找加密特定术语
            for term, weight in self.crypto_sentiment_terms.items():
                if term in text_lower:
                    base_score += weight
                    term_count += 1
                    total_weight += abs(weight)
            
            # 如果没有找到加密术语，使用基础情绪分析
            if term_count == 0:
                blob = TextBlob(text)
                base_score = blob.sentiment.polarity
                total_weight = 1.0
                term_count = 1
            else:
                # 归一化分数
                if total_weight > 0:
                    base_score = base_score / total_weight
            
            # 确定情绪类型
            if base_score > 0.2:
                sentiment_type = SentimentType.BULLISH
            elif base_score < -0.2:
                sentiment_type = SentimentType.BEARISH
            elif base_score > 0.05:
                sentiment_type = SentimentType.POSITIVE
            elif base_score < -0.05:
                sentiment_type = SentimentType.NEGATIVE
            else:
                sentiment_type = SentimentType.NEUTRAL
            
            # 置信度基于找到术语的数量和权重
            confidence = min(term_count / 5 + total_weight / 3, 1.0)
            
            return base_score, sentiment_type, confidence
            
        except Exception as e:
            self.logger.error(f"加密特定情绪提取失败: {e}")
            return 0.0, SentimentType.NEUTRAL, 0.0
    
    async def extract_symbols(self, text: str) -> List[str]:
        """提取相关币种符号"""
        try:
            text_lower = text.lower()
            found_symbols = []
            
            # 查找币种关键词
            for keyword, symbol in self.symbol_mapping.items():
                if keyword in text_lower and symbol not in found_symbols:
                    found_symbols.append(symbol)
            
            return found_symbols
            
        except Exception as e:
            self.logger.error(f"符号提取失败: {e}")
            return []


class DataSourceCollector(ABC):
    """数据源收集器抽象基类"""
    
    def __init__(self, source_type: SentimentSource, config: Dict[str, Any]):
        self.source_type = source_type
        self.config = config
        self.logger = logging.getLogger(f"collector_{source_type.value}")
        self.is_connected = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """连接到数据源"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    async def collect_data(self, symbols: List[str], hours_back: int = 24) -> List[Dict[str, Any]]:
        """收集数据"""
        pass


class TwitterDataCollector(DataSourceCollector):
    """Twitter数据收集器"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(SentimentSource.TWITTER, config)
        self.api_key = config.get('api_key')
        self.api_secret = config.get('api_secret')
        self.access_token = config.get('access_token')
        self.access_token_secret = config.get('access_token_secret')
        self.bearer_token = config.get('bearer_token')
        self.session = None
    
    async def connect(self) -> bool:
        """连接到Twitter API"""
        try:
            self.session = aiohttp.ClientSession(
                headers={
                    'Authorization': f'Bearer {self.bearer_token}',
                    'Content-Type': 'application/json'
                },
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 测试连接
            async with self.session.get("https://api.twitter.com/2/users/me") as response:
                if response.status == 200:
                    self.is_connected = True
                    self.logger.info("✅ Twitter API连接成功")
                    return True
                else:
                    self.logger.error(f"Twitter API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"Twitter连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.is_connected = False
            self.logger.info("✅ Twitter API断开连接")
    
    async def collect_data(self, symbols: List[str], hours_back: int = 24) -> List[Dict[str, Any]]:
        """收集Twitter数据"""
        if not self.is_connected:
            return []
        
        try:
            # 构建查询（简化版本，实际应该使用Twitter API v2）
            query_terms = []
            for symbol in symbols:
                query_terms.extend([
                    f"${symbol}",
                    f"#{symbol}",
                    symbol.lower()
                ])
            
            query = " OR ".join(query_terms[:10])  # 限制查询词数量
            
            # 模拟Twitter API调用
            mock_tweets = self._generate_mock_tweets(symbols, hours_back)
            
            processed_tweets = []
            for tweet in mock_tweets:
                processed_tweet = {
                    'id': tweet['id'],
                    'text': tweet['text'],
                    'author': tweet['author'],
                    'timestamp': tweet['timestamp'],
                    'likes': tweet.get('likes', 0),
                    'retweets': tweet.get('retweets', 0),
                    'source': 'twitter'
                }
                processed_tweets.append(processed_tweet)
            
            self.logger.info(f"收集到 {len(processed_tweets)} 条Twitter数据")
            return processed_tweets
            
        except Exception as e:
            self.logger.error(f"Twitter数据收集失败: {e}")
            return []
    
    def _generate_mock_tweets(self, symbols: List[str], hours_back: int) -> List[Dict[str, Any]]:
        """生成模拟推文数据"""
        mock_tweets = []
        base_time = int(time.time() * 1000)
        
        templates = [
            "{symbol} is going to the moon! 🚀",
            "Just bought more {symbol}, feeling bullish!",
            "{symbol} price looking good today",
            "Worried about {symbol} dump incoming",
            "{symbol} holding strong, diamond hands 💎",
            "Thinking of selling my {symbol} bags",
            "{symbol} technical analysis looks promising",
            "{symbol} might be overvalued right now",
            "HODL {symbol} forever!",
            "{symbol} community is amazing!"
        ]
        
        for symbol in symbols:
            for i in range(20):  # 每个币种20条推文
                template = np.random.choice(templates)
                text = template.format(symbol=symbol)
                
                # 添加一些随机性到情绪
                if np.random.random() > 0.3:
                    # 70%概率保持模板原意
                    pass
                else:
                    # 30%概率反转情绪
                    if "bullish" in text or "moon" in text:
                        text = text.replace("bullish", "bearish").replace("moon", "dump")
                    elif "worried" in text or "selling" in text:
                        text = text.replace("worried", "excited").replace("selling", "buying")
                
                tweet = {
                    'id': f"tweet_{symbol}_{i}",
                    'text': text,
                    'author': f"user_{np.random.randint(1000, 9999)}",
                    'timestamp': base_time - i * 3600 * 1000,  # 每小时一条
                    'likes': np.random.randint(0, 100),
                    'retweets': np.random.randint(0, 50)
                }
                mock_tweets.append(tweet)
        
        return mock_tweets


class RedditDataCollector(DataSourceCollector):
    """Reddit数据收集器"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(SentimentSource.REDDIT, config)
        self.client_id = config.get('client_id')
        self.client_secret = config.get('client_secret')
        self.user_agent = config.get('user_agent', 'CryptoSentimentAnalyzer/1.0')
        self.session = None
    
    async def connect(self) -> bool:
        """连接到Reddit API"""
        try:
            self.session = aiohttp.ClientSession(
                headers={'User-Agent': self.user_agent},
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 模拟连接测试
            self.is_connected = True
            self.logger.info("✅ Reddit API连接成功")
            return True
            
        except Exception as e:
            self.logger.error(f"Reddit连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.is_connected = False
            self.logger.info("✅ Reddit API断开连接")
    
    async def collect_data(self, symbols: List[str], hours_back: int = 24) -> List[Dict[str, Any]]:
        """收集Reddit数据"""
        if not self.is_connected:
            return []
        
        try:
            # 模拟Reddit数据收集
            mock_posts = self._generate_mock_reddit_posts(symbols, hours_back)
            
            processed_posts = []
            for post in mock_posts:
                processed_post = {
                    'id': post['id'],
                    'title': post['title'],
                    'text': post['text'],
                    'author': post['author'],
                    'timestamp': post['timestamp'],
                    'upvotes': post.get('upvotes', 0),
                    'comments': post.get('comments', 0),
                    'subreddit': post.get('subreddit', 'cryptocurrency'),
                    'source': 'reddit'
                }
                processed_posts.append(processed_post)
            
            self.logger.info(f"收集到 {len(processed_posts)} 条Reddit数据")
            return processed_posts
            
        except Exception as e:
            self.logger.error(f"Reddit数据收集失败: {e}")
            return []
    
    def _generate_mock_reddit_posts(self, symbols: List[str], hours_back: int) -> List[Dict[str, Any]]:
        """生成模拟Reddit帖子数据"""
        mock_posts = []
        base_time = int(time.time() * 1000)
        
        subreddits = ['Bitcoin', 'CryptoCurrency', 'CryptoMarkets', 'AltCoin']
        
        for symbol in symbols:
            for i in range(10):  # 每个币种10个帖子
                subreddit = np.random.choice(subreddits)
                
                # 生成帖子标题和内容
                if np.random.random() > 0.5:
                    title = f"Why {symbol} is the future of finance"
                    text = f"I've been holding {symbol} for years and I believe it's going to revolutionize the financial system. The technology is solid and the community is amazing."
                else:
                    title = f"Concerns about {symbol} recent performance"
                    text = f"I've noticed some concerning trends with {symbol} lately. The price volatility is high and I'm not sure about the long-term prospects."
                
                post = {
                    'id': f"reddit_{symbol}_{i}",
                    'title': title,
                    'text': text,
                    'author': f"redditor_{np.random.randint(1000, 9999)}",
                    'timestamp': base_time - i * 3600 * 1000 * 2,  # 每2小时一个帖子
                    'upvotes': np.random.randint(0, 500),
                    'comments': np.random.randint(0, 100),
                    'subreddit': subreddit
                }
                mock_posts.append(post)
        
        return mock_posts


class NewsDataCollector(DataSourceCollector):
    """新闻数据收集器"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(SentimentSource.NEWS, config)
        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://newsapi.org/v2')
        self.session = None
    
    async def connect(self) -> bool:
        """连接到新闻API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            self.is_connected = True
            self.logger.info("✅ 新闻API连接成功")
            return True
            
        except Exception as e:
            self.logger.error(f"新闻API连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.is_connected = False
            self.logger.info("✅ 新闻API断开连接")
    
    async def collect_data(self, symbols: List[str], hours_back: int = 24) -> List[Dict[str, Any]]:
        """收集新闻数据"""
        if not self.is_connected:
            return []
        
        try:
            # 模拟新闻数据收集
            mock_articles = self._generate_mock_news(symbols, hours_back)
            
            processed_articles = []
            for article in mock_articles:
                processed_article = {
                    'id': article['id'],
                    'title': article['title'],
                    'content': article['content'],
                    'author': article.get('author', 'Unknown'),
                    'timestamp': article['timestamp'],
                    'source': article.get('source', 'Unknown'),
                    'url': article.get('url', ''),
                    'category': article.get('category', 'general')
                }
                processed_articles.append(processed_article)
            
            self.logger.info(f"收集到 {len(processed_articles)} 条新闻数据")
            return processed_articles
            
        except Exception as e:
            self.logger.error(f"新闻数据收集失败: {e}")
            return []
    
    def _generate_mock_news(self, symbols: List[str], hours_back: int) -> List[Dict[str, Any]]:
        """生成模拟新闻数据"""
        mock_articles = []
        base_time = int(time.time() * 1000)
        
        news_templates = [
            {
                "title": "{symbol} Reaches New All-Time High Amid Institutional Adoption",
                "content": "{symbol} has surged to a new all-time high as major institutions continue to adopt cryptocurrency. Analysts predict further growth based on technical indicators and market sentiment."
            },
            {
                "title": "Regulatory Concerns Impact {symbol} Price Movement",
                "content": "Recent regulatory announcements have created uncertainty in the {symbol} market. Price volatility has increased as investors react to potential policy changes."
            },
            {
                "title": "Technical Analysis: {symbol} Shows Bullish Pattern",
                "content": "Chart analysis reveals a bullish pattern for {symbol}, with key resistance levels being tested. Trading volume has increased significantly in recent sessions."
            },
            {
                "title": "Market Correction Affects {symbol} and Other Cryptocurrencies",
                "content": "A broader market correction has impacted {symbol} along with other major cryptocurrencies. Market analysts suggest this could be a temporary pullback before the next leg up."
            }
        ]
        
        for symbol in symbols:
            for i, template in enumerate(news_templates):
                title = template["title"].format(symbol=symbol)
                content = template["content"].format(symbol=symbol)
                
                article = {
                    'id': f"news_{symbol}_{i}",
                    'title': title,
                    'content': content,
                    'author': f"CryptoNews_{np.random.randint(100, 999)}",
                    'timestamp': base_time - i * 6 * 3600 * 1000,  # 每6小时一篇文章
                    'source': f"CryptoNews{np.random.randint(1, 5)}",
                    'url': f"https://cryptonews{np.random.randint(1, 5)}.com/article/{i}",
                    'category': 'cryptocurrency'
                }
                mock_articles.append(article)
        
        return mock_articles


class SentimentAggregator:
    """情绪聚合器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.sentiment_history = defaultdict(lambda: defaultdict(list))
        self.aggregation_windows = {
            '1h': 3600 * 1000,
            '4h': 4 * 3600 * 1000,
            '24h': 24 * 3600 * 1000
        }
    
    async def aggregate_sentiment(self, sentiment_data_list: List[SentimentData], 
                                window: str = '1h') -> Dict[str, SentimentResult]:
        """聚合情绪数据"""
        try:
            window_ms = self.aggregation_windows.get(window, 3600 * 1000)
            current_time = int(time.time() * 1000)
            start_time = current_time - window_ms
            
            # 按币种分组
            symbol_groups = defaultdict(list)
            
            for data in sentiment_data_list:
                if data.timestamp >= start_time:
                    for symbol in data.symbols:
                        symbol_groups[symbol].append(data)
            
            results = {}
            
            for symbol, data_list in symbol_groups.items():
                if data_list:
                    result = await self._calculate_symbol_sentiment(symbol, data_list, window)
                    results[symbol] = result
            
            return results
            
        except Exception as e:
            self.logger.error(f"情绪聚合失败: {e}")
            return {}
    
    async def _calculate_symbol_sentiment(self, symbol: str, data_list: List[SentimentData], 
                                        window: str) -> SentimentResult:
        """计算单个币种的情绪"""
        try:
            if not data_list:
                return SentimentResult(
                    symbol=symbol,
                    overall_sentiment=0.0,
                    sentiment_breakdown={'positive': 0.0, 'negative': 0.0, 'neutral': 0.0},
                    volume_score=0.0,
                    trend_score=0.0,
                    confidence=0.0,
                    sources=[],
                    timestamp=int(time.time() * 1000),
                    historical_data=[]
                )
            
            # 计算加权情绪分数
            total_weight = 0.0
            weighted_sentiment = 0.0
            
            sentiment_counts = defaultdict(int)
            sources = set()
            
            # 权重因子
            weights = {
                'recency': 0.3,      # 时间权重
                'confidence': 0.4,    # 置信度权重
                'engagement': 0.2,    # 参与度权重
                'source': 0.1         # 来源权重
            }
            
            current_time = int(time.time() * 1000)
            
            for data in data_list:
                # 时间权重（越新权重越高）
                age_hours = (current_time - data.timestamp) / (3600 * 1000)
                recency_weight = max(0.1, 1.0 - (age_hours / 24))  # 24小时内线性衰减
                
                # 参与度权重（基于点赞、转发等）
                engagement_score = self._calculate_engagement_score(data)
                engagement_weight = min(engagement_score / 100, 2.0)  # 归一化到0-2
                
                # 来源权重
                source_weight = self._get_source_weight(data.source)
                
                # 综合权重
                total_weight = (
                    weights['recency'] * recency_weight +
                    weights['confidence'] * data.confidence +
                    weights['engagement'] * engagement_weight +
                    weights['source'] * source_weight
                )
                
                weighted_sentiment += data.sentiment_score * total_weight
                total_weight += total_weight
                
                # 统计情绪类型
                sentiment_counts[data.sentiment_type.value] += 1
                sources.add(data.source)
            
            # 计算最终情绪分数
            overall_sentiment = weighted_sentiment / total_weight if total_weight > 0 else 0.0
            
            # 计算情绪分布
            total_count = len(data_list)
            sentiment_breakdown = {
                'positive': sentiment_counts.get('positive', 0) / total_count,
                'negative': sentiment_counts.get('negative', 0) / total_count,
                'neutral': sentiment_counts.get('neutral', 0) / total_count,
                'bullish': sentiment_counts.get('bullish', 0) / total_count,
                'bearish': sentiment_counts.get('bearish', 0) / total_count
            }
            
            # 计算交易量分数
            volume_score = min(len(data_list) / 100, 1.0)  # 归一化到0-1
            
            # 计算趋势分数（基于时间序列分析）
            trend_score = await self._calculate_trend_score(symbol, data_list)
            
            # 总体置信度
            avg_confidence = np.mean([data.confidence for data in data_list]) if data_list else 0.0
            
            # 创建历史数据
            historical_data = [
                {
                    'timestamp': data.timestamp,
                    'sentiment_score': data.sentiment_score,
                    'sentiment_type': data.sentiment_type.value,
                    'confidence': data.confidence,
                    'source': data.source
                }
                for data in data_list
            ]
            
            return SentimentResult(
                symbol=symbol,
                overall_sentiment=overall_sentiment,
                sentiment_breakdown=sentiment_breakdown,
                volume_score=volume_score,
                trend_score=trend_score,
                confidence=avg_confidence,
                sources=list(sources),
                timestamp=int(time.time() * 1000),
                historical_data=historical_data
            )
            
        except Exception as e:
            self.logger.error(f"计算币种情绪失败: {e}")
            return SentimentResult(
                symbol=symbol,
                overall_sentiment=0.0,
                sentiment_breakdown={'positive': 0.0, 'negative': 0.0, 'neutral': 0.0},
                volume_score=0.0,
                trend_score=0.0,
                confidence=0.0,
                sources=[],
                timestamp=int(time.time() * 1000),
                historical_data=[]
            )
    
    def _calculate_engagement_score(self, data: SentimentData) -> float:
        """计算参与度分数"""
        engagement_metrics = data.metadata.get('engagement', {})
        
        likes = engagement_metrics.get('likes', 0)
        retweets = engagement_metrics.get('retweets', 0)
        comments = engagement_metrics.get('comments', 0)
        upvotes = engagement_metrics.get('upvotes', 0)
        
        # 简单的参与度计算
        engagement_score = likes + retweets * 2 + comments * 3 + upvotes
        
        return engagement_score
    
    def _get_source_weight(self, source: str) -> float:
        """获取数据源权重"""
        source_weights = {
            'twitter': 1.0,
            'reddit': 1.2,
            'news': 1.5,
            'telegram': 0.8,
            'forums': 0.9,
            'youtube': 1.1
        }
        
        return source_weights.get(source, 1.0)
    
    async def _calculate_trend_score(self, symbol: str, data_list: List[SentimentData]) -> float:
        """计算趋势分数"""
        try:
            if len(data_list) < 10:
                return 0.5  # 中性趋势
            
            # 按时间排序
            sorted_data = sorted(data_list, key=lambda x: x.timestamp)
            
            # 计算简单趋势（最近vs早期）
            recent_data = sorted_data[-10:]
            early_data = sorted_data[:10]
            
            recent_avg = np.mean([d.sentiment_score for d in recent_data])
            early_avg = np.mean([d.sentiment_score for d in early_data])
            
            # 趋势分数（-1到1）
            trend_score = (recent_avg - early_avg) / 2.0
            
            # 限制在-1到1之间
            return max(-1.0, min(1.0, trend_score))
            
        except Exception as e:
            self.logger.error(f"计算趋势分数失败: {e}")
            return 0.5


class SentimentAnalysisService(BaseMicroservice):
    """情绪分析微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="sentiment-analysis",
            service_id=f"sentiment-analysis-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8085,
            version="2.0.0",
            description="情绪分析服务 - 社交媒体、新闻和论坛情绪分析",
            dependencies=["redis"],
            tags={
                "type": "sentiment_analysis",
                "sources": "twitter,reddit,news,telegram,forums",
                "models": "textblob,transformers,crypto_specific",
                "features": "real_time,multi_source,crypto_focused"
            }
        )
        
        super().__init__(config)
        
        # 情绪提取器
        self.sentiment_extractors: Dict[str, SentimentExtractor] = {}
        
        # 数据收集器
        self.data_collectors: Dict[str, DataSourceCollector] = {}
        
        # 情绪聚合器
        self.sentiment_aggregator = SentimentAggregator()
        
        # 情绪缓存
        self.sentiment_cache = SentimentCache(self.redis_client)
        
        # 趋势分析
        self.trend_analyzer = SentimentTrendAnalyzer()
        
        # 情绪预测
        self.sentiment_predictor = SentimentPredictor()
        
        # 配置参数
        self.collection_interval = 300  # 5分钟
        self.analysis_window = '1h'     # 1小时分析窗口
        self.prediction_horizon = '4h'  # 4小时预测范围
    
    async def _initialize_components(self):
        """初始化情绪分析组件"""
        self.logger.info("初始化情绪分析组件...")
        
        # 初始化情绪提取器
        await self._initialize_sentiment_extractors()
        
        # 初始化数据收集器
        await self._initialize_data_collectors()
        
        # 初始化情绪聚合器
        await self.sentiment_aggregator.initialize()
        
        # 初始化情绪缓存
        await self.sentiment_cache.initialize()
        
        # 初始化趋势分析
        await self.trend_analyzer.initialize()
        
        # 初始化情绪预测
        await self.sentiment_predictor.initialize()
        
        self.logger.info("✅ 情绪分析组件初始化完成")
    
    async def _initialize_sentiment_extractors(self):
        """初始化情绪提取器"""
        # TextBlob提取器
        textblob_extractor = TextBlobSentimentExtractor()
        self.sentiment_extractors['textblob'] = textblob_extractor
        
        # Transformers提取器
        transformers_extractor = TransformersSentimentExtractor()
        self.sentiment_extractors['transformers'] = transformers_extractor
        
        # 加密特定提取器
        crypto_extractor = CryptoSpecificSentimentExtractor()
        self.sentiment_extractors['crypto_specific'] = crypto_extractor
        
        self.logger.info(f"✅ 初始化 {len(self.sentiment_extractors)} 个情绪提取器")
    
    async def _initialize_data_collectors(self):
        """初始化数据收集器"""
        # Twitter收集器
        twitter_config = {
            'api_key': 'mock_twitter_key',
            'api_secret': 'mock_twitter_secret',
            'access_token': 'mock_access_token',
            'access_token_secret': 'mock_access_secret',
            'bearer_token': 'mock_bearer_token',
            'max_concurrent_requests': 50
        }
        
        twitter_collector = TwitterDataCollector(twitter_config)
        self.data_collectors['twitter'] = twitter_collector
        
        # Reddit收集器
        reddit_config = {
            'client_id': 'mock_reddit_client',
            'client_secret': 'mock_reddit_secret',
            'user_agent': 'CryptoSentimentAnalyzer/2.0'
        }
        
        reddit_collector = RedditDataCollector(reddit_config)
        self.data_collectors['reddit'] = reddit_collector
        
        # 新闻收集器
        news_config = {
            'api_key': 'mock_news_key',
            'base_url': 'https://newsapi.org/v2'
        }
        
        news_collector = NewsDataCollector(news_config)
        self.data_collectors['news'] = news_collector
        
        self.logger.info(f"✅ 初始化 {len(self.data_collectors)} 个数据收集器")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动情绪分析业务逻辑...")
        
        # 连接所有数据收集器
        for name, collector in self.data_collectors.items():
            success = await collector.connect()
            if success:
                self.logger.info(f"✅ 数据收集器 {name} 连接成功")
            else:
                self.logger.error(f"❌ 数据收集器 {name} 连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("情绪分析主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._data_collection_loop()),
            asyncio.create_task(self._sentiment_processing_loop()),
            asyncio.create_task(self._sentiment_aggregation_loop()),
            asyncio.create_task(self._trend_analysis_loop()),
            asyncio.create_task(self._sentiment_prediction_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _data_collection_loop(self):
        """数据收集循环"""
        self.logger.info("数据收集循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟收集一次数据
                await asyncio.sleep(self.collection_interval)
                
                # 主要币种列表
                major_symbols = ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'DOGE', 'XRP', 'SOL']
                
                # 从各个数据源收集数据
                all_sentiment_data = []
                
                for source_name, collector in self.data_collectors.items():
                    if collector.is_connected:
                        try:
                            raw_data = await collector.collect_data(major_symbols, hours_back=2)
                            
                            # 处理原始数据
                            processed_data = await self._process_raw_data(source_name, raw_data)
                            all_sentiment_data.extend(processed_data)
                            
                            self.logger.info(f"从 {source_name} 收集到 {len(processed_data)} 条情绪数据")
                            
                        except Exception as e:
                            self.logger.error(f"处理 {source_name} 数据失败: {e}")
                
                # 存储收集的情绪数据
                if all_sentiment_data:
                    await self._store_sentiment_data(all_sentiment_data)
                    
                    self.logger.info(f"总计收集到 {len(all_sentiment_data)} 条情绪数据")
                
            except Exception as e:
                self.logger.error(f"数据收集循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _sentiment_processing_loop(self):
        """情绪处理循环"""
        self.logger.info("情绪处理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每1分钟处理一批数据
                await asyncio.sleep(60)
                
                # 获取未处理的情绪数据
                raw_data = await self._get_unprocessed_sentiment_data(limit=100)
                
                if raw_data:
                    # 使用多个提取器进行情绪分析
                    processed_data = await self._analyze_sentiment_multi_model(raw_data)
                    
                    # 存储处理结果
                    await self._store_processed_sentiment(processed_data)
                    
                    self.logger.info(f"处理完成: {len(processed_data)} 条情绪数据")
                
            except Exception as e:
                self.logger.error(f"情绪处理循环异常: {e}")
                await asyncio.sleep(30)
    
    async def _sentiment_aggregation_loop(self):
        """情绪聚合循环"""
        self.logger.info("情绪聚合循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每15分钟聚合一次
                await asyncio.sleep(900)
                
                # 获取最近的情绪数据
                recent_data = await self._get_recent_sentiment_data(hours=1)
                
                if recent_data:
                    # 按币种聚合情绪
                    aggregated_results = await self.sentiment_aggregator.aggregate_sentiment(
                        recent_data, window=self.analysis_window
                    )
                    
                    # 存储聚合结果
                    for symbol, result in aggregated_results.items():
                        await self._store_aggregated_sentiment(symbol, result)
                        
                        # 发布聚合结果
                        await self._publish_sentiment_result(symbol, result)
                    
                    self.logger.info(f"情绪聚合完成: {len(aggregated_results)} 个币种")
                
            except Exception as e:
                self.logger.error(f"情绪聚合循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _trend_analysis_loop(self):
        """趋势分析循环"""
        self.logger.info("趋势分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30分钟分析一次趋势
                await asyncio.sleep(1800)
                
                # 获取历史情绪数据
                historical_data = await self._get_historical_sentiment_data(hours=24)
                
                if historical_data:
                    # 分析情绪趋势
                    trend_results = await self.trend_analyzer.analyze_trends(historical_data)
                    
                    # 存储趋势分析结果
                    for symbol, trend_result in trend_results.items():
                        await self._store_trend_analysis(symbol, trend_result)
                    
                    self.logger.info(f"趋势分析完成: {len(trend_results)} 个币种")
                
            except Exception as e:
                self.logger.error(f"趋势分析循环异常: {e}")
                await asyncio.sleep(600)
    
    async def _sentiment_prediction_loop(self):
        """情绪预测循环"""
        self.logger.info("情绪预测循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每1小时进行一次预测
                await asyncio.sleep(3600)
                
                # 获取历史数据用于预测
                historical_data = await self._get_historical_sentiment_data(hours=48)
                
                if historical_data:
                    # 生成情绪预测
                    predictions = await self.sentiment_predictor.predict_sentiment(
                        historical_data, horizon=self.prediction_horizon
                    )
                    
                    # 存储预测结果
                    for symbol, prediction in predictions.items():
                        await self._store_sentiment_prediction(symbol, prediction)
                        
                        # 发布预测结果
                        await self._publish_sentiment_prediction(symbol, prediction)
                    
                    self.logger.info(f"情绪预测完成: {len(predictions)} 个币种")
                
            except Exception as e:
                self.logger.error(f"情绪预测循环异常: {e}")
                await asyncio.sleep(1800)
    
    # 辅助方法
    async def _process_raw_data(self, source: str, raw_data: List[Dict]) -> List[SentimentData]:
        """处理原始数据"""
        processed_data = []
        
        for item in raw_data:
            try:
                # 提取文本内容
                text = item.get('text', '')
                if not text:
                    text = item.get('content', '')
                if not text:
                    text = item.get('title', '')
                
                # 提取币种符号
                symbols = []
                for extractor in self.sentiment_extractors.values():
                    found_symbols = await extractor.extract_symbols(text)
                    symbols.extend(found_symbols)
                
                symbols = list(set(symbols))  # 去重
                
                if symbols:  # 只处理包含币种符号的数据
                    # 使用多个提取器进行情绪分析
                    sentiment_results = []
                    
                    for extractor_name, extractor in self.sentiment_extractors.items():
                        try:
                            score, sentiment_type, confidence = await extractor.extract_sentiment(text)
                            sentiment_results.append({
                                'extractor': extractor_name,
                                'score': score,
                                'type': sentiment_type.value,
                                'confidence': confidence
                            })
                        except Exception as e:
                            self.logger.error(f"情绪提取器 {extractor_name} 失败: {e}")
                    
                    # 综合多个提取器的结果
                    if sentiment_results:
                        avg_score = np.mean([r['score'] for r in sentiment_results])
                        avg_confidence = np.mean([r['confidence'] for r in sentiment_results])
                        
                        # 确定最终情绪类型
                        if avg_score > 0.1:
                            final_type = SentimentType.POSITIVE
                        elif avg_score < -0.1:
                            final_type = SentimentType.NEGATIVE
                        else:
                            final_type = SentimentType.NEUTRAL
                        
                        sentiment_data = SentimentData(
                            source=source,
                            content=text,
                            author=item.get('author', 'unknown'),
                            timestamp=item.get('timestamp', int(time.time() * 1000)),
                            symbols=symbols,
                            sentiment_score=avg_score,
                            sentiment_type=final_type,
                            confidence=avg_confidence,
                            metadata={
                                'original_data': item,
                                'sentiment_results': sentiment_results,
                                'likes': item.get('likes', 0),
                                'retweets': item.get('retweets', 0),
                                'comments': item.get('comments', 0),
                                'upvotes': item.get('upvotes', 0)
                            }
                        )
                        
                        processed_data.append(sentiment_data)
            
            except Exception as e:
                self.logger.error(f"处理原始数据失败: {e}")
        
        return processed_data
    
    async def _analyze_sentiment_multi_model(self, raw_data: List[Dict]) -> List[SentimentData]:
        """使用多模型进行情绪分析"""
        # 这里简化处理，实际应该实现更复杂的分析逻辑
        return await self._process_raw_data('multi_model', raw_data)
    
    async def _store_sentiment_data(self, data: List[SentimentData]):
        """存储情绪数据"""
        try:
            for item in data:
                key = f"sentiment_raw:{item.source}:{item.timestamp}"
                value = json.dumps({
                    'source': item.source,
                    'content': item.content,
                    'author': item.author,
                    'timestamp': item.timestamp,
                    'symbols': item.symbols,
                    'sentiment_score': item.sentiment_score,
                    'sentiment_type': item.sentiment_type.value,
                    'confidence': item.confidence,
                    'metadata': item.metadata
                })
                
                await self.redis.setex(key, 86400, value)  # 保留24小时
        
        except Exception as e:
            self.logger.error(f"存储情绪数据失败: {e}")
    
    async def _get_unprocessed_sentiment_data(self, limit: int) -> List[Dict]:
        """获取未处理的情绪数据"""
        # 这里简化处理，实际应该实现数据队列
        return []
    
    async def _store_processed_sentiment(self, data: List[SentimentData]):
        """存储处理后的情绪数据"""
        try:
            for item in data:
                for symbol in item.symbols:
                    key = f"sentiment_processed:{symbol}:{item.timestamp}"
                    value = json.dumps({
                        'symbol': symbol,
                        'source': item.source,
                        'sentiment_score': item.sentiment_score,
                        'sentiment_type': item.sentiment_type.value,
                        'confidence': item.confidence,
                        'timestamp': item.timestamp
                    })
                    
                    await self.redis.setex(key, 86400 * 7, value)  # 保留7天
        
        except Exception as e:
            self.logger.error(f"存储处理后的情绪数据失败: {e}")
    
    async def _get_recent_sentiment_data(self, hours: int) -> List[SentimentData]:
        """获取最近的情绪数据"""
        # 这里简化处理，实际应该从Redis获取
        return []
    
    async def _store_aggregated_sentiment(self, symbol: str, result: SentimentResult):
        """存储聚合的情绪结果"""
        try:
            key = f"sentiment_aggregated:{symbol}:{result.timestamp}"
            value = json.dumps({
                'symbol': result.symbol,
                'overall_sentiment': result.overall_sentiment,
                'sentiment_breakdown': result.sentiment_breakdown,
                'volume_score': result.volume_score,
                'trend_score': result.trend_score,
                'confidence': result.confidence,
                'sources': result.sources,
                'timestamp': result.timestamp
            })
            
            await self.redis.setex(key, 86400 * 30, value)  # 保留30天
            
            # 同时存储到时间序列
            timeseries_key = f"sentiment_timeseries:{symbol}"
            await self.redis.zadd(timeseries_key, {value: result.timestamp})
            await self.redis.expire(timeseries_key, 86400 * 90)  # 保留90天
            
        except Exception as e:
            self.logger.error(f"存储聚合情绪结果失败: {e}")
    
    async def _publish_sentiment_result(self, symbol: str, result: SentimentResult):
        """发布情绪结果"""
        try:
            channel = f"sentiment:{symbol}"
            message = json.dumps({
                'symbol': result.symbol,
                'overall_sentiment': result.overall_sentiment,
                'sentiment_breakdown': result.sentiment_breakdown,
                'volume_score': result.volume_score,
                'trend_score': result.trend_score,
                'confidence': result.confidence,
                'timestamp': result.timestamp
            })
            
            await self.redis.publish(channel, message)
            
            # 同时发布到通用情绪频道
            await self.redis.publish("sentiment:all", message)
            
        except Exception as e:
            self.logger.error(f"发布情绪结果失败: {e}")
    
    async def _get_historical_sentiment_data(self, hours: int) -> List[Dict]:
        """获取历史情绪数据"""
        # 这里简化处理，实际应该从Redis获取
        return []
    
    async def _store_trend_analysis(self, symbol: str, trend_result: Dict):
        """存储趋势分析结果"""
        try:
            key = f"sentiment_trend:{symbol}:{trend_result['timestamp']}"
            value = json.dumps(trend_result)
            
            await self.redis.setex(key, 86400 * 30, value)  # 保留30天
            
        except Exception as e:
            self.logger.error(f"存储趋势分析结果失败: {e}")
    
    async def _store_sentiment_prediction(self, symbol: str, prediction: Dict):
        """存储情绪预测结果"""
        try:
            key = f"sentiment_prediction:{symbol}:{prediction['timestamp']}"
            value = json.dumps(prediction)
            
            await self.redis.setex(key, 86400 * 7, value)  # 保留7天
            
        except Exception as e:
            self.logger.error(f"存储情绪预测结果失败: {e}")
    
    async def _publish_sentiment_prediction(self, symbol: str, prediction: Dict):
        """发布情绪预测结果"""
        try:
            channel = f"sentiment_prediction:{symbol}"
            message = json.dumps(prediction)
            
            await self.redis.publish(channel, message)
            
        except Exception as e:
            self.logger.error(f"发布情绪预测结果失败: {e}")


class SentimentCache:
    """情绪缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化情绪缓存"""
        self.logger.info("初始化情绪缓存...")
    
    async def get_cached_sentiment(self, symbol: str, window: str) -> Optional[SentimentResult]:
        """获取缓存的情绪结果"""
        try:
            key = f"sentiment_cache:{symbol}:{window}"
            cached_data = await self.redis.get(key)
            
            if cached_data:
                data = json.loads(cached_data.decode())
                return SentimentResult(**data)
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存情绪失败: {e}")
            return None
    
    async def cache_sentiment_result(self, result: SentimentResult, window: str, ttl: int = 900):
        """缓存情绪结果"""
        try:
            key = f"sentiment_cache:{result.symbol}:{window}"
            value = json.dumps({
                'symbol': result.symbol,
                'overall_sentiment': result.overall_sentiment,
                'sentiment_breakdown': result.sentiment_breakdown,
                'volume_score': result.volume_score,
                'trend_score': result.trend_score,
                'confidence': result.confidence,
                'sources': result.sources,
                'timestamp': result.timestamp,
                'historical_data': result.historical_data
            })
            
            await self.redis.setex(key, ttl, value)
            
        except Exception as e:
            self.logger.error(f"缓存情绪结果失败: {e}")


class SentimentTrendAnalyzer:
    """情绪趋势分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化趋势分析"""
        self.logger.info("初始化情绪趋势分析...")
    
    async def analyze_trends(self, historical_data: List[Dict]) -> Dict[str, Dict]:
        """分析情绪趋势"""
        try:
            # 按币种分组
            symbol_groups = defaultdict(list)
            
            for data in historical_data:
                symbol = data.get('symbol')
                if symbol:
                    symbol_groups[symbol].append(data)
            
            trend_results = {}
            
            for symbol, data_list in symbol_groups.items():
                if len(data_list) >= 10:  # 至少需要10个数据点
                    trend_result = await self._analyze_symbol_trend(symbol, data_list)
                    trend_results[symbol] = trend_result
            
            return trend_results
            
        except Exception as e:
            self.logger.error(f"分析情绪趋势失败: {e}")
            return {}
    
    async def _analyze_symbol_trend(self, symbol: str, data_list: List[Dict]) -> Dict:
        """分析单个币种的情绪趋势"""
        try:
            # 按时间排序
            sorted_data = sorted(data_list, key=lambda x: x.get('timestamp', 0))
            
            # 提取情绪分数
            sentiment_scores = [d.get('overall_sentiment', 0) for d in sorted_data]
            timestamps = [d.get('timestamp', 0) for d in sorted_data]
            
            # 计算趋势指标
            current_score = sentiment_scores[-1]
            avg_score = np.mean(sentiment_scores)
            
            # 简单线性趋势
            if len(sentiment_scores) >= 5:
                x = np.arange(len(sentiment_scores))
                slope, intercept = np.polyfit(x, sentiment_scores, 1)
                trend_direction = 'upward' if slope > 0.01 else 'downward' if slope < -0.01 else 'sideways'
                trend_strength = abs(slope) * 100  # 放大趋势强度
            else:
                trend_direction = 'insufficient_data'
                trend_strength = 0.0
            
            # 计算变化率
            if len(sentiment_scores) >= 2:
                change_rate = (sentiment_scores[-1] - sentiment_scores[0]) / max(abs(sentiment_scores[0]), 0.001)
            else:
                change_rate = 0.0
            
            return {
                'symbol': symbol,
                'current_sentiment': current_score,
                'average_sentiment': avg_score,
                'trend_direction': trend_direction,
                'trend_strength': trend_strength,
                'change_rate': change_rate,
                'data_points': len(sentiment_scores),
                'time_span_hours': (timestamps[-1] - timestamps[0]) / (3600 * 1000) if len(timestamps) >= 2 else 0,
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"分析币种情绪趋势失败: {e}")
            return {}


class SentimentPredictor:
    """情绪预测器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化情绪预测"""
        self.logger.info("初始化情绪预测...")
    
    async def predict_sentiment(self, historical_data: List[Dict], horizon: str) -> Dict[str, Dict]:
        """预测情绪趋势"""
        try:
            # 按币种分组
            symbol_groups = defaultdict(list)
            
            for data in historical_data:
                symbol = data.get('symbol')
                if symbol:
                    symbol_groups[symbol].append(data)
            
            predictions = {}
            
            for symbol, data_list in symbol_groups.items():
                if len(data_list) >= 20:  # 至少需要20个数据点
                    prediction = await self._predict_symbol_sentiment(symbol, data_list, horizon)
                    predictions[symbol] = prediction
            
            return predictions
            
        except Exception as e:
            self.logger.error(f"预测情绪失败: {e}")
            return {}
    
    async def _predict_symbol_sentiment(self, symbol: str, data_list: List[Dict], horizon: str) -> Dict:
        """预测单个币种的情绪"""
        try:
            # 按时间排序
            sorted_data = sorted(data_list, key=lambda x: x.get('timestamp', 0))
            
            # 提取情绪分数序列
            sentiment_scores = [d.get('overall_sentiment', 0) for d in sorted_data]
            timestamps = [d.get('timestamp', 0) for d in sorted_data]
            
            # 简单的时间序列预测（移动平均+趋势）
            if len(sentiment_scores) >= 10:
                # 最近的情绪平均值
                recent_avg = np.mean(sentiment_scores[-10:])
                
                # 长期平均值
                long_term_avg = np.mean(sentiment_scores)
                
                # 趋势分析
                recent_trend = (sentiment_scores[-1] - sentiment_scores[-5]) / 4 if len(sentiment_scores) >= 5 else 0
                
                # 简单的预测逻辑
                if recent_trend > 0.05:  # 上升趋势
                    predicted_sentiment = min(recent_avg + 0.1, 1.0)
                    prediction_confidence = 0.7
                elif recent_trend < -0.05:  # 下降趋势
                    predicted_sentiment = max(recent_avg - 0.1, -1.0)
                    prediction_confidence = 0.7
                else:  # 平稳趋势
                    predicted_sentiment = recent_avg
                    prediction_confidence = 0.5
                
                # 添加一些随机性
                noise = np.random.normal(0, 0.05)
                predicted_sentiment = max(-1.0, min(1.0, predicted_sentiment + noise))
                
                return {
                    'symbol': symbol,
                    'predicted_sentiment': predicted_sentiment,
                    'current_sentiment': sentiment_scores[-1],
                    'trend_direction': 'upward' if recent_trend > 0.02 else 'downward' if recent_trend < -0.02 else 'stable',
                    'trend_strength': abs(recent_trend),
                    'prediction_confidence': prediction_confidence,
                    'horizon': horizon,
                    'based_on_data_points': len(sentiment_scores),
                    'timestamp': int(time.time() * 1000)
                }
            else:
                return {
                    'symbol': symbol,
                    'predicted_sentiment': 0.0,
                    'current_sentiment': sentiment_scores[-1] if sentiment_scores else 0.0,
                    'trend_direction': 'insufficient_data',
                    'trend_strength': 0.0,
                    'prediction_confidence': 0.0,
                    'horizon': horizon,
                    'based_on_data_points': len(sentiment_scores),
                    'timestamp': int(time.time() * 1000)
                }
            
        except Exception as e:
            self.logger.error(f"预测币种情绪失败: {e}")
            return {}


# 使用示例和测试
async def test_sentiment_analysis_service():
    """测试情绪分析服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("💭 启动情绪分析服务测试...")
    
    # 创建服务
    service = SentimentAnalysisService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 情绪分析服务已启动，运行60秒...")
        
        # 运行一段时间
        await asyncio.sleep(60)
        
        # 测试情绪提取
        print("\n🧪 测试情绪提取...")
        
        test_text = "Bitcoin is going to the moon! 🚀 This is the best investment ever!"
        
        for extractor_name, extractor in service.sentiment_extractors.items():
            score, sentiment_type, confidence = await extractor.extract_sentiment(test_text)
            symbols = await extractor.extract_symbols(test_text)
            
            print(f"\n{extractor_name.upper()} 提取器:")
            print(f"  情绪分数: {score:.3f}")
            print(f"  情绪类型: {sentiment_type.value}")
            print(f"  置信度: {confidence:.3f}")
            print(f"  币种: {symbols}")
        
        # 获取当前情绪状态
        print("\n📊 获取当前情绪状态...")
        
        # 模拟一些情绪数据
        mock_sentiment_data = [
            SentimentData(
                source='twitter',
                content='Bitcoin is going to the moon! 🚀',
                author='user123',
                timestamp=int(time.time() * 1000),
                symbols=['BTC'],
                sentiment_score=0.8,
                sentiment_type=SentimentType.POSITIVE,
                confidence=0.9,
                metadata={'likes': 50, 'retweets': 20}
            ),
            SentimentData(
                source='reddit',
                content='ETH might dump soon, be careful!',
                author='redditor456',
                timestamp=int(time.time() * 1000) - 3600000,
                symbols=['ETH'],
                sentiment_score=-0.6,
                sentiment_type=SentimentType.NEGATIVE,
                confidence=0.7,
                metadata={'upvotes': 30, 'comments': 15}
            ),
            SentimentData(
                source='news',
                content='Binance announces new features for BNB',
                author='CryptoNews',
                timestamp=int(time.time() * 1000) - 7200000,
                symbols=['BNB'],
                sentiment_score=0.4,
                sentiment_type=SentimentType.POSITIVE,
                confidence=0.8,
                metadata={'source': 'CryptoNews'}
            )
        ]
        
        # 聚合情绪
        aggregated_results = await service.sentiment_aggregator.aggregate_sentiment(mock_sentiment_data)
        
        for symbol, result in aggregated_results.items():
            print(f"\n{symbol} 情绪分析:")
            print(f"  总体情绪: {result.overall_sentiment:.3f}")
            print(f"  情绪分布: {result.sentiment_breakdown}")
            print(f"  交易量分数: {result.volume_score:.3f}")
            print(f"  趋势分数: {result.trend_score:.3f}")
            print(f"  置信度: {result.confidence:.3f}")
        
        print("\n🛑 停止情绪分析服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 情绪分析服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_sentiment_analysis_service())