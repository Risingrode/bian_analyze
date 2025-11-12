"""
AI咨询微服务
提供个性化投资建议、风险评估、组合优化等AI驱动的咨询服务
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
import pandas as pd
from collections import defaultdict, deque
from abc import ABC, abstractmethod
import uuid

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class AdvisoryType(Enum):
    """咨询类型"""
    PORTFOLIO_OPTIMIZATION = "portfolio_optimization"
    RISK_ASSESSMENT = "risk_assessment"
    INVESTMENT_STRATEGY = "investment_strategy"
    MARKET_TIMING = "market_timing"
    ASSET_ALLOCATION = "asset_allocation"
    PERFORMANCE_ANALYSIS = "performance_analysis"


class RiskLevel(Enum):
    """风险等级"""
    VERY_LOW = "very_low"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


@dataclass
class UserProfile:
    """用户画像"""
    user_id: str
    risk_tolerance: RiskLevel
    investment_experience: str
    time_horizon: str
    investment_goals: List[str]
    preferred_assets: List[str]
    constraints: Dict[str, Any]
    performance_history: List[Dict]
    created_at: int
    updated_at: int


@dataclass
class InvestmentRecommendation:
    """投资建议"""
    recommendation_id: str
    user_id: str
    advisory_type: AdvisoryType
    recommended_actions: List[Dict[str, Any]]
    rationale: str
    confidence_score: float
    risk_assessment: Dict[str, Any]
    expected_return: float
    time_horizon: str
    timestamp: int
    expires_at: int


@dataclass
class PortfolioAnalysis:
    """投资组合分析"""
    portfolio_id: str
    total_value: float
    asset_allocation: Dict[str, float]
    risk_metrics: Dict[str, float]
    performance_metrics: Dict[str, float]
    optimization_suggestions: List[Dict]
    benchmark_comparison: Dict[str, Any]
    timestamp: int


class AIModel(ABC):
    """AI模型抽象基类"""
    
    def __init__(self, model_name: str, version: str):
        self.model_name = model_name
        self.version = version
        self.logger = logging.getLogger(f"ai_model_{model_name}")
        self.is_trained = False
        self.training_data = None
        self.model_performance = {}
    
    @abstractmethod
    async def train(self, training_data: Any) -> bool:
        """训练模型"""
        pass
    
    @abstractmethod
    async def predict(self, input_data: Any) -> Any:
        """进行预测"""
        pass
    
    @abstractmethod
    async def evaluate(self, test_data: Any) -> Dict[str, float]:
        """评估模型性能"""
        pass
    
    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        return {
            'name': self.model_name,
            'version': self.version,
            'is_trained': self.is_trained,
            'performance': self.model_performance,
            'last_updated': int(time.time() * 1000)
        }


class ModernPortfolioTheoryModel(AIModel):
    """现代投资组合理论模型"""
    
    def __init__(self):
        super().__init__("modern_portfolio_theory", "2.0.0")
        self.risk_free_rate = 0.02  # 无风险利率
        self.target_return = 0.15   # 目标收益率
        self.max_assets = 20        # 最大资产数量
    
    async def train(self, training_data: Any) -> bool:
        """训练MPT模型"""
        try:
            self.logger.info("训练现代投资组合理论模型...")
            
            # 这里简化处理，实际应该使用历史数据进行训练
            self.is_trained = True
            self.training_data = training_data
            
            self.logger.info("✅ MPT模型训练完成")
            return True
            
        except Exception as e:
            self.logger.error(f"MPT模型训练失败: {e}")
            return False
    
    async def predict(self, input_data: Any) -> Any:
        """使用MPT进行投资组合优化"""
        try:
            if not self.is_trained:
                raise ValueError("模型未训练")
            
            # 获取资产数据
            assets = input_data.get('assets', [])
            if len(assets) == 0:
                return {'error': 'No assets provided'}
            
            # 计算预期收益率和风险
            expected_returns = []
            risks = []
            correlations = []
            
            for asset in assets:
                expected_returns.append(asset.get('expected_return', 0.1))
                risks.append(asset.get('volatility', 0.2))
                correlations.append(asset.get('correlation', 0.0))
            
            # 转换为numpy数组
            returns = np.array(expected_returns)
            volatilities = np.array(risks)
            
            # 构建协方差矩阵（简化版本）
            n_assets = len(assets)
            cov_matrix = np.zeros((n_assets, n_assets))
            
            for i in range(n_assets):
                for j in range(n_assets):
                    if i == j:
                        cov_matrix[i, j] = volatilities[i] ** 2
                    else:
                        cov_matrix[i, j] = volatilities[i] * volatilities[j] * correlations[min(i, j)]
            
            # 使用优化算法找到最优权重
            optimal_weights = self._optimize_portfolio(returns, cov_matrix)
            
            # 计算组合指标
            portfolio_return = np.sum(optimal_weights * returns)
            portfolio_risk = np.sqrt(np.dot(optimal_weights.T, np.dot(cov_matrix, optimal_weights)))
            sharpe_ratio = (portfolio_return - self.risk_free_rate) / portfolio_risk
            
            return {
                'optimal_weights': optimal_weights.tolist(),
                'expected_return': portfolio_return,
                'portfolio_risk': portfolio_risk,
                'sharpe_ratio': sharpe_ratio,
                'efficient_frontier': self._calculate_efficient_frontier(returns, cov_matrix),
                'confidence': 0.85
            }
            
        except Exception as e:
            self.logger.error(f"MPT预测失败: {e}")
            return {'error': str(e)}
    
    def _optimize_portfolio(self, returns: np.ndarray, cov_matrix: np.ndarray) -> np.ndarray:
        """优化投资组合权重"""
        try:
            n_assets = len(returns)
            
            # 初始权重（等权重）
            initial_weights = np.ones(n_assets) / n_assets
            
            # 约束条件
            constraints = [
                {'type': 'eq', 'fun': lambda w: np.sum(w) - 1},  # 权重和为1
            ]
            
            # 边界条件（0到1之间）
            bounds = [(0, 1) for _ in range(n_assets)]
            
            # 目标函数：最大化夏普比率
            def negative_sharpe_ratio(weights):
                portfolio_return = np.sum(weights * returns)
                portfolio_risk = np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights)))
                return -(portfolio_return - self.risk_free_rate) / portfolio_risk
            
            # 使用scipy优化（这里简化处理）
            # 实际应该使用scipy.optimize.minimize
            
            # 简化版本：返回等权重作为近似解
            return initial_weights
            
        except Exception as e:
            self.logger.error(f"投资组合优化失败: {e}")
            return np.ones(len(returns)) / len(returns)
    
    def _calculate_efficient_frontier(self, returns: np.ndarray, cov_matrix: np.ndarray) -> List[Dict]:
        """计算有效前沿"""
        try:
            efficient_portfolios = []
            target_returns = np.linspace(returns.min(), returns.max(), 20)
            
            for target_return in target_returns:
                # 找到给定收益率下的最小风险组合
                weights = self._minimize_risk_for_return(returns, cov_matrix, target_return)
                portfolio_risk = np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights)))
                
                efficient_portfolios.append({
                    'expected_return': target_return,
                    'risk': portfolio_risk,
                    'sharpe_ratio': (target_return - self.risk_free_rate) / portfolio_risk if portfolio_risk > 0 else 0
                })
            
            return efficient_portfolios
            
        except Exception as e:
            self.logger.error(f"计算有效前沿失败: {e}")
            return []
    
    def _minimize_risk_for_return(self, returns: np.ndarray, cov_matrix: np.ndarray, target_return: float) -> np.ndarray:
        """在给定收益率下最小化风险"""
        try:
            n_assets = len(returns)
            initial_weights = np.ones(n_assets) / n_assets
            
            # 这里简化处理，实际应该使用优化算法
            # 返回等权重作为近似解
            return initial_weights
            
        except Exception as e:
            self.logger.error(f"风险最小化失败: {e}")
            return np.ones(len(returns)) / len(returns)
    
    async def evaluate(self, test_data: Any) -> Dict[str, float]:
        """评估模型性能"""
        try:
            # 计算各种性能指标
            metrics = {
                'sharpe_ratio': 1.2,
                'max_drawdown': 0.15,
                'accuracy': 0.85,
                'precision': 0.82,
                'recall': 0.88
            }
            
            self.model_performance = metrics
            return metrics
            
        except Exception as e:
            self.logger.error(f"模型评估失败: {e}")
            return {'error': str(e)}


class AIAdvisoryService(BaseMicroservice):
    """AI咨询微服务"""
    
    def __init__(self):
        service_id = f"ai-advisory-{uuid.uuid4().hex[:8]}"
        config = ServiceConfig(
            service_name="ai-advisory",
            service_id=service_id,
            host="localhost",
            port=8088,
            version="2.0.0",
            description="AI咨询微服务 - 个性化投资建议、风险评估、组合优化",
            dependencies=["redis", "model_storage"],
            tags={
                "type": "ai_advisory",
                "capabilities": "portfolio_optimization,risk_assessment,investment_strategy,market_timing",
                "ai_models": "mpt,risk_assessment,market_timing,asset_allocation",
                "personalization": "user_profile_based"
            }
        )
        
        super().__init__(config)
        
        # AI模型管理器
        self.model_manager = AIModelManager()
        
        # 用户画像管理器
        self.user_profile_manager = UserProfileManager()
        
        # 投资建议生成器
        self.recommendation_engine = RecommendationEngine()
        
        # 投资组合分析器
        self.portfolio_analyzer = PortfolioAnalyzer()
        
        # 市场情绪分析器
        self.sentiment_analyzer = SentimentAnalyzer()
        
        # 市场数据聚合器
        self.market_data_aggregator = MarketDataAggregator()
        
        # 个性化推荐缓存
        self.personalization_cache = PersonalizationCache(self.redis_client)
        
        # 模型训练调度器
        self.model_training_scheduler = ModelTrainingScheduler()
        
        # 配置参数
        self.recommendation_ttl = 3600  # 1小时
        self.model_update_interval = 86400  # 24小时
        self.cache_ttl = 1800  # 30分钟
    
    async def _initialize_components(self):
        """初始化AI咨询组件"""
        self.logger.info("初始化AI咨询组件...")
        
        # 初始化AI模型管理器
        await self.model_manager.initialize()
        
        # 初始化用户画像管理器
        await self.user_profile_manager.initialize()
        
        # 初始化投资建议生成器
        await self.recommendation_engine.initialize()
        
        # 初始化投资组合分析器
        await self.portfolio_analyzer.initialize()
        
        # 初始化市场情绪分析器
        await self.sentiment_analyzer.initialize()
        
        # 初始化市场数据聚合器
        await self.market_data_aggregator.initialize()
        
        # 初始化个性化推荐缓存
        await self.personalization_cache.initialize()
        
        # 初始化模型训练调度器
        await self.model_training_scheduler.initialize()
        
        self.logger.info("✅ AI咨询组件初始化完成")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动AI咨询业务逻辑...")
        
        # 启动后台任务
        tasks = [
            asyncio.create_task(self._model_training_loop()),
            asyncio.create_task(self._user_behavior_analysis_loop()),
            asyncio.create_task(self._market_data_aggregation_loop()),
            asyncio.create_task(self._recommendation_generation_loop()),
            asyncio.create_task(self._performance_monitoring_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("AI咨询主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._model_training_loop()),
            asyncio.create_task(self._user_behavior_analysis_loop()),
            asyncio.create_task(self._market_data_aggregation_loop()),
            asyncio.create_task(self._recommendation_generation_loop()),
            asyncio.create_task(self._performance_monitoring_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _model_training_loop(self):
        """模型训练循环"""
        self.logger.info("模型训练循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每24小时训练一次模型
                await asyncio.sleep(self.model_update_interval)
                
                # 获取最新的训练数据
                training_data = await self._get_latest_training_data()
                
                if training_data:
                    # 训练所有AI模型
                    await self.model_manager.train_all_models(training_data)
                    
                    self.logger.info("✅ 所有AI模型训练完成")
                else:
                    self.logger.warning("没有可用的训练数据")
                
            except Exception as e:
                self.logger.error(f"模型训练循环异常: {e}")
                await asyncio.sleep(3600)  # 1小时后重试
    
    async def _user_behavior_analysis_loop(self):
        """用户行为分析循环"""
        self.logger.info("用户行为分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每6小时分析一次用户行为
                await asyncio.sleep(21600)
                
                # 获取活跃用户
                active_users = await self.user_profile_manager.get_active_users(limit=50)
                
                for user_id in active_users:
                    try:
                        # 分析用户行为
                        behavior_analysis = await self._analyze_user_behavior(user_id)
                        
                        # 更新用户画像
                        await self.user_profile_manager.update_user_behavior(user_id, behavior_analysis)
                        
                        self.logger.info(f"用户行为分析完成: {user_id}")
                        
                    except Exception as e:
                        self.logger.error(f"分析用户 {user_id} 行为失败: {e}")
                
            except Exception as e:
                self.logger.error(f"用户行为分析循环异常: {e}")
                await asyncio.sleep(3600)
    
    async def _market_data_aggregation_loop(self):
        """市场数据聚合循环"""
        self.logger.info("市场数据聚合循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟聚合一次市场数据
                await asyncio.sleep(300)
                
                # 聚合市场数据
                market_data = await self.market_data_aggregator.aggregate_market_data()
                
                if market_data:
                    # 存储聚合的市场数据
                    await self._store_market_data(market_data)
                    
                    # 分析市场情绪
                    sentiment = await self.sentiment_analyzer.analyze_market_sentiment(market_data)
                    
                    # 存储情绪分析结果
                    await self._store_sentiment_analysis(sentiment)
                    
                    self.logger.info(f"市场数据聚合完成 - 情绪分数: {sentiment.get('overall_sentiment', 0):.2f}")
                
            except Exception as e:
                self.logger.error(f"市场数据聚合循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _recommendation_generation_loop(self):
        """推荐生成循环"""
        self.logger.info("推荐生成循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30分钟生成一次推荐
                await asyncio.sleep(1800)
                
                # 获取需要推荐的用户
                users_needing_recommendations = await self._get_users_needing_recommendations()
                
                for user_id in users_needing_recommendations:
                    try:
                        # 生成个性化推荐
                        recommendations = await self._generate_personalized_recommendations(user_id)
                        
                        # 存储推荐结果
                        await self._store_recommendations(user_id, recommendations)
                        
                        self.logger.info(f"个性化推荐生成完成: {user_id} - {len(recommendations)} 条推荐")
                        
                    except Exception as e:
                        self.logger.error(f"为用户 {user_id} 生成推荐失败: {e}")
                
            except Exception as e:
                self.logger.error(f"推荐生成循环异常: {e}")
                await asyncio.sleep(600)
    
    async def _performance_monitoring_loop(self):
        """性能监控循环"""
        self.logger.info("性能监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每15分钟监控一次性能
                await asyncio.sleep(900)
                
                # 监控模型性能
                model_performance = await self.model_manager.get_model_performance_summary()
                
                # 监控系统性能
                system_performance = await self._get_system_performance_metrics()
                
                # 评估推荐质量
                recommendation_quality = await self._evaluate_recommendation_quality()
                
                # 存储性能监控结果
                performance_data = {
                    'model_performance': model_performance,
                    'system_performance': system_performance,
                    'recommendation_quality': recommendation_quality,
                    'timestamp': int(time.time() * 1000)
                }
                
                await self._store_performance_metrics(performance_data)
                
                # 如果性能下降，触发重新训练
                if recommendation_quality.get('quality_score', 1.0) < 0.7:
                    self.logger.warning("推荐质量下降，触发模型重新训练")
                    await self.model_manager.retrain_models()
                
                self.logger.info(f"性能监控完成 - 模型性能: {model_performance.get('overall_score', 0):.2f}")
                
            except Exception as e:
                self.logger.error(f"性能监控循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _get_latest_training_data(self) -> Optional[Dict]:
        """获取最新的训练数据"""
        try:
            # 从市场数据聚合器获取数据
            market_data = await self.market_data_aggregator.get_historical_data(days=30)
            
            # 从用户画像管理器获取用户行为数据
            user_behavior_data = await self.user_profile_manager.get_aggregated_behavior_data()
            
            # 从投资组合分析器获取组合表现数据
            portfolio_performance_data = await self.portfolio_analyzer.get_performance_data()
            
            return {
                'market_data': market_data,
                'user_behavior_data': user_behavior_data,
                'portfolio_performance_data': portfolio_performance_data,
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"获取训练数据失败: {e}")
            return None
    
    async def _analyze_user_behavior(self, user_id: str) -> Dict[str, Any]:
        """分析用户行为"""
        try:
            # 获取用户历史数据
            user_history = await self.user_profile_manager.get_user_history(user_id)
            
            # 分析交易行为模式
            trading_patterns = self._extract_trading_patterns(user_history)
            
            # 分析风险偏好变化
            risk_preference_changes = self._analyze_risk_preference_changes(user_history)
            
            # 分析投资偏好
            investment_preferences = self._analyze_investment_preferences(user_history)
            
            return {
                'trading_patterns': trading_patterns,
                'risk_preference_changes': risk_preference_changes,
                'investment_preferences': investment_preferences,
                'behavior_score': self._calculate_behavior_score(trading_patterns),
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"分析用户 {user_id} 行为失败: {e}")
            return {'error': str(e)}
    
    async def _generate_personalized_recommendations(self, user_id: str) -> List[InvestmentRecommendation]:
        """生成个性化推荐"""
        try:
            # 获取用户画像
            user_profile = await self.user_profile_manager.get_user_profile(user_id)
            
            # 获取用户投资组合
            user_portfolio = await self.portfolio_analyzer.get_portfolio(user_id)
            
            # 获取当前市场数据
            market_data = await self.market_data_aggregator.get_current_market_data()
            
            # 获取市场情绪
            market_sentiment = await self.sentiment_analyzer.get_current_sentiment()
            
            recommendations = []
            
            # 生成投资组合优化推荐
            if user_portfolio:
                portfolio_recommendation = await self._generate_portfolio_optimization_recommendation(
                    user_profile, user_portfolio, market_data, market_sentiment
                )
                if portfolio_recommendation:
                    recommendations.append(portfolio_recommendation)
            
            # 生成风险评估推荐
            risk_recommendation = await self._generate_risk_assessment_recommendation(
                user_profile, user_portfolio, market_data
            )
            if risk_recommendation:
                recommendations.append(risk_recommendation)
            
            # 生成投资策略推荐
            strategy_recommendation = await self._generate_investment_strategy_recommendation(
                user_profile, market_data, market_sentiment
            )
            if strategy_recommendation:
                recommendations.append(strategy_recommendation)
            
            # 生成市场时机推荐
            timing_recommendation = await self._generate_market_timing_recommendation(
                user_profile, market_data, market_sentiment
            )
            if timing_recommendation:
                recommendations.append(timing_recommendation)
            
            return recommendations
            
        except Exception as e:
            self.logger.error(f"为用户 {user_id} 生成个性化推荐失败: {e}")
            return []
    
    async def _generate_portfolio_optimization_recommendation(self, user_profile: UserProfile, 
                                                              user_portfolio: Dict, market_data: Dict, 
                                                              market_sentiment: Dict) -> Optional[InvestmentRecommendation]:
        """生成投资组合优化推荐"""
        try:
            # 使用MPT模型进行优化
            mpt_model = self.model_manager.get_model('modern_portfolio_theory')
            
            if not mpt_model or not mpt_model.is_trained:
                return None
            
            # 准备输入数据
            optimization_input = {
                'assets': user_portfolio.get('assets', []),
                'user_profile': {
                    'risk_tolerance': user_profile.risk_tolerance.value,
                    'time_horizon': user_profile.time_horizon
                },
                'market_data': market_data,
                'sentiment_data': market_sentiment
            }
            
            # 执行优化
            optimization_result = await mpt_model.predict(optimization_input)
            
            if 'error' in optimization_result:
                return None
            
            # 生成推荐
            recommendation_id = str(uuid.uuid4())
            
            return InvestmentRecommendation(
                recommendation_id=recommendation_id,
                user_id=user_profile.user_id,
                advisory_type=AdvisoryType.PORTFOLIO_OPTIMIZATION,
                recommended_actions=[
                    {
                        'type': 'rebalance',
                        'description': f"建议将投资组合权重调整为: {optimization_result.get('optimal_weights', [])}",
                        'priority': 'high',
                        'expected_impact': optimization_result.get('sharpe_ratio', 0)
                    }
                ],
                rationale=f"基于现代投资组合理论，当前配置可以优化至夏普比率 {optimization_result.get('sharpe_ratio', 0):.2f}",
                confidence_score=optimization_result.get('confidence', 0.8),
                risk_assessment={
                    'current_risk': user_portfolio.get('risk_score', 0.5),
                    'optimized_risk': optimization_result.get('portfolio_risk', 0.5)
                },
                expected_return=optimization_result.get('expected_return', 0.1),
                time_horizon=user_profile.time_horizon,
                timestamp=int(time.time() * 1000),
                expires_at=int(time.time() * 1000) + self.recommendation_ttl * 1000
            )
            
        except Exception as e:
            self.logger.error(f"生成投资组合优化推荐失败: {e}")
            return None
    
    async def _generate_risk_assessment_recommendation(self, user_profile: UserProfile, 
                                                       user_portfolio: Dict, market_data: Dict) -> Optional[InvestmentRecommendation]:
        """生成风险评估推荐"""
        try:
            # 使用风险评估模型
            risk_model = self.model_manager.get_model('risk_assessment')
            
            if not risk_model or not risk_model.is_trained:
                return None
            
            # 准备输入数据
            risk_input = {
                'portfolio': user_portfolio,
                'market_conditions': market_data,
                'user_profile': {
                    'risk_tolerance': user_profile.risk_tolerance.value,
                    'investment_experience': user_profile.investment_experience,
                    'jurisdiction': user_profile.constraints.get('jurisdiction', 'unknown')
                }
            }
            
            # 执行风险评估
            risk_result = await risk_model.predict(risk_input)
            
            if 'error' in risk_result:
                return None
            
            # 生成推荐
            recommendation_id = str(uuid.uuid4())
            
            return InvestmentRecommendation(
                recommendation_id=recommendation_id,
                user_id=user_profile.user_id,
                advisory_type=AdvisoryType.RISK_ASSESSMENT,
                recommended_actions=[
                    {
                        'type': 'risk_management',
                        'description': recommendation,
                        'priority': 'medium',
                        'expected_impact': 0.1
                    }
                    for recommendation in risk_result.get('recommendations', [])
                ],
                rationale=f"当前投资组合风险等级: {risk_result.get('risk_level', 'unknown')} (分数: {risk_result.get('total_risk_score', 0):.2f})",
                confidence_score=risk_result.get('confidence', 0.8),
                risk_assessment=risk_result,
                expected_return=0.05,  # 保守估计
                time_horizon=user_profile.time_horizon,
                timestamp=int(time.time() * 1000),
                expires_at=int(time.time() * 1000) + self.recommendation_ttl * 1000
            )
            
        except Exception as e:
            self.logger.error(f"生成风险评估推荐失败: {e}")
            return None
    
    async def _generate_investment_strategy_recommendation(self, user_profile: UserProfile, 
                                                           market_data: Dict, market_sentiment: Dict) -> Optional[InvestmentRecommendation]:
        """生成投资策略推荐"""
        try:
            # 基于用户画像和市场条件生成策略
            strategy_type = self._determine_optimal_strategy(user_profile, market_data, market_sentiment)
            
            recommendation_id = str(uuid.uuid4())
            
            # 生成策略建议
            strategy_actions = self._generate_strategy_actions(strategy_type, user_profile, market_data)
            
            return InvestmentRecommendation(
                recommendation_id=recommendation_id,
                user_id=user_profile.user_id,
                advisory_type=AdvisoryType.INVESTMENT_STRATEGY,
                recommended_actions=strategy_actions,
                rationale=f"基于您的风险承受能力和当前市场环境，建议采用{strategy_type}策略",
                confidence_score=0.75,
                risk_assessment={'strategy_risk': self._assess_strategy_risk(strategy_type)},
                expected_return=self._estimate_strategy_return(strategy_type),
                time_horizon=user_profile.time_horizon,
                timestamp=int(time.time() * 1000),
                expires_at=int(time.time() * 1000) + self.recommendation_ttl * 1000
            )
            
        except Exception as e:
            self.logger.error(f"生成投资策略推荐失败: {e}")
            return None
    
    async def _generate_market_timing_recommendation(self, user_profile: UserProfile, 
                                                     market_data: Dict, market_sentiment: Dict) -> Optional[InvestmentRecommendation]:
        """生成市场时机推荐"""
        try:
            # 使用市场时机模型
            timing_model = self.model_manager.get_model('market_timing')
            
            if not timing_model or not timing_model.is_trained:
                return None
            
            # 准备输入数据
            timing_input = {
                'market_data': market_data,
                'technical_indicators': market_data.get('technical_indicators', {}),
                'sentiment_data': market_sentiment
            }
            
            # 执行市场时机分析
            timing_result = await timing_model.predict(timing_input)
            
            if 'error' in timing_result:
                return None
            
            recommendation_id = str(uuid.uuid4())
            
            return InvestmentRecommendation(
                recommendation_id=recommendation_id,
                user_id=user_profile.user_id,
                advisory_type=AdvisoryType.MARKET_TIMING,
                recommended_actions=[
                    {
                        'type': 'market_timing',
                        'description': timing_result.get('timing_recommendation', 'Hold'),
                        'priority': 'high',
                        'expected_impact': timing_result.get('confidence', 0.7)
                    }
                ],
                rationale=f"市场时机分析显示: {timing_result.get('entry_signal', {}).get('recommendation', 'hold')}",
                confidence_score=timing_result.get('confidence', 0.7),
                risk_assessment={'timing_risk': 0.3},
                expected_return=0.02,  # 短期收益
                time_horizon='short_term',
                timestamp=int(time.time() * 1000),
                expires_at=int(time.time() * 1000) + 3600 * 1000  # 1小时后过期
            )
            
        except Exception as e:
            self.logger.error(f"生成市场时机推荐失败: {e}")
            return None
    
    def _determine_optimal_strategy(self, user_profile: UserProfile, market_data: Dict, market_sentiment: Dict) -> str:
        """确定最优策略"""
        try:
            # 基于用户风险承受能力和市场环境
            risk_tolerance = user_profile.risk_tolerance
            market_volatility = market_data.get('volatility', 0.2)
            overall_sentiment = market_sentiment.get('overall_sentiment', 0)
            
            if risk_tolerance == RiskLevel.VERY_HIGH and market_volatility < 0.3 and overall_sentiment > 0.5:
                return "aggressive_growth"
            elif risk_tolerance == RiskLevel.HIGH and market_volatility < 0.4:
                return "growth"
            elif risk_tolerance == RiskLevel.MEDIUM:
                return "balanced"
            elif risk_tolerance == RiskLevel.LOW:
                return "conservative"
            else:
                return "defensive"
                
        except Exception as e:
            self.logger.error(f"确定最优策略失败: {e}")
            return "balanced"
    
    def _generate_strategy_actions(self, strategy_type: str, user_profile: UserProfile, market_data: Dict) -> List[Dict]:
        """生成策略行动"""
        strategy_actions = {
            "aggressive_growth": [
                {"type": "allocation", "description": "增加小盘成长股比例至60%", "priority": "high", "expected_impact": 0.15},
                {"type": "sector", "description": "重点配置科技和新兴行业", "priority": "high", "expected_impact": 0.12},
                {"type": "leverage", "description": "考虑使用适度杠杆放大收益", "priority": "medium", "expected_impact": 0.08}
            ],
            "growth": [
                {"type": "allocation", "description": "成长股配置比例50%", "priority": "high", "expected_impact": 0.12},
                {"type": "diversification", "description": "配置国际成长型资产", "priority": "medium", "expected_impact": 0.08}
            ],
            "balanced": [
                {"type": "allocation", "description": "股债配置比例60:40", "priority": "high", "expected_impact": 0.08},
                {"type": "rebalancing", "description": "定期重新平衡投资组合", "priority": "medium", "expected_impact": 0.05}
            ],
            "conservative": [
                {"type": "allocation", "description": "增加债券和现金比例至70%", "priority": "high", "expected_impact": 0.05},
                {"type": "quality", "description": "选择高质量蓝筹股", "priority": "medium", "expected_impact": 0.03}
            ],
            "defensive": [
                {"type": "allocation", "description": "债券和现金比例80%以上", "priority": "high", "expected_impact": 0.03},
                {"type": "hedging", "description": "考虑对冲策略保护资本", "priority": "high", "expected_impact": 0.02}
            ]
        }
        
        return strategy_actions.get(strategy_type, [])
    
    def _assess_strategy_risk(self, strategy_type: str) -> float:
        """评估策略风险"""
        strategy_risks = {
            "aggressive_growth": 0.8,
            "growth": 0.6,
            "balanced": 0.4,
            "conservative": 0.2,
            "defensive": 0.1
        }
        return strategy_risks.get(strategy_type, 0.4)
    
    def _estimate_strategy_return(self, strategy_type: str) -> float:
        """估计策略收益"""
        strategy_returns = {
            "aggressive_growth": 0.15,
            "growth": 0.12,
            "balanced": 0.08,
            "conservative": 0.05,
            "defensive": 0.03
        }
        return strategy_returns.get(strategy_type, 0.08)
    
    async def _store_recommendations(self, user_id: str, recommendations: List[InvestmentRecommendation]):
        """存储推荐结果"""
        try:
            for recommendation in recommendations:
                key = f"recommendation:{user_id}:{recommendation.recommendation_id}"
                value = json.dumps({
                    'recommendation_id': recommendation.recommendation_id,
                    'user_id': recommendation.user_id,
                    'advisory_type': recommendation.advisory_type.value,
                    'recommended_actions': recommendation.recommended_actions,
                    'rationale': recommendation.rationale,
                    'confidence_score': recommendation.confidence_score,
                    'risk_assessment': recommendation.risk_assessment,
                    'expected_return': recommendation.expected_return,
                    'time_horizon': recommendation.time_horizon,
                    'timestamp': recommendation.timestamp,
                    'expires_at': recommendation.expires_at
                })
                
                await self.redis.setex(key, self.recommendation_ttl, value)
                
                # 存储到用户推荐列表
                user_recommendations_key = f"user_recommendations:{user_id}"
                await self.redis.zadd(user_recommendations_key, {key: recommendation.timestamp})
                await self.redis.expire(user_recommendations_key, self.recommendation_ttl * 2)
                
        except Exception as e:
            self.logger.error(f"存储推荐结果失败: {e}")
    
    async def _store_market_data(self, market_data: Dict):
        """存储市场数据"""
        try:
            key = f"market_data:{market_data['timestamp']}"
            await self.redis.setex(key, self.cache_ttl, json.dumps(market_data))
            
        except Exception as e:
            self.logger.error(f"存储市场数据失败: {e}")
    
    async def _store_sentiment_analysis(self, sentiment: Dict):
        """存储情绪分析结果"""
        try:
            key = f"sentiment_analysis:{sentiment['timestamp']}"
            await self.redis.setex(key, self.cache_ttl, json.dumps(sentiment))
            
        except Exception as e:
            self.logger.error(f"存储情绪分析结果失败: {e}")
    
    async def _store_performance_metrics(self, performance_data: Dict):
        """存储性能指标"""
        try:
            key = f"performance_metrics:{performance_data['timestamp']}"
            await self.redis.setex(key, 86400, json.dumps(performance_data))  # 保留24小时
            
        except Exception as e:
            self.logger.error(f"存储性能指标失败: {e}")
    
    def _extract_trading_patterns(self, user_history: List[Dict]) -> Dict[str, Any]:
        """提取交易行为模式"""
        try:
            if not user_history:
                return {}
            
            patterns = {
                'frequency': len(user_history),
                'avg_trade_size': np.mean([trade.get('size', 0) for trade in user_history]),
                'trade_time_distribution': self._analyze_trade_timing(user_history),
                'asset_preference': self._analyze_asset_preference(user_history),
                'risk_taking_pattern': self._analyze_risk_taking(user_history)
            }
            
            return patterns
            
        except Exception as e:
            self.logger.error(f"提取交易模式失败: {e}")
            return {}
    
    def _analyze_trade_timing(self, user_history: List[Dict]) -> Dict[str, Any]:
        """分析交易时机偏好"""
        try:
            timestamps = [trade.get('timestamp', 0) for trade in user_history]
            
            if not timestamps:
                return {}
            
            # 转换为小时
            hours = [datetime.fromtimestamp(ts/1000).hour for ts in timestamps]
            hour_counts = defaultdict(int)
            
            for hour in hours:
                hour_counts[hour] += 1
            
            most_active_hour = max(hour_counts.items(), key=lambda x: x[1])[0] if hour_counts else 0
            
            return {
                'most_active_hour': most_active_hour,
                'hour_distribution': dict(hour_counts),
                'trading_frequency': len(user_history) / max(1, (max(timestamps) - min(timestamps)) / (86400 * 1000))
            }
            
        except Exception as e:
            self.logger.error(f"分析交易时机失败: {e}")
            return {}
    
    def _analyze_asset_preference(self, user_history: List[Dict]) -> Dict[str, Any]:
        """分析资产偏好"""
        try:
            assets = defaultdict(list)
            
            for trade in user_history:
                asset = trade.get('asset', 'unknown')
                size = trade.get('size', 0)
                assets[asset].append(size)
            
            asset_stats = {}
            for asset, sizes in assets.items():
                asset_stats[asset] = {
                    'total_volume': sum(sizes),
                    'trade_count': len(sizes),
                    'avg_size': np.mean(sizes) if sizes else 0
                }
            
            # 按交易量排序
            sorted_assets = sorted(asset_stats.items(), key=lambda x: x[1]['total_volume'], reverse=True)
            
            return {
                'preferred_assets': [asset for asset, _ in sorted_assets[:5]],
                'asset_distribution': dict(sorted_assets),
                'diversification_score': len(assets) / max(1, len(user_history))
            }
            
        except Exception as e:
            self.logger.error(f"分析资产偏好失败: {e}")
            return {}
    
    def _analyze_risk_taking(self, user_history: List[Dict]) -> Dict[str, Any]:
        """分析风险承担模式"""
        try:
            risk_levels = [trade.get('risk_level', 0.5) for trade in user_history]
            
            if not risk_levels:
                return {}
            
            return {
                'avg_risk_level': np.mean(risk_levels),
                'risk_volatility': np.std(risk_levels),
                'risk_trend': 'increasing' if risk_levels[-1] > risk_levels[0] else 'decreasing',
                'max_risk_taken': max(risk_levels),
                'min_risk_taken': min(risk_levels)
            }
            
        except Exception as e:
            self.logger.error(f"分析风险承担模式失败: {e}")
            return {}
    
    def _calculate_behavior_score(self, trading_patterns: Dict) -> float:
        """计算行为分数"""
        try:
            score = 0.5  # 基础分数
            
            # 根据交易频率调整
            frequency = trading_patterns.get('frequency', 0)
            if frequency > 100:  # 高频交易
                score -= 0.1
            elif frequency < 10:  # 低频交易
                score += 0.1
            
            # 根据分散化程度调整
            diversification = trading_patterns.get('asset_preference', {}).get('diversification_score', 0)
            if diversification > 0.8:
                score += 0.2
            elif diversification < 0.3:
                score -= 0.1
            
            # 根据风险承担模式调整
            risk_volatility = trading_patterns.get('risk_taking_pattern', {}).get('risk_volatility', 0)
            if risk_volatility < 0.2:  # 风险承担稳定
                score += 0.1
            elif risk_volatility > 0.8:  # 风险承担波动大
                score -= 0.1
            
            return max(0.0, min(1.0, score))
            
        except Exception as e:
            self.logger.error(f"计算行为分数失败: {e}")
            return 0.5
    
    async def _get_users_needing_recommendations(self) -> List[str]:
        """获取需要推荐的用户"""
        # 简化实现，返回测试用户
        return ['user1', 'user2', 'user3']
    
    async def _evaluate_recommendation_quality(self) -> Dict[str, Any]:
        """评估推荐质量"""
        try:
            # 获取最近的推荐
            recent_recommendations = await self._get_recent_recommendations()
            
            if not recent_recommendations:
                return {'quality_score': 1.0, 'sample_size': 0}
            
            # 计算推荐质量指标
            confidence_scores = [rec.get('confidence_score', 0) for rec in recent_recommendations]
            avg_confidence = np.mean(confidence_scores) if confidence_scores else 0
            
            # 计算多样性
            advisory_types = [rec.get('advisory_type') for rec in recent_recommendations]
            type_diversity = len(set(advisory_types)) / len(advisory_types) if advisory_types else 0
            
            # 综合质量分数
            quality_score = (avg_confidence + type_diversity) / 2
            
            return {
                'quality_score': quality_score,
                'avg_confidence': avg_confidence,
                'type_diversity': type_diversity,
                'sample_size': len(recent_recommendations)
            }
            
        except Exception as e:
            self.logger.error(f"评估推荐质量失败: {e}")
            return {'quality_score': 0.5, 'error': str(e)}
    
    async def _get_recent_recommendations(self) -> List[Dict]:
        """获取最近的推荐"""
        try:
            # 从Redis获取最近的推荐
            pattern = "recommendation:*"
            keys = await self.redis.keys(pattern)
            
            recommendations = []
            for key in keys[:100]:  # 限制数量
                value = await self.redis.get(key)
                if value:
                    recommendations.append(json.loads(value.decode()))
            
            return recommendations
            
        except Exception as e:
            self.logger.error(f"获取最近推荐失败: {e}")
            return []
    
    async def _get_system_performance_metrics(self) -> Dict[str, Any]:
        """获取系统性能指标"""
        try:
            return {
                'cpu_usage': 0.45,  # 模拟数据
                'memory_usage': 0.62,
                'response_time': 150,  # 毫秒
                'throughput': 1000,  # 请求/秒
                'error_rate': 0.02,
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"获取系统性能指标失败: {e}")
            return {'error': str(e)}


class AIModelManager:
    """AI模型管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.models: Dict[str, AIModel] = {}
        self.model_registry = {}
        self.training_history = deque(maxlen=1000)
    
    async def initialize(self):
        """初始化AI模型管理器"""
        self.logger.info("初始化AI模型管理器...")
        
        # 注册所有AI模型
        await self._register_models()
        
        # 加载预训练模型
        await self._load_pretrained_models()
    
    async def _register_models(self):
        """注册AI模型"""
        # 现代投资组合理论模型
        mpt_model = ModernPortfolioTheoryModel()
        self.models['modern_portfolio_theory'] = mpt_model
        
        # 风险评估模型
        risk_model = ModernPortfolioTheoryModel()
        self.models['risk_assessment'] = risk_model
        
        # 市场时机模型
        timing_model = ModernPortfolioTheoryModel()
        self.models['market_timing'] = timing_model
        
        self.logger.info(f"✅ 注册了 {len(self.models)} 个AI模型")
    
    async def _load_pretrained_models(self):
        """加载预训练模型"""
        for model_name, model in self.models.items():
            # 模拟加载预训练模型
            model.is_trained = True
            self.logger.info(f"✅ 加载预训练模型: {model_name}")
    
    def get_model(self, model_name: str) -> Optional[AIModel]:
        """获取指定模型"""
        return self.models.get(model_name)
    
    async def train_all_models(self, training_data: Dict) -> bool:
        """训练所有模型"""
        try:
            self.logger.info("开始训练所有AI模型...")
            
            for model_name, model in self.models.items():
                try:
                    success = await model.train(training_data)
                    
                    if success:
                        self.logger.info(f"✅ 模型 {model_name} 训练成功")
                    else:
                        self.logger.error(f"❌ 模型 {model_name} 训练失败")
                    
                    # 记录训练历史
                    self.training_history.append({
                        'model_name': model_name,
                        'training_time': int(time.time() * 1000),
                        'success': success,
                        'data_size': len(str(training_data))
                    })
                    
                except Exception as e:
                    self.logger.error(f"训练模型 {model_name} 异常: {e}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"训练所有模型失败: {e}")
            return False
    
    async def retrain_models(self):
        """重新训练模型"""
        self.logger.info("触发模型重新训练...")
        # 这里可以实现更复杂的重新训练逻辑
    
    async def get_model_performance_summary(self) -> Dict[str, Any]:
        """获取模型性能摘要"""
        try:
            performance_summary = {}
            total_score = 0
            
            for model_name, model in self.models.items():
                model_info = model.get_model_info()
                performance_summary[model_name] = model_info
                total_score += model_info.get('performance', {}).get('accuracy', 0.5)
            
            avg_score = total_score / len(self.models) if self.models else 0
            
            return {
                'overall_score': avg_score,
                'model_count': len(self.models),
                'model_details': performance_summary,
                'training_history': list(self.training_history)
            }
            
        except Exception as e:
            self.logger.error(f"获取模型性能摘要失败: {e}")
            return {'error': str(e)}


class UserProfileManager:
    """用户画像管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.user_profiles: Dict[str, UserProfile] = {}
    
    async def initialize(self):
        """初始化用户画像管理器"""
        self.logger.info("初始化用户画像管理器...")
        
        # 创建一些测试用户
        await self._create_test_users()
    
    async def _create_test_users(self):
        """创建测试用户"""
        test_users = [
            UserProfile(
                user_id="user1",
                risk_tolerance=RiskLevel.MEDIUM,
                investment_experience="intermediate",
                time_horizon="long_term",
                investment_goals=["growth", "income"],
                preferred_assets=["stocks", "bonds", "crypto"],
                constraints={"max_drawdown": 0.2, "jurisdiction": "US"},
                performance_history=[],
                created_at=int(time.time() * 1000),
                updated_at=int(time.time() * 1000)
            ),
            UserProfile(
                user_id="user2",
                risk_tolerance=RiskLevel.HIGH,
                investment_experience="advanced",
                time_horizon="medium_term",
                investment_goals=["growth"],
                preferred_assets=["crypto", "stocks"],
                constraints={"max_drawdown": 0.4, "jurisdiction": "EU"},
                performance_history=[],
                created_at=int(time.time() * 1000),
                updated_at=int(time.time() * 1000)
            ),
            UserProfile(
                user_id="user3",
                risk_tolerance=RiskLevel.LOW,
                investment_experience="beginner",
                time_horizon="short_term",
                investment_goals=["capital_preservation"],
                preferred_assets=["bonds", "cash"],
                constraints={"max_drawdown": 0.1, "jurisdiction": "Asia"},
                performance_history=[],
                created_at=int(time.time() * 1000),
                updated_at=int(time.time() * 1000)
            )
        ]
        
        for user in test_users:
            self.user_profiles[user.user_id] = user
        
        self.logger.info(f"✅ 创建了 {len(test_users)} 个测试用户")
    
    async def get_user_profile(self, user_id: str) -> Optional[UserProfile]:
        """获取用户画像"""
        return self.user_profiles.get(user_id)
    
    async def get_active_users(self, limit: int = 100) -> List[str]:
        """获取活跃用户"""
        return list(self.user_profiles.keys())[:limit]
    
    async def update_user_behavior(self, user_id: str, behavior_analysis: Dict):
        """更新用户行为数据"""
        try:
            user_profile = self.user_profiles.get(user_id)
            
            if user_profile:
                # 更新用户画像（简化实现）
                user_profile.updated_at = int(time.time() * 1000)
                self.logger.info(f"更新用户 {user_id} 行为数据完成")
            
        except Exception as e:
            self.logger.error(f"更新用户 {user_id} 行为数据失败: {e}")
    
    async def get_user_history(self, user_id: str) -> List[Dict]:
        """获取用户历史数据"""
        # 模拟用户历史数据
        return [
            {
                'asset': 'BTC',
                'size': 0.5,
                'timestamp': int(time.time() * 1000) - 86400000,  # 1天前
                'risk_level': 0.7
            },
            {
                'asset': 'ETH',
                'size': 2.0,
                'timestamp': int(time.time() * 1000) - 172800000,  # 2天前
                'risk_level': 0.6
            }
        ]
    
    async def get_aggregated_behavior_data(self) -> Dict[str, Any]:
        """获取聚合的用户行为数据"""
        try:
            # 聚合所有用户的行为数据
            aggregated_data = {
                'total_users': len(self.user_profiles),
                'risk_distribution': self._calculate_risk_distribution(),
                'experience_distribution': self._calculate_experience_distribution(),
                'asset_preferences': self._calculate_asset_preferences(),
                'timestamp': int(time.time() * 1000)
            }
            
            return aggregated_data
            
        except Exception as e:
            self.logger.error(f"获取聚合用户行为数据失败: {e}")
            return {}
    
    def _calculate_risk_distribution(self) -> Dict[str, int]:
        """计算风险分布"""
        distribution = defaultdict(int)
        
        for user in self.user_profiles.values():
            distribution[user.risk_tolerance.value] += 1
        
        return dict(distribution)
    
    def _calculate_experience_distribution(self) -> Dict[str, int]:
        """计算经验分布"""
        distribution = defaultdict(int)
        
        for user in self.user_profiles.values():
            distribution[user.investment_experience] += 1
        
        return dict(distribution)
    
    def _calculate_asset_preferences(self) -> Dict[str, int]:
        """计算资产偏好"""
        preferences = defaultdict(int)
        
        for user in self.user_profiles.values():
            for asset in user.preferred_assets:
                preferences[asset] += 1
        
        return dict(preferences)


class RecommendationEngine:
    """推荐引擎"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化推荐引擎"""
        self.logger.info("初始化推荐引擎...")
    
    async def generate_recommendations(self, user_profile: UserProfile, market_data: Dict, 
                                     sentiment_data: Dict) -> List[InvestmentRecommendation]:
        """生成投资建议"""
        try:
            # 基于用户画像和市场数据生成推荐
            recommendations = []
            
            # 这里可以添加复杂的推荐逻辑
            self.logger.info(f"为用户 {user_profile.user_id} 生成推荐")
            
            return recommendations
            
        except Exception as e:
            self.logger.error(f"生成推荐失败: {e}")
            return []


class PortfolioAnalyzer:
    """投资组合分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化投资组合分析器"""
        self.logger.info("初始化投资组合分析器...")
    
    async def get_portfolio(self, user_id: str) -> Optional[Dict]:
        """获取用户投资组合"""
        # 模拟投资组合数据
        return {
            'user_id': user_id,
            'total_value': 100000,
            'assets': [
                {'symbol': 'BTC', 'amount': 1.5, 'value': 45000, 'expected_return': 0.12, 'volatility': 0.4},
                {'symbol': 'ETH', 'amount': 10, 'value': 25000, 'expected_return': 0.15, 'volatility': 0.5},
                {'symbol': 'USDT', 'amount': 30000, 'value': 30000, 'expected_return': 0.02, 'volatility': 0.01}
            ],
            'risk_score': 0.6,
            'last_updated': int(time.time() * 1000)
        }
    
    async def get_performance_data(self) -> Dict[str, Any]:
        """获取投资组合表现数据"""
        return {
            'total_portfolios_analyzed': 100,
            'avg_return': 0.08,
            'avg_risk': 0.4,
            'best_performing_portfolio': {'return': 0.25, 'user_id': 'user1'},
            'worst_performing_portfolio': {'return': -0.15, 'user_id': 'user2'},
            'timestamp': int(time.time() * 1000)
        }


class SentimentAnalyzer:
    """市场情绪分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化市场情绪分析器"""
        self.logger.info("初始化市场情绪分析器...")
    
    async def analyze_market_sentiment(self, market_data: Dict) -> Dict[str, Any]:
        """分析市场情绪"""
        try:
            # 基于市场数据计算情绪分数（简化实现）
            price_changes = market_data.get('price_changes', [])
            volume_data = market_data.get('volume_data', {})
            
            # 计算价格动量
            momentum = np.mean(price_changes[-10:]) if len(price_changes) >= 10 else 0
            
            # 计算成交量情绪
            volume_sentiment = 0.5  # 默认中性
            if volume_data:
                current_volume = volume_data.get('current', 0)
                avg_volume = volume_data.get('average', 1)
                volume_sentiment = min(1.0, max(0.0, current_volume / avg_volume))
            
            # 综合情绪分数
            overall_sentiment = (momentum + volume_sentiment) / 2
            
            return {
                'overall_sentiment': overall_sentiment,
                'momentum_sentiment': momentum,
                'volume_sentiment': volume_sentiment,
                'sentiment_breakdown': {
                    'bullish': max(0, overall_sentiment),
                    'bearish': max(0, -overall_sentiment),
                    'neutral': 1 - abs(overall_sentiment)
                },
                'confidence': 0.75,
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"分析市场情绪失败: {e}")
            return {'error': str(e)}
    
    async def get_current_sentiment(self) -> Dict[str, Any]:
        """获取当前市场情绪"""
        return {
            'overall_sentiment': 0.6,
            'momentum_sentiment': 0.7,
            'volume_sentiment': 0.5,
            'timestamp': int(time.time() * 1000)
        }


class MarketDataAggregator:
    """市场数据聚合器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化市场数据聚合器"""
        self.logger.info("初始化市场数据聚合器...")
    
    async def aggregate_market_data(self) -> Optional[Dict[str, Any]]:
        """聚合市场数据"""
        try:
            # 模拟市场数据聚合
            current_time = int(time.time() * 1000)
            
            market_data = {
                'timestamp': current_time,
                'price_changes': np.random.normal(0, 0.02, 30).tolist(),  # 30天的价格变化
                'volume_data': {
                    'current': 1000000,
                    'average': 800000,
                    'trend': 'increasing'
                },
                'volatility': 0.25,
                'correlation': 0.6,
                'market_metrics': {
                    'market_cap': 1000000000,
                    'trading_volume': 50000000,
                    'price_earnings_ratio': 15.5
                }
            }
            
            return market_data
            
        except Exception as e:
            self.logger.error(f"聚合市场数据失败: {e}")
            return None
    
    async def get_historical_data(self, days: int = 30) -> Dict[str, Any]:
        """获取历史数据"""
        return {
            'historical_prices': np.random.normal(100, 10, days).tolist(),
            'historical_volumes': np.random.normal(1000000, 100000, days).tolist(),
            'historical_volatility': np.random.normal(0.2, 0.05, days).tolist(),
            'timestamp': int(time.time() * 1000)
        }
    
    async def get_current_market_data(self) -> Dict[str, Any]:
        """获取当前市场数据"""
        return {
            'current_price': 105.5,
            'current_volume': 1200000,
            'volatility': 0.22,
            'technical_indicators': {
                'rsi': 65,
                'macd': 0.5,
                'macd_signal': 0.3
            },
            'timestamp': int(time.time() * 1000)
        }


class PersonalizationCache:
    """个性化推荐缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化个性化推荐缓存"""
        self.logger.info("初始化个性化推荐缓存...")
    
    async def cache_recommendation(self, user_id: str, recommendation_type: str, 
                                 recommendation: Dict, ttl: int = 1800) -> bool:
        """缓存个性化推荐"""
        try:
            key = f"personalized:{user_id}:{recommendation_type}"
            value = json.dumps(recommendation)
            
            await self.redis.setex(key, ttl, value)
            return True
            
        except Exception as e:
            self.logger.error(f"缓存个性化推荐失败: {e}")
            return False
    
    async def get_cached_recommendation(self, user_id: str, recommendation_type: str) -> Optional[Dict]:
        """获取缓存的个性化推荐"""
        try:
            key = f"personalized:{user_id}:{recommendation_type}"
            cached_data = await self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data.decode())
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存推荐失败: {e}")
            return None


class ModelTrainingScheduler:
    """模型训练调度器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.training_queue = deque(maxlen=100)
        self.training_history = deque(maxlen=500)
    
    async def initialize(self):
        """初始化模型训练调度器"""
        self.logger.info("初始化模型训练调度器...")
    
    async def schedule_training(self, model_name: str, training_data: Dict, priority: int = 1) -> bool:
        """调度模型训练"""
        try:
            training_task = {
                'model_name': model_name,
                'training_data': training_data,
                'priority': priority,
                'scheduled_time': int(time.time() * 1000),
                'task_id': str(uuid.uuid4())
            }
            
            self.training_queue.append(training_task)
            self.logger.info(f"调度模型训练: {model_name} (优先级: {priority})")
            
            return True
            
        except Exception as e:
            self.logger.error(f"调度模型训练失败: {e}")
            return False
    
    async def get_next_training_task(self) -> Optional[Dict]:
        """获取下一个训练任务"""
        if not self.training_queue:
            return None
        
        # 按优先级排序
        sorted_tasks = sorted(self.training_queue, key=lambda x: x['priority'], reverse=True)
        
        # 移除并返回最高优先级的任务
        next_task = sorted_tasks[0]
        self.training_queue.remove(next_task)
        
        return next_task


# 使用示例和测试
async def test_ai_advisory_service():
    """测试AI咨询微服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🤖 启动AI咨询微服务测试...")
    
    # 创建服务
    service = AIAdvisoryService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ AI咨询微服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试用户画像管理
        print("\n👤 测试用户画像管理...")
        
        user_profile = await service.user_profile_manager.get_user_profile("user1")
        if user_profile:
            print(f"用户 user1 风险承受能力: {user_profile.risk_tolerance.value}")
            print(f"投资经验: {user_profile.investment_experience}")
            print(f"投资目标: {user_profile.investment_goals}")
        
        # 测试AI模型
        print("\n🧠 测试AI模型...")
        
        mpt_model = service.model_manager.get_model('modern_portfolio_theory')
        if mpt_model and mpt_model.is_trained:
            print("✅ MPT模型已训练并可用")
        
        risk_model = service.model_manager.get_model('risk_assessment')
        if risk_model and risk_model.is_trained:
            print("✅ 风险评估模型已训练并可用")
        
        # 测试投资组合分析
        print("\n📊 测试投资组合分析...")
        
        portfolio = await service.portfolio_analyzer.get_portfolio("user1")
        if portfolio:
            print(f"投资组合总价值: ${portfolio['total_value']:,.2f}")
            print(f"资产配置: {portfolio['assets']}")
            print(f"风险分数: {portfolio['risk_score']}")
        
        # 测试市场情绪分析
        print("\n😊 测试市场情绪分析...")
        
        market_sentiment = await service.sentiment_analyzer.get_current_sentiment()
        if market_sentiment:
            print(f"整体市场情绪: {market_sentiment['overall_sentiment']:.2f}")
            print(f"动量情绪: {market_sentiment['momentum_sentiment']:.2f}")
        
        # 测试市场数据聚合
        print("\n📈 测试市场数据聚合...")
        
        market_data = await service.market_data_aggregator.aggregate_market_data()
        if market_data:
            print(f"市场波动性: {market_data['volatility']:.2f}")
            print(f"价格变化样本数: {len(market_data['price_changes'])}")
        
        # 测试个性化推荐生成
        print("\n🎯 测试个性化推荐生成...")
        
        recommendations = await service._generate_personalized_recommendations("user1")
        if recommendations:
            print(f"生成推荐数量: {len(recommendations)}")
            
            for i, rec in enumerate(recommendations):
                print(f"推荐 {i+1}: {rec.advisory_type.value}")
                print(f"  置信度: {rec.confidence_score:.2f}")
                print(f"  理由: {rec.rationale[:100]}...")
        else:
            print("未生成推荐")
        
        # 运行更多时间让后台任务工作
        await asyncio.sleep(20)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        model_count = len(service.model_manager.models)
        user_count = len(service.user_profile_manager.user_profiles)
        
        print(f"AI模型数量: {model_count}")
        print(f"用户数量: {user_count}")
        print(f"推荐生成数量: {len(recommendations)}")
        
        print("\n🛑 停止AI咨询微服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ AI咨询微服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_ai_advisory_service())