from sanic import Blueprint, response
from database import User
import logging

# 创建 Blueprint
user_bp = Blueprint("user_api", url_prefix="/api")
logger = logging.getLogger("server")

@user_bp.post("/login")
async def user_login(request):
    """用户登录接口"""
    try:
        data = request.json
        username = data.get("username")
        password = data.get("password")
        
        if not username or not password:
            return response.json({"error": "Missing username or password"}, status=400)

        # 查库验证用户
        user = await User.get_or_none(user_name=username)
        
        if not user:
            return response.json({"error": "User not found"}, status=404)
            
        if user.password != password:
            return response.json({"error": "Invalid password"}, status=401)
            
        logger.info(f"User {username} logged in successfully")
        return response.json({
            "status": "success",
            "user_id": user.user_id,
            "username": user.user_name
        })
        
    except Exception as e:
        logger.error(f"Login error: {e}")
        return response.json({"error": "Internal server error"}, status=500)
