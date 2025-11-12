"""
区块链数据微服务
集成链上数据分析、交易追踪、钱包分析等功能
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
from abc import ABC, abstractmethod
import hashlib
import base64

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class BlockchainNetwork(Enum):
    """区块链网络"""
    ETHEREUM = "ethereum"
    BINANCE_SMART_CHAIN = "bsc"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    AVALANCHE = "avalanche"
    SOLANA = "solana"


class OnChainDataType(Enum):
    """链上数据类型"""
    TRANSACTIONS = "transactions"
    BLOCKS = "blocks"
    CONTRACTS = "contracts"
    TOKENS = "tokens"
    WALLET_BALANCES = "wallet_balances"
    DEFI_PROTOCOLS = "defi_protocols"
    NFTS = "nfts"


@dataclass
class TransactionData:
    """交易数据"""
    hash: str
    from_address: str
    to_address: str
    value: float
    gas_price: float
    gas_used: int
    block_number: int
    timestamp: int
    network: str
    status: str
    input_data: str
    logs: List[Dict]
    metadata: Dict[str, Any]


@dataclass
class WalletData:
    """钱包数据"""
    address: str
    balance: float
    transaction_count: int
    first_seen: int
    last_active: int
    network: str
    labels: List[str]
    risk_score: float
    metadata: Dict[str, Any]


@dataclass
class DeFiProtocolData:
    """DeFi协议数据"""
    protocol_name: str
    contract_address: str
    network: str
    tvl: float
    volume_24h: float
    user_count: int
    pool_count: int
    metadata: Dict[str, Any]


class BlockchainAPI(ABC):
    """区块链API抽象基类"""
    
    def __init__(self, network: BlockchainNetwork, config: Dict[str, Any]):
        self.network = network
        self.config = config
        self.logger = logging.getLogger(f"blockchain_api_{network.value}")
        self.session = None
        self.rate_limiter = None
    
    @abstractmethod
    async def connect(self) -> bool:
        """连接到区块链API"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    async def get_latest_block(self) -> Optional[Dict[str, Any]]:
        """获取最新区块"""
        pass
    
    @abstractmethod
    async def get_block_by_number(self, block_number: int) -> Optional[Dict[str, Any]]:
        """获取指定区块"""
        pass
    
    @abstractmethod
    async def get_transaction(self, tx_hash: str) -> Optional[TransactionData]:
        """获取交易"""
        pass
    
    @abstractmethod
    async def get_wallet_balance(self, address: str) -> Optional[float]:
        """获取钱包余额"""
        pass
    
    @abstractmethod
    async def get_transactions_by_address(self, address: str, limit: int = 100) -> List[TransactionData]:
        """获取地址的交易"""
        pass


class EthereumAPI(BlockchainAPI):
    """以太坊API实现"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(BlockchainNetwork.ETHEREUM, config)
        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://api.etherscan.io/api')
        self.rpc_url = config.get('rpc_url', 'https://mainnet.infura.io/v3/YOUR_PROJECT_ID')
    
    async def connect(self) -> bool:
        """连接到以太坊API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 测试连接
            async with self.session.get(f"{self.base_url}?module=stats&action=ethprice&apikey={self.api_key}") as response:
                if response.status == 200:
                    self.logger.info("✅ 以太坊API连接成功")
                    return True
                else:
                    self.logger.error(f"以太坊API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"以太坊API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info("✅ 以太坊API断开连接")
    
    async def get_latest_block(self) -> Optional[Dict[str, Any]]:
        """获取最新区块"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_blockNumber',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        block_number = int(data['result'], 16)
                        return await self.get_block_by_number(block_number)
                    
        except Exception as e:
            self.logger.error(f"获取最新区块失败: {e}")
            
        return None
    
    async def get_block_by_number(self, block_number: int) -> Optional[Dict[str, Any]]:
        """获取指定区块"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_getBlockByNumber',
                'tag': hex(block_number),
                'boolean': 'true',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        return data['result']
                    
        except Exception as e:
            self.logger.error(f"获取区块 {block_number} 失败: {e}")
            
        return None
    
    async def get_transaction(self, tx_hash: str) -> Optional[TransactionData]:
        """获取交易"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_getTransactionByHash',
                'txhash': tx_hash,
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1' and data.get('result'):
                        tx_data = data['result']
                        
                        # 获取交易收据以获取更多信息
                        receipt = await self._get_transaction_receipt(tx_hash)
                        
                        return TransactionData(
                            hash=tx_hash,
                            from_address=tx_data['from'],
                            to_address=tx_data.get('to', ''),
                            value=int(tx_data['value'], 16) / 1e18,  # 转换为ETH
                            gas_price=int(tx_data['gasPrice'], 16) / 1e9,  # 转换为Gwei
                            gas_used=receipt.get('gasUsed', 0) if receipt else 0,
                            block_number=int(tx_data['blockNumber'], 16),
                            timestamp=int(time.time()),  # 需要获取区块时间
                            network='ethereum',
                            status=receipt.get('status', '1') if receipt else 'unknown',
                            input_data=tx_data.get('input', ''),
                            logs=receipt.get('logs', []) if receipt else [],
                            metadata={'raw_data': tx_data}
                        )
                    
        except Exception as e:
            self.logger.error(f"获取交易 {tx_hash} 失败: {e}")
            
        return None
    
    async def _get_transaction_receipt(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """获取交易收据"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_getTransactionReceipt',
                'txhash': tx_hash,
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        return data.get('result')
                    
        except Exception as e:
            self.logger.error(f"获取交易收据失败: {e}")
            
        return None
    
    async def get_wallet_balance(self, address: str) -> Optional[float]:
        """获取钱包余额"""
        try:
            params = {
                'module': 'account',
                'action': 'balance',
                'address': address,
                'tag': 'latest',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        balance_wei = int(data['result'])
                        return balance_wei / 1e18  # 转换为ETH
                    
        except Exception as e:
            self.logger.error(f"获取钱包 {address} 余额失败: {e}")
            
        return None
    
    async def get_transactions_by_address(self, address: str, limit: int = 100) -> List[TransactionData]:
        """获取地址的交易"""
        transactions = []
        
        try:
            params = {
                'module': 'account',
                'action': 'txlist',
                'address': address,
                'startblock': 0,
                'endblock': 99999999,
                'page': 1,
                'offset': limit,
                'sort': 'desc',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        for tx in data.get('result', []):
                            transaction = TransactionData(
                                hash=tx['hash'],
                                from_address=tx['from'],
                                to_address=tx.get('to', ''),
                                value=int(tx['value']) / 1e18,
                                gas_price=int(tx['gasPrice']) / 1e9,
                                gas_used=int(tx['gasUsed']),
                                block_number=int(tx['blockNumber']),
                                timestamp=int(tx['timeStamp']) * 1000,
                                network='ethereum',
                                status=tx.get('txreceipt_status', '1'),
                                input_data=tx.get('input', ''),
                                logs=[],
                                metadata={'raw_data': tx}
                            )
                            transactions.append(transaction)
                    
        except Exception as e:
            self.logger.error(f"获取地址 {address} 交易失败: {e}")
            
        return transactions


class BinanceSmartChainAPI(BlockchainAPI):
    """币安智能链API实现"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(BlockchainNetwork.BINANCE_SMART_CHAIN, config)
        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://api.bscscan.com/api')
    
    async def connect(self) -> bool:
        """连接到BSC API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            # 测试连接
            params = {
                'module': 'stats',
                'action': 'bnbprice',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    self.logger.info("✅ BSC API连接成功")
                    return True
                else:
                    self.logger.error(f"BSC API连接失败: {response.status}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"BSC API连接异常: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info("✅ BSC API断开连接")
    
    async def get_latest_block(self) -> Optional[Dict[str, Any]]:
        """获取最新区块"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_blockNumber',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        block_number = int(data['result'], 16)
                        return await self.get_block_by_number(block_number)
                    
        except Exception as e:
            self.logger.error(f"获取最新区块失败: {e}")
            
        return None
    
    async def get_block_by_number(self, block_number: int) -> Optional[Dict[str, Any]]:
        """获取指定区块"""
        try:
            params = {
                'module': 'proxy',
                'action': 'eth_getBlockByNumber',
                'tag': hex(block_number),
                'boolean': 'true',
                'apikey': self.api_key
            }
            
            async with self.session.get(self.base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1':
                        return data['result']
                    
        except Exception as e:
            self.logger.error(f"获取区块 {block_number} 失败: {e}")
            
        return None


class DeFiDataCollector:
    """DeFi数据收集器"""
    
    def __init__(self, network: BlockchainNetwork, config: Dict[str, Any]):
        self.network = network
        self.config = config
        self.logger = logging.getLogger(f"defi_collector_{network.value}")
        self.session = None
        
        # DeFi协议配置
        self.defi_protocols = {
            'uniswap': {
                'name': 'Uniswap',
                'contract': '0x1F98431c8aD98523631AE4a59f267346ea31F984',
                'type': 'dex'
            },
            'compound': {
                'name': 'Compound',
                'contract': '0x3d9819210A31b4961b30EF54bE2aeD79B9c9Cd3B',
                'type': 'lending'
            },
            'aave': {
                'name': 'Aave',
                'contract': '0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9',
                'type': 'lending'
            }
        }
    
    async def connect(self) -> bool:
        """连接到DeFi数据API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
            
            self.logger.info(f"✅ DeFi数据收集器连接成功: {self.network.value}")
            return True
            
        except Exception as e:
            self.logger.error(f"DeFi数据收集器连接失败: {e}")
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            await self.session.close()
            self.logger.info(f"✅ DeFi数据收集器断开连接: {self.network.value}")
    
    async def get_protocol_tvl(self, protocol_name: str) -> Optional[float]:
        """获取协议TVL"""
        try:
            # 使用DeFiLlama API获取TVL数据
            defillama_url = f"https://api.llama.fi/protocol/{protocol_name}"
            
            async with self.session.get(defillama_url) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get('tvl', 0)
                    
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} TVL失败: {e}")
            
        return None
    
    async def get_protocol_stats(self, protocol_name: str) -> Optional[DeFiProtocolData]:
        """获取协议统计信息"""
        try:
            protocol_info = self.defi_protocols.get(protocol_name.lower())
            
            if not protocol_info:
                return None
            
            # 获取TVL
            tvl = await self.get_protocol_tvl(protocol_name)
            
            # 获取其他统计数据（模拟）
            volume_24h = np.random.uniform(1000000, 100000000)  # 模拟数据
            user_count = np.random.randint(1000, 100000)  # 模拟数据
            pool_count = np.random.randint(10, 1000)  # 模拟数据
            
            return DeFiProtocolData(
                protocol_name=protocol_info['name'],
                contract_address=protocol_info['contract'],
                network=self.network.value,
                tvl=tvl or 0,
                volume_24h=volume_24h,
                user_count=user_count,
                pool_count=pool_count,
                metadata={'type': protocol_info['type']}
            )
            
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} 统计失败: {e}")
            return None
    
    async def get_lending_rates(self, protocol_name: str) -> Optional[Dict[str, float]]:
        """获取借贷利率"""
        try:
            # 模拟借贷利率数据
            rates = {
                'supply_rate': np.random.uniform(0.01, 0.15),  # 1%-15%
                'borrow_rate': np.random.uniform(0.02, 0.25),  # 2%-25%
                'utilization_rate': np.random.uniform(0.3, 0.9)  # 30%-90%
            }
            
            return rates
            
        except Exception as e:
            self.logger.error(f"获取 {protocol_name} 借贷利率失败: {e}")
            return None


class WalletAnalyzer:
    """钱包分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.known_wallets = self._load_known_wallets()
        self.risk_indicators = self._load_risk_indicators()
    
    def _load_known_wallets(self) -> Dict[str, List[str]]:
        """加载已知钱包地址"""
        return {
            'exchanges': [
                '0x1f98431c8ad98523631ae4a59f267346ea31F984',  # Uniswap
                '0x3f5CE5FBFe3E9af3971dD833D26bA9b5C936f0bE',  # Binance
            ],
            'defi_protocols': [
                '0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9',  # Aave
                '0x3d9819210A31b4961b30EF54bE2aeD79B9c9Cd3B',  # Compound
            ],
            'whales': []  # 大额钱包
        }
    
    def _load_risk_indicators(self) -> Dict[str, Any]:
        """加载风险指标"""
        return {
            'high_frequency_threshold': 100,  # 高频交易阈值
            'large_transfer_threshold': 1000,  # 大额转账阈值（ETH）
            'mixing_service_addresses': [],  # 混币服务地址
            'sanctioned_addresses': []  # 被制裁地址
        }
    
    async def analyze_wallet(self, address: str, transactions: List[TransactionData]) -> WalletData:
        """分析钱包"""
        try:
            # 基础统计
            transaction_count = len(transactions)
            first_seen = min([tx.timestamp for tx in transactions]) if transactions else int(time.time() * 1000)
            last_active = max([tx.timestamp for tx in transactions]) if transactions else int(time.time() * 1000)
            
            # 计算风险分数
            risk_score = await self._calculate_risk_score(address, transactions)
            
            # 识别标签
            labels = await self._identify_wallet_labels(address, transactions)
            
            return WalletData(
                address=address,
                balance=0.0,  # 需要单独获取
                transaction_count=transaction_count,
                first_seen=first_seen,
                last_active=last_active,
                network='ethereum',  # 或其他网络
                labels=labels,
                risk_score=risk_score,
                metadata={
                    'avg_transaction_value': np.mean([tx.value for tx in transactions]) if transactions else 0,
                    'total_volume': sum([tx.value for tx in transactions]),
                    'unique_counterparties': len(set([tx.to_address for tx in transactions] + [tx.from_address for tx in transactions])),
                    'contract_interactions': len([tx for tx in transactions if tx.to_address and len(tx.to_address) > 2])
                }
            )
            
        except Exception as e:
            self.logger.error(f"分析钱包 {address} 失败: {e}")
            return WalletData(
                address=address,
                balance=0.0,
                transaction_count=0,
                first_seen=int(time.time() * 1000),
                last_active=int(time.time() * 1000),
                network='ethereum',
                labels=['unknown'],
                risk_score=0.5,
                metadata={}
            )
    
    async def _calculate_risk_score(self, address: str, transactions: List[TransactionData]) -> float:
        """计算风险分数"""
        risk_score = 0.0
        
        try:
            # 1. 交易频率分析
            if len(transactions) > self.risk_indicators['high_frequency_threshold']:
                risk_score += 0.2
            
            # 2. 大额转账分析
            large_transfers = [tx for tx in transactions if tx.value > self.risk_indicators['large_transfer_threshold']]
            if large_transfers:
                risk_score += 0.3 * (len(large_transfers) / len(transactions))
            
            # 3. 混币服务交互
            mixer_interactions = [tx for tx in transactions 
                                if tx.to_address in self.risk_indicators['mixing_service_addresses']]
            if mixer_interactions:
                risk_score += 0.4
            
            # 4. 被制裁地址交互
            sanctioned_interactions = [tx for tx in transactions 
                                       if tx.to_address in self.risk_indicators['sanctioned_addresses']]
            if sanctioned_interactions:
                risk_score += 0.5
            
            # 5. 时间模式分析
            if len(transactions) >= 10:
                timestamps = [tx.timestamp for tx in transactions]
                time_diffs = np.diff(timestamps)
                avg_interval = np.mean(time_diffs)
                
                # 异常频繁的交易模式
                if avg_interval < 60 * 1000:  # 平均间隔小于1分钟
                    risk_score += 0.2
            
            # 确保风险分数在0-1之间
            return min(1.0, max(0.0, risk_score))
            
        except Exception as e:
            self.logger.error(f"计算风险分数失败: {e}")
            return 0.5
    
    async def _identify_wallet_labels(self, address: str, transactions: List[TransactionData]) -> List[str]:
        """识别钱包标签"""
        labels = []
        
        try:
            # 1. 检查已知钱包
            for category, addresses in self.known_wallets.items():
                if address in addresses:
                    labels.append(category)
            
            # 2. 基于交易模式识别
            if len(transactions) > 1000:
                labels.append('high_activity')
            
            if len(transactions) > 100:
                avg_value = np.mean([tx.value for tx in transactions])
                if avg_value > 100:  # 平均交易价值大于100 ETH
                    labels.append('high_value')
            
            # 3. 合约交互分析
            contract_interactions = [tx for tx in transactions if tx.to_address and len(tx.input_data) > 10]
            if len(contract_interactions) > len(transactions) * 0.5:
                labels.append('contract_user')
            
            # 4. 时间模式分析
            if len(transactions) >= 10:
                timestamps = [tx.timestamp for tx in transactions]
                hour_distribution = [datetime.fromtimestamp(ts/1000).hour for ts in timestamps]
                
                # 检查是否有明显的时区模式
                from collections import Counter
                hour_counts = Counter(hour_distribution)
                most_common_hour = hour_counts.most_common(1)[0]
                
                if most_common_hour[1] > len(transactions) * 0.3:
                    labels.append(f'timezone_{most_common_hour[0]}')
            
            if not labels:
                labels.append('individual')
            
            return labels
            
        except Exception as e:
            self.logger.error(f"识别钱包标签失败: {e}")
            return ['unknown']


class BlockchainDataService(BaseMicroservice):
    """区块链数据微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="blockchain-data",
            service_id=f"blockchain-data-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8087,
            version="2.0.0",
            description="区块链数据服务 - 链上数据分析、交易追踪、钱包分析",
            dependencies=["redis"],
            tags={
                "type": "blockchain_data",
                "networks": "ethereum,bsc,polygon,arbitrum",
                "features": "on_chain_analysis,transaction_tracking,wallet_analysis,defi_data"
            }
        )
        
        super().__init__(config)
        
        # 区块链API客户端
        self.blockchain_apis: Dict[str, BlockchainAPI] = {}
        
        # DeFi数据收集器
        self.defi_collectors: Dict[str, DeFiDataCollector] = {}
        
        # 钱包分析器
        self.wallet_analyzer = WalletAnalyzer()
        
        # 链上数据缓存
        self.on_chain_cache = OnChainDataCache(self.redis_client)
        
        # 交易追踪器
        self.transaction_tracker = TransactionTracker()
        
        # 数据同步器
        self.data_sync = BlockchainDataSync()
        
        # 配置参数
        self.sync_interval = 60  # 60秒同步间隔
        self.cache_ttl = 300    # 5分钟缓存
        self.max_transactions_per_request = 1000
    
    async def _initialize_components(self):
        """初始化区块链数据组件"""
        self.logger.info("初始化区块链数据组件...")
        
        # 初始化区块链API
        await self._initialize_blockchain_apis()
        
        # 初始化DeFi数据收集器
        await self._initialize_defi_collectors()
        
        # 初始化钱包分析器
        await self.wallet_analyzer.initialize()
        
        # 初始化链上数据缓存
        await self.on_chain_cache.initialize()
        
        # 初始化交易追踪器
        await self.transaction_tracker.initialize()
        
        # 初始化数据同步器
        await self.data_sync.initialize()
        
        self.logger.info("✅ 区块链数据组件初始化完成")
    
    async def _initialize_blockchain_apis(self):
        """初始化区块链API"""
        # 以太坊API配置
        ethereum_config = {
            'api_key': 'YourEtherscanApiKey',  # 需要配置真实的API密钥
            'base_url': 'https://api.etherscan.io/api',
            'rpc_url': 'https://mainnet.infura.io/v3/YOUR_PROJECT_ID'
        }
        
        ethereum_api = EthereumAPI(ethereum_config)
        self.blockchain_apis['ethereum'] = ethereum_api
        
        # 币安智能链API配置
        bsc_config = {
            'api_key': 'YourBscScanApiKey',  # 需要配置真实的API密钥
            'base_url': 'https://api.bscscan.com/api'
        }
        
        bsc_api = BinanceSmartChainAPI(bsc_config)
        self.blockchain_apis['bsc'] = bsc_api
        
        self.logger.info(f"✅ 初始化 {len(self.blockchain_apis)} 个区块链API")
    
    async def _initialize_defi_collectors(self):
        """初始化DeFi数据收集器"""
        # 以太坊DeFi收集器
        ethereum_defi_config = {
            'api_key': 'YourDeFiApiKey'
        }
        
        ethereum_defi = DeFiDataCollector(BlockchainNetwork.ETHEREUM, ethereum_defi_config)
        self.defi_collectors['ethereum'] = ethereum_defi
        
        # BSC DeFi收集器
        bsc_defi_config = {
            'api_key': 'YourBscDeFiApiKey'
        }
        
        bsc_defi = DeFiDataCollector(BlockchainNetwork.BINANCE_SMART_CHAIN, bsc_defi_config)
        self.defi_collectors['bsc'] = bsc_defi
        
        self.logger.info(f"✅ 初始化 {len(self.defi_collectors)} 个DeFi数据收集器")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动区块链数据业务逻辑...")
        
        # 连接所有区块链API
        for name, api in self.blockchain_apis.items():
            success = await api.connect()
            if success:
                self.logger.info(f"✅ 区块链API {name} 连接成功")
            else:
                self.logger.error(f"❌ 区块链API {name} 连接失败")
        
        # 连接所有DeFi收集器
        for name, collector in self.defi_collectors.items():
            success = await collector.connect()
            if success:
                self.logger.info(f"✅ DeFi收集器 {name} 连接成功")
            else:
                self.logger.error(f"❌ DeFi收集器 {name} 连接失败")
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("区块链数据主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._blockchain_sync_loop()),
            asyncio.create_task(self._defi_data_collection_loop()),
            asyncio.create_task(self._wallet_analysis_loop()),
            asyncio.create_task(self._transaction_tracking_loop()),
            asyncio.create_task(self._data_validation_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _blockchain_sync_loop(self):
        """区块链同步循环"""
        self.logger.info("区块链同步循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒同步一次区块链数据
                await asyncio.sleep(self.sync_interval)
                
                # 同步每个连接的区块链
                for network_name, api in self.blockchain_apis.items():
                    if api.is_connected:
                        try:
                            # 获取最新区块
                            latest_block = await api.get_latest_block()
                            
                            if latest_block:
                                # 处理新区块
                                await self._process_new_block(network_name, latest_block)
                                
                                self.logger.info(f"同步新区块: {network_name} - 区块 #{latest_block.get('number', 'unknown')}")
                            
                        except Exception as e:
                            self.logger.error(f"同步 {network_name} 区块链数据失败: {e}")
                
            except Exception as e:
                self.logger.error(f"区块链同步循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _defi_data_collection_loop(self):
        """DeFi数据收集循环"""
        self.logger.info("DeFi数据收集循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟收集一次DeFi数据
                await asyncio.sleep(300)
                
                # 收集每个网络的DeFi数据
                for network_name, collector in self.defi_collectors.items():
                    if collector.is_connected:
                        try:
                            # 获取主要DeFi协议的数据
                            protocols = ['uniswap', 'compound', 'aave']
                            
                            for protocol in protocols:
                                protocol_data = await collector.get_protocol_stats(protocol)
                                
                                if protocol_data:
                                    # 存储DeFi协议数据
                                    await self._store_defi_protocol_data(network_name, protocol_data)
                                    
                                    self.logger.info(f"收集DeFi数据: {network_name} - {protocol} - TVL: ${protocol_data.tvl:,.2f}")
                            
                        except Exception as e:
                            self.logger.error(f"收集 {network_name} DeFi数据失败: {e}")
                
            except Exception as e:
                self.logger.error(f"DeFi数据收集循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _wallet_analysis_loop(self):
        """钱包分析循环"""
        self.logger.info("钱包分析循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10分钟分析一批钱包
                await asyncio.sleep(600)
                
                # 获取待分析的钱包地址
                wallet_addresses = await self._get_wallets_for_analysis(limit=10)
                
                for address in wallet_addresses:
                    try:
                        # 获取钱包交易历史
                        transactions = []
                        
                        for network_name, api in self.blockchain_apis.items():
                            if api.is_connected:
                                network_txs = await api.get_transactions_by_address(address, limit=100)
                                transactions.extend(network_txs)
                        
                        # 分析钱包
                        wallet_data = await self.wallet_analyzer.analyze_wallet(address, transactions)
                        
                        # 存储分析结果
                        await self._store_wallet_analysis(address, wallet_data)
                        
                        self.logger.info(f"钱包分析完成: {address} - 风险分数: {wallet_data.risk_score:.2f}")
                        
                    except Exception as e:
                        self.logger.error(f"分析钱包 {address} 失败: {e}")
                
            except Exception as e:
                self.logger.error(f"钱包分析循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _transaction_tracking_loop(self):
        """交易追踪循环"""
        self.logger.info("交易追踪循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每2分钟追踪一次交易
                await asyncio.sleep(120)
                
                # 获取待追踪的交易哈希
                tx_hashes = await self._get_transactions_for_tracking(limit=20)
                
                for tx_hash in tx_hashes:
                    try:
                        # 追踪交易
                        tracking_result = await self.transaction_tracker.track_transaction(tx_hash)
                        
                        if tracking_result:
                            # 存储追踪结果
                            await self._store_transaction_tracking(tx_hash, tracking_result)
                            
                            self.logger.info(f"交易追踪完成: {tx_hash}")
                        
                    except Exception as e:
                        self.logger.error(f"追踪交易 {tx_hash} 失败: {e}")
                
            except Exception as e:
                self.logger.error(f"交易追踪循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _data_validation_loop(self):
        """数据验证循环"""
        self.logger.info("数据验证循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每15分钟验证一次数据
                await asyncio.sleep(900)
                
                # 验证链上数据完整性
                validation_results = await self._validate_on_chain_data()
                
                for network, result in validation_results.items():
                    if not result['is_valid']:
                        self.logger.warning(f"链上数据验证失败: {network} - {result['error']}")
                        # 可以触发数据重同步
                        await self._trigger_data_resync(network)
                    else:
                        self.logger.info(f"链上数据验证成功: {network}")
                
            except Exception as e:
                self.logger.error(f"数据验证循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _process_new_block(self, network: str, block_data: Dict[str, Any]):
        """处理新区块"""
        try:
            block_number = int(block_data.get('number', '0x0'), 16)
            block_hash = block_data.get('hash', '')
            
            # 提取区块中的交易
            transactions = block_data.get('transactions', [])
            
            # 处理每笔交易
            for tx_hash in transactions:
                if isinstance(tx_hash, str):
                    # 获取完整交易数据
                    for api_name, api in self.blockchain_apis.items():
                        if api_name == network and api.is_connected:
                            tx_data = await api.get_transaction(tx_hash)
                            
                            if tx_data:
                                # 存储交易数据
                                await self._store_transaction_data(network, tx_data)
                                
                                # 追踪大额交易
                                if tx_data.value > 100:  # 大于100 ETH
                                    await self._track_large_transaction(network, tx_data)
            
            # 存储区块数据
            block_info = {
                'network': network,
                'block_number': block_number,
                'block_hash': block_hash,
                'timestamp': int(time.time() * 1000),
                'transaction_count': len(transactions)
            }
            
            await self._store_block_data(network, block_info)
            
            self.logger.info(f"处理新区块: {network} - #{block_number} - {len(transactions)} 笔交易")
            
        except Exception as e:
            self.logger.error(f"处理新区块失败: {e}")
    
    async def _store_defi_protocol_data(self, network: str, protocol_data: DeFiProtocolData):
        """存储DeFi协议数据"""
        try:
            key = f"defi_protocol:{network}:{protocol_data.protocol_name}:{protocol_data.timestamp}"
            value = json.dumps({
                'protocol_name': protocol_data.protocol_name,
                'contract_address': protocol_data.contract_address,
                'network': protocol_data.network,
                'tvl': protocol_data.tvl,
                'volume_24h': protocol_data.volume_24h,
                'user_count': protocol_data.user_count,
                'pool_count': protocol_data.pool_count,
                'metadata': protocol_data.metadata,
                'timestamp': protocol_data.timestamp
            })
            
            await self.redis.setex(key, self.cache_ttl, value)
            
            # 存储到时间序列
            timeseries_key = f"defi_protocol_timeseries:{network}:{protocol_data.protocol_name}"
            await self.redis.zadd(timeseries_key, {value: protocol_data.timestamp})
            await self.redis.expire(timeseries_key, 86400 * 30)  # 保留30天
            
        except Exception as e:
            self.logger.error(f"存储DeFi协议数据失败: {e}")
    
    async def _store_wallet_analysis(self, address: str, wallet_data: WalletData):
        """存储钱包分析结果"""
        try:
            key = f"wallet_analysis:{address}:{wallet_data.last_active}"
            value = json.dumps({
                'address': wallet_data.address,
                'balance': wallet_data.balance,
                'transaction_count': wallet_data.transaction_count,
                'first_seen': wallet_data.first_seen,
                'last_active': wallet_data.last_active,
                'network': wallet_data.network,
                'labels': wallet_data.labels,
                'risk_score': wallet_data.risk_score,
                'metadata': wallet_data.metadata
            })
            
            await self.redis.setex(key, 86400 * 7, value)  # 保留7天
            
        except Exception as e:
            self.logger.error(f"存储钱包分析结果失败: {e}")
    
    async def _store_transaction_tracking(self, tx_hash: str, tracking_result: Dict):
        """存储交易追踪结果"""
        try:
            key = f"transaction_tracking:{tx_hash}:{tracking_result['timestamp']}"
            value = json.dumps(tracking_result)
            
            await self.redis.setex(key, 86400 * 3, value)  # 保留3天
            
        except Exception as e:
            self.logger.error(f"存储交易追踪结果失败: {e}")
    
    async def _track_large_transaction(self, network: str, tx_data: TransactionData):
        """追踪大额交易"""
        try:
            if tx_data.value > 1000:  # 大于1000 ETH
                self.logger.warning(f"检测到大额交易: {network} - {tx_data.hash} - {tx_data.value:.2f} ETH")
                
                # 分析交易对手
                counterparties = [tx_data.from_address, tx_data.to_address]
                
                # 检查是否为已知钱包
                for address in counterparties:
                    if address:
                        # 可以在这里进行更深入的分析
                        pass
                
                # 发布大额交易预警
                alert_data = {
                    'type': 'large_transaction',
                    'network': network,
                    'tx_hash': tx_data.hash,
                    'value': tx_data.value,
                    'from': tx_data.from_address,
                    'to': tx_data.to_address,
                    'timestamp': tx_data.timestamp
                }
                
                await self.redis.publish("blockchain_alerts:large_transactions", json.dumps(alert_data))
                
        except Exception as e:
            self.logger.error(f"追踪大额交易失败: {e}")
    
    async def _get_wallets_for_analysis(self, limit: int) -> List[str]:
        """获取待分析的钱包地址"""
        # 这里简化处理，实际应该从数据库或队列获取
        return [
            '0x742d35Cc6634C0532925a3b8D9f2dB7d6bF6e9f1',
            '0x1234567890123456789012345678901234567890',
            '0xabcdefabcdefabcdefabcdefabcdefabcdefabcd'
        ][:limit]
    
    async def _get_transactions_for_tracking(self, limit: int) -> List[str]:
        """获取待追踪的交易哈希"""
        # 这里简化处理，实际应该从数据库或队列获取
        return [
            '0x1234567890123456789012345678901234567890123456789012345678901234',
            '0xabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcdefabcd'
        ][:limit]
    
    async def _validate_on_chain_data(self) -> Dict[str, Dict]:
        """验证链上数据"""
        validation_results = {}
        
        for network_name, api in self.blockchain_apis.items():
            if api.is_connected:
                try:
                    # 获取最新区块
                    latest_block = await api.get_latest_block()
                    
                    if latest_block:
                        validation_results[network_name] = {
                            'is_valid': True,
                            'block_number': int(latest_block.get('number', '0x0'), 16),
                            'block_hash': latest_block.get('hash', ''),
                            'timestamp': int(time.time() * 1000)
                        }
                    else:
                        validation_results[network_name] = {
                            'is_valid': False,
                            'error': '无法获取最新区块',
                            'timestamp': int(time.time() * 1000)
                        }
                    
                except Exception as e:
                    validation_results[network_name] = {
                        'is_valid': False,
                        'error': str(e),
                        'timestamp': int(time.time() * 1000)
                    }
        
        return validation_results
    
    async def _trigger_data_resync(self, network: str):
        """触发数据重同步"""
        self.logger.info(f"触发数据重同步: {network}")
        # 可以在这里实现数据重同步逻辑
    
    # 存储方法
    async def _store_transaction_data(self, network: str, tx_data: TransactionData):
        """存储交易数据"""
        try:
            key = f"transaction:{network}:{tx_data.hash}"
            value = json.dumps({
                'hash': tx_data.hash,
                'from_address': tx_data.from_address,
                'to_address': tx_data.to_address,
                'value': tx_data.value,
                'gas_price': tx_data.gas_price,
                'gas_used': tx_data.gas_used,
                'block_number': tx_data.block_number,
                'timestamp': tx_data.timestamp,
                'network': tx_data.network,
                'status': tx_data.status,
                'input_data': tx_data.input_data,
                'logs': tx_data.logs,
                'metadata': tx_data.metadata
            })
            
            await self.redis.setex(key, self.cache_ttl * 2, value)
            
            # 存储到地址索引
            address_key = f"address_transactions:{network}:{tx_data.from_address}"
            await self.redis.zadd(address_key, {tx_data.hash: tx_data.timestamp})
            await self.redis.expire(address_key, 86400 * 7)  # 保留7天
            
        except Exception as e:
            self.logger.error(f"存储交易数据失败: {e}")
    
    async def _store_block_data(self, network: str, block_info: Dict[str, Any]):
        """存储区块数据"""
        try:
            key = f"block:{network}:{block_info['block_number']}"
            value = json.dumps(block_info)
            
            await self.redis.setex(key, self.cache_ttl * 10, value)
            
            # 存储到时间序列
            timeseries_key = f"block_timeseries:{network}"
            await self.redis.zadd(timeseries_key, {value: block_info['timestamp']})
            await self.redis.expire(timeseries_key, 86400 * 30)  # 保留30天
            
        except Exception as e:
            self.logger.error(f"存储区块数据失败: {e}")


class OnChainDataCache:
    """链上数据缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化链上数据缓存"""
        self.logger.info("初始化链上数据缓存...")
    
    async def cache_on_chain_data(self, key: str, data: Dict, ttl: int = 300) -> bool:
        """缓存链上数据"""
        try:
            value = json.dumps(data)
            await self.redis.setex(key, ttl, value)
            return True
            
        except Exception as e:
            self.logger.error(f"缓存链上数据失败: {e}")
            return False
    
    async def get_cached_on_chain_data(self, key: str) -> Optional[Dict]:
        """获取缓存的链上数据"""
        try:
            cached_data = await self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data.decode())
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存链上数据失败: {e}")
            return None


class TransactionTracker:
    """交易追踪器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.tracking_queue = deque(maxlen=1000)
        self.tracking_results = {}
    
    async def initialize(self):
        """初始化交易追踪器"""
        self.logger.info("初始化交易追踪器...")
    
    async def track_transaction(self, tx_hash: str) -> Optional[Dict]:
        """追踪交易"""
        try:
            # 模拟交易追踪
            tracking_result = {
                'tx_hash': tx_hash,
                'status': 'completed',
                'confirmations': np.random.randint(1, 100),
                'tracking_path': self._generate_tracking_path(),
                'related_addresses': self._generate_related_addresses(),
                'timestamp': int(time.time() * 1000)
            }
            
            self.tracking_results[tx_hash] = tracking_result
            
            return tracking_result
            
        except Exception as e:
            self.logger.error(f"追踪交易 {tx_hash} 失败: {e}")
            return None
    
    def _generate_tracking_path(self) -> List[Dict]:
        """生成追踪路径"""
        return [
            {
                'step': 1,
                'action': 'initial_transfer',
                'from': '0x123...',
                'to': '0x456...',
                'value': 10.5,
                'timestamp': int(time.time() * 1000) - 3600000
            },
            {
                'step': 2,
                'action': 'contract_interaction',
                'contract': '0x789...',
                'value': 0,
                'timestamp': int(time.time() * 1000) - 1800000
            },
            {
                'step': 3,
                'action': 'final_transfer',
                'from': '0xabc...',
                'to': '0xdef...',
                'value': 10.5,
                'timestamp': int(time.time() * 1000)
            }
        ]
    
    def _generate_related_addresses(self) -> List[str]:
        """生成相关地址"""
        return [
            '0x1234567890123456789012345678901234567890',
            '0xabcdefabcdefabcdefabcdefabcdefabcdefabcd',
            '0x1111111111111111111111111111111111111111'
        ]


class BlockchainDataSync:
    """区块链数据同步器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.sync_status = {}
        self.last_sync_times = {}
    
    async def initialize(self):
        """初始化区块链数据同步器"""
        self.logger.info("初始化区块链数据同步器...")
    
    async def sync_historical_data(self, network: str, start_block: int, end_block: int) -> bool:
        """同步历史数据"""
        try:
            self.logger.info(f"开始同步历史数据: {network} - 区块 {start_block} 到 {end_block}")
            
            # 模拟历史数据同步
            for block_number in range(start_block, end_block + 1):
                # 处理每个区块
                if block_number % 100 == 0:
                    self.logger.info(f"同步进度: {network} - 区块 #{block_number}")
                
                # 可以在这里添加实际的同步逻辑
                await asyncio.sleep(0.01)  # 模拟处理时间
            
            self.logger.info(f"历史数据同步完成: {network}")
            return True
            
        except Exception as e:
            self.logger.error(f"同步历史数据失败: {e}")
            return False
    
    async def sync_real_time_data(self, network: str) -> bool:
        """同步实时数据"""
        try:
            self.logger.info(f"开始同步实时数据: {network}")
            
            # 模拟实时数据同步
            current_time = int(time.time() * 1000)
            self.last_sync_times[network] = current_time
            
            return True
            
        except Exception as e:
            self.logger.error(f"同步实时数据失败: {e}")
            return False
    
    def get_sync_status(self, network: str) -> Dict[str, Any]:
        """获取同步状态"""
        return {
            'network': network,
            'last_sync_time': self.last_sync_times.get(network, 0),
            'is_syncing': network in self.sync_status,
            'sync_progress': self.sync_status.get(network, 0)
        }


# 使用示例和测试
async def test_blockchain_data_service():
    """测试区块链数据服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("⛓️ 启动区块链数据服务测试...")
    
    # 创建服务
    service = BlockchainDataService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 区块链数据服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试API连接
        print("\n🔗 测试API连接...")
        
        for network_name, api in service.blockchain_apis.items():
            if api.is_connected:
                print(f"✅ {network_name} API 已连接")
            else:
                print(f"❌ {network_name} API 未连接")
        
        # 测试DeFi数据收集
        print("\n🏦 测试DeFi数据收集...")
        
        for network_name, collector in service.defi_collectors.items():
            if collector.is_connected:
                protocol_data = await collector.get_protocol_stats('uniswap')
                if protocol_data:
                    print(f"{network_name} Uniswap TVL: ${protocol_data.tvl:,.2f}")
        
        # 测试钱包分析
        print("\n👛 测试钱包分析...")
        
        test_address = "0x742d35Cc6634C0532925a3b8D9f2dB7d6bF6e9f1"
        mock_transactions = [
            TransactionData(
                hash="0x123...",
                from_address=test_address,
                to_address="0x456...",
                value=10.5,
                gas_price=20,
                gas_used=21000,
                block_number=15000000,
                timestamp=int(time.time() * 1000),
                network='ethereum',
                status='1',
                input_data='',
                logs=[],
                metadata={}
            ),
            TransactionData(
                hash="0x456...",
                from_address="0x789...",
                to_address=test_address,
                value=5.2,
                gas_price=25,
                gas_used=21000,
                block_number=15000001,
                timestamp=int(time.time() * 1000) + 3600000,
                network='ethereum',
                status='1',
                input_data='',
                logs=[],
                metadata={}
            )
        ]
        
        wallet_data = await service.wallet_analyzer.analyze_wallet(test_address, mock_transactions)
        print(f"钱包 {test_address} 风险分数: {wallet_data.risk_score:.2f}")
        print(f"钱包标签: {wallet_data.labels}")
        
        # 测试交易追踪
        print("\n🔍 测试交易追踪...")
        
        test_tx_hash = "0x1234567890123456789012345678901234567890123456789012345678901234"
        tracking_result = await service.transaction_tracker.track_transaction(test_tx_hash)
        
        if tracking_result:
            print(f"交易追踪状态: {tracking_result['status']}")
            print(f"确认数: {tracking_result['confirmations']}")
            print(f"追踪步骤: {len(tracking_result['tracking_path'])}")
        
        # 运行更多时间让后台任务工作
        await asyncio.sleep(20)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        total_apis = len(service.blockchain_apis)
        connected_apis = sum(1 for api in service.blockchain_apis.values() if api.is_connected)
        
        print(f"区块链API: {connected_apis}/{total_apis} 已连接")
        print(f"DeFi收集器: {len(service.defi_collectors)} 个")
        print(f"追踪结果数量: {len(service.transaction_tracker.tracking_results)}")
        
        print("\n🛑 停止区块链数据服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 区块链数据服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_blockchain_data_service())