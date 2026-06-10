# 云端服务 (Cloud Server)

本项目基于 **Sanic** 异步 Web 框架和 **WebSocket** 协议，构建了云边端协同系统的云端控制核心。支持高并发用户连接、设备状态管理、服务动态发现、业务流水记录及实时消息推送。

## 1. 核心架构与技术栈

### 1.1 技术选型
*   **Web 框架**: `Sanic` (Python 3.10+)
    *   选用理由: 原生支持 `asyncio`，处理高并发 WebSocket 连接性能优越。
*   **数据库**: `SQLite` (开发环境) / `MySQL` (生产环境)
    *   **ORM**: `Tortoise-ORM` (异步 ORM，非阻塞数据库操作)。
*   **通信协议**:
    *   **HTTP**: 仅用于初始身份验证 (`/api/login`) 和静态资源获取。
    *   **WebSocket**: 全面承载业务交互（服务发现、查询、控制指令、业务通知）。

### 1.2 目录结构
```text
cloud_client_ws/
├── backend/                 # 后端服务 (Sanic + WebSocket)
│   ├── webapp/              # 前端资源 (原 frontend)
│   │   ├── static/          # JS/CSS
│   │   └── templates/       # HTML 模板
│   ├── server.py            # 程序入口，App 初始化与 Blueprint 注册
│   ├── database.py          # 数据库模型定义与初始化
│   ├── api/                 # HTTP 业务接口 (用户登录)
│   ├── ws/                  # WebSocket 路由与处理逻辑
│   │   ├── ws_handler.py    # 路由分发
│   │   ├── browser_handler.py
│   │   └── edge_handler.py
│   ├── service/             # 业务逻辑层 (Service, Order, Bike)
│   ├── mydb/                # SQLite 数据库文件
│   └── requirements.txt     # 后端依赖
├── edge/                    # 边端设备模拟器
└── README.md                # 项目说明
```

## 2. 数据库设计 (Database Schema)

基于 `Tortoise-ORM` 定义，启动时自动生成 Schema。

### 2.1 用户表 (`User`)
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `user_id` | BigInt (PK) | 用户唯一标识 |
| `user_name` | Char | 用户名 |
| `password` | Char | 密码 |

### 2.2 设备表 (`Device`)
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `device_id` | Char (PK) | 设备 ID |
| `status` | Enum | `locked` / `unlocked` |
| `online_status` | Enum | `ONLINE` / `OFFLINE` (新增: 设备在线状态) |

### 2.3 服务注册表 (`Service`)
支持**服务动态发现**，客户端 UI 根据此表内容自动渲染。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | BigInt (PK) | 服务 ID |
| `name` | Char | 服务名称 (如"开锁服务") |
| `url` | Char | 接口路径 (如`/api/bike/unlock`) |
| `method` | Char | HTTP 方法 (GET/POST) |
| `params_schema` | JSON | 参数定义 (JSON Schema)，指导前端生成输入框 |

### 2.4 订单表 (`Order`)
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `order_id` | Char (PK) | UUID |
| `user_id` | BigInt | 用户 ID |
| `action_type` | Char | `unlock` / `lock` |
| `device_id` | Char | 设备 ID |
| `created_at` | Datetime | 操作时间 |

## 3. 功能实现细节

### 3.1 WebSocket 实时通信
*   **连接管理**: 使用 `CONNECTED_USERS` (Dict[str, Set]) 维护用户连接池。
*   **单点登录**: 实现了互斥登录逻辑，新连接会强制关闭旧连接。
*   **业务通知**:
    *   场景: 用户关锁成功后，服务端主动推送消息。
    *   格式: `{"type": "notification", "message": "...", "data": {"duration": ...}}`

### 3.2 设备心跳与状态监控 (Device Heartbeat)
*   **心跳机制**: 边端设备需每 **3秒** 发送一次心跳包 (`type: heartbeat`)。
*   **在线状态**:
    *   收到心跳 -> 更新数据库 `online_status` 为 `ONLINE` 并刷新内存时间戳。
    *   连接断开 -> 立即更新为 `OFFLINE`。
*   **超时监控**: 后台任务每秒检查一次，若设备超过 **5秒** 未发送心跳，判定为超时，强制更新为 `OFFLINE` 并关闭连接。

### 3.3 动态服务发现 (Service Discovery)
为了实现客户端与服务端的解耦，采用了**服务注册与发现**机制：
1.  **注册**: 系统启动时 (`database.py`)，将可用 API 及其参数定义写入 `Service` 表。
2.  **发现**: 客户端通过 WebSocket 发送 `get_service_list` 请求。
3.  **渲染**: 客户端根据 `params_schema` 动态生成 UI (输入框、按钮)。
4.  **调用**: 客户端根据 `url` (对应 message type) 通过 WebSocket 发起请求。

### 3.3 业务逻辑 (Bike Service)
*   **开锁 (`unlock_bike`)**: 校验设备状态 -> 创建 `unlock` 订单 -> 更新设备为 `unlocked`。
*   **关锁 (`lock_bike`)**: 
    1.  校验设备状态。
    2.  查找最近一次 `unlock` 订单，计算**骑行时长**。
    3.  创建 `lock` 订单 -> 更新设备为 `locked`。
    4.  通过 WebSocket 向该用户所有在线设备发送**通知消息** (含时长)。

## 4. 快速开始

### 4.1 环境准备
```bash
./setupENV.sh
```

### 4.2 启动服务
```bash
cd backend
source venv/bin/activate
python server.py
```
启动成功后，控制台将输出访问地址：
```
==================================================
🚀 Cloud Server Started Successfully!
🌍 Web Interface: http://localhost:8765
🔌 WebSocket URL (User): ws://localhost:8765/ws/user/connect
🔌 WebSocket URL (Device): ws://localhost:8765/ws/device/connect
==================================================
```

*   **端口**: `8765`
*   **功能**:
    *   **Web 界面**: 访问 `http://localhost:8765` 即可使用完整的用户控制台（登录、服务调用、WebSocket 状态监控）。
    *   **WebSocket 服务**: 
        *   用户端: `ws://localhost:8765/ws/user/connect`
        *   设备端: `ws://localhost:8765/ws/device/connect`
    *   **HTTP API**: 提供 RESTful 接口支持。
*   **自动初始化**: 首次运行会自动创建 `db.sqlite3` 并插入测试数据 (User: `user1`, Device: `code1` 等)。
