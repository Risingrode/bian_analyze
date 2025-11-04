# 🔧 快速问题修复指南

## 问题1: ModuleNotFoundError: No module named 'yaml'

### 症状
运行程序时出现：
```
ModuleNotFoundError: No module named 'yaml'
```

### 解决方案

**方法1：使用python3 -m pip（推荐）**
```bash
# 确保安装到正确的Python环境
python3 -m pip install PyYAML

# 或重新安装所有依赖
python3 -m pip install -r requirements.txt
```

**方法2：清除缓存并重新安装**
```bash
# 清除依赖安装标记
rm -f .dependencies_installed

# 重新运行安装
python3 -m pip install -r requirements.txt
```

**方法3：使用测试脚本验证**
```bash
# 运行测试脚本检查所有依赖
python3 test_run.py
```

**方法4：使用修复脚本**
```bash
# 运行依赖检查脚本
python3 check_dependencies.py
```

### 验证
```bash
# 快速验证
python3 -c "import yaml; print('✅ yaml模块可用')"

# 完整测试
python3 test_run.py
```

### 为什么会出现这个问题？
- `pip` 和 `python3` 可能指向不同的环境
- 使用 `python3 -m pip` 确保安装到正确的Python环境
- 建议始终使用 `python3 -m pip` 而不是直接使用 `pip`

---

## 问题2: TA-Lib 安装失败

### 症状
```
fatal error: ta-lib/ta_defs.h: No such file or directory
ERROR: Failed building wheel for TA-Lib
```

### 解决方案

**方法1：跳过TA-Lib（推荐）**
- TA-Lib已从requirements.txt中移除
- 系统会自动使用`ta`库（功能相同）
- 直接运行：`pip install -r requirements.txt`

**方法2：安装TA-Lib系统库**
```bash
# 使用提供的脚本
./install_ta_lib.sh

# 然后安装Python包
pip install TA-Lib
```

详细说明：查看 `FIX_TA_LIB.md`

---

## 问题3: 其他模块缺失

### 快速检查
```bash
# 运行依赖检查脚本
python3 check_dependencies.py
```

### 快速修复
```bash
# 安装所有依赖
pip install -r requirements.txt

# 或单独安装缺失的模块
pip install <模块名>
```

---

## 通用故障排除步骤

### 1. 检查Python版本
```bash
python3 --version  # 需要 Python 3.8+
```

### 2. 检查依赖
```bash
python3 check_dependencies.py
```

### 3. 重新安装依赖
```bash
pip install --upgrade -r requirements.txt
```

### 4. 清理并重新安装
```bash
# 删除安装标记
rm -f .dependencies_installed

# 重新运行安装脚本
./run.sh
```

---

## 验证系统可用性

运行以下命令验证系统是否正常工作：

```bash
# 1. 检查依赖
python3 check_dependencies.py

# 2. 测试导入
python3 -c "
import yaml, pandas, numpy, ta
from binance.client import Client
print('✅ 所有核心模块可用')
"

# 3. 测试智能分析器
python3 src/smart_analyzer.py --mode scan
```

---

## 常见错误和解决方案

| 错误 | 原因 | 解决方案 |
|------|------|----------|
| `No module named 'yaml'` | PyYAML未安装 | `pip install PyYAML` |
| `No module named 'binance'` | python-binance未安装 | `pip install python-binance` |
| `TA-Lib build failed` | 缺少系统库 | 使用`ta`库或安装系统库 |
| `Permission denied` | 权限问题 | 使用`pip install --user`或sudo |
| `pip not found` | pip未安装 | `python3 -m ensurepip --upgrade` |

---

## 获取帮助

如果以上方法都无法解决问题：

1. **查看详细文档**
   - `INSTALL.md` - 完整安装指南
   - `FIX_TA_LIB.md` - TA-Lib问题修复
   - `README.md` - 项目说明

2. **运行诊断**
   ```bash
   python3 check_dependencies.py
   python3 check_setup.py
   ```

3. **提交Issue**
   - 附上错误信息
   - 附上`check_dependencies.py`的输出
   - 说明你的操作系统和Python版本

---

**现在应该可以正常运行了！** ✅

```bash
# 快速测试
python3 src/smart_analyzer.py --mode scan
```

