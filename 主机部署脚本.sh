# 部署脚本会在部署组的每台机器上执行。一个典型脚本逻辑如下：先将制品包（在下载路径中配置的下载路径）解压缩到指定目录中，再执行启动脚本（通常在代码中维护，如示例中deploy.sh）。关于这个例子的详细解释见 https://help.aliyun.com/document_detail/153848.html 

# tar zxvf /home/admin/app/package.tgz -C /home/admin/app/
# sh /home/admin/app/deploy.sh restart
# 如果你是php之类的无需制品包的制品方式，可以使用git clone 或者 git pull将源代码更新到服务器，再执行其他命令 
# git clone ***@***.git

# 0. 环境清理
# 检查端口 8765 是否被占用，如果占用则杀掉进程
echo "Checking port 8765..."
PID=$(lsof -t -i:8765)
if [ -n "$PID" ]; then
    echo "Port 8765 is occupied by PID $PID. Killing process..."
    kill -9 $PID
else
    echo "Port 8765 is free."
fi

# 如果本地存在旧的部署目录，则删除
WORK_DIR=~/work/cloud_edge_package
if [ -d "$WORK_DIR" ]; then
    echo "Removing existing directory: $WORK_DIR"
    rm -rf "$WORK_DIR"
fi

# 1. 创建工作目录
mkdir -p ~/work/cloud_edge_package

# 2. 解压制品包到 ~/work/cloud_edge_package 下面
tar -zxvf /home/admin/app/cloud_edge_package.tgz -C ~/work/cloud_edge_package

# 3. 进入 cloud_edge_package 目录
cd ~/work/cloud_edge_package

# 4. 进入 backend 目录并调用 setupENV.sh
cd backend
bash setupENV.sh
. venv/bin/activate
nohup python server.py >/dev/null 2>&1 &
# nohup:即no hang up，程序输出重定向到nohup.out，
