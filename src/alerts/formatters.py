"""
预警消息格式化器
将 DeviationEvent 渲染为可读预警消息
"""
from datetime import datetime
from typing import Any, Dict, Optional

from src.models.pathway import DeviationEvent
from src.engine.rules import AlertLevel, DeviationType
from src.alerts.rules import AlertRuleEngine
from src.alerts.templates import AlertTemplateRegistry


def format_alert_message(
    deviation_event: DeviationEvent,
    pathway_name: Optional[str] = None,
    step_name: Optional[str] = None,
    dept_name: Optional[str] = None,
    patient_name: Optional[str] = None,
    rule_engine: Optional[AlertRuleEngine] = None,
    template_registry: Optional[AlertTemplateRegistry] = None,
    extra_context: Optional[Dict[str, Any]] = None,
) -> str:
    """
    将 DeviationEvent 渲染为可读预警消息

    Args:
        deviation_event: 偏离事件
        pathway_name: 路径名称（可选）
        step_name: 步骤名称（可选）
        dept_name: 科室名称（可选）
        patient_name: 病人姓名（可选）
        rule_engine: 预警规则引擎（可选，用于获取建议操作）
        template_registry: 消息模板注册表（可选）
        extra_context: 额外上下文变量

    Returns:
        格式化后的预警消息字符串
    """
    # 构建渲染上下文
    context: Dict[str, Any] = {
        "patient_id": deviation_event.patient_id or "未知",
        "patient_name": patient_name or "未知患者",
        "pathway_id": deviation_event.pathway_id or "未知路径",
        "pathway_name": pathway_name or deviation_event.pathway_id or "未知路径",
        "step_id": deviation_event.step_id or "未知步骤",
        "step_name": step_name or deviation_event.step_id or "未知步骤",
        "dept_name": dept_name or "未知科室",
        "detected_at": deviation_event.detected_at or datetime.now(),
        "deviation_type": _format_deviation_type(deviation_event.deviation_type),
        "deviation_type_raw": deviation_event.deviation_type or "",
        "description": deviation_event.description or "发生临床路径偏离",
        "deviation_degree": deviation_event.deviation_degree or "未知",
        "spc_score": deviation_event.spc_score,
        "alert_level": _format_alert_level(
            deviation_event.spc_score,
            deviation_event.deviation_type
        ),
        "suggested_action": deviation_event.suggested_action or "",
    }

    # 如果没有建议操作，从规则引擎获取
    if not context["suggested_action"] and rule_engine:
        context["suggested_action"] = rule_engine.get_suggested_action(
            deviation_event.deviation_type or ""
        )

    # 添加额外上下文
    if extra_context:
        context.update(extra_context)

    # 尝试使用模板注册表渲染
    if template_registry:
        return template_registry.render_message(
            deviation_type=deviation_event.deviation_type,
            alert_level=context["alert_level"],
            context=context,
        )

    # 回退到简单格式化
    return _format_simple_message(context)


def _format_deviation_type(deviation_type: Optional[str]) -> str:
    """格式化偏离类型为中文描述"""
    if not deviation_type:
        return "未知偏离"
    try:
        dev_type = DeviationType(deviation_type)
        return dev_type.description
    except ValueError:
        return "未知偏离"


def _format_alert_level(spc_score: float, deviation_type: Optional[str]) -> str:
    """根据 SPC 分数和偏离类型确定预警级别"""
    level = AlertLevel.from_score(spc_score)
    return level.value


def _format_simple_message(context: Dict[str, Any]) -> str:
    """生成简单的预警消息（无模板时使用）"""
    alert_level = context["alert_level"]
    level_emoji = {
        "URGENT": "🚨",
        "CRITICAL": "⚠️",
        "WARNING": "⏰",
        "INFO": "ℹ️",
    }.get(alert_level, "📋")

    return (
        f"{level_emoji}【临床路径{alert_level}预警】\n"
        f"患者：{context['patient_name']}（ID：{context['patient_id']}）\n"
        f"科室：{context['dept_name']}\n"
        f"路径：{context['pathway_name']}\n"
        f"发生时间：{_format_datetime(context['detected_at'])}\n"
        f"\n"
        f"偏离类型：{context['deviation_type']}\n"
        f"偏离步骤：{context['step_name']}\n"
        f"偏离描述：{context['description']}\n"
        f"偏离分数：{context['spc_score']:.1f}分\n"
        f"预警级别：{alert_level}\n"
        f"\n"
        f"📋 建议操作：\n"
        f"{context['suggested_action']}"
    )


def _format_datetime(dt: Any) -> str:
    """格式化日期时间为字符串"""
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return str(dt)


def format_alert_brief(
    deviation_event: DeviationEvent,
    patient_name: Optional[str] = None,
) -> str:
    """
    生成简短的预警摘要（一行文字）

    Args:
        deviation_event: 偏离事件
        patient_name: 病人姓名

    Returns:
        简短的预警摘要
    """
    level = AlertLevel.from_score(deviation_event.spc_score)
    level_str = level.value
    dev_type = _format_deviation_type(deviation_event.deviation_type)
    name = patient_name or deviation_event.patient_id or "患者"
    step = deviation_event.step_id or "未知步骤"

    return (
        f"[{level_str}] {name} 在步骤「{step}」发生"
        f"{dev_type}，偏离分数 {deviation_event.spc_score:.0f}分"
    )


def format_escalation_message(
    original_alert: str,
    escalation_level: str,
    new_targets: list,
) -> str:
    """
    生成预警升级消息

    Args:
        original_alert: 原始预警消息
        escalation_level: 升级后的预警级别
        new_targets: 新增的升级目标角色列表

    Returns:
        升级消息文本
    """
    target_names = [t.role for t in new_targets]
    targets_str = "、".join(target_names)

    return (
        f"\n"
        f"━━━ 【预警升级】━━━\n"
        f"原预警已升级为 {escalation_level} 级别\n"
        f"新增通知对象：{targets_str}\n"
        f"\n"
        f"【原始预警内容】\n"
        f"{original_alert}"
    )
