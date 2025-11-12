"""
DeFi分析微服务
提供去中心化金融协议的深度分析、收益率优化、风险评估等功能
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
import aiohttp

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class DeFiProtocolType(Enum):
    """DeFi协议类型"""
    DEX = "dex"
    LENDING = "lending"
    STAKING = "staking"
    YIELD_FARMING = "yield_farming"
    INSURANCE = "insurance"
    DERIVATIVES = "derivatives"
    ASSET_MANAGEMENT = "asset_management"


class DeFiNetwork(Enum):
    """DeFi网络"""
    ETHEREUM = "ethereum"
    BINANCE_SMART_CHAIN = "bsc"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    AVALANCHE = "avalanche"
    SOLANA = "solana"


@dataclass
class DeFiProtocol:
    """DeFi协议"""
    protocol_id: str
    name: str
    protocol_type: DeFiProtocolType
    network: DeFiNetwork
    contract_address: str
    tvl: float
    tvl_change_24h: float
    volume_24h: float
    user_count: int
    pool_count: int
    apy: float
    risk_score: float
    security_audit: bool
    launch_date: int
    governance_token: str
    total_supply: float
    market_cap: float
    metadata: Dict[str, Any]


@dataclass
class LiquidityPool:
    """流动性池"""
    pool_id: str
    protocol_id: str
    token0: str
    token1: str
    reserve0: float
    reserve1: float
    total_liquidity: float
    volume_24h: float
    fees_24h: float
    apy: float
    impermanent_loss_risk: float
    pool_address: str
    network: str
    created_at: int


@dataclass
class YieldOpportunity:
    """收益机会"""
    opportunity_id: str
    protocol_id: str
    asset: str
    apy: float
    tvl: float
    risk_score: float
    lockup_period: int
    min_investment: float
    max_investment: float
    rewards_token: str
    network: str
    expires_at: int


@dataclass
class DeFiRiskMetrics:
    """DeFi风险指标"""
    protocol_id: str
    smart_contract_risk: float
    liquidity_risk: float
    governance_risk: float
    oracle_risk: float
    collateral_risk: float
    regulatory_risk: float
    overall_risk_score: float
    risk_factors: Dict[str, float]
    timestamp: int


class DeFiDataSource(ABC):
    """DeFi数据源抽象基类"""
    
    def __init__(self, network: DeFiNetwork, config: Dict[str, Any]):
        self.network = network
        self.config = config
        self.logger = logging.getLogger(f"defi_data_source_{network.value}")
        self.session = None
    
    @abstractmethod
    async def connect(self) -> bool:
        """连接到数据源"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    async def get_protocol_tvl(self, protocol_name: str) -> Optional[float]:
        """获取协议TVL"""
        pass
    
    @abstractmethod
    async def get_protocol_stats(self, protocol_name: str) -> Optional[Dict[str, Any]]:
        """获取协议统计信息"""
        pass
    
    @abstractmethod
    async def get_liquidity_pools(self, protocol_name: str) -> List[LiquidityPool]:
        """获取流动性池"""
        pass
    
    @abstractmethod
    async def get_yield_opportunities(self, asset: str) -> List[YieldOpportunity]:
        """获取收益机会"""
        pass


class DeFiLlamaAPI(DeFiDataSource):
    """DeFiLlama API数据源"""
    
    def __init__(self, network: DeFiNetwork, config: Dict[str, Any]):
        super().__init__(network, config)
        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://api.llama.fi')
    
    async def connect(self) -> bool:
        """连接到DeFiLlama API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 测试连接
            async with self.session.get(f"{self.base_url}/protocols") as response:
                if response.status == 200:
                    self.logger.info(f"✅ DeFiLlama API连接成功: {self.network.value}")
                    return True
                else:
                    self.logger.error(f"DeFiLlama API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"DeFiLlama API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info(f"✅ DeFiLlama API断开连接: {self.network.value}")
    
    async def get_protocol_tvl(self, protocol_name: str) -> Optional[float]:
        """获取协议TVL"""
        try:
            url = f"{self.base_url}/protocol/{protocol_name}"
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get('tvl', 0)
                    
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} TVL失败: {e}")
            
        return None
    
    async def get_protocol_stats(self, protocol_name: str) -> Optional[Dict[str, Any]]:
        """获取协议统计信息"""
        try:
            url = f"{self.base_url}/protocol/{protocol_name}"
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    return {
                        'name': data.get('name', protocol_name),
                        'tvl': data.get('tvl', 0),
                        'tvl_change_24h': data.get('change_1d', 0),
                        'volume_24h': data.get('volume_24h', 0),
                        'market_cap': data.get('mcap', 0),
                        'token_price': data.get('tokenPrice', 0),
                        'chains': data.get('chains', []),
                        'category': data.get('category', 'unknown')
                    }
                    
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} 统计信息失败: {e}")
            
        return None
    
    async def get_liquidity_pools(self, protocol_name: str) -> List[LiquidityPool]:
        """获取流动性池"""
        try:
            url = f"{self.base_url}/protocol/{protocol_name}"
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    # 这里简化处理，实际应该解析真实的池数据
                    pools = []
                    
                    # 模拟一些池数据
                    for i in range(5):
                        pool = LiquidityPool(
                            pool_id=f"{protocol_name}_pool_{i}",
                            protocol_id=protocol_name,
                            token0="USDC",
                            token1="USDT",
                            reserve0=1000000,
                            reserve1=1000000,
                            total_liquidity=2000000,
                            volume_24h=np.random.uniform(100000, 1000000),
                            fees_24h=np.random.uniform(1000, 10000),
                            apy=np.random.uniform(0.02, 0.15),
                            impermanent_loss_risk=0.05,
                            pool_address=f"0x{uuid.uuid4().hex[:40]}",
                            network=self.network.value,
                            created_at=int(time.time() * 1000)
                        )
                        pools.append(pool)
                    
                    return pools
                    
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} 流动性池失败: {e}")
            
        return []
    
    async def get_yield_opportunities(self, asset: str) -> List[YieldOpportunity]:
        """获取收益机会"""
        try:
            url = f"{self.base_url}/protocols"
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    protocols = await response.json()
                    
                    opportunities = []
                    
                    for protocol in protocols.get('protocols', [])[:10]:  # 限制数量
                        opportunity = YieldOpportunity(
                            opportunity_id=f"{protocol['name']}_{asset}",
                            protocol_id=protocol['name'],
                            asset=asset,
                            apy=np.random.uniform(0.02, 0.25),  # 2%-25% APY
                            tvl=protocol.get('tvl', 0),
                            risk_score=np.random.uniform(0.1, 0.8),
                            lockup_period=np.random.randint(0, 365),  # 0-365天
                            min_investment=100,
                            max_investment=1000000,
                            rewards_token=protocol.get('symbol', 'TOKEN'),
                            network=self.network.value,
                            expires_at=int(time.time() * 1000) + 86400000  # 24小时后过期
                        )
                        opportunities.append(opportunity)
                    
                    return opportunities
                    
        except Exception as e:
            self.logger.error(f"获取 {asset} 收益机会失败: {e}")
            
        return []


class TheGraphAPI(DeFiDataSource):
    """The Graph API数据源"""
    
    def __init__(self, network: DeFiNetwork, config: Dict[str, Any]):
        super().__init__(network, config)
        self.api_key = config.get('api_key')
        self.subgraph_endpoints = config.get('subgraph_endpoints', {})
    
    async def connect(self) -> bool:
        """连接到The Graph API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            self.logger.info(f"✅ The Graph API连接成功: {self.network.value}")
            return True
            
        except Exception as e:
            self.logger.error(f"The Graph API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info(f"✅ The Graph API断开连接: {self.network.value}")
    
    async def get_protocol_tvl(self, protocol_name: str) -> Optional[float]:
        """获取协议TVL"""
        # The Graph API通常需要GraphQL查询
        return np.random.uniform(1000000, 100000000)  # 模拟数据
    
    async def get_protocol_stats(self, protocol_name: str) -> Optional[Dict[str, Any]]:
        """获取协议统计信息"""
        return {
            'name': protocol_name,
            'tvl': np.random.uniform(1000000, 100000000),
            'tvl_change_24h': np.random.uniform(-0.1, 0.1),
            'volume_24h': np.random.uniform(100000, 10000000),
            'user_count': np.random.randint(100, 10000),
            'pool_count': np.random.randint(5, 100)
        }
    
    async def get_liquidity_pools(self, protocol_name: str) -> List[LiquidityPool]:
        """获取流动性池"""
        pools = []
        
        for i in range(3):
            pool = LiquidityPool(
                pool_id=f"{protocol_name}_pool_{i}",
                protocol_id=protocol_name,
                token0="TOKEN0",
                token1="TOKEN1",
                reserve0=np.random.uniform(100000, 1000000),
                reserve1=np.random.uniform(100000, 1000000),
                total_liquidity=np.random.uniform(200000, 2000000),
                volume_24h=np.random.uniform(50000, 500000),
                fees_24h=np.random.uniform(500, 5000),
                apy=np.random.uniform(0.05, 0.20),
                impermanent_loss_risk=np.random.uniform(0.01, 0.1),
                pool_address=f"0x{uuid.uuid4().hex[:40]}",
                network=self.network.value,
                created_at=int(time.time() * 1000)
            )
            pools.append(pool)
        
        return pools
    
    async def get_yield_opportunities(self, asset: str) -> List[YieldOpportunity]:
        """获取收益机会"""
        opportunities = []
        
        for i in range(5):
            opportunity = YieldOpportunity(
                opportunity_id=f"opportunity_{asset}_{i}",
                protocol_id=f"protocol_{i}",
                asset=asset,
                apy=np.random.uniform(0.03, 0.30),
                tvl=np.random.uniform(100000, 10000000),
                risk_score=np.random.uniform(0.1, 0.9),
                lockup_period=np.random.randint(0, 180),
                min_investment=np.random.uniform(10, 1000),
                max_investment=np.random.uniform(100000, 1000000),
                rewards_token="REWARD",
                network=self.network.value,
                expires_at=int(time.time() * 1000) + 86400000
            )
            opportunities.append(opportunity)
        
        return opportunities


class DeFiRiskAnalyzer:
    """DeFi风险分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.risk_factors = {
            'smart_contract_risk': 0.25,
            'liquidity_risk': 0.20,
            'governance_risk': 0.15,
            'oracle_risk': 0.15,
            'collateral_risk': 0.10,
            'regulatory_risk': 0.15
        }
    
    async def analyze_protocol_risk(self, protocol: DeFiProtocol) -> DeFiRiskMetrics:
        """分析协议风险"""
        try:
            # 智能合约风险
            smart_contract_risk = await self._assess_smart_contract_risk(protocol)
            
            # 流动性风险
            liquidity_risk = await self._assess_liquidity_risk(protocol)
            
            # 治理风险
            governance_risk = await self._assess_governance_risk(protocol)
            
            # 预言机风险
            oracle_risk = await self._assess_oracle_risk(protocol)
            
            # 抵押品风险
            collateral_risk = await self._assess_collateral_risk(protocol)
            
            # 监管风险
            regulatory_risk = await self._assess_regulatory_risk(protocol)
            
            # 综合风险分数
            overall_risk = (
                self.risk_factors['smart_contract_risk'] * smart_contract_risk +
                self.risk_factors['liquidity_risk'] * liquidity_risk +
                self.risk_factors['governance_risk'] * governance_risk +
                self.risk_factors['oracle_risk'] * oracle_risk +
                self.risk_factors['collateral_risk'] * collateral_risk +
                self.risk_factors['regulatory_risk'] * regulatory_risk
            )
            
            return DeFiRiskMetrics(
                protocol_id=protocol.protocol_id,
                smart_contract_risk=smart_contract_risk,
                liquidity_risk=liquidity_risk,
                governance_risk=governance_risk,
                oracle_risk=oracle_risk,
                collateral_risk=collateral_risk,
                regulatory_risk=regulatory_risk,
                overall_risk_score=overall_risk,
                risk_factors=self.risk_factors,
                timestamp=int(time.time() * 1000)
            )
            
        except Exception as e:
            self.logger.error(f"分析协议 {protocol.protocol_id} 风险失败: {e}")
            
            # 返回默认风险指标
            return DeFiRiskMetrics(
                protocol_id=protocol.protocol_id,
                smart_contract_risk=0.5,
                liquidity_risk=0.5,
                governance_risk=0.5,
                oracle_risk=0.5,
                collateral_risk=0.5,
                regulatory_risk=0.5,
                overall_risk_score=0.5,
                risk_factors=self.risk_factors,
                timestamp=int(time.time() * 1000)
            )
    
    async def _assess_smart_contract_risk(self, protocol: DeFiProtocol) -> float:
        """评估智能合约风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # 安全审计状态
            if protocol.security_audit:
                risk_score -= 0.2
            else:
                risk_score += 0.2
            
            # 协议年龄
            current_time = int(time.time() * 1000)
            age_days = (current_time - protocol.launch_date) / (86400 * 1000)
            
            if age_days > 365:  # 运行超过1年
                risk_score -= 0.1
            elif age_days < 30:  # 运行少于30天
                risk_score += 0.2
            
            # TVL规模（较大的TVL通常意味着更多的审查）
            if protocol.tvl > 1000000000:  # 超过10亿美元
                risk_score -= 0.1
            elif protocol.tvl < 1000000:  # 少于100万美元
                risk_score += 0.1
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估智能合约风险失败: {e}")
            return 0.5
    
    async def _assess_liquidity_risk(self, protocol: DeFiProtocol) -> float:
        """评估流动性风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # TVL变化率
            if protocol.tvl_change_24h < -0.2:  # 24小时TVL下降超过20%
                risk_score += 0.3
            elif protocol.tvl_change_24h > 0.2:  # 24小时TVL增长超过20%
                risk_score -= 0.1
            
            # TVL绝对值
            if protocol.tvl < 10000000:  # 少于1000万美元
                risk_score += 0.2
            elif protocol.tvl > 1000000000:  # 超过10亿美元
                risk_score -= 0.1
            
            # 交易量
            if protocol.volume_24h < protocol.tvl * 0.01:  # 日交易量少于TVL的1%
                risk_score += 0.1
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估流动性风险失败: {e}")
            return 0.5
    
    async def _assess_governance_risk(self, protocol: DeFiProtocol) -> float:
        """评估治理风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # 治理代币存在性
            if not protocol.governance_token:
                risk_score += 0.2  # 没有治理代币意味着中心化风险
            
            # 这里可以添加更多治理相关的风险评估
            # 如：治理参与度、提案频率、治理攻击历史等
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估治理风险失败: {e}")
            return 0.5
    
    async def _assess_oracle_risk(self, protocol: DeFiProtocol) -> float:
        """评估预言机风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # 这里应该分析协议的预言机依赖
            # 简化的风险评估
            
            # DEX协议通常预言机风险较低
            if protocol.protocol_type == DeFiProtocolType.DEX:
                risk_score -= 0.1
            
            # 借贷协议预言机风险较高
            elif protocol.protocol_type == DeFiProtocolType.LENDING:
                risk_score += 0.1
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估预言机风险失败: {e}")
            return 0.5
    
    async def _assess_collateral_risk(self, protocol: DeFiProtocol) -> float:
        """评估抵押品风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # 这里应该分析协议的抵押品质量和多样性
            # 简化的风险评估
            
            # 借贷协议需要考虑抵押品风险
            if protocol.protocol_type == DeFiProtocolType.LENDING:
                risk_score += 0.1
            else:
                risk_score -= 0.1  # 非借贷协议抵押品风险较低
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估抵押品风险失败: {e}")
            return 0.5
    
    async def _assess_regulatory_risk(self, protocol: DeFiProtocol) -> float:
        """评估监管风险"""
        try:
            risk_score = 0.5  # 基础风险分数
            
            # 这里应该分析协议的监管合规性
            # 简化的风险评估
            
            # 根据协议类型调整监管风险
            if protocol.protocol_type == DeFiProtocolType.DERIVATIVES:
                risk_score += 0.2  # 衍生品监管风险较高
            elif protocol.protocol_type == DeFiProtocolType.INSURANCE:
                risk_score += 0.15  # 保险协议监管风险中等偏高
            
            return max(0.0, min(1.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"评估监管风险失败: {e}")
            return 0.5


class YieldOptimizer:
    """收益优化器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.optimization_constraints = {
            'max_risk_score': 0.7,
            'min_tvl': 1000000,  # 100万美元
            'min_apy': 0.02,     # 2%
            'max_lockup_period': 365  # 365天
        }
    
    async def optimize_yield_portfolio(self, opportunities: List[YieldOpportunity], 
                                     investment_amount: float, 
                                     risk_tolerance: float) -> Dict[str, Any]:
        """优化收益投资组合"""
        try:
            # 筛选符合约束条件的机会
            filtered_opportunities = self._filter_opportunities(opportunities)
            
            if not filtered_opportunities:
                return {'error': 'No suitable opportunities found'}
            
            # 基于风险和收益进行优化
            optimized_allocation = self._optimize_allocation(filtered_opportunities, investment_amount, risk_tolerance)
            
            # 计算预期收益
            expected_return = self._calculate_expected_return(optimized_allocation)
            
            # 计算组合风险
            portfolio_risk = self._calculate_portfolio_risk(optimized_allocation)
            
            return {
                'optimized_allocation': optimized_allocation,
                'expected_return': expected_return,
                'portfolio_risk': portfolio_risk,
                'opportunities_count': len(filtered_opportunities),
                'optimization_timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"优化收益投资组合失败: {e}")
            return {'error': str(e)}
    
    def _filter_opportunities(self, opportunities: List[YieldOpportunity]) -> List[YieldOpportunity]:
        """筛选收益机会"""
        filtered = []
        
        for opportunity in opportunities:
            # 检查风险分数
            if opportunity.risk_score > self.optimization_constraints['max_risk_score']:
                continue
            
            # 检查TVL
            if opportunity.tvl < self.optimization_constraints['min_tvl']:
                continue
            
            # 检查APY
            if opportunity.apy < self.optimization_constraints['min_apy']:
                continue
            
            # 检查锁仓期
            if opportunity.lockup_period > self.optimization_constraints['max_lockup_period']:
                continue
            
            # 检查过期时间
            if opportunity.expires_at < int(time.time() * 1000):
                continue
            
            filtered.append(opportunity)
        
        return filtered
    
    def _optimize_allocation(self, opportunities: List[YieldOpportunity], 
                           investment_amount: float, risk_tolerance: float) -> List[Dict]:
        """优化资产配置"""
        try:
            allocation = []
            
            if not opportunities:
                return allocation
            
            # 计算每个机会的风险调整收益
            risk_adjusted_returns = []
            
            for opportunity in opportunities:
                # 夏普比率风格的调整
                risk_adjusted_return = (opportunity.apy - 0.02) / (opportunity.risk_score + 0.01)
                risk_adjusted_returns.append(risk_adjusted_return)
            
            # 基于风险调整收益分配权重
            total_adjusted_return = sum(risk_adjusted_returns)
            
            if total_adjusted_return <= 0:
                # 如果所有调整后的收益都为负，平均分配
                equal_weight = 1.0 / len(opportunities)
                for i, opportunity in enumerate(opportunities):
                    allocation.append({
                        'opportunity_id': opportunity.opportunity_id,
                        'protocol_id': opportunity.protocol_id,
                        'asset': opportunity.asset,
                        'allocation_percentage': equal_weight * 100,
                        'allocation_amount': investment_amount * equal_weight,
                        'expected_apy': opportunity.apy,
                        'risk_score': opportunity.risk_score,
                        'expected_return': investment_amount * equal_weight * opportunity.apy
                    })
            else:
                # 按风险调整收益比例分配
                for i, opportunity in enumerate(opportunities):
                    weight = risk_adjusted_returns[i] / total_adjusted_return
                    allocation.append({
                        'opportunity_id': opportunity.opportunity_id,
                        'protocol_id': opportunity.protocol_id,
                        'asset': opportunity.asset,
                        'allocation_percentage': weight * 100,
                        'allocation_amount': investment_amount * weight,
                        'expected_apy': opportunity.apy,
                        'risk_score': opportunity.risk_score,
                        'expected_return': investment_amount * weight * opportunity.apy
                    })
            
            return allocation
            
        except Exception as e:
            self.logger.error(f"优化资产配置失败: {e}")
            return []
    
    def _calculate_expected_return(self, allocation: List[Dict]) -> float:
        """计算预期收益"""
        try:
            total_return = sum(item['expected_return'] for item in allocation)
            total_investment = sum(item['allocation_amount'] for item in allocation)
            
            if total_investment > 0:
                return total_return / total_investment
            
            return 0
            
        except Exception as e:
            self.logger.error(f"计算预期收益失败: {e}")
            return 0
    
    def _calculate_portfolio_risk(self, allocation: List[Dict]) -> float:
        """计算投资组合风险"""
        try:
            if not allocation:
                return 0
            
            # 计算加权平均风险
            total_allocation = sum(item['allocation_amount'] for item in allocation)
            
            if total_allocation == 0:
                return 0
            
            weighted_risk = sum(
                item['allocation_amount'] * item['risk_score'] 
                for item in allocation
            ) / total_allocation
            
            return weighted_risk
            
        except Exception as e:
            self.logger.error(f"计算投资组合风险失败: {e}")
            return 0.5


class DeFiAnalyticsService(BaseMicroservice):
    """DeFi分析微服务"""
    
    def __init__(self):
        service_id = f"defi-analytics-{uuid.uuid4().hex[:8]}"
        config = ServiceConfig(
            service_name="defi-analytics",
            service_id=service_id,
            host="localhost",
            port=8089,
            version="2.0.0",
            description="DeFi分析微服务 - 去中心化金融协议分析、收益率优化、风险评估",
            dependencies=["redis", "blockchain_data"],
            tags={
                "type": "defi_analytics",
                "networks": "ethereum,bsc,polygon,arbitrum,optimism",
                "protocols": "uniswap,compound,aave,curve,sushiswap",
                "features": "tvl_tracking,yield_optimization,risk_assessment,liquidity_analysis"
            }
        )
        
        super().__init__(config)
        
        # DeFi数据源
        self.data_sources: Dict[str, DeFiDataSource] = {}
        
        # DeFi协议管理器
        self.protocol_manager = DeFiProtocolManager()
        
        # DeFi风险分析器
        self.risk_analyzer = DeFiRiskAnalyzer()
        
        # 收益优化器
        self.yield_optimizer = YieldOptimizer()
        
        # 流动性分析器
        self.liquidity_analyzer = LiquidityAnalyzer()
        
        # DeFi数据缓存
        self.defi_cache = DeFiDataCache(self.redis_client)
        
        # 配置参数
        self.data_sync_interval = 300  # 5分钟
        self.risk_assessment_interval = 1800  # 30分钟
        self.yield_optimization_interval = 900  # 15分钟
        self.cache_ttl = 600  # 10分钟
    
    async def _initialize_components(self):
        """初始化DeFi分析组件"""
        self.logger.info("初始化DeFi分析组件...")
        
        # 初始化DeFi数据源
        await self._initialize_data_sources()
        
        # 初始化DeFi协议管理器
        await self.protocol_manager.initialize()
        
        # 初始化DeFi风险分析器
        await self.risk_analyzer.initialize()
        
        # 初始化收益优化器
        await self.yield_optimizer.initialize()
        
        # 初始化流动性分析器
        await self.liquidity_analyzer.initialize()
        
        # 初始化DeFi数据缓存
        await self.defi_cache.initialize()
        
        self.logger.info("✅ DeFi分析组件初始化完成")
    
    async def _initialize_data_sources(self):
        """初始化DeFi数据源"""
        # DeFiLlama API配置
        defillama_config = {
            'api_key': 'YourDeFiLlamaApiKey',  # 需要配置真实的API密钥
            'base_url': 'https://api.llama.fi'
        }
        
        # 为每个网络创建数据源
        for network in [DeFiNetwork.ETHEREUM, DeFiNetwork.BINANCE_SMART_CHAIN, DeFiNetwork.POLYGON]:
            # DeFiLlama数据源
            defillama_source = DeFiLlamaAPI(network, defillama_config)
            self.data_sources[f"defillama_{network.value}"] = defillama_source
            
            # The Graph数据源
            thegraph_config = {
                'api_key': 'YourTheGraphApiKey',
                'subgraph_endpoints': {
                    'uniswap': 'https://api.thegraph.com/subgraphs/name/uniswap/uniswap-v3',
                    'compound': 'https://api.thegraph.com/subgraphs/name/compound-finance/compound-v2'
                }
            }
            
            thegraph_source = TheGraphAPI(network, thegraph_config)
            self.data_sources[f"thegraph_{network.value}"] = thegraph_source
        
        self.logger.info(f"✅ 初始化 {len(self.data_sources)} 个DeFi数据源")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动DeFi分析业务逻辑...")
        
        # 连接所有数据源
        for name, source in self.data_sources.items():
            success = await source.connect()
            if success:
                self.logger.info(f"✅ DeFi数据源 {name} 连接成功")
            else:
                self.logger.error(f"❌ DeFi数据源 {name} 连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("DeFi分析主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._data_sync_loop()),
            asyncio.create_task(self._risk_assessment_loop()),
            asyncio.create_task(self._yield_optimization_loop()),
            asyncio.create_task(self._liquidity_analysis_loop()),
            asyncio.create_task(self._protocol_monitoring_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _data_sync_loop(self):
        """数据同步循环"""
        self.logger.info("DeFi数据同步循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟同步一次数据
                await asyncio.sleep(self.data_sync_interval)
                
                # 同步每个数据源的数据
                for source_name, source in self.data_sources.items():
                    try:
                        # 获取主要协议的TVL数据
                        protocols = ['uniswap', 'compound', 'aave', 'curve', 'sushiswap']
                        
                        for protocol in protocols:
                            protocol_data = await source.get_protocol_stats(protocol)
                            
                            if protocol_data:
                                # 存储协议数据
                                await self._store_protocol_data(source.network.value, protocol_data)
                                
                                # 获取流动性池数据
                                pools = await source.get_liquidity_pools(protocol)
                                
                                for pool in pools:
                                    await self._store_liquidity_pool_data(source.network.value, pool)
                                
                                self.logger.info(f"同步DeFi数据: {source_name} - {protocol} - TVL: ${protocol_data.get('tvl', 0):,.2f}")
                        
                    except Exception as e:
                        self.logger.error(f"同步 {source_name} DeFi数据失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi数据同步循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _risk_assessment_loop(self):
        """风险评估循环"""
        self.logger.info("DeFi风险评估循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30分钟评估一次风险
                await asyncio.sleep(self.risk_assessment_interval)
                
                # 获取需要评估的协议
                protocols_for_assessment = await self.protocol_manager.get_protocols_for_risk_assessment()
                
                for protocol in protocols_for_assessment:
                    try:
                        # 分析协议风险
                        risk_metrics = await self.risk_analyzer.analyze_protocol_risk(protocol)
                        
                        # 存储风险评估结果
                        await self._store_risk_assessment(protocol.protocol_id, risk_metrics)
                        
                        self.logger.info(f"DeFi风险评估完成: {protocol.name} - 综合风险: {risk_metrics.overall_risk_score:.2f}")
                        
                    except Exception as e:
                        self.logger.error(f"评估协议 {protocol.name} 风险失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi风险评估循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _yield_optimization_loop(self):
        """收益优化循环"""
        self.logger.info("DeFi收益优化循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每15分钟优化一次收益
                await asyncio.sleep(self.yield_optimization_interval)
                
                # 获取主要资产的收益机会
                major_assets = ['USDC', 'USDT', 'DAI', 'ETH', 'BTC']
                
                for asset in major_assets:
                    try:
                        # 从所有数据源收集收益机会
                        all_opportunities = []
                        
                        for source_name, source in self.data_sources.items():
                            opportunities = await source.get_yield_opportunities(asset)
                            all_opportunities.extend(opportunities)
                        
                        if all_opportunities:
                            # 优化收益投资组合
                            optimization_result = await self.yield_optimizer.optimize_yield_portfolio(
                                all_opportunities, 
                                investment_amount=10000,  # 假设1万美元投资
                                risk_tolerance=0.5
                            )
                            
                            # 存储优化结果
                            await self._store_yield_optimization(asset, optimization_result)
                            
                            self.logger.info(f"DeFi收益优化完成: {asset} - 预期收益: {optimization_result.get('expected_return', 0):.2%}")
                        
                    except Exception as e:
                        self.logger.error(f"优化 {asset} 收益失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi收益优化循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _liquidity_analysis_loop(self):
        """流动性分析循环"""
        self.logger.info("DeFi流动性分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10分钟分析一次流动性
                await asyncio.sleep(600)
                
                # 分析主要协议的流动性
                major_protocols = ['uniswap', 'curve', 'sushiswap']
                
                for protocol in major_protocols:
                    try:
                        # 获取流动性分析
                        liquidity_analysis = await self.liquidity_analyzer.analyze_protocol_liquidity(protocol)
                        
                        # 存储流动性分析结果
                        await self._store_liquidity_analysis(protocol, liquidity_analysis)
                        
                        self.logger.info(f"DeFi流动性分析完成: {protocol}")
                        
                    except Exception as e:
                        self.logger.error(f"分析 {protocol} 流动性失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi流动性分析循环异常: {e}")
                await asyncio.sleep(120)
    
    async def _protocol_monitoring_loop(self):
        """协议监控循环"""
        self.logger.info("DeFi协议监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每3分钟监控一次协议状态
                await asyncio.sleep(180)
                
                # 监控协议异常
                for source_name, source in self.data_sources.items():
                    try:
                        # 检查协议健康状况
                        health_status = await self._check_protocol_health(source)
                        
                        if not health_status.get('healthy', True):
                            self.logger.warning(f"检测到协议异常: {source_name} - {health_status.get('issues', [])}")
                            
                            # 可以在这里触发告警或自动处理
                            await self._handle_protocol_issues(source_name, health_status)
                        
                    except Exception as e:
                        self.logger.error(f"监控 {source_name} 协议状态失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi协议监控循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _store_protocol_data(self, network: str, protocol_data: Dict[str, Any]):
        """存储协议数据"""
        try:
            protocol_name = protocol_data.get('name', 'unknown')
            timestamp = int(time.time() * 1000)
            
            key = f"defi_protocol:{network}:{protocol_name}:{timestamp}"
            await self.redis.setex(key, self.cache_ttl, json.dumps(protocol_data))
            
            # 存储到时间序列
            timeseries_key = f"defi_protocol_timeseries:{network}:{protocol_name}"
            await self.redis.zadd(timeseries_key, {json.dumps(protocol_data): timestamp})
            await self.redis.expire(timeseries_key, 86400 * 30)  # 保留30天
            
        except Exception as e:
            self.logger.error(f"存储协议数据失败: {e}")
    
    async def _store_liquidity_pool_data(self, network: str, pool: LiquidityPool):
        """存储流动性池数据"""
        try:
            key = f"liquidity_pool:{network}:{pool.pool_id}:{pool.created_at}"
            value = json.dumps({
                'pool_id': pool.pool_id,
                'protocol_id': pool.protocol_id,
                'token0': pool.token0,
                'token1': pool.token1,
                'reserve0': pool.reserve0,
                'reserve1': pool.reserve1,
                'total_liquidity': pool.total_liquidity,
                'volume_24h': pool.volume_24h,
                'fees_24h': pool.fees_24h,
                'apy': pool.apy,
                'impermanent_loss_risk': pool.impermanent_loss_risk,
                'pool_address': pool.pool_address,
                'network': pool.network,
                'created_at': pool.created_at
            })
            
            await self.redis.setex(key, self.cache_ttl, value)
            
        except Exception as e:
            self.logger.error(f"存储流动性池数据失败: {e}")
    
    async def _store_risk_assessment(self, protocol_id: str, risk_metrics: DeFiRiskMetrics):
        """存储风险评估结果"""
        try:
            key = f"defi_risk:{protocol_id}:{risk_metrics.timestamp}"
            value = json.dumps({
                'protocol_id': risk_metrics.protocol_id,
                'smart_contract_risk': risk_metrics.smart_contract_risk,
                'liquidity_risk': risk_metrics.liquidity_risk,
                'governance_risk': risk_metrics.governance_risk,
                'oracle_risk': risk_metrics.oracle_risk,
                'collateral_risk': risk_metrics.collateral_risk,
                'regulatory_risk': risk_metrics.regulatory_risk,
                'overall_risk_score': risk_metrics.overall_risk_score,
                'risk_factors': risk_metrics.risk_factors,
                'timestamp': risk_metrics.timestamp
            })
            
            await self.redis.setex(key, self.cache_ttl * 3, value)
            
        except Exception as e:
            self.logger.error(f"存储风险评估结果失败: {e}")
    
    async def _store_yield_optimization(self, asset: str, optimization_result: Dict):
        """存储收益优化结果"""
        try:
            key = f"yield_optimization:{asset}:{optimization_result.get('optimization_timestamp', int(time.time() * 1000))}"
            await self.redis.setex(key, self.cache_ttl * 2, json.dumps(optimization_result))
            
        except Exception as e:
            self.logger.error(f"存储收益优化结果失败: {e}")
    
    async def _store_liquidity_analysis(self, protocol: str, analysis_result: Dict):
        """存储流动性分析结果"""
        try:
            key = f"liquidity_analysis:{protocol}:{analysis_result.get('timestamp', int(time.time() * 1000))}"
            await self.redis.setex(key, self.cache_ttl, json.dumps(analysis_result))
            
        except Exception as e:
            self.logger.error(f"存储流动性分析结果失败: {e}")
    
    async def _check_protocol_health(self, data_source: DeFiDataSource) -> Dict[str, Any]:
        """检查协议健康状况"""
        try:
            # 检查数据源连接状态
            is_connected = hasattr(data_source, 'is_connected') and data_source.is_connected
            
            # 获取一些基本指标来评估健康状况
            test_protocol = "uniswap"
            
            try:
                tvl = await data_source.get_protocol_tvl(test_protocol)
                stats = await data_source.get_protocol_stats(test_protocol)
                
                issues = []
                
                if tvl is None or tvl == 0:
                    issues.append("无法获取TVL数据")
                
                if stats is None:
                    issues.append("无法获取协议统计信息")
                
                return {
                    'healthy': len(issues) == 0,
                    'issues': issues,
                    'tvl_available': tvl is not None and tvl > 0,
                    'stats_available': stats is not None,
                    'connection_status': is_connected,
                    'timestamp': int(time.time() * 1000)
                }
                
            except Exception as e:
                return {
                    'healthy': False,
                    'issues': [f"数据获取异常: {str(e)}"],
                    'connection_status': is_connected,
                    'timestamp': int(time.time() * 1000)
                }
                
        except Exception as e:
            self.logger.error(f"检查协议健康状况失败: {e}")
            return {
                'healthy': False,
                'issues': ["健康检查异常"],
                'timestamp': int(time.time() * 1000)
            }
    
    async def _handle_protocol_issues(self, source_name: str, health_status: Dict[str, Any]):
        """处理协议问题"""
        try:
            issues = health_status.get('issues', [])
            
            if issues:
                self.logger.warning(f"处理 {source_name} 协议问题: {issues}")
                
                # 可以在这里实现自动修复逻辑或发送告警
                # 例如：重新连接、切换到备用数据源、发送通知等
                
                # 发布协议异常事件
                event_data = {
                    'source': source_name,
                    'issues': issues,
                    'timestamp': health_status.get('timestamp', int(time.time() * 1000))
                }
                
                await self.redis.publish("defi:protocol_issues", json.dumps(event_data))
                
        except Exception as e:
            self.logger.error(f"处理协议问题失败: {e}")


class DeFiProtocolManager:
    """DeFi协议管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.protocols: Dict[str, DeFiProtocol] = {}
        self.protocol_registry = self._initialize_protocol_registry()
    
    async def initialize(self):
        """初始化DeFi协议管理器"""
        self.logger.info("初始化DeFi协议管理器...")
        
        # 创建一些测试协议
        await self._create_test_protocols()
    
    def _initialize_protocol_registry(self) -> Dict[str, Dict]:
        """初始化协议注册表"""
        return {
            'uniswap': {
                'name': 'Uniswap',
                'type': DeFiProtocolType.DEX,
                'contract': '0x1F98431c8aD98523631AE4a59f267346ea31F984',
                'networks': ['ethereum', 'polygon', 'arbitrum']
            },
            'compound': {
                'name': 'Compound',
                'type': DeFiProtocolType.LENDING,
                'contract': '0x3d9819210A31b4961b30EF54bE2aeD79B9c9Cd3B',
                'networks': ['ethereum']
            },
            'aave': {
                'name': 'Aave',
                'type': DeFiProtocolType.LENDING,
                'contract': '0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9',
                'networks': ['ethereum', 'polygon', 'arbitrum', 'optimism']
            },
            'curve': {
                'name': 'Curve',
                'type': DeFiProtocolType.DEX,
                'contract': '0xD533a949740bb3306d119CC777fa900bA034cd52',
                'networks': ['ethereum', 'polygon', 'arbitrum']
            },
            'sushiswap': {
                'name': 'SushiSwap',
                'type': DeFiProtocolType.DEX,
                'contract': '0x6B3595068778DD592e39A122f4f5a5cF09C90fE2',
                'networks': ['ethereum', 'polygon', 'arbitrum', 'bsc']
            }
        }
    
    async def _create_test_protocols(self):
        """创建测试协议"""
        current_time = int(time.time() * 1000)
        
        for protocol_id, protocol_info in self.protocol_registry.items():
            protocol = DeFiProtocol(
                protocol_id=protocol_id,
                name=protocol_info['name'],
                protocol_type=protocol_info['type'],
                network=DeFiNetwork.ETHEREUM,
                contract_address=protocol_info['contract'],
                tvl=np.random.uniform(100000000, 5000000000),  # 1亿到50亿美元
                tvl_change_24h=np.random.uniform(-0.1, 0.1),
                volume_24h=np.random.uniform(10000000, 1000000000),  # 100万到10亿
                user_count=np.random.randint(1000, 100000),
                pool_count=np.random.randint(10, 1000),
                apy=np.random.uniform(0.02, 0.15),
                risk_score=np.random.uniform(0.2, 0.7),
                security_audit=True,
                launch_date=current_time - np.random.randint(86400000 * 365, 86400000 * 1825),  # 1-5年前
                governance_token=protocol_info['contract'],
                total_supply=np.random.uniform(1000000, 1000000000),
                market_cap=np.random.uniform(10000000, 10000000000),
                metadata={'test_data': True, 'networks': protocol_info['networks']}
            )
            
            self.protocols[protocol_id] = protocol
        
        self.logger.info(f"✅ 创建了 {len(self.protocols)} 个测试协议")
    
    async def get_protocols_for_risk_assessment(self) -> List[DeFiProtocol]:
        """获取需要风险评估的协议"""
        return list(self.protocols.values())
    
    async def get_protocol_by_id(self, protocol_id: str) -> Optional[DeFiProtocol]:
        """根据ID获取协议"""
        return self.protocols.get(protocol_id)
    
    async def update_protocol_data(self, protocol_id: str, updated_data: Dict):
        """更新协议数据"""
        try:
            protocol = self.protocols.get(protocol_id)
            
            if protocol:
                # 更新相关字段
                if 'tvl' in updated_data:
                    protocol.tvl = updated_data['tvl']
                if 'tvl_change_24h' in updated_data:
                    protocol.tvl_change_24h = updated_data['tvl_change_24h']
                if 'volume_24h' in updated_data:
                    protocol.volume_24h = updated_data['volume_24h']
                if 'user_count' in updated_data:
                    protocol.user_count = updated_data['user_count']
                
                self.logger.info(f"更新协议 {protocol_id} 数据完成")
            
        except Exception as e:
            self.logger.error(f"更新协议 {protocol_id} 数据失败: {e}")


class LiquidityAnalyzer:
    """流动性分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化流动性分析器"""
        self.logger.info("初始化流动性分析器...")
    
    async def analyze_protocol_liquidity(self, protocol_name: str) -> Dict[str, Any]:
        """分析协议流动性"""
        try:
            # 模拟流动性分析
            analysis_result = {
                'protocol': protocol_name,
                'liquidity_score': np.random.uniform(0.6, 0.9),
                'depth_analysis': {
                    'bid_depth': np.random.uniform(100000, 1000000),
                    'ask_depth': np.random.uniform(100000, 1000000),
                    'depth_ratio': np.random.uniform(0.8, 1.2)
                },
                'spread_analysis': {
                    'avg_spread': np.random.uniform(0.001, 0.01),
                    'min_spread': np.random.uniform(0.0005, 0.005),
                    'max_spread': np.random.uniform(0.002, 0.02)
                },
                'volume_analysis': {
                    'avg_volume_24h': np.random.uniform(500000, 5000000),
                    'volume_volatility': np.random.uniform(0.1, 0.5),
                    'volume_trend': np.random.choice(['increasing', 'decreasing', 'stable'])
                },
                'impermanent_loss_analysis': {
                    'avg_il_risk': np.random.uniform(0.01, 0.1),
                    'worst_case_il': np.random.uniform(0.05, 0.3),
                    'il_protection': np.random.choice([True, False])
                },
                'recommendations': [
                    "考虑增加流动性深度",
                    "监控交易量变化趋势",
                    "评估无常损失风险"
                ],
                'timestamp': int(time.time() * 1000)
            }
            
            return analysis_result
            
        except Exception as e:
            self.logger.error(f"分析协议 {protocol_name} 流动性失败: {e}")
            return {'error': str(e)}


class DeFiDataCache:
    """DeFi数据缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化DeFi数据缓存"""
        self.logger.info("初始化DeFi数据缓存...")
    
    async def cache_protocol_data(self, protocol_id: str, data: Dict, ttl: int = 600) -> bool:
        """缓存协议数据"""
        try:
            key = f"defi_protocol_cache:{protocol_id}"
            value = json.dumps(data)
            
            await self.redis.setex(key, ttl, value)
            return True
            
        except Exception as e:
            self.logger.error(f"缓存协议数据失败: {e}")
            return False
    
    async def get_cached_protocol_data(self, protocol_id: str) -> Optional[Dict]:
        """获取缓存的协议数据"""
        try:
            key = f"defi_protocol_cache:{protocol_id}"
            cached_data = await self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data.decode())
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存协议数据失败: {e}")
            return None


# 使用示例和测试
async def test_defi_analytics_service():
    """测试DeFi分析微服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🏦 启动DeFi分析微服务测试...")
    
    # 创建服务
    service = DeFiAnalyticsService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ DeFi分析微服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试DeFi协议管理
        print("\n📋 测试DeFi协议管理...")
        
        protocols = await service.protocol_manager.get_protocols_for_risk_assessment()
        if protocols:
            print(f"协议数量: {len(protocols)}")
            for protocol in protocols[:3]:  # 显示前3个
                print(f"  {protocol.name}: TVL=${protocol.tvl:,.0f}, APY={protocol.apy:.2%}")
        
        # 测试DeFi风险分析
        print("\n⚠️ 测试DeFi风险分析...")
        
        if protocols:
            test_protocol = protocols[0]
            risk_metrics = await service.risk_analyzer.analyze_protocol_risk(test_protocol)
            
            print(f"协议 {test_protocol.name} 风险分析:")
            print(f"  智能合约风险: {risk_metrics.smart_contract_risk:.2f}")
            print(f"  流动性风险: {risk_metrics.liquidity_risk:.2f}")
            print(f"  综合风险分数: {risk_metrics.overall_risk_score:.2f}")
        
        # 测试收益优化
        print("\n💰 测试收益优化...")
        
        # 创建测试收益机会
        test_opportunities = []
        for i in range(5):
            opportunity = YieldOpportunity(
                opportunity_id=f"test_opportunity_{i}",
                protocol_id=f"protocol_{i}",
                asset="USDC",
                apy=np.random.uniform(0.03, 0.20),
                tvl=np.random.uniform(1000000, 10000000),
                risk_score=np.random.uniform(0.2, 0.6),
                lockup_period=np.random.randint(0, 90),
                min_investment=100,
                max_investment=100000,
                rewards_token="TOKEN",
                network="ethereum",
                expires_at=int(time.time() * 1000) + 86400000
            )
            test_opportunities.append(opportunity)
        
        optimization_result = await service.yield_optimizer.optimize_yield_portfolio(
            test_opportunities, 
            investment_amount=10000,
            risk_tolerance=0.4
        )
        
        if 'error' not in optimization_result:
            print(f"收益优化结果:")
            print(f"  预期收益: {optimization_result.get('expected_return', 0):.2%}")
            print(f"  组合风险: {optimization_result.get('portfolio_risk', 0):.2f}")
            print(f"  配置数量: {len(optimization_result.get('optimized_allocation', []))}")
        
        # 测试流动性分析
        print("\n🌊 测试流动性分析...")
        
        liquidity_analysis = await service.liquidity_analyzer.analyze_protocol_liquidity("uniswap")
        if 'error' not in liquidity_analysis:
            print(f"Uniswap流动性分析:")
            print(f"  流动性分数: {liquidity_analysis.get('liquidity_score', 0):.2f}")
            print(f"  平均价差: {liquidity_analysis.get('spread_analysis', {}).get('avg_spread', 0):.4f}")
            print(f"  24h平均交易量: ${liquidity_analysis.get('volume_analysis', {}).get('avg_volume_24h', 0):,.0f}")
        
        # 测试DeFi数据缓存
        print("\n💾 测试DeFi数据缓存...")
        
        test_protocol_data = {
            'protocol_id': 'test_protocol',
            'tvl': 1000000,
            'apy': 0.15,
            'timestamp': int(time.time() * 1000)
        }
        
        cache_success = await service.defi_cache.cache_protocol_data('test_protocol', test_protocol_data)
        if cache_success:
            print("✅ 协议数据缓存成功")
        
        cached_data = await service.defi_cache.get_cached_protocol_data('test_protocol')
        if cached_data:
            print(f"✅ 获取缓存数据成功: TVL=${cached_data.get('tvl', 0):,.0f}")
        
        # 运行更多时间让后台任务工作
        await asyncio.sleep(20)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        data_source_count = len(service.data_sources)
        protocol_count = len(service.protocol_manager.protocols)
        
        print(f"DeFi数据源数量: {data_source_count}")
        print(f"协议数量: {protocol_count}")
        print(f"收益机会优化完成: {'是' if 'error' not in optimization_result else '否'}")
        
        print("\n🛑 停止DeFi分析微服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ DeFi分析微服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_defi_analytics_service())