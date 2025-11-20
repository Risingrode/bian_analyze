# /home/azureuser/bian_analyze/src/api/alert_api.py
from flask import Flask, jsonify
import os
import sys

# 添加src目录到路径，以便导入storage.db
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from storage.db import MarketDB
from kline_collector import Config # 导入Config以获取DB_PATH

app = Flask(__name__)

# 初始化数据库
db = MarketDB(Config.DB_PATH, Config)

@app.route('/alerts', methods=['GET'])
def get_alerts():
    alerts = db.query_alerts() # 需要在MarketDB中添加query_alerts方法
    return jsonify(alerts)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
