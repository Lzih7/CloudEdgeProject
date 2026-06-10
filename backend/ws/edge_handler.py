import json
import time
import asyncio
import logging
from database import Device, OnlineStatus, DeviceStatus

logger = logging.getLogger("server")

# -------------------------------------------------------------------------
# 全局状态 (Global State)
# -------------------------------------------------------------------------
# 存储 WebSocket 连接对应的设备 ID: {websocket: str(device_id)}
WS_DEVICE_MAP = {}

# 存储设备最后一次心跳时间: {str(device_id): float(timestamp)}
DEVICE_HEARTBEAT_TIMES = {}

# 存储等待中的指令 Future: {str(request_id): asyncio.Future}
PENDING_COMMANDS = {}

async def check_device_timeouts():
    """检查设备心跳超时"""
    logger.info("Starting device heartbeat monitor...")
    while True:
        try:
            now = time.time()
            timeout_devices = []
            
            # 检查超时 (超过 5 秒，给予一点宽容度，客户端3秒发一次)
            for device_id, last_time in DEVICE_HEARTBEAT_TIMES.items():
                if now - last_time > 5:
                    timeout_devices.append(device_id)
            
            for device_id in timeout_devices:
                logger.warning(f"Device {device_id} heartbeat timeout. Removing from DB.")
                try:
                    # 心跳超时，删除设备
                    await Device.filter(device_id=device_id).delete()
                except Exception as e:
                    logger.error(f"DB Error deleting device: {e}")

                if device_id in DEVICE_HEARTBEAT_TIMES:
                    del DEVICE_HEARTBEAT_TIMES[device_id]
                
                # 关闭关联的 WebSocket
                target_ws = None
                for ws, d_id in WS_DEVICE_MAP.items():
                    if d_id == device_id:
                        target_ws = ws
                        break
                
                if target_ws:
                    try:
                        await target_ws.close(code=4002, reason="Heartbeat timeout")
                    except Exception as e:
                        logger.warning(f"Error closing timeout socket: {e}")
                    
        except Exception as e:
            logger.error(f"Error in heartbeat monitor: {e}")
            
        await asyncio.sleep(1)

async def handle_heartbeat(ws, data, device_id):
    """处理设备心跳"""
    try:
        if not device_id:
            return

        # 更新设备在线状态
        await Device.filter(device_id=device_id).update(online_status=OnlineStatus.ONLINE)
        
        # 更新内存状态
        WS_DEVICE_MAP[ws] = device_id
        DEVICE_HEARTBEAT_TIMES[device_id] = time.time()
        
    except Exception as e:
        logger.error(f"Heartbeat error: {e}")

async def handle_status_report(ws, data, device_id):
    """处理设备状态上报"""
    try:
        status_str = data.get("status") # LOCKED / UNLOCKED
        if status_str not in ["LOCKED", "UNLOCKED"]:
            logger.warning(f"Invalid status report from {device_id}: {status_str}")
            return

        # 映射到数据库枚举
        new_status = DeviceStatus.UNLOCKED if status_str == "UNLOCKED" else DeviceStatus.LOCKED
        
        # 更新数据库
        await Device.filter(device_id=device_id).update(status=new_status)
        logger.info(f"Updated device {device_id} status to {new_status} based on report")
        
        # 检查是否有挂起的 RPC 请求需要唤醒
        request_id = data.get("request_id")
        if request_id and request_id in PENDING_COMMANDS:
            future = PENDING_COMMANDS.pop(request_id)
            if not future.done():
                future.set_result(new_status)
                logger.info(f"Resolved RPC request {request_id} with status {new_status}")
        
    except Exception as e:
        logger.error(f"Error handling status report: {e}")

EDGE_MESSAGE_HANDLERS = {
    "heartbeat": handle_heartbeat,
    "status_report": handle_status_report
}

async def dispatch_edge_message(ws, msg, device_id):
    """
    分发边端 WebSocket 消息到对应的处理器
    """
    try:
        data = json.loads(msg)
        msg_type = data.get("type")
        
        # 记录收到的请求 (忽略心跳以减少日志噪音)
        if msg_type != "heartbeat":
            logger.info(f"Received Edge WS request from device {device_id}: type={msg_type}")
        
        handler = EDGE_MESSAGE_HANDLERS.get(msg_type)
        if handler:
            await handler(ws, data, device_id)
        else:
            logger.warning(f"Unknown edge message type from device {device_id}: {msg_type}")
            
    except json.JSONDecodeError:
        logger.warning(f"Invalid JSON from device {device_id}: {msg}")
    except Exception as e:
        logger.error(f"Error handling edge message from device {device_id}: {e}")

async def cleanup_edge_connection(ws):
    """
    清理边端 WebSocket 连接
    """
    if ws in WS_DEVICE_MAP:
        device_id = WS_DEVICE_MAP[ws]
        try:
            # 连接断开，删除设备
            await Device.filter(device_id=device_id).delete()
            logger.info(f"Device {device_id} removed from DB (Disconnect)")
        except Exception as e:
            logger.error(f"Error removing device from DB: {e}")
        
        # 清理内存
        del WS_DEVICE_MAP[ws]
        if device_id in DEVICE_HEARTBEAT_TIMES:
            del DEVICE_HEARTBEAT_TIMES[device_id]

async def send_to_device(device_id, message):
    """
    向指定设备发送 WebSocket 消息
    :param device_id: 设备ID
    :param message: 消息字典
    """
    target_ws = None
    for ws, d_id in WS_DEVICE_MAP.items():
        if d_id == device_id:
            target_ws = ws
            break
            
    if target_ws:
        try:
            await target_ws.send(json.dumps(message))
            logger.info(f"Sent message to device {device_id}: {message}")
            return True
        except Exception as e:
            logger.error(f"Error sending to device {device_id}: {e}")
            return False
    else:
        logger.warning(f"Device {device_id} not connected, cannot send message.")
        return False

async def send_command_and_wait(device_id, message, timeout=5):
    """
    发送指令并等待设备响应 (RPC模式)
    """
    import uuid
    
    # 1. 生成唯一请求ID
    request_id = uuid.uuid4().hex
    message["request_id"] = request_id
    
    # 2. 创建 Future 并注册
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    PENDING_COMMANDS[request_id] = future
    
    # 3. 发送消息
    success = await send_to_device(device_id, message)
    if not success:
        PENDING_COMMANDS.pop(request_id, None)
        raise Exception(f"Failed to send command to device {device_id}")
        
    # 4. 等待结果
    try:
        logger.info(f"Waiting for response from {device_id} (req_id={request_id})...")
        result = await asyncio.wait_for(future, timeout=timeout)
        return result
    except asyncio.TimeoutError:
        PENDING_COMMANDS.pop(request_id, None)
        raise Exception(f"Timeout waiting for device {device_id} response")
    except Exception as e:
        PENDING_COMMANDS.pop(request_id, None)
        raise e

async def handle_edge_connection(request, ws):
    """
    处理边端设备 WebSocket 连接
    URL 参数: ?device_id=<id>
    """
    # 获取设备ID
    device_id = request.args.get("device_id")
    if not device_id:
        logger.warning("Edge WebSocket connection attempt without device_id")
        await ws.close(code=4000, reason="Missing device_id")
        return
    
    device_id = str(device_id)
    
    # 清理该设备旧的连接 (防止 stale connections)
    # 当设备重连时，如果旧连接还未完全断开，Map中可能存留旧的 WebSocket 对象
    # 这会导致发送指令时找到旧的已失效连接，从而发送失败
    ws_to_remove = [w for w, d in WS_DEVICE_MAP.items() if d == device_id]
    for w in ws_to_remove:
        logger.info(f"Force closing stale connection for {device_id}")
        # 关键：先从 map 中移除，防止触发 cleanup_edge_connection 中的 DB 删除逻辑
        if w in WS_DEVICE_MAP:
            del WS_DEVICE_MAP[w]
        try:
            await w.close(code=4001, reason="New connection replaced")
        except Exception as e:
            logger.warning(f"Error closing stale socket: {e}")

    # 记录连接
    WS_DEVICE_MAP[ws] = device_id
    logger.info(f"Device {device_id} connected via Edge WebSocket.")

    # 发送初始状态
    try:
        # 自动注册/更新设备
        device = await Device.get_or_none(device_id=device_id)
        if not device:
            logger.info(f"Registering new device {device_id}...")
            device = await Device.create(
                device_id=device_id,
                status=DeviceStatus.LOCKED,
                online_status=OnlineStatus.ONLINE
            )
        else:
            # 确保在线状态正确
            await Device.filter(device_id=device_id).update(online_status=OnlineStatus.ONLINE)
            # 重新获取最新状态
            device = await Device.get(device_id=device_id)

        # 同步当前锁状态
        action = "unlock" if device.status == DeviceStatus.UNLOCKED else "lock"
        await ws.send(json.dumps({
            "type": "command",
            "action": action
        }))
        logger.info(f"Sent initial status to {device_id}: {action}")
    except Exception as e:
        logger.error(f"Error syncing initial status for {device_id}: {e}")
    
    try:
        async for msg in ws:
            await dispatch_edge_message(ws, msg, device_id)
    except Exception as e:
        logger.error(f"Edge WebSocket error for device {device_id}: {e}")
    finally:
        await cleanup_edge_connection(ws)
