import logging
from sanic import Blueprint
from ws.browser_handler import handle_browser_connection
from ws.edge_handler import handle_edge_connection

# 创建 Blueprint
ws_bp = Blueprint("ws_handler", url_prefix="/ws")
logger = logging.getLogger("server")

@ws_bp.websocket("/user/connect")
async def handle_user_websocket_connection(request, ws):
    """
    处理浏览器用户 WebSocket 连接
    URL: /ws/user/connect?user_id=<id>
    """
    await handle_browser_connection(request, ws)

@ws_bp.websocket("/device/connect")
async def handle_device_websocket_connection(request, ws):
    """
    处理边端设备 WebSocket 连接
    URL: /ws/device/connect?device_id=<id>
    """
    await handle_edge_connection(request, ws)
