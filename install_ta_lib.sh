#!/bin/bash

# TA-Lib 安装辅助脚本
# 用于安装系统级的ta-lib C库（TA-Lib Python包的前置依赖）

set -e

echo "=========================================="
echo "TA-Lib 系统库安装脚本"
echo "=========================================="
echo ""

# 检测操作系统
if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS=$ID
else
    echo "无法检测操作系统类型"
    exit 1
fi

echo "检测到操作系统: $OS"
echo ""

# 安装依赖
case $OS in
    ubuntu|debian)
        echo "正在安装Ubuntu/Debian依赖..."
        sudo apt-get update
        sudo apt-get install -y wget build-essential
        echo "✅ 依赖安装完成"
        ;;
    centos|rhel|fedora)
        echo "正在安装CentOS/RHEL依赖..."
        sudo yum install -y wget gcc make
        echo "✅ 依赖安装完成"
        ;;
    *)
        echo "⚠️  未识别的操作系统，请手动安装以下依赖："
        echo "   - wget"
        echo "   - build-essential (Ubuntu/Debian) 或 gcc make (CentOS/RHEL)"
        read -p "按Enter继续..."
        ;;
esac

echo ""
echo "正在下载TA-Lib源码..."
cd /tmp
wget http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz

echo ""
echo "正在解压..."
tar -xzf ta-lib-0.4.0-src.tar.gz
cd ta-lib/

echo ""
echo "正在编译和安装..."
./configure --prefix=/usr
make
sudo make install

echo ""
echo "清理临时文件..."
cd ~
rm -rf /tmp/ta-lib*

echo ""
echo "=========================================="
echo "✅ TA-Lib系统库安装完成！"
echo "=========================================="
echo ""
echo "现在可以安装Python TA-Lib包："
echo "  pip install TA-Lib"
echo ""
echo "或者取消注释 requirements.txt 中的 TA-Lib 行，然后："
echo "  pip install -r requirements.txt"
echo ""

