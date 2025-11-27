"""
平台增强功能 API 端点

提供自选列表、智能筛选、报警、合约、大盘、导出等 API
"""

import os
import re
import sys
import logging
from datetime import datetime
from functools import wraps
from typing import Any, Dict, List, Optional, Tuple, Union

from flask import Flask, Blueprint, jsonify, request, Response

# 添加路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

# 导入服务
try:
    from watchlist_service import WatchlistService
    from filter_service import FilterService
    from alert_service_enhanced import AlertServiceEnhanced
    from futures_service import FuturesService
    from market_overview_service import MarketOverviewService
    from export_service import ExportService, ExportFormat
except ImportError:
    from src.watchlist_service import WatchlistService
    from src.filter_service import FilterService
    from src.alert_service_enhanced import AlertServiceEnhanced
    from src.futures_service import FuturesService
    from src.market_overview_service import MarketOverviewService
    from src.export_service import ExportService, ExportFormat

# 创建蓝图
api_bp = Blueprint('api', __name__, url_prefix='/api')

# 初始化日志
logger = logging.getLogger(__name__)


# ==================== 输入验证工具 ====================

# 合法交易对符号的正则表达式
SYMBOL_PATTERN = re.compile(r'^[A-Z0-9]{2,20}$')

# 预设名称的正则表达式（字母、数字、下划线、中文）
PRESET_NAME_PATTERN = re.compile(r'^[\w\u4e00-\u9fff\-]{1,50}$')

# 允许的报警条件类型
VALID_ALERT_CONDITION_TYPES = {'price', 'volume', 'change', 'rsi', 'macd', 'ma_cross', 'custom'}

# 允许的报警方向
VALID_ALERT_DIRECTIONS = {'above', 'below', 'cross'}

# 允许的导出格式
VALID_EXPORT_FORMATS = {'csv', 'json', 'excel'}


class ValidationError(Exception):
    """输入验证错误"""
    def __init__(self, message: str, field: str = None):
        self.message = message
        self.field = field
        super().__init__(message)


def validate_symbol(symbol: str, field_name: str = 'symbol') -> str:
    """
    验证并清理交易对符号
    
    Args:
        symbol: 输入的符号
        field_name: 字段名（用于错误消息）
    
    Returns:
        清理后的大写符号
    
    Raises:
        ValidationError: 如果符号无效
    """
    if not symbol:
        raise ValidationError(f'{field_name}不能为空', field_name)
    
    # 清理和转换
    cleaned = symbol.strip().upper()
    
    # 验证格式
    if not SYMBOL_PATTERN.match(cleaned):
        raise ValidationError(
            f'{field_name}格式无效，应为2-20个大写字母或数字',
            field_name
        )
    
    return cleaned


def validate_preset_name(name: str, field_name: str = 'name') -> str:
    """验证预设名称"""
    if not name:
        raise ValidationError(f'{field_name}不能为空', field_name)
    
    cleaned = name.strip()
    
    if not PRESET_NAME_PATTERN.match(cleaned):
        raise ValidationError(
            f'{field_name}格式无效，只允许字母、数字、下划线、中文和连字符，最长50字符',
            field_name
        )
    
    return cleaned


def validate_positive_int(value: Any, field_name: str, max_value: int = None) -> int:
    """验证正整数"""
    try:
        int_value = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f'{field_name}必须是整数', field_name)
    
    if int_value <= 0:
        raise ValidationError(f'{field_name}必须是正整数', field_name)
    
    if max_value and int_value > max_value:
        raise ValidationError(f'{field_name}不能超过{max_value}', field_name)
    
    return int_value


def validate_float(value: Any, field_name: str, min_value: float = None, max_value: float = None) -> float:
    """验证浮点数"""
    try:
        float_value = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f'{field_name}必须是数字', field_name)
    
    if min_value is not None and float_value < min_value:
        raise ValidationError(f'{field_name}不能小于{min_value}', field_name)
    
    if max_value is not None and float_value > max_value:
        raise ValidationError(f'{field_name}不能超过{max_value}', field_name)
    
    return float_value


def validate_enum(value: str, allowed_values: set, field_name: str) -> str:
    """验证枚举值"""
    if not value:
        raise ValidationError(f'{field_name}不能为空', field_name)
    
    cleaned = value.strip().lower()
    
    if cleaned not in allowed_values:
        raise ValidationError(
            f'{field_name}必须是以下值之一: {", ".join(sorted(allowed_values))}',
            field_name
        )
    
    return cleaned


def validate_alert_conditions(data: Dict) -> Dict:
    """验证报警规则条件"""
    errors = []
    
    # 验证必填字段
    if 'symbol' not in data:
        errors.append('缺少symbol参数')
    else:
        try:
            data['symbol'] = validate_symbol(data['symbol'])
        except ValidationError as e:
            errors.append(str(e))
    
    if 'condition_type' not in data:
        errors.append('缺少condition_type参数')
    else:
        try:
            data['condition_type'] = validate_enum(
                data['condition_type'],
                VALID_ALERT_CONDITION_TYPES,
                'condition_type'
            )
        except ValidationError as e:
            errors.append(str(e))
    
    if 'threshold' not in data:
        errors.append('缺少threshold参数')
    else:
        try:
            data['threshold'] = validate_float(data['threshold'], 'threshold')
        except ValidationError as e:
            errors.append(str(e))
    
    # 验证可选字段
    if 'direction' in data:
        try:
            data['direction'] = validate_enum(data['direction'], VALID_ALERT_DIRECTIONS, 'direction')
        except ValidationError as e:
            errors.append(str(e))
    
    if 'cooldown_minutes' in data:
        try:
            data['cooldown_minutes'] = validate_positive_int(data['cooldown_minutes'], 'cooldown_minutes', max_value=10080)  # 最多7天
        except ValidationError as e:
            errors.append(str(e))
    
    if 'name' in data and data['name']:
        try:
            data['name'] = validate_preset_name(data['name'], 'name')
        except ValidationError as e:
            errors.append(str(e))
    
    if errors:
        raise ValidationError('; '.join(errors))
    
    return data


def sanitize_string(value: str, max_length: int = 500) -> str:
    """清理字符串输入，移除潜在危险字符"""
    if not value:
        return ''
    
    # 移除控制字符
    cleaned = ''.join(char for char in value if ord(char) >= 32 or char in '\n\r\t')
    
    # 限制长度
    return cleaned[:max_length]


# ==================== 服务管理 ====================

# 服务实例（延迟初始化）
_services = {}


def get_service(service_name: str):
    """获取服务实例（单例模式）"""
    if service_name not in _services:
        if service_name == 'watchlist':
            _services[service_name] = WatchlistService()
        elif service_name == 'filter':
            _services[service_name] = FilterService()
        elif service_name == 'alert':
            _services[service_name] = AlertServiceEnhanced()
        elif service_name == 'futures':
            _services[service_name] = FuturesService()
        elif service_name == 'market_overview':
            _services[service_name] = MarketOverviewService()
        elif service_name == 'export':
            _services[service_name] = ExportService()
    return _services.get(service_name)


def api_response(data=None, message='success', code=200):
    """标准API响应格式"""
    return jsonify({
        'code': code,
        'message': message,
        'data': data,
        'timestamp': datetime.now().isoformat()
    }), code


def handle_errors(f):
    """错误处理装饰器"""
    @wraps(f)
    def decorated(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except ValidationError as e:
            logger.warning(f"输入验证失败: {str(e)}")
            return api_response(None, str(e), 400)
        except Exception as e:
            logger.error(f"API错误: {str(e)}", exc_info=True)
            return api_response(None, str(e), 500)
    return decorated


# ==================== 自选列表 API ====================

@api_bp.route('/watchlist', methods=['GET'])
@handle_errors
def get_watchlist():
    """获取自选列表"""
    service = get_service('watchlist')
    
    # 是否包含实时数据
    with_data = request.args.get('with_data', 'false').lower() == 'true'
    
    if with_data:
        watchlist = service.get_watchlist_with_data()
    else:
        watchlist = service.get_watchlist()
    
    return api_response(watchlist)


@api_bp.route('/watchlist', methods=['POST'])
@handle_errors
def add_to_watchlist():
    """添加到自选列表"""
    data = request.get_json()
    
    if not data or 'symbol' not in data:
        return api_response(None, '缺少symbol参数', 400)
    
    # 输入验证
    symbol = validate_symbol(data['symbol'])
    notes = sanitize_string(data.get('notes', ''), max_length=500)
    
    service = get_service('watchlist')
    success = service.add_symbol(symbol, notes=notes)
    
    if success:
        return api_response({'symbol': symbol}, '添加成功')
    else:
        return api_response(None, '添加失败，可能已存在', 400)


@api_bp.route('/watchlist/<symbol>', methods=['DELETE'])
@handle_errors
def remove_from_watchlist(symbol: str):
    """从自选列表删除"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('watchlist')
    success = service.remove_symbol(symbol)
    
    if success:
        return api_response({'symbol': symbol}, '删除成功')
    else:
        return api_response(None, '删除失败，可能不存在', 400)


@api_bp.route('/watchlist/<symbol>/check', methods=['GET'])
@handle_errors
def check_in_watchlist(symbol: str):
    """检查是否在自选列表中"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('watchlist')
    is_in = service.is_in_watchlist(symbol)
    return api_response({'symbol': symbol, 'in_watchlist': is_in})


# ==================== 智能筛选 API ====================

@api_bp.route('/filter', methods=['POST'])
@handle_errors
def filter_coins():
    """执行筛选"""
    data = request.get_json() or {}
    conditions = data.get('conditions', {})
    
    service = get_service('filter')
    result = service.filter_coins(conditions)
    
    return api_response({
        'count': len(result),
        'coins': result
    })


@api_bp.route('/filter/presets', methods=['GET'])
@handle_errors
def get_filter_presets():
    """获取筛选预设列表"""
    service = get_service('filter')
    presets = service.get_presets()
    return api_response(presets)


@api_bp.route('/filter/presets', methods=['POST'])
@handle_errors
def save_filter_preset():
    """保存筛选预设"""
    data = request.get_json()
    
    if not data or 'name' not in data or 'conditions' not in data:
        return api_response(None, '缺少name或conditions参数', 400)
    
    service = get_service('filter')
    success = service.save_preset(data['name'], data['conditions'])
    
    if success:
        return api_response({'name': data['name']}, '保存成功')
    else:
        return api_response(None, '保存失败', 500)


@api_bp.route('/filter/presets/<name>', methods=['DELETE'])
@handle_errors
def delete_filter_preset(name: str):
    """删除筛选预设"""
    service = get_service('filter')
    success = service.delete_preset(name)
    
    if success:
        return api_response({'name': name}, '删除成功')
    else:
        return api_response(None, '删除失败', 400)


@api_bp.route('/filter/presets/<name>/apply', methods=['POST'])
@handle_errors
def apply_filter_preset(name: str):
    """使用预设执行筛选"""
    service = get_service('filter')
    result = service.filter_with_preset(name)
    
    return api_response({
        'preset': name,
        'count': len(result),
        'coins': result
    })


# ==================== 报警 API ====================

@api_bp.route('/alerts/rules', methods=['GET'])
@handle_errors
def get_alert_rules():
    """获取报警规则列表"""
    service = get_service('alert')
    
    symbol = request.args.get('symbol')
    enabled = request.args.get('enabled')
    
    # 可选验证 symbol
    if symbol:
        symbol = validate_symbol(symbol)
    
    if enabled is not None:
        enabled = enabled.lower() == 'true'
    
    rules = service.get_rules(symbol=symbol, enabled=enabled)
    return api_response(rules)


@api_bp.route('/alerts/rules', methods=['POST'])
@handle_errors
def create_alert_rule():
    """创建报警规则"""
    data = request.get_json()
    
    if not data:
        return api_response(None, '请求体不能为空', 400)
    
    # 使用综合验证函数
    validated_data = validate_alert_conditions(data)
    
    service = get_service('alert')
    rule_id = service.create_rule(
        symbol=validated_data['symbol'],
        condition_type=validated_data['condition_type'],
        threshold=validated_data['threshold'],
        direction=validated_data.get('direction', 'above'),
        name=validated_data.get('name'),
        cooldown_minutes=validated_data.get('cooldown_minutes', 60),
        enabled=validated_data.get('enabled', True)
    )
    
    if rule_id:
        return api_response({'rule_id': rule_id}, '创建成功')
    else:
        return api_response(None, '创建失败', 500)


@api_bp.route('/alerts/rules/<int:rule_id>', methods=['PUT'])
@handle_errors
def update_alert_rule(rule_id: int):
    """更新报警规则"""
    data = request.get_json() or {}
    
    # 验证 rule_id
    if rule_id <= 0:
        return api_response(None, 'rule_id必须是正整数', 400)
    
    # 可选字段验证
    if 'symbol' in data:
        data['symbol'] = validate_symbol(data['symbol'])
    if 'condition_type' in data:
        data['condition_type'] = validate_enum(data['condition_type'], VALID_ALERT_CONDITION_TYPES, 'condition_type')
    if 'direction' in data:
        data['direction'] = validate_enum(data['direction'], VALID_ALERT_DIRECTIONS, 'direction')
    if 'threshold' in data:
        data['threshold'] = validate_float(data['threshold'], 'threshold')
    if 'cooldown_minutes' in data:
        data['cooldown_minutes'] = validate_positive_int(data['cooldown_minutes'], 'cooldown_minutes', max_value=10080)
    if 'name' in data and data['name']:
        data['name'] = validate_preset_name(data['name'], 'name')
    
    service = get_service('alert')
    success = service.update_rule(rule_id, **data)
    
    if success:
        return api_response({'rule_id': rule_id}, '更新成功')
    else:
        return api_response(None, '更新失败', 400)


@api_bp.route('/alerts/rules/<int:rule_id>', methods=['DELETE'])
@handle_errors
def delete_alert_rule(rule_id: int):
    """删除报警规则"""
    service = get_service('alert')
    success = service.delete_rule(rule_id)
    
    if success:
        return api_response({'rule_id': rule_id}, '删除成功')
    else:
        return api_response(None, '删除失败', 400)


@api_bp.route('/alerts/history', methods=['GET'])
@handle_errors
def get_alert_history():
    """获取报警历史"""
    service = get_service('alert')
    
    symbol = request.args.get('symbol')
    limit = request.args.get('limit', 100, type=int)
    
    history = service.get_alert_history(symbol=symbol, limit=limit)
    return api_response(history)


@api_bp.route('/alerts/check', methods=['POST'])
@handle_errors
def check_alerts():
    """手动触发报警检查"""
    data = request.get_json() or {}
    market_data = data.get('market_data', {})
    
    service = get_service('alert')
    triggered = service.check_alerts(market_data)
    
    return api_response({
        'triggered_count': len(triggered),
        'alerts': triggered
    })


# ==================== 合约数据 API ====================

@api_bp.route('/futures/<symbol>', methods=['GET'])
@handle_errors
def get_futures_data(symbol: str):
    """获取合约数据"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('futures')
    data = service.get_futures_data(symbol)
    
    if data:
        return api_response(data)
    else:
        return api_response(None, '获取数据失败', 404)


@api_bp.route('/futures/<symbol>/funding-rate', methods=['GET'])
@handle_errors
def get_funding_rate(symbol: str):
    """获取资金费率"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('futures')
    data = service.get_funding_rate(symbol)
    return api_response(data)


@api_bp.route('/futures/<symbol>/open-interest', methods=['GET'])
@handle_errors
def get_open_interest(symbol: str):
    """获取持仓量"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('futures')
    data = service.get_open_interest(symbol)
    return api_response(data)


@api_bp.route('/futures/<symbol>/long-short-ratio', methods=['GET'])
@handle_errors
def get_long_short_ratio(symbol: str):
    """获取多空比"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('futures')
    data = service.get_long_short_ratio(symbol)
    return api_response(data)


@api_bp.route('/futures/<symbol>/suggestion', methods=['GET'])
@handle_errors
def get_trade_suggestion(symbol: str):
    """获取交易建议"""
    # 输入验证
    symbol = validate_symbol(symbol)
    
    service = get_service('futures')
    suggestion = service.generate_trade_suggestion(symbol)
    return api_response(suggestion)


@api_bp.route('/futures/filter', methods=['POST'])
@handle_errors
def filter_futures():
    """合约筛选"""
    data = request.get_json() or {}
    conditions = data.get('conditions', {})
    
    service = get_service('futures')
    result = service.filter_futures_coins(conditions)
    
    return api_response({
        'count': len(result),
        'coins': result
    })


@api_bp.route('/futures/abnormal-funding', methods=['GET'])
@handle_errors
def get_abnormal_funding():
    """获取资金费率异常的合约"""
    limit = request.args.get('limit', 20, type=int)
    
    service = get_service('futures')
    result = service.get_abnormal_funding_rates(limit=limit)
    
    return api_response(result)


@api_bp.route('/futures/symbols', methods=['GET'])
@handle_errors
def get_futures_symbols():
    """获取所有合约交易对"""
    service = get_service('futures')
    symbols = service.get_all_futures_symbols()
    return api_response(symbols)


# ==================== 大盘数据 API ====================

@api_bp.route('/market/overview', methods=['GET'])
@handle_errors
def get_market_overview():
    """获取大盘概览"""
    service = get_service('market_overview')
    overview = service.get_overview()
    return api_response(overview)


@api_bp.route('/market/btc', methods=['GET'])
@handle_errors
def get_btc_status():
    """获取BTC状态"""
    service = get_service('market_overview')
    status = service.get_btc_status()
    return api_response(status)


@api_bp.route('/market/eth', methods=['GET'])
@handle_errors
def get_eth_status():
    """获取ETH状态"""
    service = get_service('market_overview')
    status = service.get_eth_status()
    return api_response(status)


@api_bp.route('/market/sentiment', methods=['GET'])
@handle_errors
def get_market_sentiment():
    """获取市场情绪"""
    service = get_service('market_overview')
    sentiment = service.get_market_sentiment()
    return api_response(sentiment)


@api_bp.route('/market/stats', methods=['GET'])
@handle_errors
def get_market_stats():
    """获取市场统计"""
    service = get_service('market_overview')
    stats = service.get_market_stats()
    return api_response(stats)


@api_bp.route('/market/futures-stats', methods=['GET'])
@handle_errors
def get_futures_market_stats():
    """获取合约市场统计"""
    service = get_service('market_overview')
    stats = service.get_futures_market_stats()
    return api_response(stats)


@api_bp.route('/market/volatility', methods=['GET'])
@handle_errors
def check_market_volatility():
    """检查大盘波动"""
    service = get_service('market_overview')
    volatility = service.check_market_volatility()
    return api_response(volatility)


@api_bp.route('/market/heatmap', methods=['GET'])
@handle_errors
def get_market_heatmap():
    """获取市场热力图数据"""
    service = get_service('market_overview')
    heatmap = service.get_market_heatmap_data()
    return api_response(heatmap)


# ==================== 数据导出 API ====================

@api_bp.route('/export/ranking', methods=['GET'])
@handle_errors
def export_ranking():
    """导出排行榜"""
    format_type = request.args.get('format', 'csv')
    
    # 验证导出格式
    format_type = validate_enum(format_type, VALID_EXPORT_FORMATS, 'format')
    
    # 获取排行榜数据（这里需要从实际数据源获取）
    # TODO: 集成实际排行榜数据
    data = []  # 占位符
    
    service = get_service('export')
    
    # 验证请求
    validation = service.validate_export_request(data, format_type)
    if not validation['valid']:
        return api_response(None, '; '.join(validation['errors']), 400)
    
    # 导出数据
    exported = service.export_ranking(data, format_type)
    
    # 设置响应
    content_type = 'text/csv' if format_type == 'csv' else 'application/json'
    filename = service.get_export_filename('ranking', format_type)
    
    return Response(
        exported,
        mimetype=content_type,
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@api_bp.route('/export/alerts', methods=['GET'])
@handle_errors
def export_alerts():
    """导出报警历史"""
    format_type = request.args.get('format', 'csv')
    
    # 获取报警历史数据
    alert_service = get_service('alert')
    data = alert_service.get_alert_history(limit=1000)
    
    service = get_service('export')
    
    # 验证请求
    validation = service.validate_export_request(data, format_type)
    if not validation['valid']:
        return api_response(None, '; '.join(validation['errors']), 400)
    
    # 导出数据
    exported = service.export_alerts(data, format_type)
    
    # 设置响应
    content_type = 'text/csv' if format_type == 'csv' else 'application/json'
    filename = service.get_export_filename('alerts', format_type)
    
    return Response(
        exported,
        mimetype=content_type,
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@api_bp.route('/export/watchlist', methods=['GET'])
@handle_errors
def export_watchlist():
    """导出自选列表"""
    format_type = request.args.get('format', 'csv')
    
    # 获取自选列表数据
    watchlist_service = get_service('watchlist')
    data = watchlist_service.get_watchlist_with_data()
    
    service = get_service('export')
    
    # 验证请求
    validation = service.validate_export_request(data, format_type)
    if not validation['valid']:
        return api_response(None, '; '.join(validation['errors']), 400)
    
    # 导出数据
    exported = service.export_watchlist(data, format_type)
    
    # 设置响应
    content_type = 'text/csv' if format_type == 'csv' else 'application/json'
    filename = service.get_export_filename('watchlist', format_type)
    
    return Response(
        exported,
        mimetype=content_type,
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@api_bp.route('/export/futures', methods=['GET'])
@handle_errors
def export_futures():
    """导出合约数据"""
    format_type = request.args.get('format', 'csv')
    
    # 获取合约数据
    futures_service = get_service('futures')
    tickers = futures_service.get_futures_ticker_24h()
    
    service = get_service('export')
    
    # 导出数据
    exported = service.export_futures_data(tickers, format_type)
    
    # 设置响应
    content_type = 'text/csv' if format_type == 'csv' else 'application/json'
    filename = service.get_export_filename('futures', format_type)
    
    return Response(
        exported,
        mimetype=content_type,
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@api_bp.route('/export/market-overview', methods=['GET'])
@handle_errors
def export_market_overview():
    """导出大盘概览"""
    format_type = request.args.get('format', 'json')
    
    # 获取大盘数据
    overview_service = get_service('market_overview')
    data = overview_service.get_overview()
    
    service = get_service('export')
    
    # 导出数据
    exported = service.export_market_overview(data, format_type)
    
    # 设置响应
    content_type = 'text/csv' if format_type == 'csv' else 'application/json'
    filename = service.get_export_filename('market_overview', format_type)
    
    return Response(
        exported,
        mimetype=content_type,
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


# ==================== 健康检查 ====================

@api_bp.route('/health', methods=['GET'])
def health_check():
    """健康检查"""
    return api_response({
        'status': 'healthy',
        'services': {
            'watchlist': 'available',
            'filter': 'available',
            'alert': 'available',
            'futures': 'available',
            'market_overview': 'available',
            'export': 'available'
        }
    })


# 创建Flask应用的工厂函数
def create_app():
    """创建Flask应用"""
    app = Flask(__name__)
    app.register_blueprint(api_bp)
    return app


# 如果直接运行此文件
if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, host='0.0.0.0', port=5001)
