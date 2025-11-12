"""
高级可视化微服务
提供交互式数据可视化、实时图表、3D可视化等功能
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

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class VisualizationType(Enum):
    """可视化类型"""
    REAL_TIME_CHART = "real_time_chart"
    HISTORICAL_CHART = "historical_chart"
    HEATMAP = "heatmap"
    SCATTER_PLOT = "scatter_plot"
    BAR_CHART = "bar_chart"
    PIE_CHART = "pie_chart"
    GAUGE = "gauge"
    3D_SURFACE = "3d_surface"
    NETWORK_GRAPH = "network_graph"
    SANKEY_DIAGRAM = "sankey_diagram"
    CANDLESTICK = "candlestick"
    VOLUME_PROFILE = "volume_profile"


@dataclass
class ChartConfig:
    """图表配置"""
    chart_id: str
    chart_type: VisualizationType
    title: str
    data_source: str
    update_interval: int  # 毫秒
    x_axis: Dict[str, Any]
    y_axis: Dict[str, Any]
    series: List[Dict[str, Any]]
    options: Dict[str, Any]
    theme: str = "dark"
    responsive: bool = True
    interactive: bool = True


@dataclass
class VisualizationData:
    """可视化数据"""
    chart_id: str
    timestamp: int
    data_points: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    update_type: str  # full, incremental, delta


class DataProcessor(ABC):
    """数据处理器抽象基类"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"data_processor_{name}")
    
    @abstractmethod
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理原始数据"""
        pass


class TimeSeriesProcessor(DataProcessor):
    """时间序列数据处理器"""
    
    def __init__(self):
        super().__init__("time_series")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理时间序列数据"""
        try:
            if isinstance(raw_data, list):
                # 假设数据格式为 [{'timestamp': ts, 'value': val, ...}, ...]
                processed_data = []
                
                for item in raw_data:
                    if 'timestamp' in item and 'value' in item:
                        processed_item = {
                            'x': item['timestamp'],
                            'y': item['value'],
                            'metadata': {k: v for k, v in item.items() if k not in ['timestamp', 'value']}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            elif isinstance(raw_data, dict):
                # 处理单个数据点
                return [{
                    'x': raw_data.get('timestamp', int(time.time() * 1000)),
                    'y': raw_data.get('value', 0),
                    'metadata': {k: v for k, v in raw_data.items() if k not in ['timestamp', 'value']}
                }]
            
            return []
            
        except Exception as e:
            self.logger.error(f"时间序列数据处理失败: {e}")
            return []


class CandlestickProcessor(DataProcessor):
    """K线数据处理器"""
    
    def __init__(self):
        super().__init__("candlestick")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理K线数据"""
        try:
            if isinstance(raw_data, list):
                processed_data = []
                
                for item in raw_data:
                    if all(key in item for key in ['timestamp', 'open', 'high', 'low', 'close']):
                        processed_item = {
                            'x': item['timestamp'],
                            'open': item['open'],
                            'high': item['high'],
                            'low': item['low'],
                            'close': item['close'],
                            'volume': item.get('volume', 0),
                            'metadata': {k: v for k, v in item.items() if k not in ['timestamp', 'open', 'high', 'low', 'close', 'volume']}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            return []
            
        except Exception as e:
            self.logger.error(f"K线数据处理失败: {e}")
            return []


class HeatmapProcessor(DataProcessor):
    """热力图数据处理器"""
    
    def __init__(self):
        super().__init__("heatmap")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理热力图数据"""
        try:
            if isinstance(raw_data, dict):
                # 假设数据格式为 {'symbol': {'metric1': value1, 'metric2': value2, ...}}
                processed_data = []
                
                for symbol, metrics in raw_data.items():
                    for metric, value in metrics.items():
                        processed_item = {
                            'x': symbol,
                            'y': metric,
                            'value': value,
                            'metadata': {'symbol': symbol, 'metric': metric}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            elif isinstance(raw_data, list):
                # 处理列表格式的数据
                processed_data = []
                
                for item in raw_data:
                    if 'symbol' in item and 'metric' in item and 'value' in item:
                        processed_item = {
                            'x': item['symbol'],
                            'y': item['metric'],
                            'value': item['value'],
                            'metadata': {k: v for k, v in item.items() if k not in ['symbol', 'metric', 'value']}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            return []
            
        except Exception as e:
            self.logger.error(f"热力图数据处理失败: {e}")
            return []


class ScatterPlotProcessor(DataProcessor):
    """散点图数据处理器"""
    
    def __init__(self):
        super().__init__("scatter_plot")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理散点图数据"""
        try:
            if isinstance(raw_data, list):
                processed_data = []
                
                for item in raw_data:
                    if 'x' in item and 'y' in item:
                        processed_item = {
                            'x': item['x'],
                            'y': item['y'],
                            'size': item.get('size', 1),
                            'color': item.get('color', '#3498db'),
                            'label': item.get('label', ''),
                            'metadata': {k: v for k, v in item.items() if k not in ['x', 'y', 'size', 'color', 'label']}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            return []
            
        except Exception as e:
            self.logger.error(f"散点图数据处理失败: {e}")
            return []


class GaugeProcessor(DataProcessor):
    """仪表盘数据处理器"""
    
    def __init__(self):
        super().__init__("gauge")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理仪表盘数据"""
        try:
            if isinstance(raw_data, dict):
                processed_data = []
                
                for metric, value in raw_data.items():
                    processed_item = {
                        'name': metric,
                        'value': value,
                        'min': 0,
                        'max': 100,
                        'thresholds': [25, 50, 75],  # 阈值
                        'metadata': {'metric': metric}
                    }
                    processed_data.append(processed_item)
                
                return processed_data
            
            elif isinstance(raw_data, list):
                processed_data = []
                
                for item in raw_data:
                    if 'name' in item and 'value' in item:
                        processed_item = {
                            'name': item['name'],
                            'value': item['value'],
                            'min': item.get('min', 0),
                            'max': item.get('max', 100),
                            'thresholds': item.get('thresholds', [25, 50, 75]),
                            'metadata': {k: v for k, v in item.items() if k not in ['name', 'value', 'min', 'max', 'thresholds']}
                        }
                        processed_data.append(processed_item)
                
                return processed_data
            
            return []
            
        except Exception as e:
            self.logger.error(f"仪表盘数据处理失败: {e}")
            return []


class NetworkGraphProcessor(DataProcessor):
    """网络图数据处理器"""
    
    def __init__(self):
        super().__init__("network_graph")
    
    async def process(self, raw_data: Any) -> List[Dict[str, Any]]:
        """处理网络图数据"""
        try:
            if isinstance(raw_data, dict):
                nodes = raw_data.get('nodes', [])
                edges = raw_data.get('edges', [])
                
                processed_data = {
                    'nodes': [],
                    'edges': []
                }
                
                # 处理节点
                for node in nodes:
                    processed_node = {
                        'id': node.get('id'),
                        'label': node.get('label', node.get('id')),
                        'x': node.get('x', np.random.randint(0, 1000)),
                        'y': node.get('y', np.random.randint(0, 1000)),
                        'size': node.get('size', 10),
                        'color': node.get('color', '#3498db'),
                        'metadata': {k: v for k, v in node.items() if k not in ['id', 'label', 'x', 'y', 'size', 'color']}
                    }
                    processed_data['nodes'].append(processed_node)
                
                # 处理边
                for edge in edges:
                    processed_edge = {
                        'from': edge.get('from'),
                        'to': edge.get('to'),
                        'weight': edge.get('weight', 1),
                        'color': edge.get('color', '#95a5a6'),
                        'metadata': {k: v for k, v in edge.items() if k not in ['from', 'to', 'weight', 'color']}
                    }
                    processed_data['edges'].append(processed_edge)
                
                return [processed_data]
            
            return []
            
        except Exception as e:
            self.logger.error(f"网络图数据处理失败: {e}")
            return []


class ChartManager:
    """图表管理器"""
    
    def __init__(self):
        self.charts = {}
        self.data_processors = {}
        self.logger = logging.getLogger(__name__)
        
        # 注册默认的数据处理器
        self._register_default_processors()
    
    def _register_default_processors(self):
        """注册默认的数据处理器"""
        self.register_processor(VisualizationType.REAL_TIME_CHART, TimeSeriesProcessor())
        self.register_processor(VisualizationType.HISTORICAL_CHART, TimeSeriesProcessor())
        self.register_processor(VisualizationType.CANDLESTICK, CandlestickProcessor())
        self.register_processor(VisualizationType.HEATMAP, HeatmapProcessor())
        self.register_processor(VisualizationType.SCATTER_PLOT, ScatterPlotProcessor())
        self.register_processor(VisualizationType.GAUGE, GaugeProcessor())
        self.register_processor(VisualizationType.NETWORK_GRAPH, NetworkGraphProcessor())
    
    def register_processor(self, chart_type: VisualizationType, processor: DataProcessor):
        """注册数据处理器"""
        self.data_processors[chart_type.value] = processor
        self.logger.info(f"注册数据处理器: {processor.name} for {chart_type.value}")
    
    async def create_chart(self, config: ChartConfig) -> bool:
        """创建图表"""
        try:
            chart_id = config.chart_id
            
            if chart_id in self.charts:
                self.logger.warning(f"图表已存在: {chart_id}")
                return False
            
            # 验证图表类型
            if config.chart_type.value not in self.data_processors:
                self.logger.error(f"未找到数据处理器: {config.chart_type.value}")
                return False
            
            self.charts[chart_id] = {
                'config': config,
                'data': [],
                'last_update': 0,
                'update_count': 0,
                'errors': 0
            }
            
            self.logger.info(f"✅ 创建图表成功: {chart_id} - {config.title}")
            return True
            
        except Exception as e:
            self.logger.error(f"创建图表失败: {e}")
            return False
    
    async def update_chart_data(self, chart_id: str, raw_data: Any, update_type: str = "full") -> bool:
        """更新图表数据"""
        try:
            if chart_id not in self.charts:
                self.logger.error(f"图表不存在: {chart_id}")
                return False
            
            chart_info = self.charts[chart_id]
            config = chart_info['config']
            processor = self.data_processors.get(config.chart_type.value)
            
            if not processor:
                self.logger.error(f"未找到数据处理器: {config.chart_type.value}")
                return False
            
            # 处理数据
            processed_data = await processor.process(raw_data)
            
            if not processed_data:
                self.logger.warning(f"数据处理结果为空: {chart_id}")
                return False
            
            # 更新图表数据
            if update_type == "full":
                chart_info['data'] = processed_data
            elif update_type == "incremental":
                chart_info['data'].extend(processed_data)
                # 限制数据点数量
                if len(chart_info['data']) > 1000:
                    chart_info['data'] = chart_info['data'][-1000:]
            elif update_type == "delta":
                # 只更新变化的点
                chart_info['data'] = self._merge_delta_data(chart_info['data'], processed_data)
            
            # 更新统计信息
            chart_info['last_update'] = int(time.time() * 1000)
            chart_info['update_count'] += 1
            
            self.logger.debug(f"更新图表数据成功: {chart_id} - {len(processed_data)} 个数据点")
            return True
            
        except Exception as e:
            self.logger.error(f"更新图表数据失败: {e}")
            
            if chart_id in self.charts:
                self.charts[chart_id]['errors'] += 1
            
            return False
    
    def _merge_delta_data(self, existing_data: List[Dict], new_data: List[Dict]) -> List[Dict]:
        """合并增量数据"""
        # 基于时间戳或其他唯一标识符合并数据
        merged_data = existing_data.copy()
        
        for new_item in new_data:
            # 查找是否存在相同的数据点
            found = False
            for i, existing_item in enumerate(merged_data):
                if existing_item.get('x') == new_item.get('x'):
                    merged_data[i] = new_item
                    found = True
                    break
            
            if not found:
                merged_data.append(new_item)
        
        return merged_data
    
    async def get_chart_data(self, chart_id: str) -> Optional[VisualizationData]:
        """获取图表数据"""
        try:
            if chart_id not in self.charts:
                return None
            
            chart_info = self.charts[chart_id]
            
            return VisualizationData(
                chart_id=chart_id,
                timestamp=chart_info['last_update'],
                data_points=chart_info['data'],
                metadata={
                    'update_count': chart_info['update_count'],
                    'errors': chart_info['errors'],
                    'chart_type': chart_info['config'].chart_type.value,
                    'title': chart_info['config'].title
                },
                update_type="full"
            )
            
        except Exception as e:
            self.logger.error(f"获取图表数据失败: {e}")
            return None
    
    def get_chart_stats(self, chart_id: str) -> Optional[Dict[str, Any]]:
        """获取图表统计信息"""
        try:
            if chart_id not in self.charts:
                return None
            
            chart_info = self.charts[chart_id]
            config = chart_info['config']
            
            return {
                'chart_id': chart_id,
                'title': config.title,
                'chart_type': config.chart_type.value,
                'data_points': len(chart_info['data']),
                'last_update': chart_info['last_update'],
                'update_count': chart_info['update_count'],
                'errors': chart_info['errors'],
                'update_interval': config.update_interval
            }
            
        except Exception as e:
            self.logger.error(f"获取图表统计失败: {e}")
            return None
    
    def list_charts(self) -> List[Dict[str, Any]]:
        """列出所有图表"""
        charts = []
        
        for chart_id, chart_info in self.charts.items():
            stats = self.get_chart_stats(chart_id)
            if stats:
                charts.append(stats)
        
        return charts
    
    async def delete_chart(self, chart_id: str) -> bool:
        """删除图表"""
        try:
            if chart_id not in self.charts:
                return False
            
            del self.charts[chart_id]
            self.logger.info(f"删除图表成功: {chart_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"删除图表失败: {e}")
            return False


class RealTimeChartManager:
    """实时图表管理器"""
    
    def __init__(self, chart_manager: ChartManager):
        self.chart_manager = chart_manager
        self.logger = logging.getLogger(__name__)
        self.active_charts = set()
        self.update_tasks = {}
        self.data_sources = {}
    
    def register_data_source(self, source_name: str, data_func: Callable):
        """注册数据源"""
        self.data_sources[source_name] = data_func
        self.logger.info(f"注册数据源: {source_name}")
    
    async def start_real_time_chart(self, chart_id: str) -> bool:
        """启动实时图表更新"""
        try:
            if chart_id not in self.chart_manager.charts:
                self.logger.error(f"图表不存在: {chart_id}")
                return False
            
            if chart_id in self.active_charts:
                self.logger.warning(f"图表已在实时更新中: {chart_id}")
                return False
            
            chart_info = self.chart_manager.charts[chart_id]
            config = chart_info['config']
            
            # 创建更新任务
            update_task = asyncio.create_task(self._chart_update_loop(chart_id, config))
            
            self.update_tasks[chart_id] = update_task
            self.active_charts.add(chart_id)
            
            self.logger.info(f"启动实时图表更新: {chart_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"启动实时图表更新失败: {e}")
            return False
    
    async def stop_real_time_chart(self, chart_id: str) -> bool:
        """停止实时图表更新"""
        try:
            if chart_id not in self.active_charts:
                return False
            
            # 取消更新任务
            if chart_id in self.update_tasks:
                task = self.update_tasks[chart_id]
                task.cancel()
                
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                
                del self.update_tasks[chart_id]
            
            self.active_charts.discard(chart_id)
            
            self.logger.info(f"停止实时图表更新: {chart_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"停止实时图表更新失败: {e}")
            return False
    
    async def _chart_update_loop(self, chart_id: str, config: ChartConfig):
        """图表更新循环"""
        try:
            self.logger.info(f"开始图表更新循环: {chart_id}")
            
            while chart_id in self.active_charts:
                try:
                    # 获取数据源
                    data_source = config.data_source
                    
                    if data_source in self.data_sources:
                        # 获取最新数据
                        raw_data = await self.data_sources[data_source]()
                        
                        if raw_data:
                            # 更新图表数据
                            success = await self.chart_manager.update_chart_data(
                                chart_id, raw_data, update_type="incremental"
                            )
                            
                            if success:
                                self.logger.debug(f"图表 {chart_id} 数据更新成功")
                            else:
                                self.logger.warning(f"图表 {chart_id} 数据更新失败")
                        
                        # 等待下次更新
                        await asyncio.sleep(config.update_interval / 1000)
                    
                    else:
                        self.logger.error(f"未找到数据源: {data_source}")
                        break
                
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    self.logger.error(f"图表更新循环异常: {e}")
                    await asyncio.sleep(5)  # 错误后等待5秒
            
            self.logger.info(f"图表更新循环结束: {chart_id}")
            
        except Exception as e:
            self.logger.error(f"图表更新循环错误: {chart_id}: {e}")
    
    def get_active_charts(self) -> List[str]:
        """获取活跃的图表列表"""
        return list(self.active_charts)


class DashboardManager:
    """仪表板管理器"""
    
    def __init__(self, chart_manager: ChartManager):
        self.chart_manager = chart_manager
        self.logger = logging.getLogger(__name__)
        self.dashboards = {}
        self.real_time_manager = RealTimeChartManager(chart_manager)
    
    async def create_dashboard(self, dashboard_id: str, name: str, layout: Dict[str, Any]) -> bool:
        """创建仪表板"""
        try:
            if dashboard_id in self.dashboards:
                self.logger.warning(f"仪表板已存在: {dashboard_id}")
                return False
            
            dashboard = {
                'id': dashboard_id,
                'name': name,
                'layout': layout,
                'charts': [],
                'created_at': int(time.time() * 1000),
                'last_updated': 0
            }
            
            self.dashboards[dashboard_id] = dashboard
            
            self.logger.info(f"✅ 创建仪表板成功: {dashboard_id} - {name}")
            return True
            
        except Exception as e:
            self.logger.error(f"创建仪表板失败: {e}")
            return False
    
    async def add_chart_to_dashboard(self, dashboard_id: str, chart_id: str, position: Dict[str, Any]) -> bool:
        """添加图表到仪表板"""
        try:
            if dashboard_id not in self.dashboards:
                self.logger.error(f"仪表板不存在: {dashboard_id}")
                return False
            
            if chart_id not in self.chart_manager.charts:
                self.logger.error(f"图表不存在: {chart_id}")
                return False
            
            dashboard = self.dashboards[dashboard_id]
            
            # 检查图表是否已在仪表板中
            existing_charts = [c['chart_id'] for c in dashboard['charts']]
            if chart_id in existing_charts:
                self.logger.warning(f"图表已在仪表板中: {chart_id}")
                return False
            
            # 添加图表
            dashboard['charts'].append({
                'chart_id': chart_id,
                'position': position,
                'added_at': int(time.time() * 1000)
            })
            
            dashboard['last_updated'] = int(time.time() * 1000)
            
            self.logger.info(f"✅ 添加图表到仪表板成功: {chart_id} -> {dashboard_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"添加图表到仪表板失败: {e}")
            return False
    
    async def get_dashboard_data(self, dashboard_id: str) -> Optional[Dict[str, Any]]:
        """获取仪表板数据"""
        try:
            if dashboard_id not in self.dashboards:
                return None
            
            dashboard = self.dashboards[dashboard_id]
            
            # 获取所有图表的数据
            charts_data = []
            
            for chart_info in dashboard['charts']:
                chart_id = chart_info['chart_id']
                chart_data = await self.chart_manager.get_chart_data(chart_id)
                
                if chart_data:
                    charts_data.append({
                        'chart_id': chart_id,
                        'position': chart_info['position'],
                        'data': chart_data
                    })
            
            return {
                'dashboard_id': dashboard_id,
                'name': dashboard['name'],
                'charts': charts_data,
                'layout': dashboard['layout'],
                'last_updated': dashboard['last_updated']
            }
            
        except Exception as e:
            self.logger.error(f"获取仪表板数据失败: {e}")
            return None
    
    async def start_dashboard_real_time(self, dashboard_id: str) -> bool:
        """启动仪表板实时更新"""
        try:
            if dashboard_id not in self.dashboards:
                return False
            
            dashboard = self.dashboards[dashboard_id]
            
            # 启动所有图表的实时更新
            success_count = 0
            
            for chart_info in dashboard['charts']:
                chart_id = chart_info['chart_id']
                success = await self.real_time_manager.start_real_time_chart(chart_id)
                
                if success:
                    success_count += 1
            
            self.logger.info(f"启动仪表板实时更新: {dashboard_id} - 成功 {success_count}/{len(dashboard['charts'])} 个图表")
            return success_count > 0
            
        except Exception as e:
            self.logger.error(f"启动仪表板实时更新失败: {e}")
            return False
    
    async def stop_dashboard_real_time(self, dashboard_id: str) -> bool:
        """停止仪表板实时更新"""
        try:
            if dashboard_id not in self.dashboards:
                return False
            
            dashboard = self.dashboards[dashboard_id]
            
            # 停止所有图表的实时更新
            success_count = 0
            
            for chart_info in dashboard['charts']:
                chart_id = chart_info['chart_id']
                success = await self.real_time_manager.stop_real_time_chart(chart_id)
                
                if success:
                    success_count += 1
            
            self.logger.info(f"停止仪表板实时更新: {dashboard_id} - 成功 {success_count}/{len(dashboard['charts'])} 个图表")
            return success_count > 0
            
        except Exception as e:
            self.logger.error(f"停止仪表板实时更新失败: {e}")
            return False


class AdvancedVisualizationService(BaseMicroservice):
    """高级可视化微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="visualization",
            service_id=f"visualization-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8086,
            version="2.0.0",
            description="高级可视化服务 - 交互式图表、实时数据、3D可视化",
            dependencies=["redis"],
            tags={
                "type": "visualization",
                "charts": "real_time,historical,candlestick,heatmap,3d",
                "features": "interactive,responsive,real_time,3d"
            }
        )
        
        super().__init__(config)
        
        # 图表管理器
        self.chart_manager = ChartManager()
        
        # 仪表板管理器
        self.dashboard_manager = DashboardManager(self.chart_manager)
        
        # 3D可视化引擎
        self.three_d_engine = ThreeDVisualizationEngine()
        
        # 动画和过渡效果
        self.animation_engine = AnimationEngine()
        
        # 主题管理
        self.theme_manager = ThemeManager()
        
        # 缓存管理
        self.visualization_cache = VisualizationCache(self.redis_client)
        
        # 预定义图表模板
        self.chart_templates = self._load_chart_templates()
    
    async def _initialize_components(self):
        """初始化可视化组件"""
        self.logger.info("初始化可视化组件...")
        
        # 初始化图表管理器
        await self.chart_manager.initialize()
        
        # 初始化3D可视化引擎
        await self.three_d_engine.initialize()
        
        # 初始化动画引擎
        await self.animation_engine.initialize()
        
        # 初始化主题管理
        await self.theme_manager.initialize()
        
        # 初始化可视化缓存
        await self.visualization_cache.initialize()
        
        # 注册数据源
        await self._register_data_sources()
        
        self.logger.info("✅ 可视化组件初始化完成")
    
    async def _register_data_sources(self):
        """注册数据源"""
        # 市场数据
        async def market_data_source():
            # 从Redis获取市场数据
            return await self._get_market_data_from_redis()
        
        # 技术指标数据
        async def technical_indicators_source():
            return await self._get_technical_indicators_from_redis()
        
        # 情绪数据
        async def sentiment_data_source():
            return await self._get_sentiment_data_from_redis()
        
        # 预测数据
        async def prediction_data_source():
            return await self._get_prediction_data_from_redis()
        
        # 注册数据源
        self.chart_manager.real_time_manager.register_data_source("market_data", market_data_source)
        self.chart_manager.real_time_manager.register_data_source("technical_indicators", technical_indicators_source)
        self.chart_manager.real_time_manager.register_data_source("sentiment", sentiment_data_source)
        self.chart_manager.real_time_manager.register_data_source("prediction", prediction_data_source)
        
        self.logger.info("✅ 数据源注册完成")
    
    def _load_chart_templates(self) -> Dict[str, ChartConfig]:
        """加载图表模板"""
        templates = {
            "price_chart": ChartConfig(
                chart_id="price_chart",
                chart_type=VisualizationType.REAL_TIME_CHART,
                title="实时价格图表",
                data_source="market_data",
                update_interval=1000,
                x_axis={'type': 'time', 'title': '时间'},
                y_axis={'type': 'linear', 'title': '价格'},
                series=[{'name': '价格', 'type': 'line', 'color': '#3498db'}],
                options={'smooth': True, 'animation': True}
            ),
            "candlestick_chart": ChartConfig(
                chart_id="candlestick_chart",
                chart_type=VisualizationType.CANDLESTICK,
                title="K线图表",
                data_source="market_data",
                update_interval=5000,
                x_axis={'type': 'time', 'title': '时间'},
                y_axis={'type': 'linear', 'title': '价格'},
                series=[{'name': 'K线', 'type': 'candlestick'}],
                options={'volume': True, 'ma_lines': [5, 10, 20]}
            ),
            "sentiment_heatmap": ChartConfig(
                chart_id="sentiment_heatmap",
                chart_type=VisualizationType.HEATMAP,
                title="情绪热力图",
                data_source="sentiment",
                update_interval=60000,
                x_axis={'type': 'category', 'title': '币种'},
                y_axis={'type': 'category', 'title': '数据源'},
                series=[{'name': '情绪分数', 'type': 'heatmap'}],
                options={'color_scale': 'RdYlGn'}
            ),
            "technical_indicators": ChartConfig(
                chart_id="technical_indicators",
                chart_type=VisualizationType.SCATTER_PLOT,
                title="技术指标散点图",
                data_source="technical_indicators",
                update_interval=30000,
                x_axis={'type': 'linear', 'title': 'RSI'},
                y_axis={'type': 'linear', 'title': 'MACD'},
                series=[{'name': '技术指标', 'type': 'scatter'}],
                options={'bubble_size': 'volume'}
            )
        }
        
        return templates
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动可视化业务逻辑...")
        
        # 创建默认仪表板
        await self._create_default_dashboards()
        
        # 启动实时图表
        await self._start_default_real_time_charts()
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("可视化主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._chart_maintenance_loop()),
            asyncio.create_task(self._cache_cleanup_loop()),
            asyncio.create_task(self._performance_monitoring_loop()),
            asyncio.create_task(self._user_interaction_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _create_default_dashboards(self):
        """创建默认仪表板"""
        try:
            # 创建主仪表板
            main_dashboard_config = {
                'name': 'Main Trading Dashboard',
                'layout': {
                    'type': 'grid',
                    'columns': 12,
                    'rows': 8
                }
            }
            
            await self.dashboard_manager.create_dashboard(
 "main_dashboard", "主交易仪表板", main_dashboard_config
            )
            
            # 添加图表到仪表板
            for template_name, template_config in self.chart_templates.items():
                # 创建图表
                await self.chart_manager.create_chart(template_config)
                
                # 添加图表到仪表板
                position = self._calculate_chart_position(template_name)
                await self.dashboard_manager.add_chart_to_dashboard(
                    "main_dashboard", template_config.chart_id, position
                )
            
            self.logger.info("✅ 默认仪表板创建完成")
            
        except Exception as e:
            self.logger.error(f"创建默认仪表板失败: {e}")
    
    def _calculate_chart_position(self, template_name: str) -> Dict[str, Any]:
        """计算图表在仪表板中的位置"""
        positions = {
            "price_chart": {"x": 0, "y": 0, "width": 8, "height": 4},
            "candlestick_chart": {"x": 8, "y": 0, "width": 4, "height": 4},
            "sentiment_heatmap": {"x": 0, "y": 4, "width": 6, "height": 2},
            "technical_indicators": {"x": 6, "y": 4, "width": 6, "height": 2}
        }
        
        return positions.get(template_name, {"x": 0, "y": 0, "width": 6, "height": 3})
    
    async def _start_default_real_time_charts(self):
        """启动默认的实时图表"""
        try:
            # 启动主仪表板的实时更新
            await self.dashboard_manager.start_dashboard_real_time("main_dashboard")
            
            self.logger.info("✅ 默认实时图表启动完成")
            
        except Exception as e:
            self.logger.error(f"启动默认实时图表失败: {e}")
    
    async def _chart_maintenance_loop(self):
        """图表维护循环"""
        self.logger.info("图表维护循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每5分钟检查一次图表状态
                await asyncio.sleep(300)
                
                # 检查图表性能
                for chart_id, chart_info in self.chart_manager.charts.items():
                    stats = self.chart_manager.get_chart_stats(chart_id)
                    
                    if stats:
                        # 检查错误率
                        if stats['errors'] > 10:
                            self.logger.warning(f"图表 {chart_id} 错误过多: {stats['errors']}")
                        
                        # 检查数据点数量
                        if stats['data_points'] > 5000:
                            self.logger.info(f"图表 {chart_id} 数据点过多，需要清理")
                            # 可以在这里实现数据清理逻辑
                
            except Exception as e:
                self.logger.error(f"图表维护循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _cache_cleanup_loop(self):
        """缓存清理循环"""
        self.logger.info("缓存清理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30分钟清理一次缓存
                await asyncio.sleep(1800)
                
                # 清理过期缓存
                await self.visualization_cache.cleanup_expired()
                
                # 清理图表缓存
                await self._cleanup_chart_cache()
                
            except Exception as e:
                self.logger.error(f"缓存清理循环异常: {e}")
                await asyncio.sleep(300)
    
    async def _cleanup_chart_cache(self):
        """清理图表缓存"""
        try:
            # 清理长时间未更新的图表数据
            current_time = int(time.time() * 1000)
            
            for chart_id, chart_info in self.chart_manager.charts.items():
                last_update = chart_info['last_update']
                
                # 如果超过1小时未更新，清理部分数据
                if current_time - last_update > 3600 * 1000:
                    if len(chart_info['data']) > 100:
                        # 保留最近100个数据点
                        chart_info['data'] = chart_info['data'][-100:]
                        self.logger.info(f"清理图表缓存: {chart_id}")
            
        except Exception as e:
            self.logger.error(f"清理图表缓存失败: {e}")
    
    async def _performance_monitoring_loop(self):
        """性能监控循环"""
        self.logger.info("性能监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每1分钟收集一次性能指标
                await asyncio.sleep(60)
                
                # 收集图表性能指标
                total_charts = len(self.chart_manager.charts)
                active_real_time = len(self.chart_manager.real_time_manager.get_active_charts())
                
                performance_metrics = {
                    'total_charts': total_charts,
                    'active_real_time_charts': active_real_time,
                    'memory_usage': self._get_memory_usage(),
                    'cache_size': await self._get_cache_size(),
                    'timestamp': int(time.time() * 1000)
                }
                
                # 存储性能指标
                await self._store_performance_metrics(performance_metrics)
                
                # 检查性能告警
                if performance_metrics['memory_usage'] > 80:  # 内存使用超过80%
                    self.logger.warning(f"内存使用过高: {performance_metrics['memory_usage']:.1f}%")
                
            except Exception as e:
                self.logger.error(f"性能监控循环异常: {e}")
                await asyncio.sleep(30)
    
    def _get_memory_usage(self) -> float:
        """获取内存使用率"""
        try:
            import psutil
            return psutil.virtual_memory().percent
        except:
            return 0.0
    
    async def _get_cache_size(self) -> int:
        """获取缓存大小"""
        try:
            # 估算缓存大小
            cache_size = 0
            
            # 图表数据缓存
            for chart_info in self.chart_manager.charts.values():
                cache_size += len(chart_info['data']) * 100  # 估算每个数据点100字节
            
            return cache_size
            
        except:
            return 0
    
    async def _store_performance_metrics(self, metrics: Dict):
        """存储性能指标"""
        try:
            key = f"visualization_performance:{metrics['timestamp']}"
            value = json.dumps(metrics)
            
            await self.redis.setex(key, 3600, value)  # 保留1小时
            
        except Exception as e:
            self.logger.error(f"存储性能指标失败: {e}")
    
    async def _user_interaction_loop(self):
        """用户交互循环"""
        self.logger.info("用户交互循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每10秒处理一次用户交互
                await asyncio.sleep(10)
                
                # 处理用户交互事件（这里简化处理）
                # 实际应该监听用户交互队列
                
                # 检查用户偏好变化
                await self._check_user_preferences()
                
            except Exception as e:
                self.logger.error(f"用户交互循环异常: {e}")
                await asyncio.sleep(5)
    
    async def _check_user_preferences(self):
        """检查用户偏好"""
        # 这里简化处理，实际应该实现用户偏好管理
        pass
    
    # 数据获取方法
    async def _get_market_data_from_redis(self) -> Optional[Dict]:
        """从Redis获取市场数据"""
        try:
            # 从市场数据频道获取数据
            # 这里简化处理，实际应该从Redis的发布/订阅获取
            
            return {
                'symbol': 'BTCUSDT',
                'timestamp': int(time.time() * 1000),
                'open': 50000,
                'high': 50100,
                'low': 49900,
                'close': 50050,
                'volume': 1000
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取市场数据失败: {e}")
            return None
    
    async def _get_technical_indicators_from_redis(self) -> Optional[Dict]:
        """从Redis获取技术指标数据"""
        try:
            # 获取技术指标数据
            return {
                'symbol': 'BTCUSDT',
                'timestamp': int(time.time() * 1000),
                'rsi': 55.0,
                'macd': 0.5,
                'macd_signal': 0.3,
                'bb_upper': 50200,
                'bb_lower': 49800,
                'sma_20': 50060,
                'volume_ratio': 1.2
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取技术指标数据失败: {e}")
            return None
    
    async def _get_sentiment_data_from_redis(self) -> Optional[Dict]:
        """从Redis获取情绪数据"""
        try:
            # 获取情绪数据
            return {
                'BTC': {'overall_sentiment': 0.6, 'positive': 0.4, 'negative': 0.2, 'neutral': 0.4},
                'ETH': {'overall_sentiment': 0.3, 'positive': 0.3, 'negative': 0.4, 'neutral': 0.3},
                'BNB': {'overall_sentiment': 0.5, 'positive': 0.5, 'negative': 0.2, 'neutral': 0.3}
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取情绪数据失败: {e}")
            return None
    
    async def _get_prediction_data_from_redis(self) -> Optional[Dict]:
        """从Redis获取预测数据"""
        try:
            # 获取预测数据
            return {
                'BTC': {'predicted_price': 51000, 'confidence': 0.8, 'trend': 'upward'},
                'ETH': {'predicted_price': 3100, 'confidence': 0.7, 'trend': 'stable'},
                'BNB': {'predicted_price': 420, 'confidence': 0.6, 'trend': 'downward'}
            }
            
        except Exception as e:
            self.logger.error(f"从Redis获取预测数据失败: {e}")
            return None


class ThreeDVisualizationEngine:
    """3D可视化引擎"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化3D可视化引擎"""
        self.logger.info("初始化3D可视化引擎...")
    
    async def create_3d_surface(self, data: np.ndarray) -> Dict[str, Any]:
        """创建3D表面图"""
        try:
            # 生成3D表面数据
            x = np.linspace(0, 1, data.shape[1])
            y = np.linspace(0, 1, data.shape[0])
            X, Y = np.meshgrid(x, y)
            
            surface_data = {
                'type': 'surface',
                'x': X.tolist(),
                'y': Y.tolist(),
                'z': data.tolist(),
                'colorscale': 'Viridis',
                'metadata': {
                    'width': data.shape[1],
                    'height': data.shape[0],
                    'min_value': float(np.min(data)),
                    'max_value': float(np.max(data))
                }
            }
            
            return surface_data
            
        except Exception as e:
            self.logger.error(f"创建3D表面图失败: {e}")
            return {}
    
    async def create_3d_scatter(self, x: List[float], y: List[float], z: List[float], 
                               colors: Optional[List[str]] = None, sizes: Optional[List[float]] = None) -> Dict[str, Any]:
        """创建3D散点图"""
        try:
            scatter_data = {
                'type': 'scatter3d',
                'x': x,
                'y': y,
                'z': z,
                'mode': 'markers',
                'marker': {
                    'size': sizes or [5] * len(x),
                    'color': colors or ['#3498db'] * len(x),
                    'opacity': 0.8
                }
            }
            
            return scatter_data
            
        except Exception as e:
            self.logger.error(f"创建3D散点图失败: {e}")
            return {}


class AnimationEngine:
    """动画引擎"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化动画引擎"""
        self.logger.info("初始化动画引擎...")
    
    async def create_transition(self, from_data: Dict, to_data: Dict, duration: int = 1000) -> List[Dict]:
        """创建过渡动画"""
        try:
            # 生成过渡帧
            frames = []
            steps = max(10, duration // 100)  # 至少10步
            
            for i in range(steps + 1):
                progress = i / steps
                
                # 线性插值
                frame_data = self._interpolate_data(from_data, to_data, progress)
                
                frames.append({
                    'frame': i,
                    'data': frame_data,
                    'progress': progress
                })
            
            return frames
            
        except Exception as e:
            self.logger.error(f"创建过渡动画失败: {e}")
            return []
    
    def _interpolate_data(self, from_data: Dict, to_data: Dict, progress: float) -> Dict:
        """插值数据"""
        interpolated = {}
        
        for key in from_data.keys():
            if key in to_data:
                from_val = from_data[key]
                to_val = to_data[key]
                
                if isinstance(from_val, (int, float)) and isinstance(to_val, (int, float)):
                    interpolated[key] = from_val + (to_val - from_val) * progress
                else:
                    interpolated[key] = from_val if progress < 0.5 else to_val
            else:
                interpolated[key] = from_data[key]
        
        return interpolated


class ThemeManager:
    """主题管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.themes = {
            'dark': {
                'background': '#1a1a1a',
                'foreground': '#ffffff',
                'primary': '#3498db',
                'secondary': '#2ecc71',
                'accent': '#e74c3c',
                'text': '#ecf0f1',
                'grid': '#34495e'
            },
            'light': {
                'background': '#ffffff',
                'foreground': '#2c3e50',
                'primary': '#3498db',
                'secondary': '#2ecc71',
                'accent': '#e74c3c',
                'text': '#2c3e50',
                'grid': '#bdc3c7'
            },
            'cyberpunk': {
                'background': '#0a0a0a',
                'foreground': '#00ff00',
                'primary': '#ff00ff',
                'secondary': '#00ffff',
                'accent': '#ffff00',
                'text': '#00ff00',
                'grid': '#ff00ff'
            }
        }
        self.current_theme = 'dark'
    
    async def initialize(self):
        """初始化主题管理"""
        self.logger.info("初始化主题管理...")
    
    def get_theme(self, theme_name: Optional[str] = None) -> Dict[str, str]:
        """获取主题配置"""
        if theme_name is None:
            theme_name = self.current_theme
        
        return self.themes.get(theme_name, self.themes['dark'])
    
    def set_theme(self, theme_name: str):
        """设置当前主题"""
        if theme_name in self.themes:
            self.current_theme = theme_name
            self.logger.info(f"切换到主题: {theme_name}")
        else:
            self.logger.warning(f"主题不存在: {theme_name}")


class VisualizationCache:
    """可视化缓存"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化可视化缓存"""
        self.logger.info("初始化可视化缓存...")
    
    async def cache_visualization(self, key: str, data: Dict, ttl: int = 300) -> bool:
        """缓存可视化数据"""
        try:
            value = json.dumps(data)
            await self.redis.setex(key, ttl, value)
            return True
            
        except Exception as e:
            self.logger.error(f"缓存可视化数据失败: {e}")
            return False
    
    async def get_cached_visualization(self, key: str) -> Optional[Dict]:
        """获取缓存的可视化数据"""
        try:
            cached_data = await self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data.decode())
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取缓存可视化数据失败: {e}")
            return None
    
    async def cleanup_expired(self):
        """清理过期缓存"""
        try:
            # 这里简化处理，实际应该扫描并清理过期键
            self.logger.info("清理可视化缓存...")
            
        except Exception as e:
            self.logger.error(f"清理缓存失败: {e}")


# 使用示例和测试
async def test_visualization_service():
    """测试可视化服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("📊 启动可视化服务测试...")
    
    # 创建服务
    service = AdvancedVisualizationService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 可视化服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试图表创建
        print("\n🎯 测试图表创建...")
        
        # 创建自定义图表
        custom_chart = ChartConfig(
            chart_id="custom_price_chart",
            chart_type=VisualizationType.REAL_TIME_CHART,
            title="自定义价格图表",
            data_source="market_data",
            update_interval=2000,
            x_axis={'type': 'time', 'title': '时间'},
            y_axis={'type': 'linear', 'title': '价格 (USDT)'},
            series=[
                {'name': 'BTC价格', 'type': 'line', 'color': '#f39c12'},
                {'name': '成交量', 'type': 'bar', 'color': '#9b59b6'}
            ],
            options={'smooth': True, 'animation': True, 'show_volume': True}
        )
        
        success = await service.chart_manager.create_chart(custom_chart)
        print(f"创建自定义图表: {'成功' if success else '失败'}")
        
        # 测试图表数据更新
        print("\n📈 测试图表数据更新...")
        
        # 模拟市场数据
        mock_market_data = [
            {'timestamp': int(time.time() * 1000), 'price': 50000, 'volume': 1000},
            {'timestamp': int(time.time() * 1000) + 1000, 'price': 50100, 'volume': 1200},
            {'timestamp': int(time.time() * 1000) + 2000, 'price': 49950, 'volume': 800}
        ]
        
        success = await service.chart_manager.update_chart_data("custom_price_chart", mock_market_data)
        print(f"更新图表数据: {'成功' if success else '失败'}")
        
        # 获取图表数据
        chart_data = await service.chart_manager.get_chart_data("custom_price_chart")
        if chart_data:
            print(f"图表数据点数量: {len(chart_data.data_points)}")
            print(f"最后更新时间: {datetime.fromtimestamp(chart_data.timestamp / 1000)}")
        
        # 测试仪表板
        print("\n📋 测试仪表板...")
        
        # 创建测试仪表板
        test_dashboard_config = {
            'name': '测试仪表板',
            'layout': {
                'type': 'grid',
                'columns': 6,
                'rows': 4
            }
        }
        
        success = await service.dashboard_manager.create_dashboard(
            "test_dashboard", "测试仪表板", test_dashboard_config
        )
        print(f"创建测试仪表板: {'成功' if success else '失败'}")
        
        # 添加图表到仪表板
        success = await service.dashboard_manager.add_chart_to_dashboard(
            "test_dashboard", "custom_price_chart", {"x": 0, "y": 0, "width": 6, "height": 2}
        )
        print(f"添加图表到仪表板: {'成功' if success else '失败'}")
        
        # 获取仪表板数据
        dashboard_data = await service.dashboard_manager.get_dashboard_data("test_dashboard")
        if dashboard_data:
            print(f"仪表板图表数量: {len(dashboard_data['charts'])}")
            print(f"仪表板名称: {dashboard_data['name']}")
        
        # 测试3D可视化
        print("\n🌐 测试3D可视化...")
        
        # 创建3D表面数据
        x = np.linspace(0, 1, 20)
        y = np.linspace(0, 1, 20)
        X, Y = np.meshgrid(x, y)
        Z = np.sin(X * 2 * np.pi) * np.cos(Y * 2 * np.pi)
        
        surface_data = await service.three_d_engine.create_3d_surface(Z)
        print(f"3D表面图数据点: {len(surface_data.get('z', []))} x {len(surface_data.get('z', [[]])[0])}")
        
        # 测试主题切换
        print("\n🎨 测试主题切换...")
        
        dark_theme = service.theme_manager.get_theme('dark')
        light_theme = service.theme_manager.get_theme('light')
        
        print(f"暗黑主题背景色: {dark_theme['background']}")
        print(f"明亮主题背景色: {light_theme['background']}")
        
        # 运行更多时间让实时图表工作
        await asyncio.sleep(20)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        charts = service.chart_manager.list_charts()
        print(f"总图表数量: {len(charts)}")
        
        active_charts = service.chart_manager.real_time_manager.get_active_charts()
        print(f"活跃实时图表: {len(active_charts)}")
        
        for chart in charts[:3]:  # 显示前3个图表
            print(f"  图表: {chart['chart_id']} - {chart['title']} - 数据点: {chart['data_points']}")
        
        print("\n🛑 停止可视化服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 可视化服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_visualization_service())