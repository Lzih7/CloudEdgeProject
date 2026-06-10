import asyncio
import json
import logging
import time
import threading
import tkinter as tk
from tkinter import ttk
import websockets
import random

# 配置日志格式
# asctime: 时间, device_id: 设备ID, message: 日志信息
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - [Device %(device_id)s] - %(message)s'
)

# 服务器 WebSocket 连接地址
# 注意：如果云端部署在远程服务器，请将 'localhost' 替换为服务器的 公网IP 或 域名
# 例如: "ws://123.45.67.89:8765/ws/device/connect"

# SERVER_URL = "ws://localhost:8765/ws/device/connect"

SERVER_URL = "ws://101.201.100.237:8765/ws/device/connect"



# 生成 10 个设备 ID (device_001 ~ device_010)
ALL_DEVICES = [f"device_{i:03d}" for i in range(1, 11)]

class DeviceClient:
    """
    单个 IoT 设备模拟客户端
    负责维护与服务器的 WebSocket 连接、发送心跳和接收指令
    """
    def __init__(self, device_id, status_callback, command_callback):
        self.device_id = device_id
        self.status_callback = status_callback   # 用于更新 UI 上的连接状态 (Online/Offline)
        self.command_callback = command_callback # 用于更新 UI 上的锁状态 (Locked/Unlocked)
        self.running = False
        self.task = None

    async def run(self):
        """
        设备运行的主协程
        建立连接 -> 循环发送心跳 -> 接收消息
        """
        # 构建连接 URL, 带上 device_id 参数
        uri = f"{SERVER_URL}?device_id={self.device_id}"
        self.running = True
        self.status_callback(self.device_id, "Connecting...")
        
        # 使用 LoggerAdapter 在日志中自动带上 device_id
        logger = logging.LoggerAdapter(logging.getLogger("edge"), {"device_id": self.device_id})
        logger.info(f"Starting simulation. Connecting to {uri}...")

        try:
            # 建立 WebSocket 连接
            # 异步上下文管理器语法：
            # 1. websockets.connect(uri) 建立连接
            # 2. async with 确保连接在使用完毕后自动关闭 (即使发生异常)
            # 3. as websocket 将建立好的连接对象赋值给变量 websocket
            async with websockets.connect(uri) as websocket:
                self.status_callback(self.device_id, "Online")
                logger.info("Connected!")
                
                # 启动后台任务接收服务器消息 (如开锁指令)
                receive_task = asyncio.create_task(self.receive_messages(websocket, logger))
                
                # 主循环: 发送心跳
                while self.running:
                    msg = {
                        "type": "heartbeat",
                        "device_id": self.device_id,
                        "timestamp": time.time()
                    }
                    try:
                        await websocket.send(json.dumps(msg))
                        logger.info("Heartbeat sent")
                    except Exception as e:
                        logger.error(f"Failed to send heartbeat: {e}")
                        break
                    
                    # 分段休眠，以便能更快地响应停止信号
                    # 总共休眠 3 秒 (30 * 0.1s)
                    for _ in range(30): 
                        if not self.running: break
                        await asyncio.sleep(0.1)
                
                # 循环结束，取消接收任务
                receive_task.cancel()
                try:
                    await receive_task
                except asyncio.CancelledError:
                    pass
                        
        except Exception as e:
            logger.error(f"Connection error: {e}")
            self.status_callback(self.device_id, "Error")
        finally:
            # 清理工作
            self.running = False
            if self.status_callback:
                 self.status_callback(self.device_id, "Offline")
            logger.info("Stopped.")

    async def receive_messages(self, websocket, logger):
        """
        监听来自服务器的消息 (独立协程)
        """
        try:
            async for message in websocket:
                logger.info(f"Received: {message}")
                try:
                    data = json.loads(message)
                    # 处理控制指令
                    if data.get("type") == "command":
                        action = data.get("action") # unlock 或 lock
                        request_id = data.get("request_id") # 获取服务端下发的请求ID
                        
                        logger.info(f"Executing command: {action}, req_id: {request_id}")
                        
                        # 1. 更新本地 UI 状态
                        self.command_callback(self.device_id, action)
                        
                        # 2. 模拟物理动作延迟 (0.5s)
                        await asyncio.sleep(0.5)
                        
                        # 3. 上报最新状态给云端
                        status_report = {
                            "type": "status_report",
                            "device_id": self.device_id,
                            "status": "UNLOCKED" if action == "unlock" else "LOCKED",
                            "timestamp": time.time(),
                            "request_id": request_id # 回传请求ID，形成闭环
                        }
                        await websocket.send(json.dumps(status_report))
                        logger.info(f"Reported status to server: {status_report['status']}")
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON: {message}")
        except Exception as e:
            if self.running: # 如果不是因为主动停止而断开，则记录错误
                logger.error(f"Receive error: {e}")

    def start(self, loop):
        """在指定的 asyncio 事件循环中启动设备任务"""
        if self.running: return
        # run_coroutine_threadsafe 允许从 GUI 线程向 Asyncio 线程提交任务
        asyncio.run_coroutine_threadsafe(self.run(), loop)

    def stop(self):
        """停止设备运行"""
        self.running = False

class SimulationApp:
    """
    边端模拟器 GUI 应用程序 (Tkinter)
    """
    def __init__(self, root, loop):
        # root 是 Tkinter 的主窗口对象 (Tk 或 Toplevel)
        # 它代表了整个图形界面的"根"，所有的按钮、标签都依附于它
        self.root = root
        self.loop = loop  # 保存 asyncio 事件循环的引用
        self.devices = {} # 存储所有 DeviceClient 实例
        self.ui_rows = {} # 存储每一行的 UI 组件引用
        
        root.title("Edge Device Simulator")
        root.geometry("600x450")
        
        # 定义样式 (红绿灯效果)
        style = ttk.Style()
        style.configure("Online.TLabel", foreground="green")
        style.configure("Offline.TLabel", foreground="red")
        style.configure("Error.TLabel", foreground="orange")
        style.configure("Locked.TLabel", foreground="red")
        style.configure("Unlocked.TLabel", foreground="green")
        
        # 主容器
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 标题
        ttk.Label(main_frame, text="Device Simulator (10 Devices)", font=("Arial", 14)).pack(pady=10)
        
        # 列表容器
        list_frame = ttk.Frame(main_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)
        
        # 表头
        ttk.Label(list_frame, text="Device ID", font=("Arial", 10, "bold")).grid(row=0, column=0, padx=10, pady=5, sticky="w")
        ttk.Label(list_frame, text="Status", font=("Arial", 10, "bold")).grid(row=0, column=1, padx=10, pady=5, sticky="w")
        ttk.Label(list_frame, text="Action", font=("Arial", 10, "bold")).grid(row=0, column=2, padx=10, pady=5, sticky="w")
        ttk.Label(list_frame, text="Lock State", font=("Arial", 10, "bold")).grid(row=0, column=3, padx=10, pady=5, sticky="w")

        # 初始化 10 行设备 UI
        for idx, device_id in enumerate(ALL_DEVICES):
            row = idx + 1
            
            # 第一列: 设备ID
            ttk.Label(list_frame, text=device_id).grid(row=row, column=0, padx=10, pady=2, sticky="w")
            
            # 第二列: 在线状态 (绑定 StringVar)
            status_var = tk.StringVar(value="Offline")
            status_lbl = ttk.Label(list_frame, textvariable=status_var, style="Offline.TLabel", width=15)
            status_lbl.grid(row=row, column=1, padx=10, pady=2, sticky="w")
            
            # 第三列: 控制按钮
            btn = ttk.Button(list_frame, text="Start Heartbeat", command=lambda d=device_id: self.toggle_device(d))
            btn.grid(row=row, column=2, padx=10, pady=2, sticky="w")

            # 第四列: 锁状态
            lock_var = tk.StringVar(value="Locked")
            lock_lbl = ttk.Label(list_frame, textvariable=lock_var, style="Locked.TLabel", width=10)
            lock_lbl.grid(row=row, column=3, padx=10, pady=2, sticky="w")
            
            # 创建设备客户端实例
            client = DeviceClient(device_id, self.update_status_threadsafe, self.update_lock_threadsafe)
            self.devices[device_id] = client
            
            # 保存 UI 引用以便后续更新
            self.ui_rows[device_id] = {
                "status_var": status_var,
                "status_lbl": status_lbl,
                "lock_var": lock_var,
                "lock_lbl": lock_lbl,
                "btn": btn
            }

        # 默认随机启动 8 个设备
        self.auto_start_random()

    def auto_start_random(self):
        """随机选择 8 个设备启动模拟"""
        selected = random.sample(ALL_DEVICES, 8)
        print(f"Auto-starting: {selected}")
        for dev_id in selected:
            self.toggle_device(dev_id)

    def update_status_threadsafe(self, device_id, status):
        """
        线程安全的 UI 更新方法 (Status)
        Asyncio 线程 -> GUI 线程
        """
        self.root.after(0, lambda: self.update_status(device_id, status))
        
    def update_lock_threadsafe(self, device_id, action):
        """
        线程安全的 UI 更新方法 (Lock State)
        Asyncio 线程 -> GUI 线程
        """
        self.root.after(0, lambda: self.update_lock(device_id, action))

    def update_lock(self, device_id, action):
        """更新锁状态 UI (在主线程执行)"""
        row = self.ui_rows[device_id]
        if action == "unlock":
            row["lock_var"].set("Unlocked")
            row["lock_lbl"].configure(style="Unlocked.TLabel")
        elif action == "lock":
            row["lock_var"].set("Locked")
            row["lock_lbl"].configure(style="Locked.TLabel")

    def update_status(self, device_id, status):
        """更新在线状态 UI (在主线程执行)"""
        row = self.ui_rows[device_id]
        row["status_var"].set(status)
        
        # 根据状态更新颜色和按钮文字
        if status == "Online":
            row["status_lbl"].configure(style="Online.TLabel")
            row["btn"].configure(text="Stop Heartbeat")
        elif status == "Offline":
            row["status_lbl"].configure(style="Offline.TLabel")
            row["btn"].configure(text="Start Heartbeat")
        elif status == "Error":
            row["status_lbl"].configure(style="Error.TLabel")
            row["btn"].configure(text="Start Heartbeat")
        elif status == "Connecting...":
            row["status_lbl"].configure(style="TLabel") # 默认颜色

    def toggle_device(self, device_id):
        """处理按钮点击：切换设备启动/停止"""
        client = self.devices[device_id]
        if client.running:
            client.stop()
        else:
            client.start(self.loop)

    def on_close(self):
        """处理窗口关闭事件"""
        # 停止所有设备
        for client in self.devices.values():
            client.stop()
        
        # 优雅关闭 asyncio 循环
        asyncio.run_coroutine_threadsafe(self.shutdown(), self.loop)
        
        # 延时销毁窗口，等待任务取消完成
        self.root.after(500, self.root.destroy)

    async def shutdown(self):
        """取消所有 asyncio 任务并停止循环"""
        current_task = asyncio.current_task()
        tasks = [t for t in asyncio.all_tasks() if t is not current_task]
        
        for task in tasks:
            task.cancel()
        
        # 等待所有任务完成取消
        await asyncio.gather(*tasks, return_exceptions=True)
        self.loop.stop()

def start_loop(loop):
    """
    在独立线程中运行 Asyncio 事件循环
    """
    asyncio.set_event_loop(loop)
    try:
        loop.run_forever()
    finally:
        # 执行清理操作
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()

if __name__ == "__main__":
    # 1. 创建一个新的 Asyncio 事件循环
    loop = asyncio.new_event_loop()
    
    # 2. 在后台线程启动事件循环 (避免阻塞 GUI)
    t = threading.Thread(target=start_loop, args=(loop,), daemon=True)
    t.start()
    
    # 3. 初始化 Tkinter 主窗口
    root = tk.Tk()
    app = SimulationApp(root, loop)
    
    # 4. 绑定关闭事件
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    
    # 5. 启动 GUI 主循环
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
