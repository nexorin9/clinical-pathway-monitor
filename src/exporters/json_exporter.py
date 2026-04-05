"""
JSON 格式导出器
将预警列表导出为结构化 JSON 格式
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def export_alerts_json(
    alerts: List[Dict[str, Any]],
    output_path: Optional[str] = None,
    include_metadata: bool = True
) -> str:
    """
    将预警列表导出为 JSON 格式

    Args:
        alerts: 预警列表
        output_path: 输出文件路径（可选，如果为 None 则返回 JSON 字符串）
        include_metadata: 是否包含元数据（生成时间、总数等）

    Returns:
        JSON 字符串（如果指定 output_path 则同时写入文件）
    """
    output = {}

    if include_metadata:
        output["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "total_count": len(alerts),
            "format": "json",
            "version": "1.0"
        }

    # 按预警级别分组统计
    level_counts: Dict[str, int] = {}
    type_counts: Dict[str, int] = {}
    for alert in alerts:
        level = alert.get("alert_level", "UNKNOWN")
        level_counts[level] = level_counts.get(level, 0) + 1

        dev_type = alert.get("deviation_type", "UNKNOWN")
        type_counts[dev_type] = type_counts.get(dev_type, 0) + 1

    if include_metadata:
        output["statistics"] = {
            "by_level": level_counts,
            "by_type": type_counts
        }

    # 预警列表
    output["alerts"] = alerts

    # 格式化输出
    json_str = json.dumps(
        output,
        ensure_ascii=False,
        indent=2,
        default=_json_serializer
    )

    if output_path:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(json_str)

    return json_str


def _json_serializer(obj: Any) -> Any:
    """JSON 序列化辅助函数，处理 datetime 等特殊类型"""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if hasattr(obj, "__dict__"):
        return obj.__dict__
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")