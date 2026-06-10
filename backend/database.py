import logging
from enum import Enum
from tortoise import Tortoise, fields, run_async
from tortoise.models import Model

# 配置日志
logger = logging.getLogger("db")

# -------------------------------------------------------------------------
# 1. 数据库模型定义 (Database Models)
# -------------------------------------------------------------------------

class User(Model):
    """用户表"""
    user_id = fields.BigIntField(pk=True)
    user_name = fields.CharField(max_length=64)
    password = fields.CharField(max_length=128)

    class Meta:
        table = "users"

class DeviceStatus(str, Enum):
    LOCKED = "locked"
    UNLOCKED = "unlocked"

class OnlineStatus(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"

class Device(Model):
    """设备表"""
    device_id = fields.CharField(pk=True, max_length=64)
    status = fields.CharEnumField(
        enum_type=DeviceStatus,
        default=DeviceStatus.LOCKED
    )
    online_status = fields.CharEnumField(
        enum_type=OnlineStatus,
        default=OnlineStatus.OFFLINE
    )

    class Meta:
        table = "devices"

class Service(Model):
    """服务注册表"""
    id = fields.BigIntField(pk=True)
    name = fields.CharField(max_length=64)
    params_schema = fields.JSONField()
    description = fields.TextField(null=True)
    url = fields.CharField(max_length=255, null=True)
    method = fields.CharField(max_length=10, default="POST")

    class Meta:
        table = "services"

class Order(Model):
    """业务流水表"""
    order_id = fields.CharField(pk=True, max_length=32)
    user_id = fields.BigIntField()
    action_type = fields.CharField(max_length=16)
    device_id = fields.CharField(max_length=64)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "orders"

# -------------------------------------------------------------------------
# 2. 数据库管理器 (Singleton Manager)
# -------------------------------------------------------------------------

import os
from pathlib import Path

class DBManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DBManager, cls).__new__(cls)
            cls._instance.inited = False
        return cls._instance

    def _get_db_url(self, env_mode):
        """根据环境获取数据库路径"""
        if env_mode == "development":
            base_dir = Path.cwd()
            logger.info("Running in DEVELOPMENT mode")
        else:
            base_dir = Path.home()
            logger.info("Running in PRODUCTION mode")

        db_dir = base_dir / "mydb"
        db_file = db_dir / "db.sqlite3"
        
        # 确保目录存在
        if not db_dir.exists():
            try:
                db_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"Created database directory: {db_dir}")
            except Exception as e:
                logger.error(f"Failed to create directory {db_dir}: {e}")
                raise e

        logger.info(f"Database path: {db_file}")
        return f"sqlite://{db_file}"

    async def init(self, env_mode="development"):
        """初始化数据库连接"""
        if self.inited:
            return
            
        db_url = self._get_db_url(env_mode)
        
        logger.info(f"Connecting to {db_url}...")
        # 初始化 Tortoise ORM
        await Tortoise.init(
            db_url=db_url,
            modules={"models": ["database"]} 
        )
        # 生成 schema
        logger.info("Generating schemas...")
        await Tortoise.generate_schemas()
        
        self.inited = True
        logger.info("Connected.")

    async def close(self):
        await Tortoise.close_connections()

    async def init_test_data(self):
        """初始化测试数据 (幂等操作)"""
        logger.info("Checking test data...")
        
        # 1. 初始化用户
        if await User.all().count() == 0:
            logger.info("Creating test users...")
            users = [
                User(user_name=f"user{i}", password="1234") 
                for i in range(1, 11)
            ]
            await User.bulk_create(users)
        
        # 2. 初始化设备 (已移除，改为动态注册)
        # if await Device.all().count() == 0:
        #     logger.info("Creating test devices...")
        #     devices = [
        #         Device(device_id=f"device_{i:03d}", status=DeviceStatus.LOCKED)
        #         for i in range(1, 11)
        #     ]
        #     await Device.bulk_create(devices)

        # 3. 初始化服务
        if await Service.all().count() == 0:
            logger.info("Creating services...")
            services = [
                Service(
                    name="查询单车",
                    params_schema={},
                    description="查询所有单车状态",
                    url="query_bike",  # url 字段复用为 message type
                    method="WS"
                ),
                Service(
                    name="搜索单车",
                    params_schema={"required": ["device_id_pattern"]},
                    description="根据ID模糊搜索单车",
                    url="search_bike",
                    method="WS"
                ),
                Service(
                    name="开锁服务",
                    params_schema={"required": ["device_id", "user_id"]},
                    description="扫码开锁",
                    url="unlock_bike",
                    method="WS"
                ),
                Service(
                    name="关锁服务",
                    params_schema={"required": ["device_id", "user_id"]},
                    description="扫码关锁",
                    url="lock_bike",
                    method="WS"
                ),
                Service(
                    name="查询订单",
                    params_schema={"required": ["user_id"]},
                    description="查询用户的历史订单",
                    url="get_order_list",
                    method="WS"
                )
            ]
            await Service.bulk_create(services)

# 全局单例
db = DBManager()
