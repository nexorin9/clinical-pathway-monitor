"""
偏离类型与规则注册表
定义五种偏离类型、预警级别，以及可配置化的偏离规则注册表
"""
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class DeviationType(str, Enum):
    """偏离类型枚举"""
    SKIP_STEP = "SKIP_STEP"               # 跳步骤：未完成当前步骤直接进入下一步
    DELAYED = "DELAYED"                   # 延迟：步骤执行超过最大允许时间
    MISSING_ACTION = "MISSING_ACTION"     # 漏做：必需操作未执行
    EXTRA_ACTION = "EXTRA_ACTION"         # 多做：执行了未规定的额外操作
    WRONG_SEQUENCE = "WRONG_SEQUENCE"    # 顺序错误：步骤执行顺序与路径定义不符

    @property
    def description(self) -> str:
        """获取偏离类型的中文描述"""
        descriptions = {
            DeviationType.SKIP_STEP: "跳步骤",
            DeviationType.DELAYED: "执行延迟",
            DeviationType.MISSING_ACTION: "漏做操作",
            DeviationType.EXTRA_ACTION: "多做操作",
            DeviationType.WRONG_SEQUENCE: "顺序错误",
        }
        return descriptions.get(self, self.value)

    @property
    def severity_weight(self) -> float:
        """
        获取偏离类型的严重程度权重（0-10）
        用于计算综合偏离分数
        """
        weights = {
            DeviationType.SKIP_STEP: 8.0,      # 跳步骤是高风险偏离
            DeviationType.DELAYED: 5.0,        # 延迟视时长可轻可重
            DeviationType.MISSING_ACTION: 7.0, # 漏做关键操作风险高
            DeviationType.EXTRA_ACTION: 4.0,  # 多做通常风险较低
            DeviationType.WRONG_SEQUENCE: 6.0, # 顺序错误可能影响质量
        }
        return weights.get(self, 5.0)


class AlertLevel(str, Enum):
    """预警级别枚举"""
    INFO = "INFO"           # 提示：轻微偏离，仅需关注
    WARNING = "WARNING"     # 警告：中等偏离，需要质控人员关注
    CRITICAL = "CRITICAL"  # 严重：严重偏离，需科室负责人介入
    URGENT = "URGENT"       # 紧急：危急风险，需立即处理

    @property
    def priority(self) -> int:
        """获取预警优先级（数值越小优先级越高）"""
        priorities = {
            AlertLevel.URGENT: 1,
            AlertLevel.CRITICAL: 2,
            AlertLevel.WARNING: 3,
            AlertLevel.INFO: 4,
        }
        return priorities.get(self, 4)

    @property
    def description(self) -> str:
        """获取预警级别的中文描述"""
        descriptions = {
            AlertLevel.INFO: "提示",
            AlertLevel.WARNING: "警告",
            AlertLevel.CRITICAL: "严重",
            AlertLevel.URGENT: "紧急",
        }
        return descriptions.get(self, self.value)

    @classmethod
    def from_score(cls, score: float) -> "AlertLevel":
        """根据偏离分数确定预警级别"""
        if score >= 80:
            return cls.URGENT
        elif score >= 60:
            return cls.CRITICAL
        elif score >= 40:
            return cls.WARNING
        else:
            return cls.INFO


@dataclass
class DeviationRule:
    """
    偏离规则定义

    Attributes:
        rule_id: 规则唯一标识
        name: 规则名称
        deviation_type: 偏离类型
        trigger_conditions: 触发条件列表
        default_level: 默认预警级别
        default_dept_codes: 默认路由科室列表
        enabled: 规则是否启用
        description: 规则描述
        version: 规则版本
        created_at: 创建时间
        updated_at: 更新时间
    """
    rule_id: str
    name: str
    deviation_type: DeviationType
    trigger_conditions: List[Dict[str, Any]] = field(default_factory=list)
    default_level: AlertLevel = AlertLevel.WARNING
    default_dept_codes: List[str] = field(default_factory=list)
    enabled: bool = True
    description: str = ""
    version: str = "1.0"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.updated_at is None:
            self.updated_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "deviation_type": self.deviation_type.value if isinstance(self.deviation_type, DeviationType) else self.deviation_type,
            "trigger_conditions": self.trigger_conditions,
            "default_level": self.default_level.value if isinstance(self.default_level, AlertLevel) else self.default_level,
            "default_dept_codes": self.default_dept_codes,
            "enabled": self.enabled,
            "description": self.description,
            "version": self.version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeviationRule":
        """从字典反序列化"""
        deviation_type = data.get("deviation_type")
        if isinstance(deviation_type, str):
            deviation_type = DeviationType(deviation_type)

        default_level = data.get("default_level")
        if isinstance(default_level, str):
            default_level = AlertLevel(default_level)

        created_at = data.get("created_at")
        if created_at and isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        updated_at = data.get("updated_at")
        if updated_at and isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)

        return cls(
            rule_id=data["rule_id"],
            name=data["name"],
            deviation_type=deviation_type,
            trigger_conditions=data.get("trigger_conditions", []),
            default_level=default_level or AlertLevel.WARNING,
            default_dept_codes=data.get("default_dept_codes", []),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
            version=data.get("version", "1.0"),
            created_at=created_at,
            updated_at=updated_at,
        )

    def validate(self) -> List[str]:
        """
        校验规则数据完整性

        Returns:
            错误信息列表，空列表表示校验通过
        """
        errors = []
        if not self.rule_id:
            errors.append("rule_id 不能为空")
        if not self.name:
            errors.append("name 不能为空")
        if not self.deviation_type:
            errors.append("deviation_type 不能为空")
        if not isinstance(self.deviation_type, DeviationType):
            errors.append(f"deviation_type 必须是 DeviationType 枚举值，实际为 {type(self.deviation_type)}")
        return errors

    def update_timestamp(self) -> None:
        """更新时间戳"""
        self.updated_at = datetime.now()


class DeviationRuleRegistry:
    """
    偏离规则注册表
    管理所有偏离规则，支持从 YAML 加载规则配置
    """

    def __init__(self):
        self._rules: Dict[str, DeviationRule] = {}
        self._rules_by_type: Dict[DeviationType, List[DeviationRule]] = {}

    def add_rule(self, rule: DeviationRule) -> None:
        """
        添加规则到注册表

        Args:
            rule: 偏离规则实例
        """
        if not rule.enabled:
            return

        self._rules[rule.rule_id] = rule

        dev_type = rule.deviation_type
        if dev_type not in self._rules_by_type:
            self._rules_by_type[dev_type] = []
        self._rules_by_type[dev_type].append(rule)

    def get_rule(self, rule_id: str) -> Optional[DeviationRule]:
        """根据规则ID获取规则"""
        return self._rules.get(rule_id)

    def get_rules_by_type(self, deviation_type: DeviationType) -> List[DeviationRule]:
        """根据偏离类型获取所有相关规则"""
        return self._rules_by_type.get(deviation_type, [])

    def get_rules_by_dept(self, dept_code: str) -> List[DeviationRule]:
        """根据科室代码获取所有相关规则"""
        result = []
        for rule in self._rules.values():
            if dept_code in rule.default_dept_codes or not rule.default_dept_codes:
                result.append(rule)
        return result

    def get_all_rules(self) -> List[DeviationRule]:
        """获取所有已注册规则"""
        return list(self._rules.values())

    def get_enabled_rules(self) -> List[DeviationRule]:
        """获取所有已启用的规则"""
        return [rule for rule in self._rules.values() if rule.enabled]

    def remove_rule(self, rule_id: str) -> bool:
        """
        从注册表中移除规则

        Args:
            rule_id: 规则ID

        Returns:
            是否成功移除
        """
        if rule_id not in self._rules:
            return False

        rule = self._rules.pop(rule_id)
        dev_type = rule.deviation_type
        if dev_type in self._rules_by_type and rule in self._rules_by_type[dev_type]:
            self._rules_by_type[dev_type].remove(rule)
        return True

    def clear(self) -> None:
        """清空所有规则"""
        self._rules.clear()
        self._rules_by_type.clear()

    def load_from_yaml(self, yaml_data: Dict[str, Any]) -> int:
        """
        从 YAML 配置加载规则

        Args:
            yaml_data: YAML 配置字典

        Returns:
            成功加载的规则数量
        """
        loaded_count = 0
        rules_data = yaml_data.get("rules", [])

        for rule_data in rules_data:
            try:
                rule = DeviationRule.from_dict(rule_data)
                errors = rule.validate()
                if errors:
                    continue
                self.add_rule(rule)
                loaded_count += 1
            except (ValueError, KeyError) as e:
                continue

        return loaded_count

    @staticmethod
    def create_default_rules() -> "DeviationRuleRegistry":
        """
        创建默认规则注册表
        包含五种偏离类型的默认规则
        """
        registry = DeviationRuleRegistry()

        # 跳步骤规则
        registry.add_rule(DeviationRule(
            rule_id="R001",
            name="跳步骤检测",
            deviation_type=DeviationType.SKIP_STEP,
            trigger_conditions=[
                {"type": "step_sequence", "logic": "must_follow", "description": "检测到非顺序进入下一步骤"}
            ],
            default_level=AlertLevel.CRITICAL,
            default_dept_codes=["MEDICAL_DEPT", "SURGERY_DEPT"],
            description="检测病人是否跳过了必需的步骤直接进入下一步",
        ))

        # 延迟规则
        registry.add_rule(DeviationRule(
            rule_id="R002",
            name="步骤延迟检测",
            deviation_type=DeviationType.DELAYED,
            trigger_conditions=[
                {"type": "time_exceed", "logic": "greater_than", "description": "步骤执行时间超过 max_delay_hours"}
            ],
            default_level=AlertLevel.WARNING,
            default_dept_codes=["MEDICAL_DEPT"],
            description="检测步骤执行是否超过最大允许时间",
        ))

        # 漏做规则
        registry.add_rule(DeviationRule(
            rule_id="R003",
            name="必需操作漏做检测",
            deviation_type=DeviationType.MISSING_ACTION,
            trigger_conditions=[
                {"type": "required_action", "logic": "must_execute", "description": "必需操作未在规定时间内完成"}
            ],
            default_level=AlertLevel.CRITICAL,
            default_dept_codes=["MEDICAL_DEPT", "NURSING_DEPT"],
            description="检测是否漏做了路径要求的必需操作",
        ))

        # 多做规则
        registry.add_rule(DeviationRule(
            rule_id="R004",
            name="额外操作检测",
            deviation_type=DeviationType.EXTRA_ACTION,
            trigger_conditions=[
                {"type": "action_not_in_pathway", "logic": "forbidden", "description": "执行了路径定义中未包含的操作"}
            ],
            default_level=AlertLevel.INFO,
            default_dept_codes=["MEDICAL_DEPT"],
            description="检测是否执行了路径定义外的额外操作",
        ))

        # 顺序错误规则
        registry.add_rule(DeviationRule(
            rule_id="R005",
            name="步骤顺序错误检测",
            deviation_type=DeviationType.WRONG_SEQUENCE,
            trigger_conditions=[
                {"type": "step_order", "logic": "must_match", "description": "步骤执行顺序与路径定义不符"}
            ],
            default_level=AlertLevel.WARNING,
            default_dept_codes=["SURGERY_DEPT"],
            description="检测步骤执行顺序是否与路径定义一致",
        ))

        return registry
