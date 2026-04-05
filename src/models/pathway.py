"""
临床路径核心数据模型
定义路径定义、步骤、路径实例、偏离事件等核心实体
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class PathwayStatus(str, Enum):
    """路径实例状态"""
    ENROLLED = "enrolled"           # 已入组
    IN_PROGRESS = "in_progress"     # 执行中
    COMPLETED = "completed"          # 已完成
    SUSPENDED = "suspended"          # 暂停
    DISCHARGED = "discharged"        # 已出院


class EventType(str, Enum):
    """临床事件类型"""
    ORDER_PLACED = "ORDER_PLACED"           # 医嘱下达
    ORDER_EXECUTED = "ORDER_EXECUTED"       # 医嘱执行
    LAB_COMPLETED = "LAB_COMPLETED"          # 检验完成
    EXAM_COMPLETED = "EXAM_COMPLETED"        # 检查完成
    STEP_ENTER = "STEP_ENTER"                # 进入步骤
    STEP_EXIT = "STEP_EXIT"                  # 退出步骤
    MEDICATION_GIVEN = "MEDICATION_GIVEN"    # 给药
    VITAL_RECORDED = "VITAL_RECORDED"        # 生命体征记录


class PathwayStep:
    """
    临床路径步骤定义

    Attributes:
        step_id: 步骤唯一标识
        name: 步骤名称
        expected_duration_hours: 预期持续时间（小时）
        required_actions: 必需执行的操作列表
        optional_actions: 可选操作列表
        max_delay_hours: 最大延迟时间（小时），超过则触发预警
    """

    def __init__(
        self,
        step_id: str,
        name: str,
        expected_duration_hours: float,
        required_actions: Optional[List[str]] = None,
        optional_actions: Optional[List[str]] = None,
        max_delay_hours: Optional[float] = None,
    ):
        self.step_id = step_id
        self.name = name
        self.expected_duration_hours = expected_duration_hours
        self.required_actions = required_actions or []
        self.optional_actions = optional_actions or []
        self.max_delay_hours = max_delay_hours or expected_duration_hours * 1.5  # 默认超时为预期时间的1.5倍

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "step_id": self.step_id,
            "name": self.name,
            "expected_duration_hours": self.expected_duration_hours,
            "required_actions": self.required_actions,
            "optional_actions": self.optional_actions,
            "max_delay_hours": self.max_delay_hours,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PathwayStep":
        """从字典反序列化"""
        return cls(
            step_id=data["step_id"],
            name=data["name"],
            expected_duration_hours=data["expected_duration_hours"],
            required_actions=data.get("required_actions", []),
            optional_actions=data.get("optional_actions", []),
            max_delay_hours=data.get("max_delay_hours"),
        )

    def validate(self) -> List[str]:
        """
        校验步骤数据完整性

        Returns:
            错误信息列表，空列表表示校验通过
        """
        errors = []
        if not self.step_id:
            errors.append("step_id 不能为空")
        if not self.name:
            errors.append("name 不能为空")
        if self.expected_duration_hours <= 0:
            errors.append("expected_duration_hours 必须大于0")
        if self.max_delay_hours is not None and self.max_delay_hours <= 0:
            errors.append("max_delay_hours 必须大于0")
        return errors


class PathwayDefinition:
    """
    临床路径定义

    Attributes:
        pathway_id: 路径唯一标识（如 ICD-10 编码或自定义编号）
        name: 路径名称（如"急性阑尾炎临床路径"）
        disease_code: 疾病诊断编码（ICD-10）
        version: 版本号
        steps: 路径步骤列表（按执行顺序排列）
        description: 路径描述
    """

    def __init__(
        self,
        pathway_id: str,
        name: str,
        disease_code: str,
        version: str = "1.0",
        steps: Optional[List[PathwayStep]] = None,
        description: Optional[str] = None,
    ):
        self.pathway_id = pathway_id
        self.name = name
        self.disease_code = disease_code
        self.version = version
        self.steps = steps or []
        self.description = description or ""

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "pathway_id": self.pathway_id,
            "name": self.name,
            "disease_code": self.disease_code,
            "version": self.version,
            "steps": [step.to_dict() for step in self.steps],
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PathwayDefinition":
        """从字典反序列化"""
        steps = [PathwayStep.from_dict(s) for s in data.get("steps", [])]
        return cls(
            pathway_id=data["pathway_id"],
            name=data["name"],
            disease_code=data["disease_code"],
            version=data.get("version", "1.0"),
            steps=steps,
            description=data.get("description", ""),
        )

    def validate(self) -> List[str]:
        """
        校验路径定义完整性

        Returns:
            错误信息列表，空列表表示校验通过
        """
        errors = []
        if not self.pathway_id:
            errors.append("pathway_id 不能为空")
        if not self.name:
            errors.append("name 不能为空")
        if not self.disease_code:
            errors.append("disease_code 不能为空")
        if not self.steps:
            errors.append("steps 不能为空，至少需要包含一个步骤")
        else:
            # 校验每个步骤
            for i, step in enumerate(self.steps):
                step_errors = step.validate()
                for err in step_errors:
                    errors.append(f"步骤[{i}] {err}")
        return errors

    def get_step(self, step_id: str) -> Optional[PathwayStep]:
        """根据 step_id 获取步骤"""
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None

    def get_step_by_index(self, index: int) -> Optional[PathwayStep]:
        """根据索引获取步骤"""
        if 0 <= index < len(self.steps):
            return self.steps[index]
        return None


class ClinicalEvent:
    """
    临床事件（记录病人在路径执行过程中的每次操作）

    Attributes:
        event_id: 事件唯一标识
        event_type: 事件类型（见 EventType 枚举）
        timestamp: 事件发生时间
        step_id: 关联的步骤ID
        action: 具体操作名称（如"血常规"、"腹部CT"）
        actor: 执行人
        notes: 备注信息
    """

    def __init__(
        self,
        event_id: Optional[str] = None,
        event_type: Optional[EventType] = None,
        timestamp: Optional[datetime] = None,
        step_id: Optional[str] = None,
        action: Optional[str] = None,
        actor: Optional[str] = None,
        notes: Optional[str] = None,
    ):
        self.event_id = event_id or str(uuid.uuid4())
        self.event_type = event_type
        self.timestamp = timestamp or datetime.now()
        self.step_id = step_id
        self.action = action
        self.actor = actor
        self.notes = notes

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value if self.event_type else None,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "step_id": self.step_id,
            "action": self.action,
            "actor": self.actor,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ClinicalEvent":
        """从字典反序列化"""
        event_type = None
        if data.get("event_type"):
            event_type = EventType(data["event_type"])

        timestamp = data.get("timestamp")
        if timestamp and isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        return cls(
            event_id=data.get("event_id"),
            event_type=event_type,
            timestamp=timestamp,
            step_id=data.get("step_id"),
            action=data.get("action"),
            actor=data.get("actor"),
            notes=data.get("notes"),
        )


class PatientPathwayInstance:
    """
    病人路径实例（病人入组后的执行状态）

    Attributes:
        patient_id: 病人ID
        patient_name: 病人姓名
        pathway_id: 路径定义ID
        current_step_index: 当前步骤索引
        enrolled_at: 入组时间
        step_started_at: 当前步骤开始时间
        events: 事件列表
        status: 路径状态
        dept_code: 科室编码
        dept_name: 科室名称
        diagnosis: 诊断信息
    """

    def __init__(
        self,
        patient_id: str,
        patient_name: str,
        pathway_id: str,
        current_step_index: int = 0,
        enrolled_at: Optional[datetime] = None,
        step_started_at: Optional[datetime] = None,
        events: Optional[List[ClinicalEvent]] = None,
        status: PathwayStatus = PathwayStatus.ENROLLED,
        dept_code: Optional[str] = None,
        dept_name: Optional[str] = None,
        diagnosis: Optional[str] = None,
    ):
        self.patient_id = patient_id
        self.patient_name = patient_name
        self.pathway_id = pathway_id
        self.current_step_index = current_step_index
        self.enrolled_at = enrolled_at or datetime.now()
        self.step_started_at = step_started_at or datetime.now()
        self.events = events or []
        self.status = status
        self.dept_code = dept_code
        self.dept_name = dept_name
        self.diagnosis = diagnosis

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "patient_id": self.patient_id,
            "patient_name": self.patient_name,
            "pathway_id": self.pathway_id,
            "current_step_index": self.current_step_index,
            "enrolled_at": self.enrolled_at.isoformat() if self.enrolled_at else None,
            "step_started_at": self.step_started_at.isoformat() if self.step_started_at else None,
            "events": [e.to_dict() for e in self.events],
            "status": self.status.value if isinstance(self.status, PathwayStatus) else self.status,
            "dept_code": self.dept_code,
            "dept_name": self.dept_name,
            "diagnosis": self.diagnosis,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PatientPathwayInstance":
        """从字典反序列化"""
        enrolled_at = data.get("enrolled_at")
        if enrolled_at and isinstance(enrolled_at, str):
            enrolled_at = datetime.fromisoformat(enrolled_at)

        step_started_at = data.get("step_started_at")
        if step_started_at and isinstance(step_started_at, str):
            step_started_at = datetime.fromisoformat(step_started_at)

        status = data.get("status", PathwayStatus.ENROLLED)
        if isinstance(status, str):
            status = PathwayStatus(status)

        events = [ClinicalEvent.from_dict(e) for e in data.get("events", [])]

        return cls(
            patient_id=data["patient_id"],
            patient_name=data["patient_name"],
            pathway_id=data["pathway_id"],
            current_step_index=data.get("current_step_index", 0),
            enrolled_at=enrolled_at,
            step_started_at=step_started_at,
            events=events,
            status=status,
            dept_code=data.get("dept_code"),
            dept_name=data.get("dept_name"),
            diagnosis=data.get("diagnosis"),
        )

    def validate(self) -> List[str]:
        """
        校验路径实例完整性

        Returns:
            错误信息列表，空列表表示校验通过
        """
        errors = []
        if not self.patient_id:
            errors.append("patient_id 不能为空")
        if not self.patient_name:
            errors.append("patient_name 不能为空")
        if not self.pathway_id:
            errors.append("pathway_id 不能为空")
        if self.current_step_index < 0:
            errors.append("current_step_index 不能为负数")
        if self.enrolled_at and self.step_started_at and self.enrolled_at > self.step_started_at:
            errors.append("入组时间不能晚于步骤开始时间")
        return errors

    def add_event(self, event: ClinicalEvent) -> None:
        """添加临床事件"""
        self.events.append(event)

    def get_events_by_step(self, step_id: str) -> List[ClinicalEvent]:
        """获取指定步骤的所有事件"""
        return [e for e in self.events if e.step_id == step_id]

    def get_events_by_type(self, event_type: EventType) -> List[ClinicalEvent]:
        """获取指定类型的所有事件"""
        return [e for e in self.events if e.event_type == event_type]


class DeviationEvent:
    """
    偏离事件（检测到病人执行偏离路径时生成）

    Attributes:
        event_id: 偏离事件唯一标识
        patient_id: 病人ID
        pathway_id: 路径定义ID
        step_id: 发生偏离的步骤ID
        deviation_type: 偏离类型
        deviation_degree: 偏离程度（轻度/中度/重度）
        spc_score: SPC 统计过程控制分数（0-100）
        detected_at: 检测时间
        description: 偏离描述
        suggested_action: 建议整改操作
    """

    def __init__(
        self,
        event_id: Optional[str] = None,
        patient_id: Optional[str] = None,
        pathway_id: Optional[str] = None,
        step_id: Optional[str] = None,
        deviation_type: Optional[str] = None,
        deviation_degree: Optional[str] = None,
        spc_score: float = 0.0,
        detected_at: Optional[datetime] = None,
        description: Optional[str] = None,
        suggested_action: Optional[str] = None,
    ):
        self.event_id = event_id or str(uuid.uuid4())
        self.patient_id = patient_id
        self.pathway_id = pathway_id
        self.step_id = step_id
        self.deviation_type = deviation_type
        self.deviation_degree = deviation_degree
        self.spc_score = spc_score
        self.detected_at = detected_at or datetime.now()
        self.description = description
        self.suggested_action = suggested_action

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "event_id": self.event_id,
            "patient_id": self.patient_id,
            "pathway_id": self.pathway_id,
            "step_id": self.step_id,
            "deviation_type": self.deviation_type,
            "deviation_degree": self.deviation_degree,
            "spc_score": self.spc_score,
            "detected_at": self.detected_at.isoformat() if self.detected_at else None,
            "description": self.description,
            "suggested_action": self.suggested_action,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeviationEvent":
        """从字典反序列化"""
        detected_at = data.get("detected_at")
        if detected_at and isinstance(detected_at, str):
            detected_at = datetime.fromisoformat(detected_at)

        return cls(
            event_id=data.get("event_id"),
            patient_id=data.get("patient_id"),
            pathway_id=data.get("pathway_id"),
            step_id=data.get("step_id"),
            deviation_type=data.get("deviation_type"),
            deviation_degree=data.get("deviation_degree"),
            spc_score=data.get("spc_score", 0.0),
            detected_at=detected_at,
            description=data.get("description"),
            suggested_action=data.get("suggested_action"),
        )

    def validate(self) -> List[str]:
        """
        校验偏离事件完整性

        Returns:
            错误信息列表，空列表表示校验通过
        """
        errors = []
        if not self.event_id:
            errors.append("event_id 不能为空")
        if not self.patient_id:
            errors.append("patient_id 不能为空")
        if not self.pathway_id:
            errors.append("pathway_id 不能为空")
        if not self.deviation_type:
            errors.append("deviation_type 不能为空")
        if self.spc_score < 0 or self.spc_score > 100:
            errors.append("spc_score 必须在 0-100 之间")
        return errors

    @property
    def alert_level(self) -> str:
        """根据 SPC 分数推断预警级别"""
        if self.spc_score >= 80:
            return "CRITICAL"
        elif self.spc_score >= 60:
            return "WARNING"
        elif self.spc_score >= 40:
            return "INFO"
        else:
            return "INFO"
