# 项目文件清单

本文档列出了币安行情分析系统的所有文件及其用途。

## 📁 目录结构

```
bian_analyze/
├── 📄 文档文件 (7个)
├── 📂 源代码 (7个Python文件)
├── 📂 配置文件 (2个)
├── 🔧 工具脚本 (2个)
├── 📁 数据目录 (4个)
└── 🔒 Git配置 (1个)
```

---

## 📄 文档文件

| 文件名 | 大小 | 描述 |
|--------|------|------|
| `README.md` | ~7KB | 项目主文档，包含功能介绍和使用说明 |
| `INSTALL.md` | ~5KB | 详细的安装指南和环境配置说明 |
| `QUICKSTART.md` | ~4KB | 5分钟快速上手指南 |
| `EXAMPLES.md` | ~11KB | 20+个实用代码示例 |
| `PROJECT_SUMMARY.md` | ~9KB | 项目技术总结和架构说明 |
| `FILES.md` | ~3KB | 本文件，项目文件清单 |
| `LICENSE` | ~2KB | MIT许可证和免责声明 |

**总计**: 7个文档文件，约41KB

---

## 📂 源代码文件

### src/ 目录

| 文件名 | 行数 | 描述 | 主要功能 |
|--------|------|------|----------|
| `__init__.py` | ~20 | 包初始化文件 | 导出主要类 |
| `binance_client.py` | ~300 | 币安数据采集客户端 | REST API、WebSocket、数据缓存 |
| `technical_analyzer.py` | ~400 | 技术指标分析器 | MA/RSI/MACD/布林带/KDJ等指标 |
| `alert_system.py` | ~350 | 智能报警系统 | 规则引擎、Telegram通知 |
| `visualizer.py` | ~350 | 数据可视化模块 | K线图、指标图、热力图 |
| `dashboard.py` | ~400 | Web仪表盘 | Dash界面、实时更新 |
| `main.py` | ~300 | 主程序入口 | 模块整合、命令行接口 |

**总计**: 7个Python文件，约2120行代码

### 核心功能模块

```python
# 数据流向
┌─────────────────┐
│ binance_client  │ ──► 获取数据
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│technical_analyzer│ ──► 技术分析
└────────┬────────┘
         │
         ├──► ┌──────────┐
         │    │visualizer│ ──► 可视化
         │    └──────────┘
         │
         ├──► ┌──────────┐
         │    │dashboard │ ──► Web界面
         │    └──────────┘
         │
         └──► ┌──────────┐
              │alert_sys │ ──► 报警通知
              └──────────┘
```

---

## 📂 配置文件

### config/ 目录

| 文件名 | 用途 |
|--------|------|
| `config.yaml` | 主配置文件（需要用户填写） |
| `config.yaml.template` | 配置文件模板（参考） |

### 配置项说明

```yaml
配置文件包含:
├── binance         # 币安API配置
├── redis           # Redis缓存配置
├── mongodb         # MongoDB存储配置（可选）
├── telegram        # Telegram报警配置
├── monitoring      # 监控参数
├── indicators      # 技术指标参数
├── alerts          # 报警规则
├── storage         # 数据存储配置
├── dashboard       # Web仪表盘配置
└── logging         # 日志配置
```

---

## 🔧 工具脚本

| 文件名 | 类型 | 用途 |
|--------|------|------|
| `run.sh` | Bash脚本 | 快速启动脚本，交互式选择运行模式 |
| `check_setup.py` | Python脚本 | 环境检查工具，验证依赖和配置 |

### run.sh 功能

```bash
提供4种运行模式:
1. Web仪表盘
2. 实时监控
3. 一次性分析
4. 生成报告
```

### check_setup.py 检查项

```
✓ Python版本
✓ 依赖包安装
✓ 项目结构完整性
✓ 配置文件正确性
✓ Redis连接
✓ 文件权限
```

---

## 📁 数据目录

| 目录名 | 用途 | 自动创建 |
|--------|------|----------|
| `data/` | 存储生成的报告、导出的数据 | ✅ |
| `logs/` | 存储系统日志文件 | ✅ |
| `static/` | 静态资源文件（CSS、JS等） | ✅ |
| `templates/` | HTML模板文件 | ✅ |

### 数据文件示例

```
data/
├── BTCUSDT_report_20241104.png    # 分析报告
├── ETHUSDT_report_20241104.png    # 分析报告
└── market_data.csv                # 导出数据

logs/
├── binance_analyzer.log           # 主日志
├── binance_analyzer.log.1         # 轮转日志
└── binance_analyzer.log.2         # 轮转日志
```

---

## 🔒 其他文件

| 文件名 | 用途 |
|--------|------|
| `.gitignore` | Git忽略规则，防止敏感信息上传 |
| `requirements.txt` | Python依赖包列表 |

### requirements.txt 包含

```
核心依赖:
- python-binance     # 币安API客户端
- pandas             # 数据处理
- ta / TA-Lib        # 技术指标
- dash / plotly      # Web界面
- redis              # 缓存
- python-telegram-bot # 通知

总计: 20+ 个依赖包
```

---

## 📊 代码统计

### 文件数量统计

| 类型 | 数量 |
|------|------|
| Python源文件 | 7 |
| 配置文件 | 2 |
| 文档文件 | 7 |
| 脚本文件 | 2 |
| 目录 | 6 |
| **总计** | **24** |

### 代码行数统计

| 文件 | 代码行数 |
|------|----------|
| binance_client.py | ~300 |
| technical_analyzer.py | ~400 |
| alert_system.py | ~350 |
| visualizer.py | ~350 |
| dashboard.py | ~400 |
| main.py | ~300 |
| __init__.py | ~20 |
| **总计** | **~2120** |

### 文档字数统计

| 文件 | 字数 |
|------|------|
| README.md | ~3000 |
| INSTALL.md | ~2000 |
| EXAMPLES.md | ~4000 |
| PROJECT_SUMMARY.md | ~3500 |
| QUICKSTART.md | ~1500 |
| **总计** | **~14000** |

---

## 🎯 文件重要性等级

### ⭐⭐⭐ 核心文件（必需）

- `src/main.py` - 程序入口
- `src/binance_client.py` - 数据采集
- `src/technical_analyzer.py` - 技术分析
- `config/config.yaml` - 配置文件
- `requirements.txt` - 依赖列表

### ⭐⭐ 重要文件（推荐）

- `src/alert_system.py` - 报警功能
- `src/dashboard.py` - Web界面
- `src/visualizer.py` - 可视化
- `README.md` - 使用文档
- `run.sh` - 启动脚本

### ⭐ 辅助文件（可选）

- `INSTALL.md` - 安装指南
- `EXAMPLES.md` - 使用示例
- `QUICKSTART.md` - 快速开始
- `check_setup.py` - 环境检查
- `PROJECT_SUMMARY.md` - 技术总结

---

## 📦 完整项目包内容

下载或克隆项目后，你应该得到:

```
✓ 7个Python源代码文件
✓ 2个配置文件
✓ 7个文档文件
✓ 2个脚本工具
✓ 6个数据目录
✓ 1个依赖列表

总计: 约2100行代码 + 14000字文档
```

---

## 🔍 查找文件

### 按功能查找

```bash
# 数据采集相关
src/binance_client.py

# 技术分析相关
src/technical_analyzer.py

# 报警相关
src/alert_system.py

# 可视化相关
src/visualizer.py
src/dashboard.py

# 配置相关
config/config.yaml
```

### 按文档类型查找

```bash
# 快速开始
QUICKSTART.md

# 详细安装
INSTALL.md

# 代码示例
EXAMPLES.md

# 技术架构
PROJECT_SUMMARY.md
```

---

## 📝 文件维护

### 需要用户修改的文件

- ✏️ `config/config.yaml` - 填写API密钥等配置

### 不应修改的文件

- 🔒 `src/*.py` - 核心代码（除非二次开发）
- 🔒 `requirements.txt` - 依赖列表
- 🔒 文档文件

### 系统生成的文件

- 📊 `data/*.png` - 分析报告
- 📝 `logs/*.log` - 系统日志
- 💾 `.dependencies_installed` - 安装标记

---

## ✅ 文件完整性检查

运行检查脚本验证所有文件:

```bash
python check_setup.py
```

或手动检查:

```bash
# 检查源代码文件
ls -la src/

# 检查配置文件
ls -la config/

# 检查文档文件
ls -la *.md

# 统计代码行数
find src -name "*.py" -exec wc -l {} +
```

---

**最后更新**: 2024-11-04  
**项目版本**: 1.0.0  
**文件总数**: 24个

