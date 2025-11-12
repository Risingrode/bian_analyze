"""
智能分析主程序
整合市场监控、机会发现、报警等功能
专注于发现投资机会和盈利信号
"""

import asyncio
import logging
from datetime import datetime
from typing import Dict, List

from config_manager import ConfigManagerError, get_config_manager

from market_monitor import MultiMarketMonitor
from opportunity_finder import OpportunityFinder
from opportunity_alerter import OpportunityAlerter
from binance_client import BinanceDataCollector
from storage.db import MarketDB


class SmartAnalyzer:
    """智能分析系统 - 专注投资机会"""
    
    def __init__(self, config_path: str = 'config/config.yaml'):
        self.config_manager = get_config_manager(config_path)
        try:
            self.config = self.config_manager.get_config()
        except ConfigManagerError as exc:
            raise RuntimeError(f"无法加载配置文件 {config_path}: {exc}") from exc
        
        # 设置日志
        self.logger = logging.getLogger(__name__)
        
        # 初始化各模块
        api_key = self.config['binance']['api_key']
        api_secret = self.config['binance']['api_secret']
        
        self.market_monitor = MultiMarketMonitor(api_key, api_secret)
        # 数据库
        db_cfg = self.config.get('database', {})
        self.db = None
        if db_cfg.get('enabled', True) and db_cfg.get('engine', 'sqlite') == 'sqlite':
            try:
                self.db = MarketDB(db_cfg.get('path', 'data/market.db'))
            except Exception:
                self.db = None
        self.data_collector = BinanceDataCollector(api_key, api_secret, db=self.db)
        self.opportunity_finder = OpportunityFinder()
        
        # 初始化报警器（邮件）
        email_cfg = self.config.get('email', {})
        if email_cfg.get('enabled'):
            try:
                from src.notifiers.email_notifier import EmailNotifier
            except Exception:
                from notifiers.email_notifier import EmailNotifier
            email_notifier = EmailNotifier(
                smtp_server=email_cfg.get('smtp_server', 'smtp.qq.com'),
                smtp_port=int(email_cfg.get('smtp_port', 465)),
                use_ssl=bool(email_cfg.get('use_ssl', True)),
                username=email_cfg.get('username'),
                password=email_cfg.get('password'),
                from_addr=email_cfg.get('from_addr', email_cfg.get('username')),
                to_addrs=email_cfg.get('to_addrs', [])
            )
            self.alerter = OpportunityAlerter(email_notifier)
        else:
            self.alerter = None
        
        self.logger.info("智能分析系统初始化完成")
    
    async def analyze_single_symbol(self, symbol: str, 
                                   market_type: str = 'SPOT') -> Dict:
        """
        分析单个币种
        
        Args:
            symbol: 交易对
            market_type: 市场类型 (SPOT/FUTURES)
            
        Returns:
            分析结果
        """
        self.logger.info(f"分析 {symbol} ({market_type})")
        
        try:
            # 获取市场数据
            if market_type == 'SPOT':
                market_data = await self.market_monitor.get_spot_market_data(symbol)
            else:
                market_data = await self.market_monitor.get_futures_market_data(symbol)
            
            if not market_data:
                return {}
            
            # 获取K线数据
            klines = self.data_collector.get_klines(symbol, '1h', 200)
            
            if klines.empty:
                return {}
            
            # 发现投资机会
            opportunity_data = self.opportunity_finder.analyze_opportunity(
                symbol, klines, market_data
            )
            
            # 检查并发送报警
            if self.alerter:
                await self.alerter.check_and_alert(
                    symbol, opportunity_data, market_data
                )
            
            # 合并结果
            result = {
                **market_data,
                **opportunity_data,
                'market_type': market_type
            }
            
            return result
            
        except Exception as e:
            self.logger.error(f"分析{symbol}失败: {e}")
            return {}
    
    async def scan_all_markets(self) -> Dict:
        """
        扫描所有市场，发现投资机会
        
        Returns:
            所有市场的分析结果
        """
        self.logger.info("开始全市场扫描...")
        
        results = {
            'spot': [],
            'futures': [],
            'alpha': [],
            'market_overview': {},
            'top_opportunities': [],
            'timestamp': datetime.now()
        }
        
        # 获取市场概览
        results['market_overview'] = await self.market_monitor.get_market_overview()
        
        # 获取配置
        spot_symbols = self.config['monitoring'].get('spot_symbols', [])
        futures_symbols = self.config['monitoring'].get('futures_symbols', [])
        
        # 并发分析现货
        spot_tasks = [
            self.analyze_single_symbol(symbol, 'SPOT') 
            for symbol in spot_symbols
        ]
        spot_results = await asyncio.gather(*spot_tasks, return_exceptions=True)
        results['spot'] = [r for r in spot_results if isinstance(r, dict) and r]
        
        # 并发分析合约
        futures_tasks = [
            self.analyze_single_symbol(symbol, 'FUTURES') 
            for symbol in futures_symbols
        ]
        futures_results = await asyncio.gather(*futures_tasks, return_exceptions=True)
        results['futures'] = [r for r in futures_results if isinstance(r, dict) and r]
        
        # 发现Alpha机会
        alpha_config = self.config['monitoring'].get('alpha_monitoring', {})
        if alpha_config.get('enabled'):
            alpha_coins = await self.market_monitor.get_alpha_opportunities(
                min_volume=alpha_config.get('min_volume_usdt', 1000000)
            )
            
            # 分析Alpha币种
            alpha_tasks = [
                self.analyze_single_symbol(coin['symbol'], 'SPOT')
                for coin in alpha_coins[:10]  # 只分析前10个
            ]
            alpha_results = await asyncio.gather(*alpha_tasks, return_exceptions=True)
            results['alpha'] = [r for r in alpha_results if isinstance(r, dict) and r]
        
        # 汇总所有机会并排名
        all_opportunities = results['spot'] + results['futures'] + results['alpha']
        top_opportunities = self.opportunity_finder.rank_opportunities(
            all_opportunities, top_n=20
        )
        results['top_opportunities'] = top_opportunities
        
        # 发送市场总结
        if self.alerter and top_opportunities:
            await self.alerter.send_market_summary(
                results['market_overview'],
                top_opportunities
            )
        
        self.logger.info(f"扫描完成，发现{len(top_opportunities)}个投资机会")
        
        return results
    
    async def continuous_monitoring(self):
        """持续监控模式"""
        self.logger.info("启动持续监控模式...")
        
        update_interval = self.config['monitoring'].get('update_interval', 60)
        
        while True:
            try:
                # 扫描所有市场
                results = await self.scan_all_markets()
                
                # 打印摘要
                self._print_summary(results)
                
                # 等待下一次更新
                self.logger.info(f"等待{update_interval}秒后下次扫描...")
                await asyncio.sleep(update_interval)
                
            except KeyboardInterrupt:
                self.logger.info("收到停止信号")
                break
            except Exception as e:
                self.logger.error(f"监控过程出错: {e}")
                await asyncio.sleep(10)
    
    def _print_summary(self, results: Dict):
        """打印分析摘要"""
        print("\n" + "="*80)
        print(f"市场分析摘要 - {results['timestamp'].strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*80)
        
        # 市场概览
        overview = results.get('market_overview', {})
        if overview:
            print(f"\n📊 市场概览:")
            print(f"  BTC价格: ${overview.get('btc_price', 0):,.2f} ({overview.get('btc_change_percent', 0):+.2f}%)")
            print(f"  市场情绪: {overview.get('market_status', '未知')} ({overview.get('market_sentiment', 0)*100:.1f}%)")
            print(f"  上涨/下跌: {overview.get('gainers_count', 0)}/{overview.get('losers_count', 0)}")
        
        # TOP机会
        top_opps = results.get('top_opportunities', [])
        if top_opps:
            print(f"\n🔥 TOP {min(len(top_opps), 10)} 投资机会:")
            for i, opp in enumerate(top_opps[:10], 1):
                symbol = opp.get('symbol', 'Unknown')
                score = opp.get('opportunity_score', 0)
                risk = opp.get('risk_level', '未知')
                price = opp.get('current_price', 0)
                change = opp.get('price_change_percent', 0)
                recommendation = opp.get('recommendation', '')
                
                print(f"\n  {i}. {symbol}")
                print(f"     价格: ${price:,.4f} ({change:+.2f}%)")
                print(f"     评分: {score:.1f}/100  风险: {risk}")
                print(f"     建议: {recommendation}")
        
        # 统计
        print(f"\n📈 分析统计:")
        print(f"  现货: {len(results.get('spot', []))} 个")
        print(f"  合约: {len(results.get('futures', []))} 个")
        print(f"  Alpha: {len(results.get('alpha', []))} 个")
        print(f"  总机会: {len(top_opps)} 个")
        
        print("\n" + "="*80 + "\n")


async def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='智能投资机会分析系统')
    parser.add_argument('--config', default='config/config.yaml', 
                       help='配置文件路径')
    parser.add_argument('--mode', choices=['scan', 'monitor', 'symbol'],
                       default='scan', help='运行模式')
    parser.add_argument('--symbol', help='指定币种（symbol模式）')
    parser.add_argument('--market', choices=['SPOT', 'FUTURES'],
                       default='SPOT', help='市场类型')
    
    args = parser.parse_args()
    
    # 初始化分析器
    analyzer = SmartAnalyzer(args.config)
    
    if args.mode == 'scan':
        # 单次扫描
        results = await analyzer.scan_all_markets()
        analyzer._print_summary(results)
        
    elif args.mode == 'monitor':
        # 持续监控
        await analyzer.continuous_monitoring()
        
    elif args.mode == 'symbol':
        # 分析单个币种
        if not args.symbol:
            print("错误: symbol模式需要指定 --symbol 参数")
            return
        
        result = await analyzer.analyze_single_symbol(args.symbol, args.market)
        
        if result:
            print(f"\n{args.symbol} 分析结果:")
            print(f"价格: ${result.get('current_price', 0):,.4f}")
            print(f"24h涨跌: {result.get('price_change_percent', 0):+.2f}%")
            print(f"机会评分: {result.get('opportunity_score', 0):.1f}/100")
            print(f"风险等级: {result.get('risk_level', '未知')}")
            print(f"建议: {result.get('recommendation', '')}")


if __name__ == "__main__":
    import logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    asyncio.run(main())
