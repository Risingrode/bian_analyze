"""
LLM 接入管理

支持：
- DeepSeek（OpenAI 兼容）
- Qwen Max（阿里云 DashScope 兼容模式）
- Grok（xAI - OpenAI 兼容）

使用：
  在 config/config.yaml 中配置 llm.*
"""

from typing import Dict, List, Optional
import logging
import os


class LLMManager:
    def __init__(self, config: Dict):
        self.cfg = config.get('llm', {})
        self.enabled = bool(self.cfg.get('enabled', False))
        self.logger = logging.getLogger(__name__)
        self.provider_priority: List[str] = self.cfg.get('provider_priority', ['grok', 'qwen', 'deepseek'])

        # 延迟导入 openai 以避免无依赖报错
        self._openai = None

    def _get_openai(self):
        if self._openai is None:
            try:
                import openai
                self._openai = openai
            except Exception as e:
                self.logger.error(f"openai 库未安装: {e}")
                raise
        return self._openai

    def _build_messages(self, symbol: str, interval: str, analysis: Dict, top_opps: Optional[List[Dict]] = None, overview: Optional[Dict] = None) -> List[Dict]:
        sys_prompt = (
            "你是资深加密交易分析师。基于给定的技术指标、波动、支撑阻力与市场环境，"
            "输出简明中文要点，包含：趋势判断、关键位、风险提示与可操作思路（不构成投资建议）。"
        )
        user_parts = [
            f"标的: {symbol}",
            f"周期: {interval}",
            f"当前价: {analysis.get('current_price')}",
            f"涨跌幅: {analysis.get('price_change_percent'):+.2f}%",
            f"趋势: {analysis.get('trend')}",
            f"RSI: {analysis.get('rsi'):.2f}",
            f"MACD_hist: {analysis.get('macd_hist'):.4f}",
            f"ATR%: {analysis.get('atr_percent'):.2f}%" if analysis.get('atr_percent') is not None else "ATR%: -",
            f"支撑: {analysis.get('support_levels')}",
            f"阻力: {analysis.get('resistance_levels')}",
            f"综合信号: {analysis.get('combined_signal'):+.2f}",
            f"成交量状态: {analysis.get('volume_analysis', {}).get('volume_status')} (ratio={analysis.get('volume_analysis', {}).get('volume_ratio')})",
        ]
        if overview:
            user_parts.append(
                f"市场环境: BTC {overview.get('btc_price',0):.2f} ({overview.get('btc_change_percent',0):+.2f}%), 情绪={overview.get('market_status','-')}/{overview.get('market_sentiment',0)*100:.1f}%"
            )
        if top_opps:
            user_parts.append("Top机会样本(前5): " + ", ".join([f"{o.get('symbol')}:{o.get('opportunity_score',0):.0f}" for o in top_opps[:5]]))

        content = "\n".join(user_parts)
        return [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": content},
        ]

    def summarize(self, symbol: str, interval: str, analysis: Dict, top_opps: Optional[List[Dict]] = None, overview: Optional[Dict] = None) -> str:
        if not self.enabled:
            return "LLM 未启用，请在 config.llm.enabled = true 并配置 API Key。"

        messages = self._build_messages(symbol, interval, analysis, top_opps, overview)
        last_error = None
        for provider in self.provider_priority:
            try:
                if provider.lower().startswith('grok') or provider.lower() == 'grok':
                    reply = self._call_grok(messages)
                elif provider.lower().startswith('qwen') or provider.lower() == 'qwen':
                    reply = self._call_qwen(messages)
                elif provider.lower().startswith('deepseek') or provider.lower() == 'deepseek':
                    reply = self._call_deepseek(messages)
                else:
                    continue
                if reply:
                    return reply
            except Exception as e:
                last_error = e
                self.logger.warning(f"{provider} 调用失败: {e}")
        return f"LLM 调用失败: {last_error}" if last_error else "LLM 无可用提供方"

    def _call_deepseek(self, messages: List[Dict]) -> str:
        oc = self._get_openai()
        cfg = self.cfg.get('deepseek', {})
        api_key = cfg.get('api_key') or os.getenv('DEEPSEEK_API_KEY')
        base_url = cfg.get('base_url', 'https://api.deepseek.com')
        model = cfg.get('model', 'deepseek-chat')
        if not api_key:
            raise RuntimeError('DeepSeek API Key 未配置')
        client = oc.OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(model=model, messages=messages, temperature=0.3)
        return resp.choices[0].message.content.strip()

    def _call_qwen(self, messages: List[Dict]) -> str:
        oc = self._get_openai()
        cfg = self.cfg.get('qwen', {})
        api_key = cfg.get('api_key') or os.getenv('DASHSCOPE_API_KEY') or os.getenv('QWEN_API_KEY')
        base_url = cfg.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
        model = cfg.get('model', 'qwen-max')
        if not api_key:
            raise RuntimeError('Qwen API Key 未配置')
        client = oc.OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(model=model, messages=messages, temperature=0.3)
        return resp.choices[0].message.content.strip()
    
    def _call_grok(self, messages: List[Dict]) -> str:
        """调用xAI的Grok模型"""
        oc = self._get_openai()
        cfg = self.cfg.get('grok', {})
        api_key = cfg.get('api_key') or os.getenv('XAI_API_KEY') or os.getenv('GROK_API_KEY')
        base_url = cfg.get('base_url', 'https://api.x.ai/v1')
        model = cfg.get('model', 'grok-beta')
        if not api_key:
            raise RuntimeError('Grok API Key 未配置')
        client = oc.OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(model=model, messages=messages, temperature=0.3)
        return resp.choices[0].message.content.strip()

