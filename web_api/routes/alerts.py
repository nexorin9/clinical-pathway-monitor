"""
预警管理路由
GET /api/alerts - 预警历史查询（多维度筛选）
WebSocket /api/ws/alerts - 实时预警推送
"""
import json
from datetime import datetime
from typing import List, Optional

import fastapi
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect

from web_api.database import get_db_connection
from web_api.websocket_manager import ws_manager

router = APIRouter()
ws_router = APIRouter()


# 偏离类型中文映射
DEVIATION_TYPE_MAP = {
    "SKIP_STEP": "跳步骤",
    "DELAYED": "延迟",
    "MISSING_ACTION": "漏做",
    "EXTRA_ACTION": "多做",
    "WRONG_SEQUENCE": "顺序错误",
}

# 预警级别中文映射
ALERT_LEVEL_MAP = {
    "INFO": "提示",
    "WARNING": "警告",
    "CRITICAL": "严重",
    "URGENT": "紧急",
}


@router.get("/alerts")
async def list_alerts(
    level: Optional[str] = Query(None, description="预警级别筛选"),
    pathway_id: Optional[str] = Query(None, description="路径ID筛选"),
    dept_code: Optional[str] = Query(None, description="科室编码筛选"),
    from_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)"),
    patient_id: Optional[str] = Query(None, description="病人ID筛选"),
    deviation_type: Optional[str] = Query(None, description="偏离类型筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
) -> dict:
    """
    预警历史查询

    支持多维度筛选：预警级别、路径ID、科室、日期范围、病人ID、偏离类型
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 构建查询条件
    conditions = []
    params = []

    if level:
        conditions.append("a.alert_level = ?")
        params.append(level)

    if pathway_id:
        conditions.append("a.pathway_id = ?")
        params.append(pathway_id)

    if dept_code:
        conditions.append("p.dept_code = ?")
        params.append(dept_code)

    if patient_id:
        conditions.append("a.patient_id = ?")
        params.append(patient_id)

    if deviation_type:
        conditions.append("a.deviation_type = ?")
        params.append(deviation_type)

    if from_date:
        conditions.append("DATE(a.detected_at) >= ?")
        params.append(from_date)

    if to_date:
        conditions.append("DATE(a.detected_at) <= ?")
        params.append(to_date)

    where_clause = " AND ".join(conditions) if conditions else "1=1"

    # 查询总数
    cursor.execute(f"""
        SELECT COUNT(*) as total
        FROM deviation_events a
        LEFT JOIN patients p ON a.patient_id = p.patient_id
        WHERE {where_clause}
    """, params)
    total = cursor.fetchone()["total"]

    # 计算偏移量
    offset = (page - 1) * page_size

    # 查询预警列表
    cursor.execute(f"""
        SELECT a.event_id, a.patient_id, a.pathway_id, a.step_id, a.deviation_type,
               a.deviation_degree, a.spc_score, a.detected_at, a.description,
               a.suggested_action, a.alert_level,
               p.patient_name, p.dept_code, p.dept_name,
               pd.name as pathway_name
        FROM deviation_events a
        LEFT JOIN patients p ON a.patient_id = p.patient_id
        LEFT JOIN pathway_definitions pd ON a.pathway_id = pd.pathway_id
        WHERE {where_clause}
        ORDER BY a.detected_at DESC
        LIMIT ? OFFSET ?
    """, (*params, page_size, offset))

    rows = cursor.fetchall()
    conn.close()

    alerts = []
    for row in rows:
        deviation_type_cn = DEVIATION_TYPE_MAP.get(row["deviation_type"], row["deviation_type"])
        alert_level_cn = ALERT_LEVEL_MAP.get(row["alert_level"], row["alert_level"])

        alerts.append({
            "event_id": row["event_id"],
            "patient_id": row["patient_id"],
            "patient_name": row["patient_name"],
            "pathway_id": row["pathway_id"],
            "pathway_name": row["pathway_name"],
            "step_id": row["step_id"],
            "deviation_type": row["deviation_type"],
            "deviation_type_cn": deviation_type_cn,
            "deviation_degree": row["deviation_degree"],
            "spc_score": row["spc_score"],
            "detected_at": row["detected_at"],
            "description": row["description"],
            "suggested_action": row["suggested_action"],
            "alert_level": row["alert_level"],
            "alert_level_cn": alert_level_cn,
            "dept_code": row["dept_code"],
            "dept_name": row["dept_name"],
        })

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "alerts": alerts,
    }


@router.get("/alerts/stats")
async def get_alerts_stats(
    from_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)"),
) -> dict:
    """
    获取预警统计信息

    Returns:
        按级别、类型、科室的统计数据
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 构建日期条件
    date_condition = ""
    params = []
    if from_date:
        date_condition += " AND DATE(a.detected_at) >= ?"
        params.append(from_date)
    if to_date:
        date_condition += " AND DATE(a.detected_at) <= ?"
        params.append(to_date)

    # 按预警级别统计
    cursor.execute(f"""
        SELECT alert_level, COUNT(*) as count
        FROM deviation_events a
        WHERE 1=1 {date_condition}
        GROUP BY alert_level
    """, params)

    level_stats = {row["alert_level"]: row["count"] for row in cursor.fetchall()}

    # 按偏离类型统计
    cursor.execute(f"""
        SELECT deviation_type, COUNT(*) as count
        FROM deviation_events a
        WHERE 1=1 {date_condition}
        GROUP BY deviation_type
    """, params)

    type_stats = {row["deviation_type"]: row["count"] for row in cursor.fetchall()}

    # 按科室统计
    cursor.execute(f"""
        SELECT p.dept_code, p.dept_name, COUNT(*) as count
        FROM deviation_events a
        LEFT JOIN patients p ON a.patient_id = p.patient_id
        WHERE p.dept_code IS NOT NULL {date_condition}
        GROUP BY p.dept_code, p.dept_name
        ORDER BY count DESC
    """, params)

    dept_stats = [
        {"dept_code": row["dept_code"], "dept_name": row["dept_name"], "count": row["count"]}
        for row in cursor.fetchall()
    ]

    # 按路径统计
    cursor.execute(f"""
        SELECT a.pathway_id, pd.name, COUNT(*) as count
        FROM deviation_events a
        LEFT JOIN pathway_definitions pd ON a.pathway_id = pd.pathway_id
        WHERE 1=1 {date_condition}
        GROUP BY a.pathway_id
        ORDER BY count DESC
    """, params)

    pathway_stats = [
        {"pathway_id": row["pathway_id"], "pathway_name": row["name"], "count": row["count"]}
        for row in cursor.fetchall()
    ]

    # 总数
    cursor.execute(f"SELECT COUNT(*) as total FROM deviation_events a WHERE 1=1 {date_condition}", params)
    total = cursor.fetchone()["total"]

    conn.close()

    return {
        "total": total,
        "by_level": level_stats,
        "by_type": type_stats,
        "by_department": dept_stats,
        "by_pathway": pathway_stats,
    }


@ws_router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket):
    """
    WebSocket 实时预警推送

    客户端连接后可实时接收新的预警事件
    """
    await ws_manager.connect(websocket, channel="alerts")
    try:
        while True:
            # 保持连接，可以接收客户端消息
            data = await websocket.receive_text()
            # 客户端可以发送消息，如 ping
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, channel="alerts")
    except Exception:
        ws_manager.disconnect(websocket, channel="alerts")


async def push_alert(alert_data: dict):
    """
    推送新预警到所有 WebSocket 客户端

    Args:
        alert_data: 预警数据
    """
    deviation_type = alert_data.get("deviation_type", "")
    alert_level = alert_data.get("alert_level", "")

    # 添加中文映射
    alert_data["deviation_type_cn"] = DEVIATION_TYPE_MAP.get(deviation_type, deviation_type)
    alert_data["alert_level_cn"] = ALERT_LEVEL_MAP.get(alert_level, alert_level)

    await ws_manager.broadcast(alert_data, channel="alerts")