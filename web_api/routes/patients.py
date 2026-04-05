"""
病人路径路由
GET /api/patients/{patient_id}/pathway - 查询指定病人在院路径状态
GET /api/patients - 列出所有在院病人
"""
import json
from typing import List, Optional

import fastapi
from fastapi import APIRouter, HTTPException, Query

from web_api.database import get_db_connection

router = APIRouter()


@router.get("/patients")
async def list_patients(
    dept_code: Optional[str] = Query(None, description="科室编码"),
    status: Optional[str] = Query(None, description="路径状态"),
    limit: int = Query(100, ge=1, le=1000, description="返回数量限制"),
    offset: int = Query(0, ge=0, description="偏移量"),
) -> dict:
    """
    列出所有在院病人

    Args:
        dept_code: 科室编码筛选
        status: 路径状态筛选
        limit: 返回数量限制
        offset: 偏移量

    Returns:
        病人列表及总数
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 构建查询条件
    conditions = []
    params = []

    if dept_code:
        conditions.append("(dept_code = ? OR dept_name LIKE ?)")
        params.extend([dept_code, f"%{dept_code}%"])

    if status:
        conditions.append("status = ?")
        params.append(status)

    where_clause = " AND ".join(conditions) if conditions else "1=1"

    # 查询总数
    cursor.execute(f"SELECT COUNT(*) as total FROM patients WHERE {where_clause}", params)
    total = cursor.fetchone()["total"]

    # 查询病人列表
    cursor.execute(f"""
        SELECT patient_id, patient_name, pathway_id, current_step_index, status,
               dept_code, dept_name, diagnosis, enrolled_at, step_started_at
        FROM patients
        WHERE {where_clause}
        ORDER BY enrolled_at DESC
        LIMIT ? OFFSET ?
    """, (*params, limit, offset))

    rows = cursor.fetchall()
    conn.close()

    patients = []
    for row in rows:
        patients.append({
            "patient_id": row["patient_id"],
            "patient_name": row["patient_name"],
            "pathway_id": row["pathway_id"],
            "current_step_index": row["current_step_index"],
            "status": row["status"],
            "dept_code": row["dept_code"],
            "dept_name": row["dept_name"],
            "diagnosis": row["diagnosis"],
            "enrolled_at": row["enrolled_at"],
            "step_started_at": row["step_started_at"],
        })

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "patients": patients,
    }


@router.get("/patients/{patient_id}/pathway")
async def get_patient_pathway(patient_id: str) -> dict:
    """
    查询指定病人在院路径状态

    Args:
        patient_id: 病人ID

    Returns:
        病人路径详情
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 查询病人信息
    cursor.execute("""
        SELECT patient_id, patient_name, pathway_id, current_step_index, status,
               dept_code, dept_name, diagnosis, enrolled_at, step_started_at, instance_json
        FROM patients
        WHERE patient_id = ?
    """, (patient_id,))

    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail=f"病人不存在: {patient_id}")

    # 查询路径定义
    pathway_id = row["pathway_id"]
    cursor.execute("""
        SELECT pathway_id, name, disease_code, version, description, steps_json
        FROM pathway_definitions
        WHERE pathway_id = ?
    """, (pathway_id,))

    pathway_row = cursor.fetchone()

    # 查询该病人的偏离事件
    cursor.execute("""
        SELECT event_id, pathway_id, step_id, deviation_type, deviation_degree,
               spc_score, detected_at, description, suggested_action, alert_level
        FROM deviation_events
        WHERE patient_id = ?
        ORDER BY detected_at DESC
    """, (patient_id,))

    deviation_rows = cursor.fetchall()

    conn.close()

    # 解析路径步骤
    pathway_steps = []
    current_step_info = None

    if pathway_row:
        steps = json.loads(pathway_row["steps_json"]) if pathway_row["steps_json"] else []
        pathway_steps = steps

        # 获取当前步骤信息
        current_step_index = row["current_step_index"]
        if 0 <= current_step_index < len(steps):
            current_step_info = {
                "index": current_step_index,
                "step_id": steps[current_step_index].get("step_id"),
                "name": steps[current_step_index].get("name"),
                "expected_duration_hours": steps[current_step_index].get("expected_duration_hours"),
                "max_delay_hours": steps[current_step_index].get("max_delay_hours"),
            }

    # 构建偏离事件列表
    deviations = []
    for dev_row in deviation_rows:
        deviations.append({
            "event_id": dev_row["event_id"],
            "pathway_id": dev_row["pathway_id"],
            "step_id": dev_row["step_id"],
            "deviation_type": dev_row["deviation_type"],
            "deviation_degree": dev_row["deviation_degree"],
            "spc_score": dev_row["spc_score"],
            "detected_at": dev_row["detected_at"],
            "description": dev_row["description"],
            "suggested_action": dev_row["suggested_action"],
            "alert_level": dev_row["alert_level"],
        })

    return {
        "patient": {
            "patient_id": row["patient_id"],
            "patient_name": row["patient_name"],
            "status": row["status"],
            "dept_code": row["dept_code"],
            "dept_name": row["dept_name"],
            "diagnosis": row["diagnosis"],
            "enrolled_at": row["enrolled_at"],
            "step_started_at": row["step_started_at"],
        },
        "pathway": {
            "pathway_id": pathway_row["pathway_id"] if pathway_row else None,
            "name": pathway_row["name"] if pathway_row else None,
            "disease_code": pathway_row["disease_code"] if pathway_row else None,
            "steps": pathway_steps,
        } if pathway_row else None,
        "current_step": current_step_info,
        "deviations": deviations,
    }


@router.get("/patients/{patient_id}/deviations")
async def get_patient_deviations(
    patient_id: str,
    limit: int = Query(50, ge=1, le=500, description="返回数量限制"),
) -> dict:
    """
    获取指定病人的偏离事件历史

    Args:
        patient_id: 病人ID
        limit: 返回数量限制

    Returns:
        偏离事件列表
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 查询病人是否存在
    cursor.execute("SELECT patient_id FROM patients WHERE patient_id = ?", (patient_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail=f"病人不存在: {patient_id}")

    # 查询偏离事件
    cursor.execute("""
        SELECT event_id, pathway_id, step_id, deviation_type, deviation_degree,
               spc_score, detected_at, description, suggested_action, alert_level
        FROM deviation_events
        WHERE patient_id = ?
        ORDER BY detected_at DESC
        LIMIT ?
    """, (patient_id, limit))

    rows = cursor.fetchall()
    conn.close()

    deviations = []
    for row in rows:
        deviations.append({
            "event_id": row["event_id"],
            "pathway_id": row["pathway_id"],
            "step_id": row["step_id"],
            "deviation_type": row["deviation_type"],
            "deviation_degree": row["deviation_degree"],
            "spc_score": row["spc_score"],
            "detected_at": row["detected_at"],
            "description": row["description"],
            "suggested_action": row["suggested_action"],
            "alert_level": row["alert_level"],
        })

    return {
        "patient_id": patient_id,
        "total": len(deviations),
        "deviations": deviations,
    }