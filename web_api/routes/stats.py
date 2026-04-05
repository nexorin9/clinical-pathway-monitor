"""
统计概览路由
GET /api/stats/department - 各科室当前偏离统计概览
GET /api/stats/overview - 全局预警统计
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Query

from web_api.database import get_db_connection

router = APIRouter()


@router.get("/stats/department")
async def get_department_stats() -> dict:
    """
    各科室当前偏离统计概览

    Returns:
        各科室的在院病人数、偏离事件数、预警级别分布
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 按科室统计在院病人
    cursor.execute("""
        SELECT dept_code, dept_name, COUNT(*) as patient_count
        FROM patients
        WHERE status IN ('enrolled', 'in_progress')
        GROUP BY dept_code, dept_name
        ORDER BY patient_count DESC
    """)

    dept_patients = {
        row["dept_code"]: {
            "dept_code": row["dept_code"],
            "dept_name": row["dept_name"],
            "patient_count": row["patient_count"],
        }
        for row in cursor.fetchall()
    }

    # 按科室统计偏离事件（最近7天）
    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT p.dept_code, p.dept_name,
               a.alert_level, COUNT(*) as deviation_count
        FROM deviation_events a
        LEFT JOIN patients p ON a.patient_id = p.patient_id
        WHERE DATE(a.detected_at) >= ?
        GROUP BY p.dept_code, p.dept_name, a.alert_level
    """, (seven_days_ago,))

    for row in cursor.fetchall():
        dept_code = row["dept_code"]
        if dept_code and dept_code in dept_patients:
            if "deviations" not in dept_patients[dept_code]:
                dept_patients[dept_code]["deviations"] = {}
            dept_patients[dept_code]["deviations"][row["alert_level"]] = row["deviation_count"]

    # 按科室统计偏离事件（未解决的）
    cursor.execute("""
        SELECT p.dept_code, p.dept_name,
               a.alert_level, COUNT(*) as active_count
        FROM deviation_events a
        LEFT JOIN patients p ON a.patient_id = p.patient_id
        WHERE p.status IN ('enrolled', 'in_progress')
        GROUP BY p.dept_code, p.dept_name, a.alert_level
    """)

    for row in cursor.fetchall():
        dept_code = row["dept_code"]
        if dept_code and dept_code in dept_patients:
            if "active_alerts" not in dept_patients[dept_code]:
                dept_patients[dept_code]["active_alerts"] = {}
            dept_patients[dept_code]["active_alerts"][row["alert_level"]] = row["active_count"]

    conn.close()

    # 转换为列表
    dept_list = list(dept_patients.values())

    return {
        "total_departments": len(dept_list),
        "departments": dept_list,
    }


@router.get("/stats/overview")
async def get_overview_stats() -> dict:
    """
    全局预警统计概览

    Returns:
        全局统计数据：病人数、路径数、预警统计、SPC分数分布
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 病人统计
    cursor.execute("""
        SELECT status, COUNT(*) as count
        FROM patients
        GROUP BY status
    """)
    patient_status = {row["status"]: row["count"] for row in cursor.fetchall()}

    total_patients = sum(patient_status.values())
    active_patients = patient_status.get("enrolled", 0) + patient_status.get("in_progress", 0)

    # 路径定义统计
    cursor.execute("SELECT COUNT(*) as count FROM pathway_definitions")
    total_pathways = cursor.fetchone()["count"]

    # 偏离事件统计（今天）
    today = datetime.now().strftime("%Y-%m-%d")
    cursor.execute("""
        SELECT COUNT(*) as count FROM deviation_events
        WHERE DATE(detected_at) = ?
    """, (today,))
    today_alerts = cursor.fetchone()["count"]

    # 偏离事件统计（最近7天）
    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    cursor.execute("""
        SELECT COUNT(*) as count FROM deviation_events
        WHERE DATE(detected_at) >= ?
    """, (seven_days_ago,))
    week_alerts = cursor.fetchone()["count"]

    # 按预警级别统计（今天）
    cursor.execute("""
        SELECT alert_level, COUNT(*) as count
        FROM deviation_events
        WHERE DATE(detected_at) = ?
        GROUP BY alert_level
    """, (today,))
    today_by_level = {row["alert_level"]: row["count"] for row in cursor.fetchall()}

    # SPC 分数分布（今天）
    cursor.execute("""
        SELECT
            CASE
                WHEN spc_score >= 80 THEN 'URGENT'
                WHEN spc_score >= 60 THEN 'CRITICAL'
                WHEN spc_score >= 40 THEN 'WARNING'
                ELSE 'INFO'
            END as level,
            COUNT(*) as count
        FROM deviation_events
        WHERE DATE(detected_at) = ?
        GROUP BY level
    """, (today,))
    spc_distribution = {row["level"]: row["count"] for row in cursor.fetchall()}

    # 按偏离类型统计（今天）
    cursor.execute("""
        SELECT deviation_type, COUNT(*) as count
        FROM deviation_events
        WHERE DATE(detected_at) = ?
        GROUP BY deviation_type
    """, (today,))
    today_by_type = {row["deviation_type"]: row["count"] for row in cursor.fetchall()}

    # 平均 SPC 分数（今天）
    cursor.execute("""
        SELECT AVG(spc_score) as avg_score
        FROM deviation_events
        WHERE DATE(detected_at) = ?
    """, (today,))
    avg_score_row = cursor.fetchone()
    avg_spc_score = avg_score_row["avg_score"] if avg_score_row["avg_score"] else 0

    conn.close()

    return {
        "patients": {
            "total": total_patients,
            "active": active_patients,
            "by_status": patient_status,
        },
        "pathways": {
            "total": total_pathways,
        },
        "alerts": {
            "today": today_alerts,
            "this_week": week_alerts,
            "today_by_level": today_by_level,
            "today_by_type": today_by_type,
            "avg_spc_score": round(avg_spc_score, 2),
            "spc_distribution": spc_distribution,
        },
    }


@router.get("/stats/trends")
async def get_trends(
    days: int = Query(7, ge=1, le=30, description="统计天数"),
) -> dict:
    """
    预警趋势统计

    Args:
        days: 统计天数（1-30）

    Returns:
        每日预警数量趋势
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT DATE(detected_at) as date,
               alert_level, COUNT(*) as count
        FROM deviation_events
        WHERE DATE(detected_at) >= ?
        GROUP BY DATE(detected_at), alert_level
        ORDER BY date
    """, (start_date,))

    rows = cursor.fetchall()

    # 按日期聚合
    trends = {}
    for row in rows:
        date = row["date"]
        if date not in trends:
            trends[date] = {"date": date, "total": 0}
        trends[date][row["alert_level"]] = row["count"]
        trends[date]["total"] += row["count"]

    conn.close()

    return {
        "days": days,
        "trends": list(trends.values()),
    }