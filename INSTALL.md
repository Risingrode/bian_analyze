# 安装指南

## 系统要求

- **操作系统**: Linux / macOS / Windows
- **Python版本**: 3.8 或更高
- **内存**: 至少 2GB RAM
- **磁盘空间**: 至少 1GB

## 详细安装步骤

### 1. 安装Python依赖

#### Ubuntu/Debian
```bash
# 更新系统
sudo apt update && sudo apt upgrade -y

# 安装Python和pip
sudo apt install python3 python3-pip python3-venv -y

# 安装TA-Lib依赖
sudo apt install build-essential wget -y

# 下载并安装TA-Lib
cd /tmp
wget http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz
tar -xzf ta-lib-0.4.0-src.tar.gz
cd ta-lib/
./configure --prefix=/usr
make
sudo make install
cd ~
```

#### CentOS/RHEL
```bash
sudo yum install python3 python3-pip python3-devel gcc -y
sudo yum install ta-lib -y
```

#### macOS
```bash
# 安装Homebrew (如果未安装)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 安装依赖
brew install python3
brew install ta-lib
```

#### Windows
```powershell
# 1. 从 python.org 下载并安装 Python 3.8+
# 2. 下载TA-Lib预编译包:
#    https://github.com/mrjbq7/ta-lib#windows
# 3. 安装TA-Lib: pip install TA_Lib-0.4.XX-cpXX-cpXX-win_amd64.whl
```

### 2. 安装Redis (可选但推荐)

#### Ubuntu/Debian
```bash
sudo apt install redis-server -y
sudo systemctl start redis
sudo systemctl enable redis
```

#### macOS
```bash
brew install redis
brew services start redis
```

#### Windows
下载 Redis for Windows: https://github.com/microsoftarchive/redis/releases

### 3. 克隆项目并安装

```bash
# 克隆项目
git clone https://github.com/yourusername/bian_analyze.git
cd bian_analyze

# 创建虚拟环境
python3 -m venv venv

# 激活虚拟环境
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 升级pip
pip install --upgrade pip

# 安装依赖
pip install -r requirements.txt
```

### 4. 配置系统

#### 获取币安API密钥

1. 登录 [币安官网](https://www.binance.com)
2. 进入 **API管理** 页面
3. 创建新的API密钥
4. **重要**: 只启用"读取"权限，不要启用交易权限
5. 保存API Key和Secret Key

#### 配置Telegram Bot (可选)

1. 在Telegram中搜索 `@BotFather`
2. 发送 `/newbot` 创建新机器人
3. 按照提示设置机器人名称
4. 保存返回的Bot Token
5. 获取Chat ID:
   - 搜索 `@userinfobot`
   - 发送任意消息获取你的Chat ID

#### 编辑配置文件

```bash
# 复制配置模板
cp config/config.yaml.template config/config.yaml

# 编辑配置文件
vim config/config.yaml
# 或使用其他编辑器
nano config/config.yaml
```

填写以下必要信息：
```yaml
binance:
  api_key: "你的API密钥"
  api_secret: "你的API密钥"

telegram:
  enabled: true  # 如果不需要Telegram报警，设为false
  bot_token: "你的Bot Token"
  chat_ids:
    - "你的Chat ID"
```

### 5. 验证安装

```bash
# 测试导入
python -c "import binance, pandas, ta, redis, telegram; print('所有依赖安装成功!')"

# 测试TA-Lib
python -c "import talib; print('TA-Lib版本:', talib.__version__)"

# 测试Redis连接
python -c "import redis; r=redis.Redis(); r.ping(); print('Redis连接成功!')"
```

### 6. 首次运行

```bash
# 运行测试
./run.sh

# 或直接运行
python src/main.py --mode analyze
```

## 常见问题解决

### TA-Lib安装失败

**问题**: `error: command 'gcc' failed`

**解决方案**:
```bash
# Ubuntu/Debian
sudo apt install build-essential python3-dev

# CentOS/RHEL
sudo yum install gcc python3-devel
```

### Redis连接失败

**问题**: `ConnectionError: Error connecting to Redis`

**解决方案**:
```bash
# 检查Redis状态
sudo systemctl status redis

# 启动Redis
sudo systemctl start redis

# 或在配置中禁用Redis
# 系统会自动降级，不影响核心功能
```

### 币安API限流

**问题**: `429 Too Many Requests`

**解决方案**:
- 增加 `update_interval` 配置
- 减少监控的币种数量
- 使用WebSocket而不是频繁的REST API调用

### Telegram通知失败

**问题**: `Unauthorized`

**解决方案**:
- 检查Bot Token是否正确
- 确保先向Bot发送 `/start` 消息
- 验证Chat ID是否正确

## 性能优化建议

### 1. 启用Redis缓存
```bash
sudo apt install redis-server
sudo systemctl enable redis
```

### 2. 使用SSD存储
将数据目录放在SSD上以提高读写速度

### 3. 调整监控参数
```yaml
monitoring:
  update_interval: 120  # 增加更新间隔
  symbols: ["BTCUSDT", "ETHUSDT"]  # 减少监控币种
```

### 4. 系统资源监控
```bash
# 监控CPU和内存使用
htop

# 监控Python进程
ps aux | grep python
```

## 更新系统

```bash
# 进入项目目录
cd bian_analyze

# 拉取最新代码
git pull

# 激活虚拟环境
source venv/bin/activate

# 更新依赖
pip install -r requirements.txt --upgrade

# 重启服务
./run.sh
```

## 卸载

```bash
# 停止所有运行的进程
pkill -f "python.*main.py"

# 删除虚拟环境
rm -rf venv/

# 删除数据（可选）
rm -rf data/ logs/

# 删除项目目录
cd ..
rm -rf bian_analyze/
```

## 技术支持

如遇到安装问题，请：

1. 查看日志文件: `logs/binance_analyzer.log`
2. 提交Issue并附上错误信息
3. 加入讨论群组获取帮助

---

✅ 安装完成后，请阅读 [README.md](README.md) 了解使用方法

