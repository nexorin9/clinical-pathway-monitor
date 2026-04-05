"""
CSV 格式导出器
将预警列表导出为 CSV 表格格式
"""
import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO
import io


def export_alerts_csv(
    alerts: List[Dict[str, Any]],
    output_path: Optional[str] = None,
    include_header: bool = True
) -> str:
    """
    将预警列表导出为 CSV 格式

    Args:
        alerts: 预警列表
        output_path: 输出文件路径（可选，如果为 None 则返回 CSV 字符串）
        include_header: 是否包含表头

    Returns:
        CSV 字符串（如果指定 output_path 则同时写入文件）
    """
    if not alerts:
        csv_str = ""
        if output_path:
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(csv_str)
        return csv_str

    # 定义 CSV 列
    fieldnames = [
        "event_id",
        "patient_id",
        "patient_name",
        "pathway_id",
        "pathway_name",
        "step_id",
        "step_name",
        "deviation_type",
        "deviation_type_desc",
        "deviation_degree",
        "spc_score",
        "alert_level",
        "dept_code",
        "dept_name",
        "detected_at",
        "description",
        "suggested_action"
    ]

    # 偏离类型中文描述映射
    deviation_type_map = {
        "SKIP_STEP": "跳步骤",
        "DELAYED": "延迟",
        "MISSING_ACTION": "漏做",
        "EXTRA_ACTION": "多做",
        "WRONG_SEQUENCE": "顺序错误"
    }

    # 预警级别中文描述映射
    alert_level_map = {
        "INFO": "提示",
        "WARNING": "警告",
        "CRITICAL": "严重",
        "URGENT": "紧急"
    }

    # 构建输出流
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")

    if include_header:
        writer.writeheader()

    for alert in alerts:
        row = {}

        # 基础字段
        for field in fieldnames:
            if field in alert:
                value = alert[field]
                # 格式化日期时间
                if field == "detected_at" and isinstance(value, str):
                    try:
                        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                        value = dt.strftime("%Y-%m-%d %H:%M:%S")
                    except (ValueError, TypeError):
                        pass
                row[field] = value
            else:
                row[field] = ""

        # 转换偏离类型为中文描述
        dev_type = alert.get("deviation_type", "")
        row["deviation_type_desc"] = deviation_type_map.get(dev_type, dev_type)

        # 转换预警级别为中文描述
        level = alert.get("alert_level", "")
        row["alert_level"] = alert_level_map.get(level, level)

        # 如果有 pathway_definition，提取路径名称
        pathway_def = alert.get("pathway_definition")
        if pathway_def and isinstance(pathway_def, dict):
            row["pathway_name"] = pathway_def.get("name", pathway_def.get("pathway_id", ""))

        writer.writerow(row)

    csv_str = output.getvalue()
    output.close()

    if output_path:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8", newline="") as f:
            f.write(csv_str)

    return csv_str