"""
Web仪表盘
使用Dash创建交互式数据仪表盘
"""

import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
# 图表已移除，不再依赖Plotly对象
import pandas as pd
from datetime import datetime, timedelta
import logging
from typing import Dict, List
from threading import Lock
import asyncio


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
        # 实时WS缓存
        self.realtime_enabled = True
        self._ws_active = set()
        self._rt_lock = Lock()
        self.realtime_buffer: Dict[str, List[Dict]] = {}
        # 重型区块缓存（减少频繁REST调用）
        self._alpha_cache = None
        self._alpha_cache_ts = 0
        self._ranking_cache = (None, None)
        self._ranking_cache_ts = 0
        self._funding_cache = None
        self._funding_cache_ts = 0
        # 最近报警缓存（仅展示，最多保留50条）
        self._recent_alerts: List[Dict] = []
        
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
                                className="mb-3 dark-dropdown"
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
                                className="mb-3 dark-dropdown"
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
                            # WebSocket 实时
                            dbc.Checklist(
                                options=[
                                    {"label": "实时WS(5秒)", "value": 1}
                                ],
                                value=[1],
                                id="ws-switch",
                                switch=True,
                                className="mt-2"
                            ),
                            # 重型板块开关（默认关闭，按需加载）
                            html.Hr(),
                            dbc.Checklist(
                                options=[{"label": "显示Alpha热点", "value": 1}],
                                value=[], id="toggle-alpha", switch=True, className="mb-2"
                            ),
                            dbc.Checklist(
                                options=[{"label": "显示排行榜", "value": 1}],
                                value=[], id="toggle-ranking", switch=True, className="mb-2"
                            ),
                            dbc.Checklist(
                                options=[{"label": "显示资金费率", "value": 1}],
                                value=[], id="toggle-funding", switch=True
                            ),
                        ])
                    ])
                ], width=3, className="dark-card"),
                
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

                    # 实时报警展示（替代K线图）
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("实时报警", className="card-title"),
                            html.Hr(),
                            html.Div(id='alerts-display')
                        ])
                    ], className="mb-4"),

                    # AI 解读
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("AI 解读 (DeepSeek / Qwen)", className="card-title"),
                            html.Hr(),
                            dbc.Button("生成AI点评", id='ai-generate', color='secondary', className='mb-2'),
                            dcc.Loading(id='ai-loading', children=html.Div(id='ai-text'), type='circle')
                        ])
                    ], className="mb-4"),

                    # 排行榜（上涨/下跌）
                    dbc.Row([
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H5("最可能上涨", className="card-title"),
                                    html.Hr(),
                                    html.Div(id='ranking-up')
                                ])
                            ])
                        ], width=6),
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H5("最可能下跌", className="card-title"),
                                    html.Hr(),
                                    html.Div(id='ranking-down')
                                ])
                            ])
                        ], width=6),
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
                    ], className="mb-4"),

                    # Alpha监控
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("Alpha监控", className="card-title"),
                            html.Hr(),
                            html.Div(id='alpha-table')
                        ])
                    ], className="mb-4"),

                    # 资金费率监控
                    dbc.Card([
                        dbc.CardBody([
                            html.H5("资金费率监控 (UM 永续)", className="card-title"),
                            html.Hr(),
                            html.Div(id='funding-table')
                        ])
                    ])
                ], width=9)
            ]),
            
            # 自动刷新定时器
            dcc.Interval(
                id='interval-component',
                interval=5*1000,
                n_intervals=0,
                disabled=False
            ),
            
            # 数据存储
            dcc.Store(id='data-store')
            
        ], fluid=True, className="p-4")
    
    def _setup_callbacks(self):
        """设置回调函数"""
        
        @self.app.callback(
            [Output('interval-component', 'disabled'),
             Output('interval-component', 'interval')],
            [Input('auto-refresh-switch', 'value'),
             Input('ws-switch', 'value')]
        )
        def toggle_auto_refresh(auto_value, ws_value):
            """切换自动刷新 & WS 刷新周期"""
            use_ws = len(ws_value or []) > 0
            if use_ws:
                return False, 5*1000
            disabled = len(auto_value or []) == 0
            return disabled, 30*1000

        @self.app.callback(
            [
                Output('data-store', 'data'),
                Output('current-price', 'children'),
                Output('price-change', 'children'),
                Output('price-change', 'className'),
                Output('volume-24h', 'children'),
                Output('trend', 'children'),
                Output('alerts-display', 'children'),
                Output('indicators-display', 'children'),
                Output('trading-suggestion', 'children'),
                Output('resistance-levels', 'children'),
                Output('support-levels', 'children'),
                Output('alpha-table', 'children'),
                Output('ranking-up', 'children'),
                Output('ranking-down', 'children'),
                Output('funding-table', 'children'),
            ],
            [
                Input('refresh-button', 'n_clicks'),
                Input('interval-component', 'n_intervals'),
                Input('toggle-alpha', 'value'),
                Input('toggle-ranking', 'value'),
                Input('toggle-funding', 'value'),
            ],
            [
                State('symbol-dropdown', 'value'),
                State('interval-dropdown', 'value'),
                State('limit-slider', 'value'),
                State('ws-switch', 'value')
            ]
        )
        def update_dashboard(n_clicks, n_intervals, alpha_toggle, ranking_toggle, funding_toggle,
                             symbol, interval, limit, ws_value):
            """更新仪表盘数据"""
            try:
                # 校验选择的交易对，防止非法值（如中文/手动输入）
                symbol = self._normalize_symbol(symbol)
                use_ws = len(ws_value or []) > 0
                # 获取数据（WS优先）
                if use_ws:
                    self._ensure_ws(symbol, interval)
                    klines = self._get_realtime_klines(symbol, interval, limit)
                else:
                    klines = self.analyzer.binance_client.get_klines(symbol, interval, limit)
                    # 可选：写入数据库（历史补齐），仅REST路径时执行
                    if self.analyzer.db is not None and not klines.empty:
                        try:
                            rows = []
                            for ts, row in klines.iterrows():
                                rows.append((
                                    'SPOT', symbol.upper(), interval,
                                    int(pd.Timestamp(ts).value // 1_000_000),
                                    float(row['open']), float(row['high']), float(row['low']), float(row['close']), float(row['volume']), True
                                ))
                            if rows:
                                self.analyzer.db.upsert_klines_bulk(rows)
                        except Exception:
                            pass
                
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
                
                # 检查并发送报警（同步封装）
                alerts = self._check_and_send_alerts_sync(symbol, analysis)
                if alerts:
                    # 记录最近报警
                    self._recent_alerts.extend(alerts)
                    self._recent_alerts = self._recent_alerts[-50:]
                alerts_display = self._format_alerts(self._recent_alerts)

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

                # Alpha列表（按需加载）
                alpha_table = html.P("未启用")
                if len(alpha_toggle or []) > 0:
                    alpha_table = self._build_alpha_table()

                # 排行榜（按需加载）
                rank_up, rank_down = html.P("未启用"), html.P("未启用")
                if len(ranking_toggle or []) > 0:
                    rank_up, rank_down = self._build_rankings(interval)

                # 资金费率（按需加载）
                funding_table = html.P("未启用")
                if len(funding_toggle or []) > 0:
                    funding_table = self._build_funding_table()
                
                return (
                    klines.to_json(),
                    current_price,
                    price_change,
                    price_change_class,
                    volume_24h,
                    trend,
                    alerts_display,
                    indicators_display,
                    trading_suggestion,
                    resistance_display,
                    support_display,
                    alpha_table,
                    rank_up,
                    rank_down,
                    funding_table
                )

            except Exception as e:
                self.logger.error(f"更新仪表盘失败: {e}")
                return self._empty_response()

        # AI 解读回调
        @self.app.callback(
            Output('ai-text', 'children'),
            Input('ai-generate', 'n_clicks'),
            State('symbol-dropdown', 'value'),
            State('interval-dropdown', 'value'),
            prevent_initial_call=True
        )
        def generate_ai(n_clicks, symbol, interval):
            try:
                kl = self.analyzer.binance_client.get_klines(symbol, interval, limit=300)
                if kl.empty:
                    return html.P("无数据可分析")
                analysis = self.analyzer.technical_analyzer.comprehensive_analysis(kl)
                # 获取市场总览和TOP机会（轻量调用）
                overview = self.analyzer.market_monitor and self.analyzer.market_monitor and {}
                try:
                    overview = self.analyzer.market_monitor and self.analyzer.market_monitor.get_market_overview()
                except Exception:
                    overview = {}
                top = []
                try:
                    # 粗略构造：当前symbol信息作为样本
                    top = [{'symbol': symbol, 'opportunity_score': 60}]
                except Exception:
                    top = []
                text = self.analyzer.llm.summarize(symbol, interval, analysis, top, overview)
                return html.Pre(text, style={'whiteSpace': 'pre-wrap'})
            except Exception as e:
                self.logger.error(f"AI 解读失败: {e}")
                return html.P("AI 解读失败")

        # 移除 TradingView 客户端回调（不再需要K线展示）
    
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
        return (
            None,
            "N/A",
            "N/A",
            "text-muted",
            "N/A",
            "N/A",
            html.P("暂无报警"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据"),
            html.P("暂无数据")
        )

    def _format_alerts(self, alerts: List[Dict]) -> html.Div:
        """格式化报警列表"""
        if not alerts:
            return html.P("暂无报警")
        rows = []
        for a in reversed(alerts[-20:]):
            ts = a.get('timestamp')
            ts_str = ts.strftime('%H:%M:%S') if isinstance(ts, datetime) else str(ts)
            typ = a.get('type', '-')
            sym = a.get('symbol', '-')
            msg = a.get('message', '')
            color = 'danger' if 'sell' in msg.lower() or '下跌' in msg else 'success' if 'buy' in msg.lower() or '上涨' in msg else 'warning'
            rows.append(
                html.Tr([
                    html.Td(ts_str),
                    html.Td(sym),
                    html.Td(typ),
                    html.Td(msg, className=f'text-{color}')
                ])
            )
        table = dbc.Table([
            html.Thead(html.Tr([html.Th('时间'), html.Th('Symbol'), html.Th('类型'), html.Th('信息')])),
            html.Tbody(rows)
        ], bordered=False, hover=True, striped=True, className='alpha-table')
        return table

    def _check_and_send_alerts_sync(self, symbol: str, analysis: Dict) -> List[Dict]:
        """同步检查并发送报警（Dash回调内使用）"""
        alerts = []
        try:
            # 同步执行规则检查
            for rule in self.analyzer.alert_system.rules.values():
                try:
                    alert = rule.check(analysis)
                    if alert:
                        alert['symbol'] = symbol
                        alert['timestamp'] = datetime.now()
                        alerts.append(alert)
                except Exception as e:
                    self.logger.error(f"规则检查错误: {e}")
            # 发送报警（异步方法包装为同步）
            for a in alerts:
                try:
                    asyncio.run(self.analyzer.alert_system.send_alert(a))
                except RuntimeError:
                    # 已存在事件循环时，创建新任务（兼容性处理）
                    loop = asyncio.get_event_loop()
                    loop.create_task(self.analyzer.alert_system.send_alert(a))
                except Exception as e:
                    self.logger.error(f"发送报警失败: {e}")
        except Exception as e:
            self.logger.error(f"报警流程失败: {e}")
        return alerts

    def run(self, host: str = '0.0.0.0', port: int = 8050, debug: bool = False):
        """运行仪表盘"""
        self.logger.info(f"启动Web仪表盘: http://{host}:{port}")
        self.app.run_server(host=host, port=port, debug=debug)

    def _ws_key(self, symbol: str, interval: str) -> str:
        return f"{symbol}:{interval}"

    def _ensure_ws(self, symbol: str, interval: str):
        key = self._ws_key(symbol, interval)
        if key in self._ws_active:
            return
        
        def on_kline(data: Dict):
            try:
                # 处理时间戳：统一转换为毫秒整数
                ts = data.get('timestamp')
                if isinstance(ts, datetime):
                    ts = int(ts.timestamp() * 1000)
                elif isinstance(ts, (int, float)):
                    # 可能已经是毫秒时间戳
                    ts = int(ts)
                else:
                    self.logger.warning(f"无法解析时间戳: {ts}")
                    return
                
                rec = {
                    'timestamp': ts,
                    'open': float(data.get('open', 0)),
                    'high': float(data.get('high', 0)),
                    'low': float(data.get('low', 0)),
                    'close': float(data.get('close', 0)),
                    'volume': float(data.get('volume', 0))
                }
                
                with self._rt_lock:
                    buf = self.realtime_buffer.setdefault(key, [])
                    # 更新或追加数据
                    if buf and buf[-1]['timestamp'] == ts:
                        buf[-1] = rec
                    else:
                        buf.append(rec)
                    # 保持最新1000条数据
                    if len(buf) > 1000:
                        del buf[:-1000]
                    
                self.logger.debug(f"接收到K线数据: {symbol} {interval} @ {ts}")
            except Exception as e:
                self.logger.error(f"处理K线数据失败: {e}, 数据: {data}")
        
        self.analyzer.binance_client.start_kline_socket(symbol, interval, on_kline)
        self._ws_active.add(key)
        self.logger.info(f"已订阅WebSocket: {key}")

    def _get_realtime_klines(self, symbol: str, interval: str, limit: int) -> pd.DataFrame:
        key = self._ws_key(symbol, interval)
        with self._rt_lock:
            buf = list(self.realtime_buffer.get(key, []))
        
        # 如果缓冲区为空或数据不足，先从REST API加载历史数据
        if len(buf) < limit:
            self.logger.info(f"实时缓冲区数据不足({len(buf)}/{limit})，从REST API加载历史数据")
            historical_df = self.analyzer.binance_client.get_klines(symbol, interval, limit)
            
            # 将历史数据填充到缓冲区
            if not historical_df.empty:
                with self._rt_lock:
                    # 转换历史数据为缓冲区格式
                    hist_records = []
                    for ts, row in historical_df.iterrows():
                        hist_records.append({
                            'timestamp': int(ts.timestamp() * 1000),  # 转换为毫秒时间戳
                            'open': float(row['open']),
                            'high': float(row['high']),
                            'low': float(row['low']),
                            'close': float(row['close']),
                            'volume': float(row['volume'])
                        })
                    self.realtime_buffer[key] = hist_records
                    buf = hist_records
        
        if not buf:
            return pd.DataFrame()
            
        df = pd.DataFrame(buf)
        # 支持 datetime 与 epoch-ms 两种时间戳
        if pd.api.types.is_numeric_dtype(df['timestamp']):
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', errors='coerce')
        else:
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
        df = df.sort_values('timestamp').set_index('timestamp')
        if len(df) > limit:
            df = df.iloc[-limit:]
        return df

    def _normalize_symbol(self, symbol_value: str) -> str:
        """若传入的symbol不在配置列表中，则回退到第一个或BTCUSDT。"""
        symbols = self.config.get('monitoring', {}).get('symbols', []) or []
        if symbol_value in symbols:
            return symbol_value
        fallback = symbols[0] if symbols else 'BTCUSDT'
        if symbol_value and symbol_value != fallback:
            self.logger.warning(f"非法或未知交易对 {symbol_value}，已回退为 {fallback}")
        return fallback

    def _build_alpha_table(self):
        """构建Alpha监控表（基于24h数据快速筛）"""
        import time
        now = time.time()
        cache_ttl = int(self.config.get('dashboard', {}).get('heavy_refresh_sec', 90))
        if self._alpha_cache and now - self._alpha_cache_ts < cache_ttl:
            return self._alpha_cache
        try:
            tickers = self.analyzer.binance_client.client.get_ticker()
            ex_info = self.analyzer.binance_client.client.get_exchange_info()
            valid_spot_usdt = {
                s['symbol'] for s in ex_info.get('symbols', [])
                if s.get('status') == 'TRADING' and s.get('quoteAsset') == 'USDT' and s.get('isSpotTradingAllowed', False)
            }
        except Exception:
            return html.P("获取Alpha数据失败")

        alpha_cfg = self.config.get('monitoring', {}).get('alpha_monitoring', {})
        min_vol = alpha_cfg.get('min_volume_usdt', 1_000_000)
        min_change = alpha_cfg.get('min_price_change', 5.0)

        items = []
        for t in tickers:
            sym = t.get('symbol', '')
            if sym not in valid_spot_usdt:
                continue
            try:
                qvol = float(t.get('quoteVolume', 0) or 0)
                chg = float(t.get('priceChangePercent', 0) or 0)
                last = float(t.get('lastPrice', 0) or 0)
                high = float(t.get('highPrice', 0) or 0)
                low = float(t.get('lowPrice', 0) or 0)
            except Exception:
                continue
            if qvol >= min_vol and abs(chg) >= min_change:
                volat = ((high - low) / last * 100) if last else 0
                score = abs(chg) * qvol
                items.append({
                    'symbol': sym,
                    'price': last,
                    'change': chg,
                    'volume': qvol,
                    'volatility': volat,
                    'score': score
                })

        if not items:
            return html.P("暂无Alpha热点")

        items.sort(key=lambda x: x['score'], reverse=True)
        items = items[:12]

        def row(it):
            cls = 'pos' if it['change'] >= 0 else 'neg'
            return html.Tr([
                html.Td(it['symbol']),
                html.Td(f"${it['price']:.4f}"),
                html.Td(f"{it['change']:+.2f}%", className=cls),
                html.Td(f"${it['volume']:,.0f}"),
                html.Td(f"{it['volatility']:.1f}%")
            ])

        table = dbc.Table([
            html.Thead(html.Tr([
                html.Th('Symbol'), html.Th('Price'), html.Th('Change'),
                html.Th('Quote Vol'), html.Th('Volatility')
            ])),
            html.Tbody([row(i) for i in items])
        ], bordered=False, hover=True, striped=True, className='alpha-table')
        self._alpha_cache = table
        self._alpha_cache_ts = now
        return self._alpha_cache

    def _build_rankings(self, interval: str):
        """生成最可能上涨/下跌排行榜（基于综合信号 combined_signal）"""
        # 仅使用现货USDT列表，避免期货符号导致现货K线拉取报错
        import time
        now = time.time()
        cache_ttl = int(self.config.get('dashboard', {}).get('heavy_refresh_sec', 90))
        if self._ranking_cache[0] is not None and now - self._ranking_cache_ts < cache_ttl:
            return self._ranking_cache
        symbols = self.config.get('monitoring', {}).get('spot_symbols', [])
        topn = self.config.get('monitoring', {}).get('top_n_by_volume', 60) or 60
        symbols = symbols[:topn]
        rows_up = []
        rows_down = []
        for sym in symbols:
            try:
                kl = self.analyzer.binance_client.get_klines(sym, interval, limit=200)
                if kl.empty:
                    continue
                sig = self.analyzer.technical_analyzer.generate_signals(kl)
                cs = float(sig['combined_signal'].iloc[-1])
                rsi = float(sig['RSI'].iloc[-1]) if 'RSI' in sig else None
                price = float(kl['close'].iloc[-1])
                item = {'symbol': sym, 'signal': cs, 'rsi': rsi, 'price': price}
                if cs > 0:
                    rows_up.append(item)
                elif cs < 0:
                    rows_down.append(item)
            except Exception:
                continue

        rows_up.sort(key=lambda x: x['signal'], reverse=True)
        rows_down.sort(key=lambda x: x['signal'])
        rows_up = rows_up[:10]
        rows_down = rows_down[:10]

        def table(items, positive=True):
            if not items:
                return html.P("暂无数据")
            body = []
            for it in items:
                cls = 'pos' if positive else 'neg'
                body.append(html.Tr([
                    html.Td(it['symbol']),
                    html.Td(f"${it['price']:.4f}"),
                    html.Td(f"{it['signal']:+.2f}", className=cls),
                    html.Td(f"{(it['rsi'] or 0):.1f}")
                ]))
            return dbc.Table([
                html.Thead(html.Tr([html.Th('Symbol'), html.Th('Price'), html.Th('Signal'), html.Th('RSI')])),
                html.Tbody(body)
            ], bordered=False, hover=True, striped=True)

        self._ranking_cache = (table(rows_up, True), table(rows_down, False))
        self._ranking_cache_ts = now
        return self._ranking_cache

    def _build_funding_table(self):
        """资金费率监控（UM 永续）"""
        import time
        now = time.time()
        cache_ttl = int(self.config.get('dashboard', {}).get('heavy_refresh_sec', 90))
        if self._funding_cache and now - self._funding_cache_ts < cache_ttl:
            return self._funding_cache
        try:
            from binance.um_futures import UMFutures
            um = UMFutures(key=self.config['binance']['api_key'], secret=self.config['binance']['api_secret'])
            futures_syms = self.config.get('monitoring', {}).get('futures_symbols', [])
            topn = self.config.get('monitoring', {}).get('top_n_by_volume', 60) or 60
            futures_syms = futures_syms[:topn]
            items = []
            for s in futures_syms:
                try:
                    fr = um.funding_rate(symbol=s, limit=1)
                    if fr:
                        rate = float(fr[0]['fundingRate']) * 100
                        time_ms = int(fr[0].get('fundingTime', 0))
                        items.append({'symbol': s, 'rate': rate, 'time': time_ms})
                except Exception:
                    continue
            if not items:
                return html.P("暂无资金费率数据")
            items.sort(key=lambda x: x['rate'], reverse=True)
            top_pos = items[:8]
            items.sort(key=lambda x: x['rate'])
            top_neg = items[:8]

            def table_block(title, data):
                rows = []
                for it in data:
                    cls = 'pos' if it['rate'] >= 0 else 'neg'
                    rows.append(html.Tr([
                        html.Td(it['symbol']),
                        html.Td(f"{it['rate']:.3f}%", className=cls)
                    ]))
                return dbc.Col([
                    html.H6(title),
                    dbc.Table([
                        html.Thead(html.Tr([html.Th('Symbol'), html.Th('Funding')])) ,
                        html.Tbody(rows)
                    ], bordered=False, hover=True, striped=True)
                ], width=6)

            self._funding_cache = dbc.Row([
                table_block('最高资金费率', top_pos),
                table_block('最低资金费率', top_neg)
            ])
            self._funding_cache_ts = now
            return self._funding_cache
        except Exception as e:
            self.logger.error(f"资金费率构建失败: {e}")
            return html.P("资金费率加载失败")
