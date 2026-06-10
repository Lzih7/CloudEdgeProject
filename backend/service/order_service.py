from database import Order
import logging

logger = logging.getLogger("server")

async def get_orders_data(user_id=None):
    """
    获取订单列表 (供 WebSocket 复用)
    """
    query = Order.all()
    if user_id:
        query = query.filter(user_id=user_id)
        
    # 按开始时间倒序排列
    orders = await query.order_by("-created_at").values()
    
    # 格式化时间字符串
    for order in orders:
        if order.get("created_at"):
            order["created_at"] = str(order["created_at"])
            
    return orders
