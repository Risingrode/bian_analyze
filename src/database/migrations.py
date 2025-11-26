"""
数据库迁移脚本

用于创建和更新数据库表结构
"""

from sqlalchemy import text
from models.base import get_engine, Base
from models import WatchlistItem, FilterPreset, AlertRule, AlertHistory


def create_watchlist_table(engine):
    """创建自选列表表"""
    WatchlistItem.__table__.create(engine, checkfirst=True)
    print("✓ watchlist 表创建成功")


def create_filter_presets_table(engine):
    """创建筛选预设表"""
    FilterPreset.__table__.create(engine, checkfirst=True)
    print("✓ filter_presets 表创建成功")


def create_alert_rules_table(engine):
    """创建报警规则表"""
    AlertRule.__table__.create(engine, checkfirst=True)
    print("✓ alert_rules 表创建成功")


def create_alert_history_table(engine):
    """创建报警历史表"""
    AlertHistory.__table__.create(engine, checkfirst=True)
    print("✓ alert_history 表创建成功")


def run_migrations():
    """运行所有迁移"""
    print("开始数据库迁移...")
    engine = get_engine()
    
    # 创建新表
    create_watchlist_table(engine)
    create_filter_presets_table(engine)
    create_alert_rules_table(engine)
    create_alert_history_table(engine)
    
    print("\n数据库迁移完成!")


def init_all_tables():
    """初始化所有表（包括新表）"""
    print("初始化所有数据库表...")
    engine = get_engine()
    Base.metadata.create_all(engine)
    print("所有表初始化完成!")


if __name__ == '__main__':
    run_migrations()
