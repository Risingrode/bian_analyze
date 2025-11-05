"""
邮件通知器（QQ邮箱）

配置示例：

email:
  enabled: true
  smtp_server: smtp.qq.com
  smtp_port: 465
  use_ssl: true
  username: "your@qq.com"
  password: "your_qq_mail_auth_code"  # QQ邮箱授权码
  from_addr: "your@qq.com"
  to_addrs: ["notify@qq.com"]
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr
from typing import Dict, List
import logging
from datetime import datetime


class EmailNotifier:
    def __init__(self,
                 smtp_server: str,
                 smtp_port: int,
                 use_ssl: bool,
                 username: str,
                 password: str,
                 from_addr: str,
                 to_addrs: List[str]):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.use_ssl = use_ssl
        self.username = username
        self.password = password
        self.from_addr = from_addr
        self.to_addrs = to_addrs
        self.logger = logging.getLogger(__name__)

    async def send(self, alert: Dict):
        try:
            subject = self._format_subject(alert)
            html_body = self._format_html(alert)

            msg = MIMEMultipart("alternative")
            msg["From"] = formataddr(("Binance Analyzer", self.from_addr))
            msg["To"] = ", ".join(self.to_addrs)
            msg["Subject"] = subject
            msg.attach(MIMEText(html_body, "html", "utf-8"))

            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=15)
            else:
                server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=15)
                server.starttls()
            try:
                server.login(self.username, self.password)
                server.sendmail(self.from_addr, self.to_addrs, msg.as_string())
                self.logger.info("已发送邮件报警")
            finally:
                server.quit()
        except Exception as e:
            self.logger.error(f"发送邮件失败: {e}")

    def _format_subject(self, alert: Dict) -> str:
        symbol = alert.get("symbol", "?")
        alert_type = alert.get("type", "Alert")
        return f"[{symbol}] {alert_type}"

    def _format_html(self, alert: Dict) -> str:
        symbol = alert.get('symbol', 'Unknown')
        alert_type = alert.get('type', 'Unknown')
        message = alert.get('message', '')
        timestamp = alert.get('timestamp', datetime.now())
        data = alert.get('data', {})

        rows = ""
        for k, v in data.items():
            if isinstance(v, float):
                rows += (
                    "<tr><td style='padding:4px 8px;color:#666'>" + k +
                    "</td><td style='padding:4px 8px'>" + f"{v:.6f}" + "</td></tr>"
                )
            else:
                rows += (
                    "<tr><td style='padding:4px 8px;color:#666'>" + k +
                    "</td><td style='padding:4px 8px'>" + str(v) + "</td></tr>"
                )

        table_html = f"<table style='border-collapse:collapse;'>{rows}</table>" if rows else ""
        html = (
            f"<div style=\"font-family:Arial,Helvetica,sans-serif;\">"
            f"  <h3 style=\"margin:0 0 8px;\">{alert_type}</h3>"
            f"  <div style=\"color:#333;margin-bottom:8px;\">"
            f"    <b>币种:</b> {symbol} &nbsp;&nbsp; <b>时间:</b> {timestamp.strftime('%Y-%m-%d %H:%M:%S')}"
            f"  </div>"
            f"  <div style=\"margin:10px 0;\">{message}</div>"
            f"  {table_html}"
            f"  <div style=\"margin-top:12px;color:#888;font-size:12px;\">* 投资有风险，本邮件仅供参考</div>"
            f"  <div style=\"margin-top:4px;color:#aaa;font-size:11px;\">Binance Analyzer</div>"
            f"  <hr style=\"border:none;border-top:1px solid #eee;margin:12px 0;\"/>"
            f"  <div style=\"color:#aaa;font-size:11px;\">此邮件由系统自动发送</div>"
            f"</div>"
        )
        return html

