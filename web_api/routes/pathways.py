"""
路径定义路由
GET /api/pathways - 获取所有路径定义列表
POST /api/pathways - 导入新路径定义
GET /api/pathways/{pathway_id} - 获取指定路径定义详情
"""
import json
from typing import List, Optional

import fastapi
import yaml
from fastapi import APIRouter, HTTPException, UploadFile, File

from web_api.database import get_db_connection, get_db_path

router = APIRouter()


@router.get("/pathways")
async def list_pathways() -> List[dict]:
    """
    获取所有路径定义列表

    Returns:
        路径定义列表
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT pathway_id, name, disease_code, version, description, created_at, updated_at
        FROM pathway_definitions
        ORDER BY name
    """)

    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "pathway_id": row["pathway_id"],
            "name": row["name"],
            "disease_code": row["disease_code"],
            "version": row["version"],
            "description": row["description"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


@router.get("/pathways/{pathway_id}")
async def get_pathway(pathway_id: str) -> dict:
    """
    获取指定路径定义详情

    Args:
        pathway_id: 路径ID

    Returns:
        路径定义详情（含步骤列表）
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT pathway_id, name, disease_code, version, description, steps_json, created_at, updated_at
        FROM pathway_definitions
        WHERE pathway_id = ?
    """, (pathway_id,))

    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail=f"路径定义不存在: {pathway_id}")

    steps = json.loads(row["steps_json"]) if row["steps_json"] else []

    return {
        "pathway_id": row["pathway_id"],
        "name": row["name"],
        "disease_code": row["disease_code"],
        "version": row["version"],
        "description": row["description"],
        "steps": steps,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.post("/pathways")
async def create_pathway(pathway_data: dict) -> dict:
    """
    创建或更新路径定义

    Args:
        pathway_data: 路径定义数据

    Returns:
        创建结果
    """
    pathway_id = pathway_data.get("pathway_id")
    if not pathway_id:
        raise HTTPException(status_code=400, detail="pathway_id 不能为空")

    conn = get_db_connection()
    cursor = conn.cursor()

    steps = pathway_data.get("steps", [])
    steps_json = json.dumps(steps, ensure_ascii=False)

    try:
        cursor.execute("""
            INSERT OR REPLACE INTO pathway_definitions
            (pathway_id, name, disease_code, version, description, steps_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            pathway_id,
            pathway_data.get("name", ""),
            pathway_data.get("disease_code", ""),
            pathway_data.get("version", "1.0"),
            pathway_data.get("description", ""),
            steps_json,
        ))
        conn.commit()
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=500, detail=f"创建路径定义失败: {str(e)}")

    conn.close()
    return {"message": "路径定义创建成功", "pathway_id": pathway_id}


@router.delete("/pathways/{pathway_id}")
async def delete_pathway(pathway_id: str) -> dict:
    """
    删除路径定义

    Args:
        pathway_id: 路径ID

    Returns:
        删除结果
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT pathway_id FROM pathway_definitions WHERE pathway_id = ?", (pathway_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail=f"路径定义不存在: {pathway_id}")

    cursor.execute("DELETE FROM pathway_definitions WHERE pathway_id = ?", (pathway_id,))
    conn.commit()
    conn.close()

    return {"message": "路径定义删除成功", "pathway_id": pathway_id}


@router.post("/pathways/import")
async def import_pathways_from_yaml(file: UploadFile = File(...)) -> dict:
    """
    从 YAML 文件导入路径定义

    Args:
        file: YAML 文件

    Returns:
        导入结果
    """
    if not file.filename.endswith((".yaml", ".yml")):
        raise HTTPException(status_code=400, detail="只支持 .yaml 或 .yml 文件")

    content = await file.read()

    try:
        data = yaml.safe_load(content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"YAML 解析失败: {str(e)}")

    pathways = []
    if "pathway_id" in data:
        pathways.append(data)
    elif "pathways" in data:
        pathways.extend(data["pathways"])

    if not pathways:
        raise HTTPException(status_code=400, detail="未找到有效的路径定义")

    conn = get_db_connection()
    cursor = conn.cursor()
    imported = 0

    for pathway in pathways:
        pathway_id = pathway.get("pathway_id")
        if not pathway_id:
            continue

        steps = pathway.get("steps", [])
        steps_json = json.dumps(steps, ensure_ascii=False)

        try:
            cursor.execute("""
                INSERT OR REPLACE INTO pathway_definitions
                (pathway_id, name, disease_code, version, description, steps_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                pathway_id,
                pathway.get("name", ""),
                pathway.get("disease_code", ""),
                pathway.get("version", "1.0"),
                pathway.get("description", ""),
                steps_json,
            ))
            imported += 1
        except Exception:
            continue

    conn.commit()
    conn.close()

    return {"message": f"成功导入 {imported} 个路径定义", "imported": imported}