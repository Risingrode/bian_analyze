"""
数据导出服务

提供排行榜、报警历史、自选列表等数据的导出功能
支持 CSV 和 JSON 格式
"""

import csv
import json
import logging
import io
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from enum import Enum


class ExportFormat(Enum):
    """导出格式枚举"""
    CSV = "csv"
    JSON = "json"


class ExportService:
    """数据导出服务"""
    
    def __init__(self):
        """初始化导出服务"""
        self.logger = logging.getLogger(__name__)
        
        # 分页导出配置
        self.page_size = 1000
        self.max_export_size = 10000
    
    def export_ranking(self, data: List[Dict], 
                       format: Union[str, ExportFormat] = ExportFormat.CSV,
                       include_fields: Optional[List[str]] = None) -> str:
        """
        导出排行榜数据
        
        Args:
            data: 排行榜数据列表
            format: 导出格式 (csv/json)
            include_fields: 要包含的字段列表，None表示全部
            
        Returns:
            导出的数据字符串
        """
        if isinstance(format, str):
            format = ExportFormat(format.lower())
        
        # 默认排行榜字段
        default_fields = [
            'rank', 'symbol', 'current_price', 'price_change_24h',
            'volume_24h', 'potential_score', 'risk_score', 'confidence',
            'trend', 'rsi', 'recommendation', 'technical_score',
            'momentum_score', 'volume_score', 'volatility_score',
            'support_level', 'resistance_level', 'timestamp'
        ]
        
        fields = include_fields or default_fields
        
        # 处理数据
        processed_data = self._process_ranking_data(data, fields)
        
        if format == ExportFormat.CSV:
            return self._to_csv(processed_data, fields)
        else:
            return self._to_json(processed_data)
    
    def export_alerts(self, data: List[Dict],
                      format: Union[str, ExportFormat] = ExportFormat.CSV,
                      include_fields: Optional[List[str]] = None) -> str:
        """
        导出报警历史数据
        
        包含报警时间、类型、触发条件和币种详情
        
        Args:
            data: 报警历史数据列表
            format: 导出格式 (csv/json)
            include_fields: 要包含的字段列表
            
        Returns:
            导出的数据字符串
        """
        if isinstance(format, str):
            format = ExportFormat(format.lower())
        
        # 默认报警字段
        default_fields = [
            'id', 'symbol', 'alert_type', 'condition_type',
            'threshold', 'actual_value', 'triggered_at',
            'message', 'price_at_trigger', 'acknowledged',
            'rule_name'
        ]
        
        fields = include_fields or default_fields
        
        # 处理数据
        processed_data = self._process_alert_data(data, fields)
        
        if format == ExportFormat.CSV:
            return self._to_csv(processed_data, fields)
        else:
            return self._to_json(processed_data)
    
    def export_watchlist(self, data: List[Dict],
                         format: Union[str, ExportFormat] = ExportFormat.CSV,
                         include_fields: Optional[List[str]] = None) -> str:
        """
        导出自选列表数据
        
        Args:
            data: 自选列表数据
            format: 导出格式 (csv/json)
            include_fields: 要包含的字段列表
            
        Returns:
            导出的数据字符串
        """
        if isinstance(format, str):
            format = ExportFormat(format.lower())
        
        # 默认自选列表字段
        default_fields = [
            'symbol', 'added_at', 'current_price', 'price_change_24h',
            'volume_24h', 'potential_score', 'risk_score',
            'notes', 'target_price', 'stop_loss'
        ]
        
        fields = include_fields or default_fields
        
        # 处理数据
        processed_data = self._process_watchlist_data(data, fields)
        
        if format == ExportFormat.CSV:
            return self._to_csv(processed_data, fields)
        else:
            return self._to_json(processed_data)
    
    def export_futures_data(self, data: List[Dict],
                           format: Union[str, ExportFormat] = ExportFormat.CSV,
                           include_fields: Optional[List[str]] = None) -> str:
        """
        导出合约数据
        
        Args:
            data: 合约数据列表
            format: 导出格式 (csv/json)
            include_fields: 要包含的字段列表
            
        Returns:
            导出的数据字符串
        """
        if isinstance(format, str):
            format = ExportFormat(format.lower())
        
        # 默认合约数据字段
        default_fields = [
            'symbol', 'price', 'price_change_24h', 'volume_24h',
            'funding_rate', 'funding_rate_percent', 'funding_rate_abnormal',
            'open_interest', 'open_interest_change_24h',
            'long_short_ratio', 'long_ratio', 'short_ratio',
            'trade_suggestion', 'suggestion_confidence', 'timestamp'
        ]
        
        fields = include_fields or default_fields
        
        # 处理数据
        processed_data = self._process_futures_data(data, fields)
        
        if format == ExportFormat.CSV:
            return self._to_csv(processed_data, fields)
        else:
            return self._to_json(processed_data)
    
    def export_market_overview(self, data: Dict,
                              format: Union[str, ExportFormat] = ExportFormat.JSON) -> str:
        """
        导出大盘概览数据
        
        Args:
            data: 大盘概览数据
            format: 导出格式 (csv/json)
            
        Returns:
            导出的数据字符串
        """
        if isinstance(format, str):
            format = ExportFormat(format.lower())
        
        # 大盘数据更适合JSON格式
        if format == ExportFormat.JSON:
            return self._to_json(data)
        else:
            # CSV格式需要展平数据
            flat_data = self._flatten_market_overview(data)
            fields = list(flat_data.keys())
            return self._to_csv([flat_data], fields)
    
    def _process_ranking_data(self, data: List[Dict], 
                              fields: List[str]) -> List[Dict]:
        """处理排行榜数据"""
        processed = []
        
        for idx, item in enumerate(data):
            row = {'rank': idx + 1}
            
            # 提取所需字段
            for field in fields:
                if field == 'rank':
                    continue
                
                value = self._get_nested_value(item, field)
                row[field] = self._format_value(value, field)
            
            processed.append(row)
        
        return processed
    
    def _process_alert_data(self, data: List[Dict], 
                           fields: List[str]) -> List[Dict]:
        """处理报警数据"""
        processed = []
        
        for item in data:
            row = {}
            
            for field in fields:
                value = self._get_nested_value(item, field)
                
                # 特殊处理触发时间
                if field == 'triggered_at' and value:
                    if isinstance(value, datetime):
                        value = value.strftime('%Y-%m-%d %H:%M:%S')
                
                row[field] = self._format_value(value, field)
            
            processed.append(row)
        
        return processed
    
    def _process_watchlist_data(self, data: List[Dict], 
                                fields: List[str]) -> List[Dict]:
        """处理自选列表数据"""
        processed = []
        
        for item in data:
            row = {}
            
            for field in fields:
                value = self._get_nested_value(item, field)
                
                # 特殊处理添加时间
                if field == 'added_at' and value:
                    if isinstance(value, datetime):
                        value = value.strftime('%Y-%m-%d %H:%M:%S')
                
                row[field] = self._format_value(value, field)
            
            processed.append(row)
        
        return processed
    
    def _process_futures_data(self, data: List[Dict],
                             fields: List[str]) -> List[Dict]:
        """处理合约数据"""
        processed = []
        
        for item in data:
            row = {}
            
            for field in fields:
                value = self._get_nested_value(item, field)
                row[field] = self._format_value(value, field)
            
            processed.append(row)
        
        return processed
    
    def _flatten_market_overview(self, data: Dict) -> Dict:
        """展平大盘概览数据"""
        flat = {}
        
        # BTC数据
        btc = data.get('btc', {})
        flat['btc_price'] = btc.get('price', 0)
        flat['btc_change_24h'] = btc.get('price_change_24h', 0)
        flat['btc_trend'] = btc.get('trend', '')
        flat['btc_funding_rate'] = btc.get('funding_rate_percent', 0)
        
        # ETH数据
        eth = data.get('eth', {})
        flat['eth_price'] = eth.get('price', 0)
        flat['eth_change_24h'] = eth.get('price_change_24h', 0)
        flat['eth_trend'] = eth.get('trend', '')
        
        # 市场情绪
        sentiment = data.get('sentiment', {})
        flat['fear_greed_index'] = sentiment.get('fear_greed_index', 50)
        flat['sentiment_label'] = sentiment.get('sentiment_label', '')
        
        # 市场统计
        stats = data.get('stats', {})
        flat['up_count'] = stats.get('up_count', 0)
        flat['down_count'] = stats.get('down_count', 0)
        flat['up_percent'] = stats.get('up_percent', 0)
        flat['total_volume_24h'] = stats.get('total_volume_24h', 0)
        
        # 合约统计
        futures = data.get('futures_stats', {})
        flat['total_open_interest'] = futures.get('total_open_interest_value', 0)
        flat['open_interest_change_24h'] = futures.get('open_interest_change_24h', 0)
        
        # 波动警示
        volatility = data.get('volatility', {})
        flat['has_volatility_alert'] = volatility.get('has_alert', False)
        flat['volatility_message'] = volatility.get('message', '')
        
        # 时间戳
        flat['timestamp'] = data.get('timestamp', datetime.now().isoformat())
        
        return flat
    
    def _get_nested_value(self, data: Dict, key: str) -> Any:
        """
        获取嵌套字典的值
        支持 breakdown.technical 这种格式
        """
        if '.' in key:
            keys = key.split('.')
            value = data
            for k in keys:
                if isinstance(value, dict):
                    value = value.get(k)
                else:
                    return None
            return value
        return data.get(key)
    
    def _format_value(self, value: Any, field: str) -> Any:
        """格式化字段值"""
        if value is None:
            return ''
        
        # 数值格式化
        if isinstance(value, float):
            # 价格字段保留更多小数位
            if 'price' in field.lower():
                if value >= 1:
                    return round(value, 4)
                else:
                    return round(value, 8)
            # 百分比字段
            elif 'percent' in field.lower() or 'change' in field.lower() or 'ratio' in field.lower():
                return round(value, 4)
            # 分数字段
            elif 'score' in field.lower():
                return round(value, 2)
            else:
                return round(value, 6)
        
        # 布尔值
        if isinstance(value, bool):
            return 'Yes' if value else 'No'
        
        # 日期时间
        if isinstance(value, datetime):
            return value.strftime('%Y-%m-%d %H:%M:%S')
        
        return value
    
    def _to_csv(self, data: List[Dict], fields: List[str]) -> str:
        """转换为CSV格式"""
        if not data:
            return ''
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction='ignore')
        
        writer.writeheader()
        for row in data:
            writer.writerow(row)
        
        return output.getvalue()
    
    def _to_json(self, data: Any) -> str:
        """转换为JSON格式"""
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)
    
    def export_paginated(self, data: List[Dict], 
                         format: Union[str, ExportFormat],
                         export_type: str,
                         page: int = 1) -> Dict:
        """
        分页导出大量数据
        
        当数据量超过1000条时使用
        
        Args:
            data: 完整数据列表
            format: 导出格式
            export_type: 导出类型 (ranking/alerts/watchlist/futures)
            page: 页码
            
        Returns:
            包含导出数据和分页信息的字典
        """
        total = len(data)
        total_pages = (total + self.page_size - 1) // self.page_size
        
        start = (page - 1) * self.page_size
        end = min(start + self.page_size, total)
        
        page_data = data[start:end]
        
        # 根据类型导出
        if export_type == 'ranking':
            exported = self.export_ranking(page_data, format)
        elif export_type == 'alerts':
            exported = self.export_alerts(page_data, format)
        elif export_type == 'watchlist':
            exported = self.export_watchlist(page_data, format)
        elif export_type == 'futures':
            exported = self.export_futures_data(page_data, format)
        else:
            exported = self._to_json(page_data)
        
        return {
            'data': exported,
            'pagination': {
                'page': page,
                'page_size': self.page_size,
                'total': total,
                'total_pages': total_pages,
                'has_next': page < total_pages,
                'has_prev': page > 1
            }
        }
    
    def get_export_filename(self, export_type: str, 
                           format: Union[str, ExportFormat]) -> str:
        """
        生成导出文件名
        
        Args:
            export_type: 导出类型
            format: 导出格式
            
        Returns:
            建议的文件名
        """
        if isinstance(format, ExportFormat):
            format = format.value
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        type_names = {
            'ranking': '排行榜',
            'alerts': '报警历史',
            'watchlist': '自选列表',
            'futures': '合约数据',
            'market_overview': '大盘概览'
        }
        
        type_name = type_names.get(export_type, export_type)
        
        return f"{type_name}_{timestamp}.{format}"
    
    def validate_export_request(self, data: List, 
                                format: str) -> Dict[str, Any]:
        """
        验证导出请求
        
        Args:
            data: 待导出数据
            format: 导出格式
            
        Returns:
            验证结果字典
        """
        errors = []
        warnings = []
        
        # 验证格式
        try:
            ExportFormat(format.lower())
        except ValueError:
            errors.append(f"不支持的导出格式: {format}")
        
        # 验证数据量
        if not data:
            errors.append("没有可导出的数据")
        elif len(data) > self.max_export_size:
            warnings.append(f"数据量超过{self.max_export_size}条，建议使用分页导出")
        elif len(data) > self.page_size:
            warnings.append(f"数据量较大({len(data)}条)，可能需要一些时间")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'data_count': len(data) if data else 0
        }
