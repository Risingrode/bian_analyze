"""
相关性分析和配对交易模块
分析币种间的相关性，发现套利和对冲机会
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from scipy import stats
from sklearn.linear_model import LinearRegression
from dataclasses import dataclass


@dataclass
class PairTradingSignal:
    """配对交易信号"""
    pair: Tuple[str, str]
    z_score: float
    signal: str  # 'LONG_A_SHORT_B', 'SHORT_A_LONG_B', 'NEUTRAL'
    confidence: float
    hedge_ratio: float
    spread: float
    timestamp: pd.Timestamp


class CorrelationAnalyzer:
    """相关性分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_correlation_matrix(self, price_data: Dict[str, pd.Series],
                                     method: str = 'pearson') -> pd.DataFrame:
        """
        计算相关性矩阵
        
        Args:
            price_data: {symbol: price_series} 字典
            method: 相关性计算方法 ('pearson', 'spearman', 'kendall')
            
        Returns:
            相关性矩阵
        """
        # 转换为DataFrame
        df = pd.DataFrame(price_data)
        
        # 对齐数据（处理缺失值）
        df = df.dropna()
        
        if len(df) < 10:
            self.logger.warning("数据点不足，相关性分析可能不准确")
        
        # 计算相关性
        corr_matrix = df.corr(method=method)
        
        return corr_matrix
    
    def find_highly_correlated_pairs(self, price_data: Dict[str, pd.Series],
                                    threshold: float = 0.7,
                                    method: str = 'pearson') -> List[Dict]:
        """
        找出高度相关的币对
        
        Args:
            price_data: 价格数据
            threshold: 相关性阈值
            method: 计算方法
            
        Returns:
            高相关性币对列表
        """
        corr_matrix = self.calculate_correlation_matrix(price_data, method)
        
        highly_correlated = []
        symbols = corr_matrix.columns.tolist()
        
        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                corr = corr_matrix.iloc[i, j]
                
                if abs(corr) >= threshold:
                    highly_correlated.append({
                        'pair': (symbols[i], symbols[j]),
                        'correlation': corr,
                        'type': '正相关' if corr > 0 else '负相关',
                        'strength': self._interpret_correlation(abs(corr))
                    })
        
        # 按相关性强度排序
        highly_correlated.sort(key=lambda x: abs(x['correlation']), reverse=True)
        
        return highly_correlated
    
    def calculate_rolling_correlation(self, series1: pd.Series, series2: pd.Series,
                                     window: int = 30) -> pd.Series:
        """
        计算滚动相关性
        
        Args:
            series1: 价格序列1
            series2: 价格序列2
            window: 滚动窗口
            
        Returns:
            滚动相关性序列
        """
        return series1.rolling(window=window).corr(series2)
    
    def calculate_beta(self, asset_returns: pd.Series, 
                      market_returns: pd.Series) -> Dict:
        """
        计算Beta系数
        
        Args:
            asset_returns: 资产收益率
            market_returns: 市场收益率
            
        Returns:
            Beta分析结果
        """
        # 对齐数据
        aligned_data = pd.DataFrame({
            'asset': asset_returns,
            'market': market_returns
        }).dropna()
        
        if len(aligned_data) < 10:
            return {
                'beta': 1.0,
                'alpha': 0.0,
                'r_squared': 0.0,
                'error': '数据不足'
            }
        
        X = aligned_data['market'].values.reshape(-1, 1)
        y = aligned_data['asset'].values
        
        # 线性回归
        model = LinearRegression()
        model.fit(X, y)
        
        beta = model.coef_[0]
        alpha = model.intercept_
        
        # R方
        y_pred = model.predict(X)
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0
        
        # 解释
        interpretation = self._interpret_beta(beta)
        
        return {
            'beta': beta,
            'alpha': alpha,
            'r_squared': r_squared,
            'interpretation': interpretation,
            'systematic_risk': '高' if abs(beta) > 1.5 else '中' if abs(beta) > 0.5 else '低'
        }
    
    def _interpret_correlation(self, corr: float) -> str:
        """解释相关性强度"""
        if corr >= 0.9:
            return "非常强"
        elif corr >= 0.7:
            return "强"
        elif corr >= 0.5:
            return "中等"
        elif corr >= 0.3:
            return "弱"
        else:
            return "非常弱"
    
    def _interpret_beta(self, beta: float) -> str:
        """解释Beta值"""
        if beta > 1.2:
            return "高Beta，波动性大于市场，进攻型"
        elif beta > 0.8:
            return "接近市场Beta，跟随市场走势"
        elif beta > 0.3:
            return "低Beta，波动性小于市场，防御型"
        elif beta > -0.3:
            return "接近零Beta，与市场相关性很弱"
        else:
            return "负Beta，与市场反向运动"


class PairTradingStrategy:
    """配对交易策略"""
    
    def __init__(self, lookback_period: int = 60, z_threshold: float = 2.0):
        """
        初始化配对交易策略
        
        Args:
            lookback_period: 回看周期
            z_threshold: Z-score阈值
        """
        self.logger = logging.getLogger(__name__)
        self.lookback_period = lookback_period
        self.z_threshold = z_threshold
    
    def find_cointegrated_pairs(self, price_data: Dict[str, pd.Series],
                               significance_level: float = 0.05) -> List[Dict]:
        """
        找出协整的币对
        
        Args:
            price_data: 价格数据
            significance_level: 显著性水平
            
        Returns:
            协整币对列表
        """
        from statsmodels.tsa.stattools import coint
        
        symbols = list(price_data.keys())
        cointegrated_pairs = []
        
        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                symbol1, symbol2 = symbols[i], symbols[j]
                series1 = price_data[symbol1].dropna()
                series2 = price_data[symbol2].dropna()
                
                # 对齐数据
                common_index = series1.index.intersection(series2.index)
                if len(common_index) < 30:
                    continue
                
                s1 = series1[common_index]
                s2 = series2[common_index]
                
                try:
                    # 协整检验
                    score, pvalue, _ = coint(s1, s2)
                    
                    if pvalue < significance_level:
                        # 计算对冲比率
                        hedge_ratio = self._calculate_hedge_ratio(s1, s2)
                        
                        cointegrated_pairs.append({
                            'pair': (symbol1, symbol2),
                            'p_value': pvalue,
                            'test_score': score,
                            'hedge_ratio': hedge_ratio,
                            'significance': '强' if pvalue < 0.01 else '中等'
                        })
                except Exception as e:
                    self.logger.debug(f"协整检验失败 {symbol1}-{symbol2}: {e}")
        
        # 按p-value排序
        cointegrated_pairs.sort(key=lambda x: x['p_value'])
        
        return cointegrated_pairs
    
    def _calculate_hedge_ratio(self, series1: pd.Series, series2: pd.Series) -> float:
        """计算对冲比率"""
        X = series2.values.reshape(-1, 1)
        y = series1.values
        
        model = LinearRegression()
        model.fit(X, y)
        
        return model.coef_[0]
    
    def calculate_spread(self, price1: pd.Series, price2: pd.Series,
                        hedge_ratio: float = None) -> pd.Series:
        """
        计算价差
        
        Args:
            price1: 价格序列1
            price2: 价格序列2
            hedge_ratio: 对冲比率（如果为None则自动计算）
            
        Returns:
            价差序列
        """
        if hedge_ratio is None:
            hedge_ratio = self._calculate_hedge_ratio(price1, price2)
        
        spread = price1 - hedge_ratio * price2
        
        return spread
    
    def calculate_z_score(self, spread: pd.Series, window: int = None) -> pd.Series:
        """
        计算Z-score
        
        Args:
            spread: 价差序列
            window: 滚动窗口（如果为None则使用全部数据）
            
        Returns:
            Z-score序列
        """
        if window is None:
            window = self.lookback_period
        
        rolling_mean = spread.rolling(window=window).mean()
        rolling_std = spread.rolling(window=window).std()
        
        z_score = (spread - rolling_mean) / rolling_std
        
        return z_score
    
    def generate_signals(self, price1: pd.Series, price2: pd.Series,
                        symbol1: str, symbol2: str,
                        hedge_ratio: float = None) -> List[PairTradingSignal]:
        """
        生成配对交易信号
        
        Args:
            price1: 价格序列1
            price2: 价格序列2
            symbol1: 币种1
            symbol2: 币种2
            hedge_ratio: 对冲比率
            
        Returns:
            信号列表
        """
        # 计算价差和Z-score
        spread = self.calculate_spread(price1, price2, hedge_ratio)
        z_score = self.calculate_z_score(spread)
        
        if hedge_ratio is None:
            hedge_ratio = self._calculate_hedge_ratio(price1, price2)
        
        signals = []
        
        for i in range(len(z_score)):
            if pd.isna(z_score.iloc[i]):
                continue
            
            z = z_score.iloc[i]
            
            # 生成信号
            if z > self.z_threshold:
                # 价差过大，做多价差（做空symbol1，做多symbol2）
                signal = 'SHORT_A_LONG_B'
                confidence = min((z - self.z_threshold) / self.z_threshold, 1.0)
            elif z < -self.z_threshold:
                # 价差过小，做空价差（做多symbol1，做空symbol2）
                signal = 'LONG_A_SHORT_B'
                confidence = min((abs(z) - self.z_threshold) / self.z_threshold, 1.0)
            elif abs(z) < 0.5:
                # 接近均值，平仓
                signal = 'CLOSE'
                confidence = 1.0 - abs(z) / 0.5
            else:
                # 持有
                signal = 'HOLD'
                confidence = 0.5
            
            signals.append(PairTradingSignal(
                pair=(symbol1, symbol2),
                z_score=z,
                signal=signal,
                confidence=confidence,
                hedge_ratio=hedge_ratio,
                spread=spread.iloc[i],
                timestamp=z_score.index[i]
            ))
        
        return signals
    
    def get_latest_signal(self, price1: pd.Series, price2: pd.Series,
                         symbol1: str, symbol2: str,
                         hedge_ratio: float = None) -> Optional[PairTradingSignal]:
        """获取最新信号"""
        signals = self.generate_signals(price1, price2, symbol1, symbol2, hedge_ratio)
        
        if signals:
            return signals[-1]
        return None
    
    def backtest_pair(self, price1: pd.Series, price2: pd.Series,
                     symbol1: str, symbol2: str,
                     initial_capital: float = 10000) -> Dict:
        """
        回测配对交易策略
        
        Args:
            price1: 价格序列1
            price2: 价格序列2
            symbol1: 币种1
            symbol2: 币种2
            initial_capital: 初始资金
            
        Returns:
            回测结果
        """
        signals = self.generate_signals(price1, price2, symbol1, symbol2)
        
        capital = initial_capital
        position = None  # None, 'LONG_SPREAD', 'SHORT_SPREAD'
        entry_price1 = None
        entry_price2 = None
        trades = []
        equity_curve = []
        
        for i, signal in enumerate(signals):
            current_price1 = price1.iloc[i]
            current_price2 = price2.iloc[i]
            
            # 开仓
            if position is None:
                if signal.signal == 'LONG_A_SHORT_B':
                    # 做多A，做空B
                    position = 'LONG_SPREAD'
                    entry_price1 = current_price1
                    entry_price2 = current_price2
                    
                elif signal.signal == 'SHORT_A_LONG_B':
                    # 做空A，做多B
                    position = 'SHORT_SPREAD'
                    entry_price1 = current_price1
                    entry_price2 = current_price2
            
            # 平仓
            elif signal.signal == 'CLOSE' or (
                position == 'LONG_SPREAD' and signal.signal == 'SHORT_A_LONG_B'
            ) or (
                position == 'SHORT_SPREAD' and signal.signal == 'LONG_A_SHORT_B'
            ):
                # 计算盈亏
                if position == 'LONG_SPREAD':
                    pnl_pct = ((current_price1 - entry_price1) / entry_price1 - 
                              (current_price2 - entry_price2) / entry_price2)
                else:  # SHORT_SPREAD
                    pnl_pct = ((entry_price1 - current_price1) / entry_price1 - 
                              (entry_price2 - current_price2) / entry_price2)
                
                pnl = capital * pnl_pct * 0.5  # 假设50%仓位
                capital += pnl
                
                trades.append({
                    'entry_time': signals[i - 10].timestamp if i >= 10 else signals[0].timestamp,
                    'exit_time': signal.timestamp,
                    'position': position,
                    'pnl': pnl,
                    'pnl_percent': pnl_pct * 100
                })
                
                position = None
            
            equity_curve.append(capital)
        
        # 计算统计
        if trades:
            total_return = ((capital - initial_capital) / initial_capital) * 100
            num_trades = len(trades)
            winning_trades = [t for t in trades if t['pnl'] > 0]
            win_rate = len(winning_trades) / num_trades if num_trades > 0 else 0
            avg_pnl = np.mean([t['pnl'] for t in trades])
        else:
            total_return = 0
            num_trades = 0
            win_rate = 0
            avg_pnl = 0
        
        return {
            'initial_capital': initial_capital,
            'final_capital': capital,
            'total_return_percent': total_return,
            'num_trades': num_trades,
            'win_rate': win_rate,
            'avg_pnl': avg_pnl,
            'trades': trades,
            'equity_curve': equity_curve
        }


class StatisticalArbitrageAnalyzer:
    """统计套利分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def detect_arbitrage_opportunities(self, exchange_prices: Dict[str, Dict[str, float]],
                                      min_spread_percent: float = 0.5) -> List[Dict]:
        """
        检测跨交易所套利机会
        
        Args:
            exchange_prices: {exchange: {symbol: price}}
            min_spread_percent: 最小价差百分比
            
        Returns:
            套利机会列表
        """
        opportunities = []
        
        # 找出所有交易所都有的币种
        common_symbols = set.intersection(*[set(prices.keys()) for prices in exchange_prices.values()])
        
        for symbol in common_symbols:
            prices = {exchange: prices[symbol] for exchange, prices in exchange_prices.items() 
                     if symbol in prices}
            
            if len(prices) < 2:
                continue
            
            # 找最高价和最低价
            max_exchange = max(prices, key=prices.get)
            min_exchange = min(prices, key=prices.get)
            
            max_price = prices[max_exchange]
            min_price = prices[min_exchange]
            
            # 计算价差
            spread_percent = ((max_price - min_price) / min_price) * 100
            
            if spread_percent >= min_spread_percent:
                # 扣除交易费用（假设0.1%）
                estimated_profit = spread_percent - 0.2  # 双边手续费
                
                if estimated_profit > 0:
                    opportunities.append({
                        'symbol': symbol,
                        'buy_exchange': min_exchange,
                        'sell_exchange': max_exchange,
                        'buy_price': min_price,
                        'sell_price': max_price,
                        'spread_percent': spread_percent,
                        'estimated_profit_percent': estimated_profit,
                        'action': f'在{min_exchange}买入，在{max_exchange}卖出'
                    })
        
        # 按利润排序
        opportunities.sort(key=lambda x: x['estimated_profit_percent'], reverse=True)
        
        return opportunities
    
    def analyze_triangular_arbitrage(self, prices: Dict[Tuple[str, str], float]) -> List[Dict]:
        """
        三角套利分析
        
        Args:
            prices: {(base, quote): price} 例如 {('BTC', 'USDT'): 50000}
            
        Returns:
            三角套利机会
        """
        opportunities = []
        
        # 简化示例：BTC/USDT, ETH/USDT, ETH/BTC
        if (('BTC', 'USDT') in prices and 
            ('ETH', 'USDT') in prices and 
            ('ETH', 'BTC') in prices):
            
            btc_usdt = prices[('BTC', 'USDT')]
            eth_usdt = prices[('ETH', 'USDT')]
            eth_btc = prices[('ETH', 'BTC')]
            
            # 路径1: USDT -> BTC -> ETH -> USDT
            implied_eth_usdt = btc_usdt * eth_btc
            spread1 = ((implied_eth_usdt - eth_usdt) / eth_usdt) * 100
            
            # 路径2: USDT -> ETH -> BTC -> USDT
            implied_btc_usdt = eth_usdt / eth_btc
            spread2 = ((implied_btc_usdt - btc_usdt) / btc_usdt) * 100
            
            # 扣除手续费（3次交易，假设每次0.1%）
            min_profitable_spread = 0.3
            
            if spread1 > min_profitable_spread:
                opportunities.append({
                    'path': 'USDT -> BTC -> ETH -> USDT',
                    'spread_percent': spread1,
                    'estimated_profit': spread1 - 0.3,
                    'steps': [
                        f'用USDT买入BTC',
                        f'用BTC买入ETH',
                        f'卖出ETH换回USDT'
                    ]
                })
            
            if spread2 > min_profitable_spread:
                opportunities.append({
                    'path': 'USDT -> ETH -> BTC -> USDT',
                    'spread_percent': spread2,
                    'estimated_profit': spread2 - 0.3,
                    'steps': [
                        f'用USDT买入ETH',
                        f'用ETH买入BTC',
                        f'卖出BTC换回USDT'
                    ]
                })
        
        return opportunities


def comprehensive_correlation_analysis(price_data: Dict[str, pd.Series]) -> Dict:
    """
    综合相关性分析
    
    Args:
        price_data: 多个币种的价格数据
        
    Returns:
        综合分析结果
    """
    analyzer = CorrelationAnalyzer()
    
    # 相关性矩阵
    corr_matrix = analyzer.calculate_correlation_matrix(price_data)
    
    # 高相关性币对
    high_corr_pairs = analyzer.find_highly_correlated_pairs(price_data, threshold=0.6)
    
    # 配对交易
    pair_trading = PairTradingStrategy()
    cointegrated_pairs = pair_trading.find_cointegrated_pairs(price_data)
    
    return {
        'correlation_matrix': corr_matrix,
        'highly_correlated_pairs': high_corr_pairs[:10],  # Top 10
        'cointegrated_pairs': cointegrated_pairs[:5],  # Top 5
        'num_symbols': len(price_data),
        'analysis_timestamp': pd.Timestamp.now()
    }

