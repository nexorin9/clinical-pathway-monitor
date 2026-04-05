"""
健康检查路由
GET /api/health - 健康检查接口
"""
import os
import sqlite3
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from web_api.database import get_db_path


class HealthStatus(BaseModel):
    status: str
    database: str
    database_exists: bool
    version: str


router = APIRouter()


@router.get("/health")
async def health_check() -> HealthStatus:
    """
    健康检查接口

    供 Docker healthcheck 和负载均衡使用
    检查数据库连接是否正常
    """
    db_path = get_db_path()
    db_exists = db_path.exists()

    db_status = "ok"
    if db_exists:
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.execute("SELECT COUNT(*) FROM pathway_definitions")
            conn.close()
        except Exception:
            db_status = "error"
    else:
        db_status = "not_initialized"

    # 尝试导入 src 模块验证依赖
    dependency_status = "ok"
    try:
        import yaml
        import fastapi
        import uvicorn
    except ImportError as e:
        dependency_status = f"missing: {e}"

    overall_status = "ok"
    if db_status != "ok" or dependency_status != "ok":
        overall_status = "degraded"

    return HealthStatus(
        status=overall_status,
        database=db_status,
        database_exists=db_exists,
        version="0.1.0",
    )


@router.get("/health/ready")
async def readiness_check() -> dict:
    """
    就绪检查

    检查系统是否准备好接收流量
    """
    db_path = get_db_path()

    if not db_path.exists():
        return {"ready": False, "reason": "Database not initialized"}

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        conn.close()
        return {"ready": True}
    except Exception as e:
        return {"ready": False, "reason": str(e)}


@router.get("/health/live")
async def liveness_check() -> dict:
    """
    存活检查

    简单的存活确认，不检查外部依赖
    """
    return {"alive": True}