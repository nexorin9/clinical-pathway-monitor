"""
偏离规则注册表测试
"""
import pytest
from datetime import datetime
from src.engine.rules import (
    AlertLevel,
    DeviationRule,
    DeviationRuleRegistry,
    DeviationType,
)


class TestDeviationType:
    """测试 DeviationType 枚举"""

    def test_deviation_type_values(self):
        """测试偏离类型枚举值"""
        assert DeviationType.SKIP_STEP.value == "SKIP_STEP"
        assert DeviationType.DELAYED.value == "DELAYED"
        assert DeviationType.MISSING_ACTION.value == "MISSING_ACTION"
        assert DeviationType.EXTRA_ACTION.value == "EXTRA_ACTION"
        assert DeviationType.WRONG_SEQUENCE.value == "WRONG_SEQUENCE"

    def test_deviation_type_descriptions(self):
        """测试偏离类型中文描述"""
        assert DeviationType.SKIP_STEP.description == "跳步骤"
        assert DeviationType.DELAYED.description == "执行延迟"
        assert DeviationType.MISSING_ACTION.description == "漏做操作"
        assert DeviationType.EXTRA_ACTION.description == "多做操作"
        assert DeviationType.WRONG_SEQUENCE.description == "顺序错误"

    def test_deviation_type_severity_weights(self):
        """测试偏离类型严重程度权重"""
        assert DeviationType.SKIP_STEP.severity_weight == 8.0
        assert DeviationType.DELAYED.severity_weight == 5.0
        assert DeviationType.MISSING_ACTION.severity_weight == 7.0
        assert DeviationType.EXTRA_ACTION.severity_weight == 4.0
        assert DeviationType.WRONG_SEQUENCE.severity_weight == 6.0


class TestAlertLevel:
    """测试 AlertLevel 枚举"""

    def test_alert_level_values(self):
        """测试预警级别枚举值"""
        assert AlertLevel.INFO.value == "INFO"
        assert AlertLevel.WARNING.value == "WARNING"
        assert AlertLevel.CRITICAL.value == "CRITICAL"
        assert AlertLevel.URGENT.value == "URGENT"

    def test_alert_level_priority(self):
        """测试预警级别优先级"""
        assert AlertLevel.URGENT.priority == 1
        assert AlertLevel.CRITICAL.priority == 2
        assert AlertLevel.WARNING.priority == 3
        assert AlertLevel.INFO.priority == 4

    def test_alert_level_descriptions(self):
        """测试预警级别中文描述"""
        assert AlertLevel.INFO.description == "提示"
        assert AlertLevel.WARNING.description == "警告"
        assert AlertLevel.CRITICAL.description == "严重"
        assert AlertLevel.URGENT.description == "紧急"

    def test_alert_level_from_score(self):
        """测试根据分数确定预警级别"""
        assert AlertLevel.from_score(0) == AlertLevel.INFO
        assert AlertLevel.from_score(30) == AlertLevel.INFO
        assert AlertLevel.from_score(40) == AlertLevel.WARNING
        assert AlertLevel.from_score(50) == AlertLevel.WARNING
        assert AlertLevel.from_score(60) == AlertLevel.CRITICAL
        assert AlertLevel.from_score(70) == AlertLevel.CRITICAL
        assert AlertLevel.from_score(80) == AlertLevel.URGENT
        assert AlertLevel.from_score(90) == AlertLevel.URGENT
        assert AlertLevel.from_score(100) == AlertLevel.URGENT


class TestDeviationRule:
    """测试 DeviationRule 类"""

    def test_deviation_rule_creation(self):
        """测试创建偏离规则"""
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
            default_level=AlertLevel.CRITICAL,
            description="测试偏离规则",
        )

        assert rule.rule_id == "TEST001"
        assert rule.name == "测试规则"
        assert rule.deviation_type == DeviationType.SKIP_STEP
        assert rule.default_level == AlertLevel.CRITICAL
        assert rule.enabled is True
        assert rule.created_at is not None
        assert rule.updated_at is not None

    def test_deviation_rule_to_dict(self):
        """测试偏离规则序列化"""
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.DELAYED,
            default_level=AlertLevel.WARNING,
            default_dept_codes=["DEPT001", "DEPT002"],
            description="测试规则",
        )

        rule_dict = rule.to_dict()

        assert rule_dict["rule_id"] == "TEST001"
        assert rule_dict["name"] == "测试规则"
        assert rule_dict["deviation_type"] == "DELAYED"
        assert rule_dict["default_level"] == "WARNING"
        assert rule_dict["default_dept_codes"] == ["DEPT001", "DEPT002"]
        assert rule_dict["enabled"] is True

    def test_deviation_rule_from_dict(self):
        """测试偏离规则反序列化"""
        rule_dict = {
            "rule_id": "TEST001",
            "name": "测试规则",
            "deviation_type": "MISSING_ACTION",
            "default_level": "CRITICAL",
            "default_dept_codes": ["DEPT001"],
            "enabled": True,
            "description": "测试规则",
            "trigger_conditions": [{"type": "test"}],
        }

        rule = DeviationRule.from_dict(rule_dict)

        assert rule.rule_id == "TEST001"
        assert rule.deviation_type == DeviationType.MISSING_ACTION
        assert rule.default_level == AlertLevel.CRITICAL
        assert len(rule.trigger_conditions) == 1

    def test_deviation_rule_validate(self):
        """测试偏离规则校验"""
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
        )

        errors = rule.validate()
        assert len(errors) == 0

    def test_deviation_rule_validate_missing_fields(self):
        """测试偏离规则校验 - 缺失字段"""
        rule = DeviationRule(
            rule_id="",
            name="",
            deviation_type=DeviationType.SKIP_STEP,
        )

        errors = rule.validate()
        assert len(errors) >= 2

    def test_deviation_rule_update_timestamp(self):
        """测试更新时间戳"""
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
        )

        original_updated_at = rule.updated_at
        rule.name = "修改后的规则名称"
        rule.update_timestamp()

        assert rule.updated_at >= original_updated_at


class TestDeviationRuleRegistry:
    """测试 DeviationRuleRegistry 类"""

    def test_registry_creation(self):
        """测试创建规则注册表"""
        registry = DeviationRuleRegistry()
        assert len(registry.get_all_rules()) == 0

    def test_registry_add_rule(self):
        """测试添加规则"""
        registry = DeviationRuleRegistry()
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
        )

        registry.add_rule(rule)

        assert len(registry.get_all_rules()) == 1
        assert registry.get_rule("TEST001") == rule

    def test_registry_add_disabled_rule(self):
        """测试添加禁用的规则"""
        registry = DeviationRuleRegistry()
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
            enabled=False,
        )

        registry.add_rule(rule)

        assert len(registry.get_all_rules()) == 0

    def test_registry_get_rules_by_type(self):
        """测试按偏离类型获取规则"""
        registry = DeviationRuleRegistry()

        rule1 = DeviationRule(
            rule_id="TEST001",
            name="跳步骤规则",
            deviation_type=DeviationType.SKIP_STEP,
        )
        rule2 = DeviationRule(
            rule_id="TEST002",
            name="延迟规则",
            deviation_type=DeviationType.DELAYED,
        )
        rule3 = DeviationRule(
            rule_id="TEST003",
            name="另一个跳步骤规则",
            deviation_type=DeviationType.SKIP_STEP,
        )

        registry.add_rule(rule1)
        registry.add_rule(rule2)
        registry.add_rule(rule3)

        skip_rules = registry.get_rules_by_type(DeviationType.SKIP_STEP)
        assert len(skip_rules) == 2

        delay_rules = registry.get_rules_by_type(DeviationType.DELAYED)
        assert len(delay_rules) == 1

    def test_registry_get_rules_by_dept(self):
        """测试按科室获取规则"""
        registry = DeviationRuleRegistry()

        rule1 = DeviationRule(
            rule_id="TEST001",
            name="内科规则",
            deviation_type=DeviationType.SKIP_STEP,
            default_dept_codes=["MEDICAL_DEPT"],
        )
        rule2 = DeviationRule(
            rule_id="TEST002",
            name="外科规则",
            deviation_type=DeviationType.DELAYED,
            default_dept_codes=["SURGERY_DEPT"],
        )
        rule3 = DeviationRule(
            rule_id="TEST003",
            name="通用规则",
            deviation_type=DeviationType.MISSING_ACTION,
            default_dept_codes=[],
        )

        registry.add_rule(rule1)
        registry.add_rule(rule2)
        registry.add_rule(rule3)

        medical_rules = registry.get_rules_by_dept("MEDICAL_DEPT")
        assert len(medical_rules) == 2  # rule1 + rule3 (通用规则)

        surgery_rules = registry.get_rules_by_dept("SURGERY_DEPT")
        assert len(surgery_rules) == 2  # rule2 + rule3 (通用规则)

    def test_registry_remove_rule(self):
        """测试移除规则"""
        registry = DeviationRuleRegistry()
        rule = DeviationRule(
            rule_id="TEST001",
            name="测试规则",
            deviation_type=DeviationType.SKIP_STEP,
        )

        registry.add_rule(rule)
        assert len(registry.get_all_rules()) == 1

        result = registry.remove_rule("TEST001")
        assert result is True
        assert len(registry.get_all_rules()) == 0

    def test_registry_remove_nonexistent_rule(self):
        """测试移除不存在的规则"""
        registry = DeviationRuleRegistry()
        result = registry.remove_rule("NONEXISTENT")
        assert result is False

    def test_registry_clear(self):
        """测试清空注册表"""
        registry = DeviationRuleRegistry()
        rule1 = DeviationRule(
            rule_id="TEST001",
            name="规则1",
            deviation_type=DeviationType.SKIP_STEP,
        )
        rule2 = DeviationRule(
            rule_id="TEST002",
            name="规则2",
            deviation_type=DeviationType.DELAYED,
        )

        registry.add_rule(rule1)
        registry.add_rule(rule2)
        assert len(registry.get_all_rules()) == 2

        registry.clear()
        assert len(registry.get_all_rules()) == 0

    def test_registry_load_from_yaml(self):
        """测试从 YAML 加载规则"""
        registry = DeviationRuleRegistry()

        yaml_data = {
            "rules": [
                {
                    "rule_id": "YAML001",
                    "name": "YAML规则1",
                    "deviation_type": "SKIP_STEP",
                    "default_level": "CRITICAL",
                    "default_dept_codes": ["DEPT001"],
                    "enabled": True,
                    "description": "测试YAML加载",
                    "trigger_conditions": [],
                },
                {
                    "rule_id": "YAML002",
                    "name": "YAML规则2",
                    "deviation_type": "DELAYED",
                    "default_level": "WARNING",
                    "default_dept_codes": ["DEPT002"],
                    "enabled": True,
                    "description": "测试YAML加载2",
                    "trigger_conditions": [],
                },
            ]
        }

        loaded_count = registry.load_from_yaml(yaml_data)
        assert loaded_count == 2
        assert len(registry.get_all_rules()) == 2

    def test_registry_load_from_yaml_with_invalid(self):
        """测试从 YAML 加载规则 - 包含无效规则"""
        registry = DeviationRuleRegistry()

        yaml_data = {
            "rules": [
                {
                    "rule_id": "YAML001",
                    "name": "有效规则",
                    "deviation_type": "SKIP_STEP",
                    "default_level": "CRITICAL",
                    "enabled": True,
                },
                {
                    "rule_id": "",  # 无效 rule_id
                    "name": "无效规则",
                    "deviation_type": "DELAYED",
                    "default_level": "WARNING",
                    "enabled": True,
                },
            ]
        }

        loaded_count = registry.load_from_yaml(yaml_data)
        assert loaded_count == 1
        assert len(registry.get_all_rules()) == 1

    def test_registry_create_default_rules(self):
        """测试创建默认规则"""
        registry = DeviationRuleRegistry.create_default_rules()

        rules = registry.get_all_rules()
        assert len(rules) == 5  # 5种默认规则

        # 验证各类型规则存在
        skip_rules = registry.get_rules_by_type(DeviationType.SKIP_STEP)
        assert len(skip_rules) == 1

        delay_rules = registry.get_rules_by_type(DeviationType.DELAYED)
        assert len(delay_rules) == 1

        missing_rules = registry.get_rules_by_type(DeviationType.MISSING_ACTION)
        assert len(missing_rules) == 1

        extra_rules = registry.get_rules_by_type(DeviationType.EXTRA_ACTION)
        assert len(extra_rules) == 1

        sequence_rules = registry.get_rules_by_type(DeviationType.WRONG_SEQUENCE)
        assert len(sequence_rules) == 1

    def test_registry_enabled_rules(self):
        """测试获取已启用规则"""
        registry = DeviationRuleRegistry()

        rule1 = DeviationRule(
            rule_id="TEST001",
            name="启用规则",
            deviation_type=DeviationType.SKIP_STEP,
            enabled=True,
        )
        rule2 = DeviationRule(
            rule_id="TEST002",
            name="禁用规则",
            deviation_type=DeviationType.DELAYED,
            enabled=False,
        )

        registry.add_rule(rule1)
        registry.add_rule(rule2)

        enabled = registry.get_enabled_rules()
        assert len(enabled) == 1
        assert enabled[0].rule_id == "TEST001"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
