"""
Web仪表盘
使用Dash创建交互式数据仪表盘
"""

import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from datetime import datetime, timedelta
import logging
from typing import Dict, List


class Dashboard:
    """Web仪表盘"""
    
    def __init__(self, analyzer_instance, config: Dict):
        """
        初始化仪表盘
        
        Args:
            analyzer_instance: 分析器实例
            config: 配置信息
        """
        self.analyzer = analyzer_instance
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # 创建Dash应用
        self.app = dash.Dash(
            __name__,
            external_stylesheets=[dbc.themes.DARKLY],
            title="币安行情分析系统"
        )
        
        # 设置布局
        self._setup_layout()
        
        # 设置回调
        self._setup_callbacks()
    
    def _setup_layout(self):
        """设置页面布局"""
        self.app.layout = dbc.Container([
            # 标题栏
            dbc.Row([
                dbc.Col([
                    html.H1("🚀 币安行情分析系统", 
                           className="text-center text-primary mb-4")
                ])
            ]),
            
            # 控制面板
            dbc.Row([
                dbc.Col([
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("控制面板", className="card-title"),
                            html.Hr(),
                            
                            # 交易对选择
                            html.Label("选择交易对:"),
                            dcc.Dropdown(
                                id='symbol-dropdown',
                                options=[
                                    {'label': symbol, 'value': symbol}
                                    for symbol in self.config['monitoring']['symbols']
                                ],
                                value=self.config['monitoring']['symbols'][0],
                                className="mb-3"
                            ),
                            
                            # 时间周期选择
                            html.Label("K线周期:"),
                            dcc.Dropdown(
                                id='interval-dropdown',
                                options=[
                                    {'label': '1分钟', 'value': '1m'},
                                    {'label': '5分钟', 'value': '5m'},
                                    {'label': '15分钟', 'value': '15m'},
                                    {'label': '1小时', 'value': '1h'},
                                    {'label': '4小时', 'value': '4h'},
                                    {'label': '1天', 'value': '1d'}
                                ],
                                value='1h',
                                className="mb-3"
                            ),
                            
                            # 数据量选择
                            html.Label("数据量:"),
                            dcc.Slider(
                                id='limit-slider',
                                min=50,
                                max=500,
                                step=50,
                                value=200,
                                marks={i: str(i) for i in range(50, 501, 100)},
                                className="mb-3"
                            ),
                            
                            # 刷新按钮
                            dbc.Button(
                                "刷新数据",
                                id='refresh-button',
                                color="primary",
                                className="w-100 mb-2"
                            ),
                            
                            # 自动刷新开关
                            dbc.Checklist(
                                options=[
                                    {"label": "自动刷新(30秒)", "value": 1}
                                ],
                                value=[],
                                id="auto-refresh-switch",
                                switch=True,
                            ),
                        ])
                    ])
                ], width=3),
                
                # 主要内容区域
                dbc.Col([
                    # 概览信息
                    dbc.Row([
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("当前价格", className="card-subtitle"),
                                    html.H3(id='current-price', className="text-success")
                                ])
                            ])
                        ], width=3),
                        
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("24h涨跌幅", className="card-subtitle"),
                                    html.H3(id='price-change', className="text-info")
                                ])
                            ])
                        ], width=3),
                        
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("24h成交量", className="card-subtitle"),
                                    html.H3(id='volume-24h', className="text-warning")
                                ])
                            ])
                        ], width=3),
                        
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("趋势", className="card-subtitle"),
                                    html.H3(id='trend', className="text-primary")
                                ])
                            ])
                        ], width=3),
                    ], className="mb-4"),
                    
                    # K线图
                    dbc.Card([
                        dbc.CardBody([
                            dcc.Loading(
                                id="loading-candlestick",
                                type="default",
                                children=dcc.Graph(id='candlestick-chart', 
                                                 style={'height': '600px'})
                            )
                        ])
                    ], className="mb-4"),
                    
                    # 技术指标
                    dbc.Row([
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H5("技术指标", className="card-title"),
                                    html.Hr(),
                                    html.Div(id='indicators-display')
                                ])
                            ])
                        ], width=6),
                        
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H5("交易建议", className="card-title"),
                                    html.Hr(),
                                    html.Div(id='trading-suggestion')
                                ])
                            ])
                        ], width=6),
                    ], className="mb-4"),
                    
                    # 支撑阻力位
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("支撑位与阻力位", className="card-title"),
                            html.Hr(),
                            dbc.Row([
                                dbc.Col([
                                    html.H6("阻力位", className="text-danger"),
                                    html.Div(id='resistance-levels')
                                ], width=6),
                                dbc.Col([
                                    html.H6("支撑位", className="text-success"),
                                    html.Div(id='support-levels')
                                ], width=6),
                            ])
                        ])
                    ])
                ], width=9)
            ]),
            
            # 自动刷新定时器
            dcc.Interval(
                id='interval-component',
                interval=30*1000,  # 30秒
                n_intervals=0,
                disabled=True
            ),
            
            # 数据存储
            dcc.Store(id='data-store')
            
        ], fluid=True, className="p-4")
    
    def _setup_callbacks(self):
        """设置回调函数"""
        
        @self.app.callback(
            Output('interval-component', 'disabled'),
            Input('auto-refresh-switch', 'value')
        )
        def toggle_auto_refresh(switch_value):
            """切换自动刷新"""
            return len(switch_value) == 0
        
        @self.app.callback(
            [
                Output('data-store', 'data'),
                Output('current-price', 'children'),
                Output('price-change', 'children'),
                Output('price-change', 'className'),
                Output('volume-24h', 'children'),
                Output('trend', 'children'),
                Output('candlestick-chart', 'figure'),
                Output('indicators-display', 'children'),
                Output('trading-suggestion', 'children'),
                Output('resistance-levels', 'children'),
                Output('support-levels', 'children'),
            ],
            [
                Input('refresh-button', 'n_clicks'),
                Input('interval-component', 'n_intervals')
            ],
            [
                State('symbol-dropdown', 'value'),
                State('interval-dropdown', 'value'),
                State('limit-slider', 'value')
            ]
        )
        def update_dashboard(n_clicks, n_intervals, symbol, interval, limit):
            """更新仪表盘数据"""
            try:
                # 获取数据
                klines = self.analyzer.binance_client.get_klines(
                    symbol, interval, limit
                )
                
                if klines.empty:
                    return self._empty_response()
                
                # 获取24h ticker
                ticker_24h = self.analyzer.binance_client.get_ticker_24h(symbol)
                
                # 计算技术指标
                analysis = self.analyzer.technical_analyzer.comprehensive_analysis(klines)
                signals = self.analyzer.technical_analyzer.generate_signals(klines)
                
                # 当前价格
                current_price = f"${analysis['current_price']:,.4f}"
                
                # 价格变动
                change_percent = analysis['price_change_percent']
                price_change = f"{change_percent:+.2f}%"
                price_change_class = "text-success" if change_percent >= 0 else "text-danger"
                
                # 24h成交量
                volume_24h = f"${float(ticker_24h.get('quoteVolume', 0)):,.0f}"
                
                # 趋势
                trend = analysis['trend']
                
                # 绘制K线图
                ma_data = self.analyzer.technical_analyzer.calculate_ma(
                    klines['close'], [7, 25, 99]
                )
                macd_data = self.analyzer.technical_analyzer.calculate_macd(klines['close'])
                bb_data = self.analyzer.technical_analyzer.calculate_bollinger_bands(
                    klines['close']
                )
                
                indicators = {
                    'ma': ma_data,
                    'macd': macd_data,
                    'bb': bb_data
                }
                
                fig = self.analyzer.visualizer.plot_candlestick_plotly(
                    klines, indicators, f"{symbol} - {interval}"
                )
                
                # 技术指标显示
                indicators_display = self._format_indicators(analysis, signals)
                
                # 交易建议
                trading_suggestion = self._format_suggestion(analysis)
                
                # 支撑阻力位
                resistance_display = self._format_levels(
                    analysis['resistance_levels'], "resistance"
                )
                support_display = self._format_levels(
                    analysis['support_levels'], "support"
                )
                
                return (
                    klines.to_json(),
                    current_price,
                    price_change,
                    price_change_class,
                    volume_24h,
                    trend,
                    fig,
                    indicators_display,
                    trading_suggestion,
                    resistance_display,
                    support_display
                )
                
            except Exception as e:
                self.logger.error(f"更新仪表盘失败: {e}")
                return self._empty_response()
    
    def _format_indicators(self, analysis: Dict, signals: pd.DataFrame) -> html.Div:
        """格式化技术指标显示"""
        return html.Div([
            dbc.Row([
                dbc.Col([
                    html.P([
                        html.Strong("RSI: "),
                        html.Span(f"{analysis['rsi']:.2f}", 
                                className=self._rsi_color(analysis['rsi']))
                    ])
                ]),
            ]),
            dbc.Row([
                dbc.Col([
                    html.P([
                        html.Strong("MACD: "),
                        html.Span(f"{analysis['macd_hist']:.4f}",
                                className="text-info")
                    ])
                ]),
            ]),
            dbc.Row([
                dbc.Col([
                    html.P([
                        html.Strong("综合信号: "),
                        html.Span(f"{analysis['combined_signal']:.2f}",
                                className=self._signal_color(analysis['combined_signal']))
                    ])
                ]),
            ]),
        ])
    
    def _format_suggestion(self, analysis: Dict) -> html.Div:
        """格式化交易建议"""
        suggestion = analysis['suggestion']
        
        if "买入" in suggestion:
            color = "success"
            icon = "📈"
        elif "卖出" in suggestion:
            color = "danger"
            icon = "📉"
        else:
            color = "warning"
            icon = "⚖️"
        
        return html.Div([
            dbc.Alert([
                html.H4([icon, f" {suggestion}"], className="alert-heading"),
                html.Hr(),
                html.P(f"基于当前市场状况和技术指标分析"),
                html.P([
                    html.Strong("风险提示: "),
                    "投资有风险，决策需谨慎"
                ], className="mb-0 small")
            ], color=color)
        ])
    
    def _format_levels(self, levels: List[float], level_type: str) -> html.Div:
        """格式化支撑/阻力位显示"""
        if not levels:
            return html.P("暂无数据")
        
        color = "danger" if level_type == "resistance" else "success"
        
        return html.Div([
            dbc.Badge(f"${level:.4f}", color=color, className="me-2 mb-2")
            for level in levels
        ])
    
    def _rsi_color(self, rsi: float) -> str:
        """RSI颜色"""
        if rsi < 30:
            return "text-success"
        elif rsi > 70:
            return "text-danger"
        else:
            return "text-info"
    
    def _signal_color(self, signal: float) -> str:
        """信号颜色"""
        if signal > 0.3:
            return "text-success"
        elif signal < -0.3:
            return "text-danger"
        else:
            return "text-warning"
    
    def _empty_response(self):
        """空响应"""
        empty_fig = go.Figure()
        empty_fig.update_layout(
            title="暂无数据",
            template="plotly_dark"
        )
        
        return (
            None,
            "N/A",
            "N/A",
            "text-muted",
            "N/A",
            "N/A",
            empty_fig,
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据")
        )
    
    def run(self, host: str = '0.0.0.0', port: int = 8050, debug: bool = False):
        """运行仪表盘"""
        self.logger.info(f"启动Web仪表盘: http://{host}:{port}")
        self.app.run_server(host=host, port=port, debug=debug)

