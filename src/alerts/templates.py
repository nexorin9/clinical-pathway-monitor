"""
预警消息模板
定义预警消息模板，支持变量插值
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class AlertTemplate:
    """
    预警消息模板

    Attributes:
        template_id: 模板唯一标识
        name: 模板名称
        content: 模板内容，支持变量插值
        variables: 支持的变量列表
        alert_level: 适用的预警级别
        deviation_type: 适用的偏离类型（可选，为空则适用于所有类型）
    """
    template_id: str
    name: str
    content: str
    variables: List[str] = field(default_factory=list)
    alert_level: Optional[str] = None
    deviation_type: Optional[str] = None

    # 模板变量正则表达式
    VARIABLE_PATTERN = re.compile(r'\{\{(\w+)\}\}')

    def render(self, context: Dict[str, Any]) -> str:
        """
        渲染模板，将变量替换为实际值

        Args:
            context: 变量上下文字典

        Returns:
            渲染后的消息字符串
        """
        result = self.content

        # 遍历所有匹配的变量
        for match in self.VARIABLE_PATTERN.finditer(self.content):
            var_name = match.group(1)
            if var_name in context:
                value = context[var_name]
                # 处理 None 值
                if value is None:
                    value = "未知"
                # 处理日期时间格式化
                elif isinstance(value, datetime):
                    value = value.strftime("%Y-%m-%d %H:%M:%S")
                # 处理列表或对象
                elif not isinstance(value, (str, int, float, bool)):
                    value = str(value)
                result = result.replace(match.group(0), str(value))
            else:
                # 未找到变量，使用占位符提示
                result = result.replace(match.group(0), f"[[{var_name}]]")

        return result

    def extract_variables(self) -> List[str]:
        """从模板内容中提取所有变量名"""
        return self.VARIABLE_PATTERN.findall(self.content)


class AlertTemplateRegistry:
    """
    预警消息模板注册表
    管理所有预警消息模板，支持按偏离类型和预警级别查询
    """

    # 默认中文预警模板
    DEFAULT_TEMPLATES = [
        # 跳步骤模板
        AlertTemplate(
            template_id="T001",
            name="跳步骤预警",
            content=(
                "【临床路径偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "⚠️ 偏离类型：跳步骤\n"
                "偏离步骤：{{step_name}}\n"
                "偏离描述：{{description}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "请及时核实处理。"
            ),
            variables=["patient_name", "patient_id", "pathway_name", "detected_at",
                       "step_name", "description", "spc_score", "alert_level", "suggested_action"],
            alert_level="CRITICAL",
            deviation_type="SKIP_STEP"
        ),

        # 延迟模板
        AlertTemplate(
            template_id="T002",
            name="步骤延迟预警",
            content=(
                "【临床路径偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "⏰ 偏离类型：步骤延迟\n"
                "偏离步骤：{{step_name}}\n"
                "预期时长：{{expected_duration}}小时\n"
                "实际时长：{{actual_duration}}小时\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "请关注该患者的后续诊疗安排。"
            ),
            variables=["patient_name", "patient_id", "pathway_name", "detected_at",
                       "step_name", "expected_duration", "actual_duration",
                       "spc_score", "alert_level", "suggested_action"],
            alert_level="WARNING",
            deviation_type="DELAYED"
        ),

        # 漏做模板
        AlertTemplate(
            template_id="T003",
            name="漏做操作预警",
            content=(
                "【临床路径偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "❌ 偏离类型：漏做操作\n"
                "偏离步骤：{{step_name}}\n"
                "漏做项目：{{missing_action}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "⚠️ 请立即核实并补做相关操作。"
            ),
            variables=["patient_name", "patient_id", "pathway_name", "detected_at",
                       "step_name", "missing_action", "spc_score", "alert_level",
                       "suggested_action"],
            alert_level="CRITICAL",
            deviation_type="MISSING_ACTION"
        ),

        # 多做模板
        AlertTemplate(
            template_id="T004",
            name="额外操作提示",
            content=(
                "【临床路径偏离提示】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "ℹ️ 偏离类型：额外操作\n"
                "偏离步骤：{{step_name}}\n"
                "额外操作：{{extra_action}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "请关注该患者是否有特殊病情变化。"
            ),
            variables=["patient_name", "patient_id", "pathway_name", "detected_at",
                       "step_name", "extra_action", "spc_score", "alert_level",
                       "suggested_action"],
            alert_level="INFO",
            deviation_type="EXTRA_ACTION"
        ),

        # 顺序错误模板
        AlertTemplate(
            template_id="T005",
            name="顺序错误预警",
            content=(
                "【临床路径偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "🔄 偏离类型：顺序错误\n"
                "当前步骤：{{current_step}}\n"
                "期望步骤：{{expected_step}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "请核实该患者的诊疗流程。"
            ),
            variables=["patient_name", "patient_id", "pathway_name", "detected_at",
                       "current_step", "expected_step", "spc_score", "alert_level",
                       "suggested_action"],
            alert_level="WARNING",
            deviation_type="WRONG_SEQUENCE"
        ),

        # 通用 CRITICAL 模板
        AlertTemplate(
            template_id="T006",
            name="严重偏离通用模板",
            content=(
                "【⚠️ 临床路径严重偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "科室：{{dept_name}}\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "偏离类型：{{deviation_type}}\n"
                "偏离步骤：{{step_name}}\n"
                "偏离描述：{{description}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "⚠️ 请科室负责人立即关注处理！"
            ),
            variables=["patient_name", "patient_id", "dept_name", "pathway_name",
                       "detected_at", "deviation_type", "step_name", "description",
                       "spc_score", "alert_level", "suggested_action"],
            alert_level="CRITICAL",
            deviation_type=None
        ),

        # 通用 URGENT 模板
        AlertTemplate(
            template_id="T007",
            name="紧急偏离预警模板",
            content=(
                "【🚨 临床路径紧急偏离预警】\n"
                "患者：{{patient_name}}（ID：{{patient_id}}）\n"
                "科室：{{dept_name}}\n"
                "路径：{{pathway_name}}\n"
                "发生时间：{{detected_at}}\n"
                "\n"
                "偏离类型：{{deviation_type}}\n"
                "偏离步骤：{{step_name}}\n"
                "偏离描述：{{description}}\n"
                "偏离分数：{{spc_score}}分\n"
                "预警级别：{{alert_level}}\n"
                "\n"
                "📋 建议操作：\n"
                "{{suggested_action}}\n"
                "\n"
                "🚨 请立即处理并上报医务处！"
            ),
            variables=["patient_name", "patient_id", "dept_name", "pathway_name",
                       "detected_at", "deviation_type", "step_name", "description",
                       "spc_score", "alert_level", "suggested_action"],
            alert_level="URGENT",
            deviation_type=None
        ),

        # 汇总日报模板
        AlertTemplate(
            template_id="T008",
            name="偏离统计日报",
            content=(
                "【临床路径偏离统计日报】\n"
                "统计时间：{{report_date}}\n"
                "统计范围：{{dept_name}}\n"
                "\n"
                "偏离概况：\n"
                "- 总偏离次数：{{total_count}}次\n"
                "- 严重偏离（CRITICAL+）：{{critical_count}}次\n"
                "- 警告偏离（WARNING）：{{warning_count}}次\n"
                "- 提示偏离（INFO）：{{info_count}}次\n"
                "\n"
                "偏离类型分布：\n"
                "{{deviation_distribution}}\n"
                "\n"
                "请各科室质控医师关注并处理。"
            ),
            variables=["report_date", "dept_name", "total_count", "critical_count",
                       "warning_count", "info_count", "deviation_distribution"],
            alert_level=None,
            deviation_type=None
        ),
    ]

    def __init__(self):
        self._templates: Dict[str, AlertTemplate] = {}
        self._templates_by_level: Dict[str, List[AlertTemplate]] = {}
        self._templates_by_type: Dict[str, List[AlertTemplate]] = {}
        # 加载默认模板
        for template in self.DEFAULT_TEMPLATES:
            self.add_template(template)

    def add_template(self, template: AlertTemplate) -> None:
        """添加模板到注册表"""
        self._templates[template.template_id] = template

        # 按预警级别索引
        if template.alert_level:
            if template.alert_level not in self._templates_by_level:
                self._templates_by_level[template.alert_level] = []
            self._templates_by_level[template.alert_level].append(template)

        # 按偏离类型索引
        if template.deviation_type:
            if template.deviation_type not in self._templates_by_type:
                self._templates_by_type[template.deviation_type] = []
            self._templates_by_type[template.deviation_type].append(template)

    def get_template(self, template_id: str) -> Optional[AlertTemplate]:
        """根据模板ID获取模板"""
        return self._templates.get(template_id)

    def get_templates_by_level(self, alert_level: str) -> List[AlertTemplate]:
        """根据预警级别获取模板列表"""
        return self._templates_by_level.get(alert_level, [])

    def get_templates_by_type(self, deviation_type: str) -> List[AlertTemplate]:
        """根据偏离类型获取模板列表"""
        return self._templates_by_type.get(deviation_type, [])

    def find_best_template(
        self,
        deviation_type: Optional[str] = None,
        alert_level: Optional[str] = None
    ) -> Optional[AlertTemplate]:
        """
        根据偏离类型和预警级别查找最匹配的模板

        匹配规则：
        1. 优先精确匹配偏离类型和预警级别
        2. 次选匹配偏离类型（预警级别不限）
        3. 再选匹配预警级别（偏离类型不限）
        4. 最后返回通用模板
        """
        # 优先精确匹配
        if deviation_type and alert_level:
            type_templates = self._templates_by_type.get(deviation_type, [])
            for t in type_templates:
                if t.alert_level == alert_level:
                    return t

        # 次选匹配偏离类型
        if deviation_type:
            type_templates = self._templates_by_type.get(deviation_type, [])
            if type_templates:
                # 返回第一个有预警级别限制的模板
                for t in type_templates:
                    if t.alert_level:
                        return t
                return type_templates[0]

        # 再选匹配预警级别
        if alert_level:
            level_templates = self._templates_by_level.get(alert_level, [])
            if level_templates:
                return level_templates[0]

        # 最后返回 CRITICAL 的通用模板
        critical_templates = self._templates_by_level.get("CRITICAL", [])
        for t in critical_templates:
            if t.deviation_type is None:
                return t

        return None

    def get_all_templates(self) -> List[AlertTemplate]:
        """获取所有模板"""
        return list(self._templates.values())

    def render_message(
        self,
        deviation_type: Optional[str],
        alert_level: Optional[str],
        context: Dict[str, Any]
    ) -> str:
        """
        根据偏离类型和预警级别渲染消息

        Args:
            deviation_type: 偏离类型
            alert_level: 预警级别
            context: 渲染上下文

        Returns:
            渲染后的消息字符串
        """
        template = self.find_best_template(deviation_type, alert_level)
        if template is None:
            return f"【预警】{context.get('description', '发生临床路径偏离')}"
        return template.render(context)
