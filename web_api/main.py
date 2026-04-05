"""
FastAPI 主应用
临床路径偏离实时预警系统 - REST API
"""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import fastapi
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# 添加 src 目录到路径以导入模块
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from web_api.routes import pathways, patients, alerts, stats, health
from web_api.websocket_manager import WebSocketManager


# 全局 WebSocket 管理器
ws_manager = WebSocketManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    yield
    # 关闭时
    ws_manager.disconnect_all()


def create_app() -> FastAPI:
    """创建 FastAPI 应用"""
    app = FastAPI(
        title="Clinical Pathway Monitor API",
        description="临床路径偏离实时预警系统 - REST API",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # CORS 配置
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 生产环境应限制
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册路由
    app.include_router(health.router, prefix="/api", tags=["健康检查"])
    app.include_router(pathways.router, prefix="/api", tags=["路径定义"])
    app.include_router(patients.router, prefix="/api", tags=["病人路径"])
    app.include_router(alerts.router, prefix="/api", tags=["预警管理"])
    app.include_router(stats.router, prefix="/api", tags=["统计概览"])

    # WebSocket 路由
    app.include_router(alerts.ws_router, prefix="/api", tags=["WebSocket"])

    # 挂载 Web UI 静态文件
    ui_path = project_root / "web_ui"
    if ui_path.exists():
        app.mount("/ui", StaticFiles(directory=str(ui_path), html=True), name="web_ui")

    @app.get("/")
    async def root():
        """API 根路径"""
        return {
            "name": "Clinical Pathway Monitor API",
            "version": "0.1.0",
            "docs": "/api/docs",
            "health": "/api/health",
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "web_api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )