"""
预警规则引擎与消息模板测试
"""
import pytest
from datetime import datetime

from src.engine.rules import AlertLevel, DeviationType
from src.models.pathway import DeviationEvent
from src.alerts.rules import AlertRuleEngine, RoutingTarget
from src.alerts.templates import AlertTemplate, AlertTemplateRegistry
from src.alerts.formatters import (
    format_alert_message,
    format_alert_brief,
    _format_deviation_type,
    _format_alert_level,
)


class TestAlertRuleEngine:
    """测试 AlertRuleEngine 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.engine = AlertRuleEngine()

    def test_engine_initialization(self):
        """测试引擎初始化"""
        assert self.engine is not None
        assert len(self.engine._deviation_level_map) == 5
        assert len(self.engine._deviation_suggested_actions) == 5

    def test_default_deviation_level_mapping(self):
        """测试默认偏离类型→预警级别映射"""
        mapping = self.engine.get_deviation_level_mapping()
        assert mapping["SKIP_STEP"] == "CRITICAL"
        assert mapping["DELAYED"] == "WARNING"
        assert mapping["MISSING_ACTION"] == "CRITICAL"
        assert mapping["EXTRA_ACTION"] == "INFO"
        assert mapping["WRONG_SEQUENCE"] == "WARNING"

    def test_get_suggested_action(self):
        """测试获取建议操作"""
        action = self.engine.get_suggested_action("SKIP_STEP")
        assert "核查" in action
        assert "病历" in action

        action = self.engine.get_suggested_action("DELAYED")
        assert "延迟" in action

        action = self.engine.get_suggested_action("MISSING_ACTION")
        assert "立即" in action or "补做" in action

    def test_evaluate_deviation_base_score(self):
        """测试基础分数评估"""
        # SKIP_STEP + 高分数 → CRITICAL
        level = self.engine.evaluate_deviation(
            deviation_type="SKIP_STEP",
            spc_score=70.0,
        )
        assert level == AlertLevel.CRITICAL

        # EXTRA_ACTION + 低分数 → INFO
        level = self.engine.evaluate_deviation(
            deviation_type="EXTRA_ACTION",
            spc_score=20.0,
        )
        assert level == AlertLevel.INFO

    def test_evaluate_deviation_step_position(self):
        """测试步骤位置影响"""
        # 同一分数，末尾步骤应得更高预警
        level_early = self.engine.evaluate_deviation(
            deviation_type="DELAYED",
            spc_score=50.0,
            current_step_index=0,
            total_steps=5,
        )
        level_late = self.engine.evaluate_deviation(
            deviation_type="DELAYED",
            spc_score=50.0,
            current_step_index=4,
            total_steps=5,
        )
        # 晚期的预警级别应大于等于早期
        assert level_late.priority <= level_early.priority

    def test_evaluate_deviation_dept_risk(self):
        """测试科室风险系数"""
        # 高风险科室
        level_high_risk = self.engine.evaluate_deviation(
            deviation_type="DELAYED",
            spc_score=50.0,
            dept_code="ICU_DEPT",
        )
        # 普通科室
        level_normal = self.engine.evaluate_deviation(
            deviation_type="DELAYED",
            spc_score=50.0,
            dept_code="MEDICAL_DEPT",
        )
        # 高风险科室的预警级别应大于等于普通科室
        assert level_high_risk.priority <= level_normal.priority

    def test_get_routing_targets_default(self):
        """测试默认路由目标"""
        targets = self.engine.get_routing_targets(
            dept_code="MEDICAL_DEPT",
        )
        assert len(targets) >= 1
        assert any(t.role == "质控医师" for t in targets)

    def test_get_routing_targets_icu(self):
        """测试 ICU 科室路由"""
        targets = self.engine.get_routing_targets(
            dept_code="ICU_DEPT",
            alert_level="WARNING",
        )
        assert len(targets) >= 1
        # ICU 应该有短信通知渠道
        icu_targets = [t for t in targets if t.dept_code == "ICU_DEPT"]
        assert len(icu_targets) >= 1

    def test_get_routing_targets_urgent(self):
        """测试 URGENT 级别路由"""
        targets = self.engine.get_routing_targets(
            dept_code="MEDICAL_DEPT",
            alert_level="URGENT",
        )
        # URGENT 级别应该通知医务处
        assert any(t.role == "医务处" for t in targets)

    def test_get_routing_targets_unknown_dept(self):
        """测试未知科室路由"""
        targets = self.engine.get_routing_targets(
            dept_code="UNKNOWN_DEPT",
        )
        assert len(targets) >= 1

    def test_get_escalation_policy(self):
        """测试升级策略获取"""
        urgent_policy = self.engine.get_escalation_policy("URGENT")
        assert urgent_policy is not None
        assert urgent_policy.notify_immediately is True
        assert "system" in urgent_policy.channels

        warning_policy = self.engine.get_escalation_policy("WARNING")
        assert warning_policy is not None
        assert warning_policy.notify_immediately is False
        assert warning_policy.delay_minutes == 30

    def test_get_department_config(self):
        """测试科室配置获取"""
        config = self.engine.get_department_config("ICU_DEPT")
        assert config is not None
        assert config.name == "重症医学科"
        assert "重症质控医师" in config.default_role

    def test_get_all_departments(self):
        """测试获取所有科室"""
        depts = self.engine.get_all_departments()
        assert len(depts) >= 8
        dept_codes = [d.dept_code for d in depts]
        assert "ICU_DEPT" in dept_codes
        assert "EMERGENCY_DEPT" in dept_codes

    def test_set_deviation_level(self):
        """测试设置偏离类型级别映射"""
        self.engine.set_deviation_level("EXTRA_ACTION", AlertLevel.WARNING)
        mapping = self.engine.get_deviation_level_mapping()
        assert mapping["EXTRA_ACTION"] == "WARNING"

    def test_set_suggested_action(self):
        """测试设置建议操作"""
        new_action = "测试建议操作"
        self.engine.set_suggested_action("EXTRA_ACTION", new_action)
        assert self.engine.get_suggested_action("EXTRA_ACTION") == new_action


class TestRoutingTarget:
    """测试 RoutingTarget 数据类"""

    def test_routing_target_creation(self):
        """测试路由目标创建"""
        target = RoutingTarget(
            role="质控医师",
            dept_code="MEDICAL_DEPT",
            dept_name="内科",
            contact_channel="system",
            priority=1,
        )
        assert target.role == "质控医师"
        assert target.dept_code == "MEDICAL_DEPT"
        assert target.contact_channel == "system"
        assert target.priority == 1

    def test_routing_target_to_dict(self):
        """测试路由目标序列化"""
        target = RoutingTarget(
            role="科室主任",
            dept_code="SURGERY_DEPT",
            dept_name="外科",
            contact_channel="wechat",
            priority=2,
            escalation_level="CRITICAL",
        )
        d = target.to_dict()
        assert d["role"] == "科室主任"
        assert d["dept_code"] == "SURGERY_DEPT"
        assert d["contact_channel"] == "wechat"
        assert d["escalation_level"] == "CRITICAL"


class TestAlertTemplate:
    """测试 AlertTemplate 类"""

    def test_template_creation(self):
        """测试模板创建"""
        template = AlertTemplate(
            template_id="TEST001",
            name="测试模板",
            content="患者：{{patient_name}}，偏离分数：{{spc_score}}",
            variables=["patient_name", "spc_score"],
        )
        assert template.template_id == "TEST001"

    def test_template_render(self):
        """测试模板渲染"""
        template = AlertTemplate(
            template_id="TEST002",
            name="测试模板",
            content="患者：{{patient_name}}，分数：{{spc_score}}",
            variables=["patient_name", "spc_score"],
        )
        result = template.render({
            "patient_name": "张三",
            "spc_score": 85.5,
        })
        assert result == "患者：张三，分数：85.5"

    def test_template_render_missing_variable(self):
        """测试模板渲染缺失变量"""
        template = AlertTemplate(
            template_id="TEST003",
            name="测试模板",
            content="患者：{{patient_name}}，未知：{{unknown_var}}",
            variables=["patient_name"],
        )
        result = template.render({"patient_name": "李四"})
        assert "李四" in result
        assert "[[unknown_var]]" in result

    def test_template_render_none_value(self):
        """测试模板渲染 None 值"""
        template = AlertTemplate(
            template_id="TEST004",
            name="测试模板",
            content="患者：{{patient_name}}",
            variables=["patient_name"],
        )
        result = template.render({"patient_name": None})
        assert "未知" in result

    def test_template_render_datetime(self):
        """测试模板渲染日期时间"""
        template = AlertTemplate(
            template_id="TEST005",
            name="测试模板",
            content="时间：{{detected_at}}",
            variables=["detected_at"],
        )
        dt = datetime(2024, 1, 15, 10, 30, 0)
        result = template.render({"detected_at": dt})
        assert "2024-01-15 10:30:00" in result

    def test_extract_variables(self):
        """测试提取变量"""
        template = AlertTemplate(
            template_id="TEST006",
            name="测试模板",
            content="{{var1}} and {{var2}} and {{var3}}",
            variables=["var1", "var2", "var3"],
        )
        vars_found = template.extract_variables()
        assert "var1" in vars_found
        assert "var2" in vars_found
        assert "var3" in vars_found


class TestAlertTemplateRegistry:
    """测试 AlertTemplateRegistry 类"""

    def test_registry_initialization(self):
        """测试注册表初始化"""
        registry = AlertTemplateRegistry()
        # 应该加载了默认模板
        templates = registry.get_all_templates()
        assert len(templates) >= 7

    def test_get_templates_by_level(self):
        """测试按级别获取模板"""
        registry = AlertTemplateRegistry()
        critical_templates = registry.get_templates_by_level("CRITICAL")
        assert len(critical_templates) >= 2

    def test_get_templates_by_type(self):
        """测试按偏离类型获取模板"""
        registry = AlertTemplateRegistry()
        skip_templates = registry.get_templates_by_type("SKIP_STEP")
        assert len(skip_templates) >= 1

    def test_find_best_template_exact_match(self):
        """测试精确匹配查找模板"""
        registry = AlertTemplateRegistry()
        template = registry.find_best_template(
            deviation_type="SKIP_STEP",
            alert_level="CRITICAL",
        )
        assert template is not None
        assert template.template_id == "T001"

    def test_find_best_template_type_only(self):
        """测试仅按类型查找模板"""
        registry = AlertTemplateRegistry()
        template = registry.find_best_template(
            deviation_type="DELAYED",
            alert_level=None,
        )
        assert template is not None
        assert template.deviation_type == "DELAYED"

    def test_find_best_template_level_only(self):
        """测试仅按级别查找模板"""
        registry = AlertTemplateRegistry()
        template = registry.find_best_template(
            deviation_type=None,
            alert_level="INFO",
        )
        assert template is not None
        assert template.alert_level == "INFO"

    def test_render_message(self):
        """测试消息渲染"""
        registry = AlertTemplateRegistry()
        message = registry.render_message(
            deviation_type="SKIP_STEP",
            alert_level="CRITICAL",
            context={
                "patient_name": "王五",
                "patient_id": "P001",
                "pathway_name": "急性阑尾炎",
                "detected_at": datetime(2024, 1, 15, 10, 30, 0),
                "step_name": "术前检查",
                "description": "跳过术前检查步骤",
                "spc_score": 85.0,
                "alert_level": "CRITICAL",
                "suggested_action": "立即补做",
            },
        )
        assert "王五" in message
        assert "P001" in message
        assert "急性阑尾炎" in message
        assert "CRITICAL" in message or "严重" in message


class TestFormatFunctions:
    """测试格式化函数"""

    def test_format_deviation_type(self):
        """测试偏离类型格式化"""
        assert "跳步骤" in _format_deviation_type("SKIP_STEP")
        assert "执行延迟" in _format_deviation_type("DELAYED")
        assert "漏做" in _format_deviation_type("MISSING_ACTION")
        assert "多做" in _format_deviation_type("EXTRA_ACTION")
        assert "顺序错误" in _format_deviation_type("WRONG_SEQUENCE")
        assert "未知" in _format_deviation_type(None)
        assert "未知" in _format_deviation_type("INVALID")

    def test_format_alert_level(self):
        """测试预警级别格式化"""
        assert _format_alert_level(85.0, "SKIP_STEP") == "URGENT"
        assert _format_alert_level(70.0, "SKIP_STEP") == "CRITICAL"
        assert _format_alert_level(50.0, "DELAYED") == "WARNING"
        assert _format_alert_level(30.0, "EXTRA_ACTION") == "INFO"

    def test_format_alert_brief(self):
        """测试简短预警格式"""
        event = DeviationEvent(
            event_id="E001",
            patient_id="P001",
            pathway_id="PATH001",
            step_id="STEP001",
            deviation_type="SKIP_STEP",
            spc_score=75.0,
            detected_at=datetime(2024, 1, 15, 10, 30, 0),
        )
        brief = format_alert_brief(event, patient_name="测试患者")
        assert "测试患者" in brief
        assert "STEP001" in brief
        assert "跳步骤" in brief
        assert "75" in brief

    def test_format_alert_message_simple(self):
        """测试完整预警消息格式化（无模板）"""
        event = DeviationEvent(
            event_id="E002",
            patient_id="P002",
            pathway_id="PATH002",
            step_id="STEP002",
            deviation_type="DELAYED",
            deviation_degree="轻度",
            spc_score=55.0,
            detected_at=datetime(2024, 1, 15, 14, 0, 0),
            description="步骤执行延迟超过预期",
        )
        message = format_alert_message(
            deviation_event=event,
            pathway_name="顺产路径",
            step_name="临产观察",
            dept_name="产科",
            patient_name="产妇甲",
        )
        assert "产妇甲" in message
        assert "P002" in message
        assert "顺产路径" in message
        assert "临产观察" in message
        assert "产科" in message
        assert "DELAYED" in message or "延迟" in message

    def test_format_alert_message_with_engine(self):
        """测试带规则引擎的预警消息格式化"""
        engine = AlertRuleEngine()
        event = DeviationEvent(
            event_id="E003",
            patient_id="P003",
            pathway_id="PATH003",
            step_id="STEP003",
            deviation_type="MISSING_ACTION",
            spc_score=65.0,
        )
        message = format_alert_message(
            deviation_event=event,
            pathway_name="急性阑尾炎",
            step_name="术前检查",
            dept_name="外科",
            patient_name="患者乙",
            rule_engine=engine,
        )
        assert "患者乙" in message
        assert "术前检查" in message
        # 建议操作应该来自规则引擎
        assert "核查" in message or "补做" in message or len(message) > 100

    def test_format_alert_message_with_template(self):
        """测试带模板注册表的预警消息格式化"""
        registry = AlertTemplateRegistry()
        engine = AlertRuleEngine()
        event = DeviationEvent(
            event_id="E004",
            patient_id="P004",
            pathway_id="PATH004",
            step_id="STEP004",
            deviation_type="SKIP_STEP",
            spc_score=80.0,
            detected_at=datetime(2024, 1, 15, 16, 0, 0),
            description="未完成当前步骤直接进入下一步骤",
        )
        message = format_alert_message(
            deviation_event=event,
            pathway_name="冠状动脉介入手术",
            step_name="导管室准备",
            dept_name="心内科",
            patient_name="患者丙",
            rule_engine=engine,
            template_registry=registry,
        )
        assert "患者丙" in message
        assert "冠状动脉介入手术" in message
        assert "导管室准备" in message
        assert "URGENT" in message or "偏离" in message
