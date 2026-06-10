from database import Service
import logging

logger = logging.getLogger("server")

async def get_services_data():
    """
    获取服务数据的公共函数 (供 HTTP 和 WebSocket 复用)
    """
    return await Service.all().values("id", "name", "description", "params_schema", "url", "method")
