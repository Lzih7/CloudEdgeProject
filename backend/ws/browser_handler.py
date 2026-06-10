import logging
import json
from service.service_list import get_services_data
from service.order_service import get_orders_data
from service.bike_service import get_bike_status, unlock_bike_logic, lock_bike_logic, search_bike_logic

logger = logging.getLogger("server")

# -------------------------------------------------------------------------
# 全局状态 (Global State)
# -------------------------------------------------------------------------
# 存储在线用户的 WebSocket 连接: {str(user_id): set(websocket)}
# 允许同一个用户在多个设备同时在线
CONNECTED_USERS = {}

async def handle_get_service_list(ws, data, user_id):
    """处理获取服务列表请求"""
    services = await get_services_data()
    await ws.send(json.dumps({
        "type": "service_list_response",
        "status": "success",
        "services": services,
        "msg_id": data.get("msg_id")
    }))
    logger.info(f"Sent service list to user {user_id}")

async def handle_get_order_list(ws, data, user_id):
    """处理获取订单列表请求"""
    orders = await get_orders_data(user_id=user_id)
    await ws.send(json.dumps({
        "type": "get_order_list_response",
        "status": "success",
        "orders": orders,
        "msg_id": data.get("msg_id")
    }))

async def handle_query_bike(ws, data, user_id):
    """处理查询单车请求"""
    devices = await get_bike_status()
    await ws.send(json.dumps({
        "type": "query_bike_response",
        "status": "success",
        "devices": devices,
        "msg_id": data.get("msg_id")
    }))

async def handle_search_bike(ws, data, user_id):
    """处理搜索单车请求"""
    pattern = data.get("device_id_pattern")
    devices = await search_bike_logic(pattern)
    await ws.send(json.dumps({
        "type": "search_bike_response",
        "status": "success",
        "devices": devices,
        "msg_id": data.get("msg_id")
    }))

async def handle_unlock_bike(ws, data, user_id):
    """处理开锁请求"""
    try:
        device_id = data.get("device_id")
        result = await unlock_bike_logic(user_id, device_id)
        result["type"] = "unlock_bike_response"
        result["msg_id"] = data.get("msg_id")
        await ws.send(json.dumps(result))
    except Exception as e:
        logger.error(f"Unlock error: {e}")
        await ws.send(json.dumps({
            "type": "unlock_bike_response",
            "status": "error",
            "error": str(e),
            "msg_id": data.get("msg_id")
        }))

async def handle_lock_bike(ws, data, user_id):
    """处理关锁请求"""
    try:
        device_id = data.get("device_id")
        result, notification = await lock_bike_logic(user_id, device_id)
        
        # Send response to caller
        result["type"] = "lock_bike_response"
        result["msg_id"] = data.get("msg_id")
        await ws.send(json.dumps(result))
        
        # Broadcast notification
        if notification:
            user_id_str = str(user_id)
            if user_id_str in CONNECTED_USERS:
                connections = CONNECTED_USERS[user_id_str]
                logger.info(f"Broadcasting lock notification to {len(connections)} devices for user {user_id}")
                
                for user_ws in list(connections):
                    # Skip the current connection (initiator already got the response)
                    if user_ws == ws:
                        continue
                        
                    try:
                        await user_ws.send(json.dumps(notification))
                    except Exception as e:
                        logger.warning(f"Failed to send notification to device: {e}")
                        # If sending fails, we might want to close the socket to trigger cleanup
                        # but let's just log for now.
    except Exception as e:
        logger.error(f"Lock error: {e}")
        await ws.send(json.dumps({
            "type": "lock_bike_response",
            "status": "error",
            "error": str(e),
            "msg_id": data.get("msg_id")
        }))

# 消息类型映射表
BROWSER_MESSAGE_HANDLERS = {
    "get_service_list": handle_get_service_list,
    "get_order_list": handle_get_order_list,
    "query_bike": handle_query_bike,
    "search_bike": handle_search_bike,
    "unlock_bike": handle_unlock_bike,
    "lock_bike": handle_lock_bike,
}

async def dispatch_browser_message(ws, msg, user_id):
    """
    分发浏览器 WebSocket 消息到对应的处理器
    """
    try:
        data = json.loads(msg)
        msg_type = data.get("type")
        msg_id = data.get("msg_id", "unknown")
        
        logger.info(f"Received Browser WS request from user {user_id}: type={msg_type}, msg_id={msg_id}")
        
        handler = BROWSER_MESSAGE_HANDLERS.get(msg_type)
        if handler:
            await handler(ws, data, user_id)
        else:
            logger.warning(f"Unknown browser message type from user {user_id}: {msg_type}")
            
    except json.JSONDecodeError:
        logger.warning(f"Invalid JSON from user {user_id}: {msg}")
    except Exception as e:
        logger.error(f"Error handling browser message from user {user_id}: {e}")

async def cleanup_browser_connection(user_id, ws):
    """
    清理浏览器 WebSocket 连接
    """
    if user_id in CONNECTED_USERS:
        if ws in CONNECTED_USERS[user_id]:
            CONNECTED_USERS[user_id].remove(ws)
        
        # 如果该用户所有设备都下线，则删除 Key
        if not CONNECTED_USERS[user_id]:
            del CONNECTED_USERS[user_id]
            logger.info(f"User {user_id} disconnected (All browser tabs).")
        else:
            logger.info(f"User {user_id} browser tab disconnected. Remaining: {len(CONNECTED_USERS[user_id])}")

async def handle_browser_connection(request, ws):
    """
    处理浏览器 WebSocket 连接
    URL 参数: ?user_id=<id>
    """
    user_id = request.args.get("user_id")
    if not user_id:
        logger.warning("Browser WebSocket connection attempt without user_id")
        await ws.close(code=4000, reason="Missing user_id")
        return
    
    user_id = str(user_id)
    
    # 加入连接池
    if user_id not in CONNECTED_USERS:
        CONNECTED_USERS[user_id] = set()
    CONNECTED_USERS[user_id].add(ws)
    
    logger.info(f"User {user_id} connected via Browser WebSocket.")
    
    try:
        async for msg in ws:
            await dispatch_browser_message(ws, msg, user_id)
    except Exception as e:
        logger.error(f"Browser WebSocket error for user {user_id}: {e}")
    finally:
        await cleanup_browser_connection(user_id, ws)
