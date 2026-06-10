#!/bin/bash

# 简单的虚拟环境设置脚本
echo "正在设置Python虚拟环境..."

# 删除现有虚拟环境（如果存在）
if [ -d "venv" ]; then
    echo "删除现有虚拟环境..."
    rm -rf venv
fi

# 创建新的虚拟环境
echo "创建新的虚拟环境..."
python3 -m venv venv

# 激活虚拟环境并安装依赖
echo "激活虚拟环境并安装依赖..."
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 检查 Tkinter 支持
echo "检查 Tkinter 支持..."
if python -c "import tkinter" &> /dev/null; then
    echo "Tkinter 已安装。"
else
    echo "错误: 未找到 Tkinter。正在尝试通过 Homebrew 安装..."
    if command -v brew &> /dev/null; then
        brew install python-tk@3.11
        echo "请尝试重新运行此脚本或手动检查安装。"
    else
        echo "错误: 未找到 Homebrew。请手动安装 python-tk (例如: sudo apt-get install python3-tk 或 brew install python-tk@3.11)"
    fi
fi

echo "虚拟环境设置完成！"
echo "使用方法："
echo "  激活环境: source venv/bin/activate"
echo "  退出环境: deactivate"