# CloudEdgeProject — 云边端协同共享单车系统

基于 **Sanic** 异步框架 + **WebSocket** 实时通信构建的云边端协同系统，模拟共享单车业务的完整生命周期：设备注册、心跳监控、开锁/关锁、订单记录与服务动态发现。

## 架构概览

```mermaid
graph TB
    subgraph Client["客户端"]
        Browser["Browser (浏览器)<br/>登录 / 服务调用 / 动态 UI 渲染"]
    end

    subgraph Cloud["云端服务"]
        SanicApp["Sanic 应用核心"]
        ProtocolLayer["协议层<br/>HTTP API + WebSocket Handler"]
        BusinessLayer["业务层<br/>用户服务 / 单车业务 / 订单服务"]
        DataLayer["数据层<br/>Tortoise ORM"]
        SanicApp --> ProtocolLayer --> BusinessLayer --> DataLayer
    end

    subgraph Edge["边端"]
        Simulator["Edge Simulator<br/>心跳上报 / 指令响应 / Tkinter GUI"]
    end

    DB[("SQLite / MySQL")]

    Client <== "WebSocket (全双工)" ==> Cloud
    Edge <== "WebSocket (全双工)" ==> Cloud
    DataLayer --> DB
```

## 核心特性

- **WebSocket 优先通信** — HTTP 仅用于登录认证，所有业务交互走 WebSocket 长连接，支持实时推送
- **服务驱动 UI (Server-Driven UI)** — 后端定义服务元数据（名称、参数 Schema），前端动态渲染表单，新增业务无需前端发版
- **边端设备生命周期管理** — 设备上线自动注册、心跳保活（3s 间隔）、超时 5s 自动注销
- **单点登录 / 互斥** — 同一用户新连接自动踢掉旧连接
- **完整业务流程** — 查询单车 → 搜索单车 → 开锁 → 关锁（含骑行时长计算）→ 订单查询
- **边端模拟器** — 基于 Tkinter 的 GUI 工具，可同时模拟最多 10 台设备

## 项目结构

```
CloudEdgeProject/
├── backend/                    # 云端服务
│   ├── server.py               # 入口：Sanic 应用初始化 & 启动
│   ├── database.py             # 数据模型 (User/Device/Service/Order) & 初始化
│   ├── api/                    # HTTP 接口层
│   │   └── user_service.py     # 用户登录
│   ├── ws/                     # WebSocket 处理层
│   │   ├── ws_handler.py       # 路由分发
│   │   ├── browser_handler.py  # 浏览器端消息处理
│   │   └── edge_handler.py     # 边端消息处理 & 心跳超时监控
│   ├── service/                # 业务逻辑层
│   │   ├── bike_service.py     # 单车业务 (开锁/关锁)
│   │   ├── order_service.py    # 订单业务
│   │   └── service_list.py     # 服务发现
│   ├── webapp/                 # 前端资源
│   │   ├── templates/index.html
│   │   └── static/
│   ├── mydb/                   # SQLite 数据库文件目录
│   ├── requirements.txt
│   └── setupENV.sh             # 虚拟环境初始化脚本
├── edge/                       # 边端设备模拟器
│   ├── simulate_client.py      # 模拟器主程序 (Tkinter GUI)
│   ├── requirements.txt
│   └── setupENV.sh
├── 系统架构设计.md              # 详细架构设计文档 (含时序图)
├── 运行说明.md                  # 运行 & 测试指南
├── clean.sh                    # 清理缓存/临时文件脚本
└── 主机部署脚本.sh              # 阿里云主机部署脚本
```

## 快速开始

### 环境要求

- Python 3.10+
- Linux / macOS / Windows (WSL)

### 1. 启动云端服务

```bash
cd backend
bash setupENV.sh              # 创建虚拟环境 & 安装依赖
source venv/bin/activate
python server.py
```

启动成功标志：

```
==================================================
🚀 Cloud Server Started Successfully!
🌍 Web Interface: http://localhost:8765
🔌 WebSocket URL (User): ws://localhost:8765/ws/user/connect
🔌 WebSocket URL (Device): ws://localhost:8765/ws/device/connect
==================================================
```

### 2. 启动边端模拟器

```bash
# 新开一个终端
cd edge
bash setupENV.sh
source venv/bin/activate
python simulate_client.py
```

模拟器窗口弹出后，可手动点击 "Start Heartbeat" 启动设备心跳上报。

### 3. 浏览器端测试

1. 打开浏览器访问 **http://localhost:8765**
2. 使用测试账号登录：
   - 用户名：`user1`
   - 密码：`1234`
3. 点击 **服务列表 (Services)** Tab，即可看到动态加载的服务
4. 选择服务（查询单车 / 开锁 / 关锁），输入参数，点击执行

### 4. 重置环境

```bash
rm backend/mydb/db.sqlite3    # 删除数据库，重启 server 后自动重建
```

## 数据库模型

| 表 | 说明 | 关键字段 |
|:---|:---|:---|
| `users` | 用户表 | `user_id`, `user_name`, `password` |
| `devices` | 设备表 | `device_id`, `status` (locked/unlocked), `online_status` |
| `services` | 服务注册表 | `name`, `params_schema` (JSON), `method` (WS/HTTP) |
| `orders` | 订单流水表 | `order_id`, `user_id`, `action_type`, `device_id`, `created_at` |

## WebSocket 消息协议

### 客户端 → 服务端

```json
{ "type": "get_service_list" }
{ "type": "query_bike" }
{ "type": "unlock_bike", "device_id": "device_001", "user_id": 1 }
{ "type": "lock_bike", "device_id": "device_001", "user_id": 1 }
{ "type": "get_order_list", "user_id": 1 }
```

### 服务端 → 客户端

```json
{ "type": "service_list_response", "services": [...] }
{ "type": "unlock_bike_response", "status": "success" }
{ "type": "lock_bike_response", "status": "success", "duration": "00:03:25" }
{ "type": "notification", "message": "关锁成功", "data": {...} }
```

### 边端心跳

```json
{ "type": "heartbeat", "device_id": "device_001" }
```

## 技术栈

| 层面 | 技术 |
|:---|:---|
| Web 框架 | [Sanic](https://sanic.dev/) (异步) |
| ORM | [Tortoise ORM](https://tortoise.github.io/) |
| 数据库 | SQLite (开发) / MySQL (生产) |
| 实时通信 | WebSocket (via Sanic) |
| 边端 GUI | Tkinter + [websockets](https://pypi.org/project/websockets/) |
| 前端 | 原生 HTML/JS + Jinja2 模板 |

## 设计文档

- [系统架构设计.md](./系统架构设计.md) — 架构图、时序图、关键设计说明
- [运行说明.md](./运行说明.md) — 详细的运行与功能测试指南
- [backend/README.md](./backend/README.md) — 后端详细技术文档
