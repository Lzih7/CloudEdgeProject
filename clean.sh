#!/bin/bash

# 打印提示信息
echo "Start cleaning up useless files for Git..."

# 1. 删除 Python 缓存文件
echo "Removing __pycache__ directories..."
find . -type d -name "__pycache__" -exec rm -rf {} +
echo "Removing .pyc files..."
find . -type f -name "*.pyc" -delete

# 2. 删除系统临时文件
echo "Removing .DS_Store files..."
find . -type f -name ".DS_Store" -delete

# 3. 删除虚拟环境目录 (可选，如果希望上传前保持干净环境)
# 提示用户是否删除 venv
read -p "Do you want to delete 'venv' directories? (y/n) " answer
if [[ $answer =~ ^[Yy]$ ]]
then
    echo "Removing venv directories..."
    find . -type d -name "venv" -exec rm -rf {} +
    echo "venv directories removed."
else
    echo "Skipping venv removal."
fi

# 4. 删除本地 SQLite 数据库 (可选，通常不上传本地开发数据库)
read -p "Do you want to delete local sqlite database (db.sqlite3)? (y/n) " db_answer
if [[ $db_answer =~ ^[Yy]$ ]]
then
    echo "Removing db.sqlite3..."
    rm -rf backend/mydb
    echo "Database removed."
else
    echo "Skipping database removal."
fi

# 5. 删除日志文件
echo "Removing log files..."
find . -type f -name "*.log" -delete

echo "Cleanup finished! The project is ready for 'git init'."
