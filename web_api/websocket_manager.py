"""
WebSocket 连接管理器
管理实时预警推送的 WebSocket 连接
"""
import asyncio
import json
from typing import Dict, List, Set

from fastapi import WebSocket


class WebSocketManager:
    """WebSocket 连接管理器"""

    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, channel: str = "alerts"):
        """连接 WebSocket"""
        await websocket.accept()
        if channel not in self.active_connections:
            self.active_connections[channel] = set()
        self.active_connections[channel].add(websocket)

    def disconnect(self, websocket: WebSocket, channel: str = "alerts"):
        """断开 WebSocket 连接"""
        if channel in self.active_connections:
            self.active_connections[channel].discard(websocket)
            if not self.active_connections[channel]:
                del self.active_connections[channel]

    async def broadcast(self, message: dict, channel: str = "alerts"):
        """
        广播消息到指定频道的所有连接

        Args:
            message: 要广播的消息字典
            channel: 频道名称
        """
        if channel not in self.active_connections:
            return

        disconnected = set()
        for connection in self.active_connections[channel]:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.add(connection)

        # 清理断开的连接
        for conn in disconnected:
            self.active_connections[channel].discard(conn)

    async def send_personal(self, websocket: WebSocket, message: dict):
        """发送消息到指定连接"""
        try:
            await websocket.send_json(message)
        except Exception:
            pass

    def disconnect_all(self):
        """断开所有连接"""
        self.active_connections.clear()

    def get_connection_count(self, channel: str = "alerts") -> int:
        """获取指定频道的连接数"""
        return len(self.active_connections.get(channel, set()))

    def get_total_connections(self) -> int:
        """获取所有频道的连接总数"""
        return sum(len(conns) for conns in self.active_connections.values())


# 全局 WebSocket 管理器实例
ws_manager = WebSocketManager()