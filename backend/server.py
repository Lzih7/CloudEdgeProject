import os
import logging
from sanic import Sanic, response
from database import db

# 引入 Blueprints
from api.user_service import user_bp
from ws.ws_handler import ws_bp
from ws.edge_handler import check_device_timeouts

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("server")

# 环境配置: "development" or "production"
ENV_MODE = os.getenv("ENV_MODE", "development")

app = Sanic("CloudServer")

# 注册 Blueprints
app.blueprint(user_bp)
app.blueprint(ws_bp)

# -------------------------------------------------------------------------
# 系统初始化 (System Initialization)
# -------------------------------------------------------------------------
@app.before_server_start
async def init_server(app, loop):
    """系统启动时初始化数据库连接和数据"""
    try:
        # 数据库初始化逻辑已封装在 database.py 中
        await db.init(env_mode=ENV_MODE)
        await db.init_test_data()
        
        # 启动心跳监控后台任务
        app.add_task(check_device_timeouts())
        
    except Exception as e:
        logger.error(f"Database init failed: {e}")

@app.after_server_stop
async def close_db(app, loop):
    await db.close()

# -------------------------------------------------------------------------
# HTTP 接口
# -------------------------------------------------------------------------

# 配置静态文件
app.static('/static', 'webapp/static')

# 注册模板引擎 (简单使用 Jinja2 或直接返回 HTML 文件)
# 这里为了简单，我们直接读取 templates/index.html 并返回
@app.route("/")
async def index(request):
    try:
        with open("webapp/templates/index.html", "r", encoding="utf-8") as f:
            # 读取 HTML 文件内容，并通过 HTTP 响应返回给浏览器
            # response.html() 会自动设置 Content-Type: text/html 头信息
            return response.html(f.read())
    except Exception as e:
        return response.text(f"Error loading template: {e}", status=500)

@app.route("/api_proxy/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
async def api_proxy(request, path):
    """
    为了兼容前端代码中的 /api_proxy/ 路径，将其重定向到 /api/
    前端代码: /api_proxy/services/list -> 后端: /api/services/list
    注意：Sanic 的 response.redirect 默认会变成 GET 请求。
    对于 POST 请求，redirect 会导致丢失 body 和方法变更 (302 Found)。
    为了正确转发 POST 请求，我们需要使用 307 Temporary Redirect，或者直接代理转发。
    
    这里为了简单且兼容，我们使用 307 重定向，浏览器会保持 method 和 body。
    """
    # 构造新的 URL
    new_url = f"/api/{path}"
    if request.query_string:
        new_url += f"?{request.query_string}"
    
    # 使用 307 Temporary Redirect 保持 HTTP 方法和 Body
    return response.redirect(new_url, status=307)


@app.after_server_start
async def notify_server_started(app, loop):
    print("\n" + "="*50)
    print("🚀 Cloud Server Started Successfully!")
    print(f"🌍 Web Interface: http://localhost:8765")
    print(f"🔌 WebSocket URL (User): ws://localhost:8765/ws/user/connect")
    print(f"🔌 WebSocket URL (Device): ws://localhost:8765/ws/device/connect")
    print("="*50 + "\n")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8765)
