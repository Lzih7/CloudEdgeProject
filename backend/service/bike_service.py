import logging
from database import Device, Order, DeviceStatus
import uuid
import datetime
import json
from ws.edge_handler import send_to_device

logger = logging.getLogger("server")

async def get_bike_status():
    """
    获取单车状态逻辑
    """
    devices = await Device.all().values("device_id", "status","online_status")
    return devices

async def search_bike_logic(pattern):
    """
    模糊搜索单车
    """
    if not pattern:
        return []
    
    # 使用 __contains 进行模糊匹配 (LIKE %pattern%)
    devices = await Device.filter(device_id__contains=pattern).values("device_id", "status", "online_status")
    return devices

async def unlock_bike_logic(user_id, device_id):
    """
    开锁业务逻辑
    Returns: dict (success response or raises Exception)
    """
    if not user_id or not device_id:
        raise ValueError("Missing params")
        
    # 1. 校验设备
    device = await Device.get_or_none(device_id=device_id)
    if not device:
        raise ValueError("Device not found")
        
    if device.status == DeviceStatus.UNLOCKED:
        raise ValueError("Device already unlocked")
        
    # 2. 创建订单 (业务流水)
    order_id = uuid.uuid4().hex
    await Order.create(
        order_id=order_id,
        user_id=user_id,
        action_type="unlock",
        device_id=device_id
    )
    
    # 3. 通知设备 (边端) 并等待结果
    from ws.edge_handler import send_command_and_wait
    try:
        # 发送指令并等待设备确认 (超时时间 5s)
        final_status = await send_command_and_wait(device_id, {
            "type": "command",
            "action": "unlock",
            "user_id": user_id,
            "order_id": order_id
        }, timeout=5)
        
        # 4. 根据设备返回结果更新数据库
        if final_status == DeviceStatus.UNLOCKED:
            device.status = DeviceStatus.UNLOCKED
            await device.save()
            logger.info(f"User {user_id} successfully unlocked bike {device_id} (Confirmed by device)")
        else:
            raise ValueError("Device failed to unlock")
            
    except Exception as e:
        logger.error(f"Unlock failed for {device_id}: {e}")
        # 回滚订单状态 (可选) 或记录失败
        raise ValueError(f"Unlock command failed: {str(e)}")
    
    return {
        "status": "success",
        "message": "Unlocked successfully",
        "order_id": order_id
    }

async def lock_bike_logic(user_id, device_id):
    """
    关锁业务逻辑
    Returns: (result_dict, notification_dict)
    """
    if not user_id or not device_id:
        raise ValueError("Missing params")
        
    # 1. 校验设备
    device = await Device.get_or_none(device_id=device_id)
    if not device:
        raise ValueError("Device not found")
        
    if device.status == DeviceStatus.LOCKED:
        raise ValueError("Device already locked")
        
    # 2. 结束订单 (找到最近一个未结束的订单)
    last_unlock = await Order.filter(
        device_id=device_id, 
        action_type="unlock"
    ).order_by("-created_at").first()
    
    duration_str = "未知"
    duration_seconds = 0
    
    if last_unlock:
        # 计算时长
        start_time = last_unlock.created_at
        now = datetime.datetime.now(datetime.timezone.utc)
        
        # 如果 start_time 是 naive 的 (sqlite 默认可能是)，则需要转换
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=datetime.timezone.utc)
            
        delta = now - start_time
        duration_seconds = int(delta.total_seconds())
        
        # 格式化显示 HH:MM:SS
        m, s = divmod(duration_seconds, 60)
        h, m = divmod(m, 60)
        duration_str = f"{h:02d}:{m:02d}:{s:02d}"

    order_id = uuid.uuid4().hex
    await Order.create(
        order_id=order_id,
        user_id=user_id,
        action_type="lock",
        device_id=device_id
    )
    
    # 3. 通知设备 (边端) 并等待结果
    from ws.edge_handler import send_command_and_wait
    try:
        final_status = await send_command_and_wait(device_id, {
            "type": "command",
            "action": "lock",
            "user_id": user_id,
            "order_id": order_id,
            "duration": duration_seconds
        }, timeout=5)

        # 4. 根据设备返回结果更新数据库
        if final_status == DeviceStatus.LOCKED:
            device.status = DeviceStatus.LOCKED
            await device.save()
            logger.info(f"User {user_id} successfully locked bike {device_id} (Confirmed by device). Duration: {duration_str}")
        else:
            raise ValueError("Device failed to lock")
            
    except Exception as e:
        logger.error(f"Lock failed for {device_id}: {e}")
        raise ValueError(f"Lock command failed: {str(e)}")
    
    result = {
        "status": "success",
        "message": "Locked successfully",
        "order_id": order_id,
        "duration": duration_str
    }
    
    notification = {
        "type": "notification",
        "message": f"关锁成功！本次骑行时长: {duration_str}",
        "data": {
            "duration": duration_seconds,
            "device_id": device_id,
            "order_id": order_id
        }
    }
    
    return result, notification
