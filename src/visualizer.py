"""
数据可视化模块
提供K线图、指标图等可视化功能
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
import seaborn as sns
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Dict, List, Optional
import logging


class Visualizer:
    """数据可视化器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        # 设置中文字体
        plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False
        # 设置样式
        sns.set_style("darkgrid")
    
    def plot_candlestick_matplotlib(self, data: pd.DataFrame, 
                                   title: str = "K线图",
                                   save_path: Optional[str] = None):
        """
        使用Matplotlib绘制K线图
        
        Args:
            data: K线数据
            title: 图表标题
            save_path: 保存路径
        """
        fig, ax = plt.subplots(figsize=(15, 8))
        
        # 准备数据
        dates = data.index
        opens = data['open']
        highs = data['high']
        lows = data['low']
        closes = data['close']
        
        # 绘制K线
        for i in range(len(data)):
            color = 'red' if closes.iloc[i] >= opens.iloc[i] else 'green'
            
            # 实体
            height = abs(closes.iloc[i] - opens.iloc[i])
            bottom = min(opens.iloc[i], closes.iloc[i])
            rect = Rectangle((i - 0.4, bottom), 0.8, height, 
                           facecolor=color, edgecolor=color, alpha=0.8)
            ax.add_patch(rect)
            
            # 影线
            ax.plot([i, i], [lows.iloc[i], highs.iloc[i]], 
                   color=color, linewidth=1)
        
        ax.set_xlim(-0.5, len(data) - 0.5)
        ax.set_ylim(data['low'].min() * 0.99, data['high'].max() * 1.01)
        ax.set_title(title, fontsize=16)
        ax.set_xlabel('时间', fontsize=12)
        ax.set_ylabel('价格', fontsize=12)
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"图表已保存至 {save_path}")
        
        return fig
    
    def plot_candlestick_plotly(self, data: pd.DataFrame, 
                               indicators: Optional[Dict] = None,
                               title: str = "K线图") -> go.Figure:
        """
        使用Plotly绘制交互式K线图
        
        Args:
            data: K线数据
            indicators: 技术指标数据
            title: 图表标题
            
        Returns:
            Plotly图表对象
        """
        # 创建子图
        rows = 3 if indicators else 1
        row_heights = [0.6, 0.2, 0.2] if indicators else [1.0]
        
        fig = make_subplots(
            rows=rows, cols=1,
            shared_xaxes=True,
            vertical_spacing=0.03,
            row_heights=row_heights,
            subplot_titles=(title, '成交量', 'MACD') if indicators else (title,)
        )
        
        # K线图
        fig.add_trace(
            go.Candlestick(
                x=data.index,
                open=data['open'],
                high=data['high'],
                low=data['low'],
                close=data['close'],
                name='K线',
                increasing_line_color='red',
                decreasing_line_color='green'
            ),
            row=1, col=1
        )
        
        # 添加均线
        if indicators and 'ma' in indicators:
            ma_data = indicators['ma']
            colors = ['blue', 'orange', 'purple', 'brown']
            for i, col in enumerate(ma_data.columns):
                fig.add_trace(
                    go.Scatter(
                        x=ma_data.index,
                        y=ma_data[col],
                        name=col,
                        line=dict(color=colors[i % len(colors)], width=1)
                    ),
                    row=1, col=1
                )
        
        # 添加布林带
        if indicators and 'bb' in indicators:
            bb_data = indicators['bb']
            fig.add_trace(
                go.Scatter(
                    x=bb_data.index,
                    y=bb_data['BB_upper'],
                    name='布林上轨',
                    line=dict(color='gray', width=1, dash='dash')
                ),
                row=1, col=1
            )
            fig.add_trace(
                go.Scatter(
                    x=bb_data.index,
                    y=bb_data['BB_lower'],
                    name='布林下轨',
                    line=dict(color='gray', width=1, dash='dash'),
                    fill='tonexty',
                    fillcolor='rgba(128,128,128,0.1)'
                ),
                row=1, col=1
            )
        
        # 成交量图
        if indicators:
            colors = ['red' if data['close'].iloc[i] >= data['open'].iloc[i] 
                     else 'green' for i in range(len(data))]
            
            fig.add_trace(
                go.Bar(
                    x=data.index,
                    y=data['volume'],
                    name='成交量',
                    marker_color=colors,
                    showlegend=False
                ),
                row=2, col=1
            )
        
        # MACD图
        if indicators and 'macd' in indicators:
            macd_data = indicators['macd']
            
            # MACD线
            fig.add_trace(
                go.Scatter(
                    x=macd_data.index,
                    y=macd_data['MACD'],
                    name='MACD',
                    line=dict(color='blue', width=1)
                ),
                row=3, col=1
            )
            
            # 信号线
            fig.add_trace(
                go.Scatter(
                    x=macd_data.index,
                    y=macd_data['MACD_signal'],
                    name='信号线',
                    line=dict(color='orange', width=1)
                ),
                row=3, col=1
            )
            
            # 柱状图
            colors = ['red' if val >= 0 else 'green' 
                     for val in macd_data['MACD_hist']]
            fig.add_trace(
                go.Bar(
                    x=macd_data.index,
                    y=macd_data['MACD_hist'],
                    name='MACD柱',
                    marker_color=colors,
                    showlegend=False
                ),
                row=3, col=1
            )
        
        # 更新布局
        fig.update_layout(
            height=800,
            hovermode='x unified',
            dragmode='pan',
            template='plotly_dark',
            uirevision='keep'
        )
        # 打开K线范围滑块，便于拖动到目标位置
        try:
            fig.update_xaxes(rangeslider_visible=True, row=1, col=1)
        except Exception:
            fig.update_xaxes(rangeslider_visible=True)
        
        return fig
    
    def plot_indicators(self, data: pd.DataFrame, indicators: Dict,
                       save_path: Optional[str] = None):
        """
        绘制技术指标图
        
        Args:
            data: K线数据
            indicators: 指标数据
            save_path: 保存路径
        """
        fig, axes = plt.subplots(4, 1, figsize=(15, 12), sharex=True)
        
        # 价格和均线
        ax1 = axes[0]
        ax1.plot(data.index, data['close'], label='收盘价', linewidth=2)
        
        if 'ma' in indicators:
            ma_data = indicators['ma']
            for col in ma_data.columns:
                ax1.plot(ma_data.index, ma_data[col], label=col, alpha=0.7)
        
        ax1.set_ylabel('价格', fontsize=12)
        ax1.legend(loc='best')
        ax1.grid(True, alpha=0.3)
        ax1.set_title('价格与均线', fontsize=14)
        
        # RSI
        ax2 = axes[1]
        if 'rsi' in indicators:
            ax2.plot(data.index, indicators['rsi'], label='RSI', color='purple')
            ax2.axhline(y=70, color='r', linestyle='--', alpha=0.5)
            ax2.axhline(y=30, color='g', linestyle='--', alpha=0.5)
            ax2.fill_between(data.index, 30, 70, alpha=0.1)
        
        ax2.set_ylabel('RSI', fontsize=12)
        ax2.legend(loc='best')
        ax2.grid(True, alpha=0.3)
        ax2.set_ylim(0, 100)
        
        # MACD
        ax3 = axes[2]
        if 'macd' in indicators:
            macd_data = indicators['macd']
            ax3.plot(macd_data.index, macd_data['MACD'], label='MACD', color='blue')
            ax3.plot(macd_data.index, macd_data['MACD_signal'], 
                    label='信号线', color='orange')
            
            # 柱状图
            colors = ['red' if val >= 0 else 'green' 
                     for val in macd_data['MACD_hist']]
            ax3.bar(macd_data.index, macd_data['MACD_hist'], 
                   color=colors, alpha=0.5, label='MACD柱')
        
        ax3.set_ylabel('MACD', fontsize=12)
        ax3.legend(loc='best')
        ax3.grid(True, alpha=0.3)
        ax3.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        
        # 成交量
        ax4 = axes[3]
        colors = ['red' if data['close'].iloc[i] >= data['open'].iloc[i] 
                 else 'green' for i in range(len(data))]
        ax4.bar(data.index, data['volume'], color=colors, alpha=0.5)
        ax4.set_ylabel('成交量', fontsize=12)
        ax4.set_xlabel('时间', fontsize=12)
        ax4.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"图表已保存至 {save_path}")
        
        return fig
    
    def plot_heatmap(self, correlation_matrix: pd.DataFrame,
                    title: str = "相关性热力图",
                    save_path: Optional[str] = None):
        """
        绘制相关性热力图
        
        Args:
            correlation_matrix: 相关性矩阵
            title: 标题
            save_path: 保存路径
        """
        fig, ax = plt.subplots(figsize=(12, 10))
        
        sns.heatmap(
            correlation_matrix,
            annot=True,
            fmt='.2f',
            cmap='coolwarm',
            center=0,
            square=True,
            linewidths=1,
            cbar_kws={"shrink": 0.8},
            ax=ax
        )
        
        ax.set_title(title, fontsize=16, pad=20)
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"热力图已保存至 {save_path}")
        
        return fig
    
    def plot_price_distribution(self, data: pd.DataFrame,
                               save_path: Optional[str] = None):
        """
        绘制价格分布图
        
        Args:
            data: K线数据
            save_path: 保存路径
        """
        fig, axes = plt.subplots(1, 2, figsize=(15, 5))
        
        # 价格分布直方图
        ax1 = axes[0]
        ax1.hist(data['close'], bins=50, color='skyblue', edgecolor='black', alpha=0.7)
        ax1.axvline(data['close'].mean(), color='red', 
                   linestyle='--', label=f'均值: {data["close"].mean():.2f}')
        ax1.axvline(data['close'].median(), color='green', 
                   linestyle='--', label=f'中位数: {data["close"].median():.2f}')
        ax1.set_xlabel('价格', fontsize=12)
        ax1.set_ylabel('频数', fontsize=12)
        ax1.set_title('价格分布', fontsize=14)
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # 价格箱线图
        ax2 = axes[1]
        ax2.boxplot([data['close']], labels=['收盘价'])
        ax2.set_ylabel('价格', fontsize=12)
        ax2.set_title('价格箱线图', fontsize=14)
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"分布图已保存至 {save_path}")
        
        return fig
    
    def plot_volume_analysis(self, data: pd.DataFrame,
                           save_path: Optional[str] = None):
        """
        绘制成交量分析图
        
        Args:
            data: K线数据
            save_path: 保存路径
        """
        fig, axes = plt.subplots(2, 1, figsize=(15, 10), sharex=True)
        
        # 价格和成交量
        ax1 = axes[0]
        ax1.plot(data.index, data['close'], label='收盘价', color='blue')
        ax1.set_ylabel('价格', fontsize=12)
        ax1.legend(loc='upper left')
        ax1.grid(True, alpha=0.3)
        ax1.set_title('价格与成交量分析', fontsize=14)
        
        # 成交量
        ax2 = axes[1]
        colors = ['red' if data['close'].iloc[i] >= data['open'].iloc[i] 
                 else 'green' for i in range(len(data))]
        ax2.bar(data.index, data['volume'], color=colors, alpha=0.5)
        
        # 成交量均线
        vol_ma = data['volume'].rolling(window=20).mean()
        ax2.plot(data.index, vol_ma, color='orange', 
                label='成交量20日均线', linewidth=2)
        
        ax2.set_ylabel('成交量', fontsize=12)
        ax2.set_xlabel('时间', fontsize=12)
        ax2.legend(loc='upper left')
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"成交量分析图已保存至 {save_path}")
        
        return fig
    
    def plot_backtest_results(self, equity_curve: pd.Series, 
                             trades: List = None,
                             save_path: Optional[str] = None):
        """
        绘制回测结果
        
        Args:
            equity_curve: 权益曲线
            trades: 交易记录
            save_path: 保存路径
        """
        fig, axes = plt.subplots(2, 1, figsize=(15, 10), sharex=True)
        
        # 权益曲线
        ax1 = axes[0]
        ax1.plot(equity_curve.index, equity_curve, label='权益曲线', linewidth=2, color='blue')
        
        # 计算回撤
        cummax = equity_curve.cummax()
        drawdown = (equity_curve - cummax) / cummax * 100
        
        ax1.fill_between(equity_curve.index, equity_curve, cummax, 
                        where=equity_curve<cummax, alpha=0.3, color='red', label='回撤区域')
        
        ax1.set_ylabel('权益', fontsize=12)
        ax1.set_title('回测权益曲线', fontsize=14)
        ax1.legend(loc='best')
        ax1.grid(True, alpha=0.3)
        
        # 回撤曲线
        ax2 = axes[1]
        ax2.fill_between(drawdown.index, drawdown, 0, 
                        where=drawdown<0, alpha=0.5, color='red')
        ax2.plot(drawdown.index, drawdown, color='darkred', linewidth=1)
        ax2.set_ylabel('回撤 (%)', fontsize=12)
        ax2.set_xlabel('时间', fontsize=12)
        ax2.set_title('回撤曲线', fontsize=14)
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"回测结果图已保存至 {save_path}")
        
        return fig
    
    def plot_sentiment_gauge(self, sentiment_score: float, 
                            title: str = "市场情绪指数",
                            save_path: Optional[str] = None):
        """
        绘制情绪仪表盘
        
        Args:
            sentiment_score: 情绪分数 (0-100)
            title: 标题
            save_path: 保存路径
        """
        fig, ax = plt.subplots(figsize=(10, 6), subplot_kw={'projection': 'polar'})
        
        # 设置角度范围 (0-180度)
        theta = np.linspace(0, np.pi, 100)
        
        # 背景颜色区域
        colors = ['darkred', 'red', 'yellow', 'lightgreen', 'green']
        boundaries = [0, 20, 40, 60, 80, 100]
        
        for i in range(len(colors)):
            start_angle = boundaries[i] / 100 * np.pi
            end_angle = boundaries[i+1] / 100 * np.pi
            theta_segment = np.linspace(start_angle, end_angle, 20)
            ax.fill_between(theta_segment, 0, 1, alpha=0.3, color=colors[i])
        
        # 指针
        needle_angle = sentiment_score / 100 * np.pi
        ax.arrow(needle_angle, 0, 0, 0.9, width=0.05, 
                head_width=0.15, head_length=0.1, fc='black', ec='black')
        
        # 标签
        labels = ['极度恐惧', '恐惧', '中性', '贪婪', '极度贪婪']
        label_positions = [10, 30, 50, 70, 90]
        
        for label, pos in zip(labels, label_positions):
            angle = pos / 100 * np.pi
            ax.text(angle, 1.15, label, ha='center', va='center', fontsize=10)
        
        ax.set_ylim(0, 1.2)
        ax.set_theta_zero_location('W')
        ax.set_theta_direction(1)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(f'{title}\n分数: {sentiment_score:.1f}', 
                    fontsize=14, pad=20)
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"情绪仪表盘已保存至 {save_path}")
        
        return fig
    
    def plot_risk_return_scatter(self, symbols_data: Dict[str, Dict], 
                                 save_path: Optional[str] = None):
        """
        绘制风险收益散点图
        
        Args:
            symbols_data: {symbol: {'return': x, 'volatility': y, 'sharpe': z}}
            save_path: 保存路径
        """
        fig, ax = plt.subplots(figsize=(12, 8))
        
        symbols = list(symbols_data.keys())
        returns = [symbols_data[s]['return'] for s in symbols]
        volatilities = [symbols_data[s]['volatility'] for s in symbols]
        sharpes = [symbols_data[s].get('sharpe', 0) for s in symbols]
        
        # 根据夏普比率设置颜色
        scatter = ax.scatter(volatilities, returns, s=200, c=sharpes, 
                           cmap='RdYlGn', alpha=0.6, edgecolors='black')
        
        # 添加标签
        for i, symbol in enumerate(symbols):
            ax.annotate(symbol, (volatilities[i], returns[i]), 
                       fontsize=9, ha='center')
        
        # 颜色条
        cbar = plt.colorbar(scatter, ax=ax)
        cbar.set_label('夏普比率', fontsize=12)
        
        ax.set_xlabel('波动率 (风险)', fontsize=12)
        ax.set_ylabel('收益率 (%)', fontsize=12)
        ax.set_title('风险-收益分析', fontsize=14)
        ax.grid(True, alpha=0.3)
        ax.axhline(y=0, color='black', linestyle='--', linewidth=0.5)
        ax.axvline(x=0, color='black', linestyle='--', linewidth=0.5)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"风险收益图已保存至 {save_path}")
        
        return fig
    
    def plot_pattern_recognition(self, data: pd.DataFrame, patterns: List,
                                 save_path: Optional[str] = None):
        """
        绘制K线形态识别结果
        
        Args:
            data: K线数据
            patterns: 形态列表
            save_path: 保存路径
        """
        fig, ax = plt.subplots(figsize=(15, 8))
        
        # 绘制K线
        for i in range(len(data)):
            o = data['open'].iloc[i]
            c = data['close'].iloc[i]
            h = data['high'].iloc[i]
            l = data['low'].iloc[i]
            
            color = 'red' if c >= o else 'green'
            
            # 实体
            ax.add_patch(plt.Rectangle((i - 0.4, min(o, c)), 0.8, abs(c - o),
                                      facecolor=color, edgecolor=color, alpha=0.8))
            
            # 影线
            ax.plot([i, i], [l, h], color=color, linewidth=1)
        
        # 标注形态
        for pattern in patterns:
            idx = pattern.index
            price = pattern.price
            
            # 根据形态类型选择颜色
            if '看涨' in pattern.signal.value or '买入' in pattern.recommendation:
                marker_color = 'green'
                marker = '^'
            elif '看跌' in pattern.signal.value or '卖出' in pattern.recommendation:
                marker_color = 'red'
                marker = 'v'
            else:
                marker_color = 'blue'
                marker = 'o'
            
            ax.scatter(idx, price, s=200, c=marker_color, marker=marker, 
                      edgecolors='black', linewidths=2, zorder=5)
            ax.annotate(pattern.type.value, (idx, price), 
                       xytext=(10, 10), textcoords='offset points',
                       fontsize=8, bbox=dict(boxstyle='round,pad=0.5', 
                       facecolor=marker_color, alpha=0.3))
        
        ax.set_xlim(-0.5, len(data) - 0.5)
        ax.set_ylim(data['low'].min() * 0.99, data['high'].max() * 1.01)
        ax.set_title('K线形态识别', fontsize=14)
        ax.set_xlabel('时间', fontsize=12)
        ax.set_ylabel('价格', fontsize=12)
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            self.logger.info(f"形态识别图已保存至 {save_path}")
        
        return fig