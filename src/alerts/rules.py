"""
预警规则引擎
实现偏离类型 → 预警级别映射、科室/角色路由规则
"""
import yaml
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.engine.rules import AlertLevel, DeviationType


@dataclass
class RoutingTarget:
    """
    预警路由目标

    Attributes:
        role: 角色名称
        dept_code: 科室编码
        dept_name: 科室名称
        contact_channel: 联系方式类型（system/wechat/sms/email）
        priority: 优先级（数值越小优先级越高）
        escalation_level: 升级阈值（当预警级别高于此值时触发升级）
    """
    role: str
    dept_code: str
    dept_name: str = ""
    contact_channel: str = "system"
    priority: int = 1
    escalation_level: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "role": self.role,
            "dept_code": self.dept_code,
            "dept_name": self.dept_name,
            "contact_channel": self.contact_channel,
            "priority": self.priority,
            "escalation_level": self.escalation_level,
        }


@dataclass
class DepartmentConfig:
    """科室配置"""
    dept_code: str
    name: str
    default_role: str
    contact_channels: List[Dict[str, Any]] = field(default_factory=list)
    escalation_roles: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class EscalationPolicy:
    """预警升级策略"""
    level: str
    notify_immediately: bool = False
    delay_minutes: int = 0
    channels: List[str] = field(default_factory=list)
    include_higher_roles: bool = False
    batch_notify: bool = False


class AlertRuleEngine:
    """
    预警规则引擎
    管理偏离类型 → 预警级别映射、科室路由、角色通知配置
    """

    # 预警级别优先级映射
    LEVEL_PRIORITY = {
        "URGENT": 1,
        "CRITICAL": 2,
        "WARNING": 3,
        "INFO": 4,
    }

    def __init__(self, routing_config_path: Optional[str] = None):
        """
        初始化预警规则引擎

        Args:
            routing_config_path: 路由规则配置文件路径
        """
        self._routing_config: Dict[str, Any] = {}
        self._departments: Dict[str, DepartmentConfig] = {}
        self._global_roles: Dict[str, Dict[str, str]] = {}
        self._escalation_policies: Dict[str, EscalationPolicy] = {}

        # 偏离类型 → 默认预警级别映射
        self._deviation_level_map: Dict[str, AlertLevel] = {
            DeviationType.SKIP_STEP.value: AlertLevel.CRITICAL,
            DeviationType.DELAYED.value: AlertLevel.WARNING,
            DeviationType.MISSING_ACTION.value: AlertLevel.CRITICAL,
            DeviationType.EXTRA_ACTION.value: AlertLevel.INFO,
            DeviationType.WRONG_SEQUENCE.value: AlertLevel.WARNING,
        }

        # 偏离类型 → 默认建议操作映射
        self._deviation_suggested_actions: Dict[str, str] = {
            DeviationType.SKIP_STEP.value: (
                "1. 立即核查患者病历记录\n"
                "2. 确认是否漏做关键检查或操作\n"
                "3. 如已漏做，及时补做并记录\n"
                "4. 填写《临床路径偏离登记表》\n"
                "5. 向科室主任报告情况"
            ),
            DeviationType.DELAYED.value: (
                "1. 核查延迟原因（人员/设备/物资/患者因素）\n"
                "2. 评估延迟对患者预后的影响\n"
                "3. 加快后续步骤执行进度\n"
                "4. 如影响预后，填写《路径延迟说明》\n"
                "5. 加强后续步骤时间节点监控"
            ),
            DeviationType.MISSING_ACTION.value: (
                "1. 立即核查必需操作未执行的原因\n"
                "2. 评估对患者安全的影响\n"
                "3. 立即补做相关操作（如适用）\n"
                "4. 填写《漏做操作报告》\n"
                "5. 向质控医师及科室主任报告\n"
                "6. 密切观察患者病情变化"
            ),
            DeviationType.EXTRA_ACTION.value: (
                "1. 核查额外操作的原因（医嘱修改/患者要求/病情变化）\n"
                "2. 评估额外操作的必要性和合理性\n"
                "3. 确认是否需要调整路径计划\n"
                "4. 在病历中详细记录原因\n"
                "5. 如涉及费用变更，办理相关手续"
            ),
            DeviationType.WRONG_SEQUENCE.value: (
                "1. 核查顺序调整的原因\n"
                "2. 评估对患者诊疗的影响\n"
                "3. 如影响路径执行，及时调整后续安排\n"
                "4. 在病历中说明调整原因\n"
                "5. 填写《路径调整说明》\n"
                "6. 加强后续步骤质量监控"
            ),
        }

        if routing_config_path:
            self.load_routing_config(routing_config_path)
        else:
            self._load_default_routing_config()

    def _load_default_routing_config(self) -> None:
        """加载默认路由配置"""
        default_config = {
            "departments": {
                "MEDICAL_DEPT": {
                    "name": "内科",
                    "default_role": "质控医师",
                    "contact_channels": [{"type": "system", "priority": 1}],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "CRITICAL"},
                        {"role": "医务处", "level_threshold": "URGENT"}
                    ]
                },
                "SURGERY_DEPT": {
                    "name": "外科",
                    "default_role": "质控医师",
                    "contact_channels": [{"type": "system", "priority": 1}],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "CRITICAL"},
                        {"role": "医务处", "level_threshold": "URGENT"}
                    ]
                },
                "NURSING_DEPT": {
                    "name": "护理部",
                    "default_role": "护理质控员",
                    "contact_channels": [{"type": "system", "priority": 1}],
                    "escalation_roles": [
                        {"role": "护理部主任", "level_threshold": "CRITICAL"}
                    ]
                },
                "ICU_DEPT": {
                    "name": "重症医学科",
                    "default_role": "重症质控医师",
                    "contact_channels": [
                        {"type": "system", "priority": 1},
                        {"type": "sms", "priority": 2}
                    ],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "WARNING"},
                        {"role": "医务处", "level_threshold": "CRITICAL"}
                    ]
                },
                "EMERGENCY_DEPT": {
                    "name": "急诊科",
                    "default_role": "急诊质控医师",
                    "contact_channels": [
                        {"type": "system", "priority": 1},
                        {"type": "sms", "priority": 2}
                    ],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "WARNING"},
                        {"role": "医务处", "level_threshold": "CRITICAL"}
                    ]
                },
                "PEDIATRIC_DEPT": {
                    "name": "儿科",
                    "default_role": "儿科质控医师",
                    "contact_channels": [
                        {"type": "system", "priority": 1},
                        {"type": "wechat", "priority": 2}
                    ],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "CRITICAL"}
                    ]
                },
                "OBSTETRICS_DEPT": {
                    "name": "产科",
                    "default_role": "产科质控医师",
                    "contact_channels": [
                        {"type": "system", "priority": 1},
                        {"type": "wechat", "priority": 2}
                    ],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "CRITICAL"},
                        {"role": "医务处", "level_threshold": "URGENT"}
                    ]
                },
                "TCM_DEPT": {
                    "name": "中医科",
                    "default_role": "质控医师",
                    "contact_channels": [{"type": "system", "priority": 1}],
                    "escalation_roles": [
                        {"role": "科室主任", "level_threshold": "CRITICAL"}
                    ]
                },
            },
            "global_roles": {
                "质控医师": {"wechat_group": "质控医师沟通群"},
                "科室主任": {"wechat_group": "科室主任沟通群"},
                "医务处": {"wechat_group": "医务处沟通群"},
                "护理部主任": {"wechat_group": "护理部沟通群"},
            },
            "escalation_policy": {
                "URGENT": {
                    "notify_immediately": True,
                    "channels": ["system", "sms", "wechat"],
                    "include_higher_roles": True
                },
                "CRITICAL": {
                    "notify_immediately": False,
                    "delay_minutes": 5,
                    "channels": ["system", "wechat"],
                    "include_higher_roles": True
                },
                "WARNING": {
                    "notify_immediately": False,
                    "delay_minutes": 30,
                    "channels": ["system"],
                    "include_higher_roles": False
                },
                "INFO": {
                    "notify_immediately": False,
                    "delay_minutes": 120,
                    "batch_notify": True,
                    "channels": ["system"],
                    "include_higher_roles": False
                },
            }
        }
        self._apply_routing_config(default_config)

    def load_routing_config(self, config_path: str) -> None:
        """
        从 YAML 文件加载路由配置

        Args:
            config_path: 配置文件路径
        """
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"路由配置文件不存在: {config_path}")

        with open(path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        self._apply_routing_config(config)

    def _apply_routing_config(self, config: Dict[str, Any]) -> None:
        """应用路由配置"""
        self._routing_config = config

        # 解析科室配置
        self._departments.clear()
        departments_data = config.get("departments", {})
        for dept_code, dept_data in departments_data.items():
            self._departments[dept_code] = DepartmentConfig(
                dept_code=dept_code,
                name=dept_data.get("name", dept_code),
                default_role=dept_data.get("default_role", "质控医师"),
                contact_channels=dept_data.get("contact_channels", []),
                escalation_roles=dept_data.get("escalation_roles", []),
            )

        # 解析全局角色
        self._global_roles = config.get("global_roles", {})

        # 解析升级策略
        self._escalation_policies.clear()
        escalation_data = config.get("escalation_policy", {})
        for level, policy_data in escalation_data.items():
            self._escalation_policies[level] = EscalationPolicy(
                level=level,
                notify_immediately=policy_data.get("notify_immediately", False),
                delay_minutes=policy_data.get("delay_minutes", 0),
                channels=policy_data.get("channels", []),
                include_higher_roles=policy_data.get("include_higher_roles", False),
                batch_notify=policy_data.get("batch_notify", False),
            )

    def get_routing_targets(
        self,
        pathway_id: Optional[str] = None,
        deviation_type: Optional[str] = None,
        dept_code: Optional[str] = None,
        alert_level: Optional[str] = None
    ) -> List[RoutingTarget]:
        """
        根据路径ID和偏离类型返回目标角色列表

        Args:
            pathway_id: 路径定义ID
            deviation_type: 偏离类型
            dept_code: 科室编码
            alert_level: 预警级别

        Returns:
            路由目标列表，按优先级排序
        """
        targets: Dict[str, RoutingTarget] = {}

        # 获取科室配置
        dept_config = self._departments.get(dept_code) if dept_code else None

        # 添加科室默认角色
        if dept_config:
            role = dept_config.default_role
            if role not in targets:
                contact_channel = "system"
                if dept_config.contact_channels:
                    sorted_channels = sorted(
                        dept_config.contact_channels,
                        key=lambda x: x.get("priority", 999)
                    )
                    contact_channel = sorted_channels[0].get("type", "system")

                targets[role] = RoutingTarget(
                    role=role,
                    dept_code=dept_code,
                    dept_name=dept_config.name,
                    contact_channel=contact_channel,
                    priority=1,
                )

            # 添加升级角色
            if alert_level and self._should_escalate(alert_level, dept_config):
                for esc_role in dept_config.escalation_roles:
                    esc_level = esc_role.get("level_threshold", "CRITICAL")
                    if self._level_higher_or_equal(alert_level, esc_level):
                        role_name = esc_role.get("role", "")
                        if role_name and role_name not in targets:
                            targets[role_name] = RoutingTarget(
                                role=role_name,
                                dept_code=dept_code,
                                dept_name=dept_config.name,
                                contact_channel="system",
                                priority=2,
                                escalation_level=esc_level,
                            )
        else:
            # 无科室信息时，使用默认角色
            if "质控医师" not in targets:
                targets["质控医师"] = RoutingTarget(
                    role="质控医师",
                    dept_code=dept_code or "UNKNOWN",
                    dept_name="未知科室",
                    contact_channel="system",
                    priority=1,
                )

        # URGENT 级别额外通知医务处
        if alert_level == "URGENT" and "医务处" not in targets:
            targets["医务处"] = RoutingTarget(
                role="医务处",
                dept_code="MEDICAL_ADMIN",
                dept_name="医务处",
                contact_channel="sms",
                priority=1,
            )

        # 按优先级排序
        result = list(targets.values())
        result.sort(key=lambda x: x.priority)
        return result

    def _should_escalate(self, alert_level: str, dept_config: DepartmentConfig) -> bool:
        """判断是否应该升级"""
        if not dept_config:
            return False
        return any(
            self._level_higher_or_equal(alert_level, esc.get("level_threshold", "CRITICAL"))
            for esc in dept_config.escalation_roles
        )

    def _level_higher_or_equal(self, level1: str, level2: str) -> bool:
        """判断 level1 是否大于等于 level2"""
        p1 = self.LEVEL_PRIORITY.get(level1, 999)
        p2 = self.LEVEL_PRIORITY.get(level2, 999)
        return p1 <= p2

    def evaluate_deviation(
        self,
        deviation_type: str,
        spc_score: float,
        pathway_id: Optional[str] = None,
        current_step_index: int = 0,
        total_steps: int = 1,
        dept_code: Optional[str] = None,
    ) -> AlertLevel:
        """
        综合偏离类型、分数、路径阶段计算最终预警级别

        Args:
            deviation_type: 偏离类型
            spc_score: SPC 分数（0-100）
            pathway_id: 路径定义ID
            current_step_index: 当前步骤索引（从0开始）
            total_steps: 总步骤数
            dept_code: 科室编码

        Returns:
            计算后的预警级别
        """
        # 步骤位置系数（越接近结尾风险越高）
        step_position_factor = 1.0
        if total_steps > 1:
            position_ratio = current_step_index / (total_steps - 1)
            # 位置比例 0->0.8, 0.5->1.0, 1.0->1.2
            step_position_factor = 0.8 + 0.4 * position_ratio

        # 科室风险系数
        dept_risk_factor = 1.0
        high_risk_depts = ["ICU_DEPT", "EMERGENCY_DEPT", "OBSTETRICS_DEPT"]
        if dept_code in high_risk_depts:
            dept_risk_factor = 1.3

        # 计算综合分数
        base_score = spc_score
        adjusted_score = base_score * step_position_factor * dept_risk_factor
        adjusted_score = min(adjusted_score, 100.0)

        # 获取偏离类型的默认级别
        default_level = self._deviation_level_map.get(deviation_type, AlertLevel.WARNING)

        # 基于调整后的分数计算级别
        score_level = AlertLevel.from_score(adjusted_score)

        # 返回较高级别
        if score_level.priority < default_level.priority:
            return score_level
        return default_level

    def get_suggested_action(self, deviation_type: str) -> str:
        """
        获取偏离类型的建议操作文本

        Args:
            deviation_type: 偏离类型

        Returns:
            建议操作文本
        """
        return self._deviation_suggested_actions.get(
            deviation_type,
            "1. 核查偏离原因\n2. 评估对患者的影响\n3. 采取相应措施\n4. 记录处理情况"
        )

    def get_escalation_policy(self, alert_level: str) -> Optional[EscalationPolicy]:
        """获取预警级别的升级策略"""
        return self._escalation_policies.get(alert_level)

    def get_department_config(self, dept_code: str) -> Optional[DepartmentConfig]:
        """获取科室配置"""
        return self._departments.get(dept_code)

    def get_all_departments(self) -> List[DepartmentConfig]:
        """获取所有科室配置"""
        return list(self._departments.values())

    def get_deviation_level_mapping(self) -> Dict[str, str]:
        """获取偏离类型 → 预警级别映射"""
        return {
            dev_type: level.value
            for dev_type, level in self._deviation_level_map.items()
        }

    def set_deviation_level(
        self,
        deviation_type: str,
        alert_level: AlertLevel
    ) -> None:
        """
        设置偏离类型的预警级别映射

        Args:
            deviation_type: 偏离类型
            alert_level: 预警级别
        """
        self._deviation_level_map[deviation_type] = alert_level

    def set_suggested_action(
        self,
        deviation_type: str,
        action: str
    ) -> None:
        """
        设置偏离类型的建议操作

        Args:
            deviation_type: 偏离类型
            action: 建议操作文本
        """
        self._deviation_suggested_actions[deviation_type] = action
