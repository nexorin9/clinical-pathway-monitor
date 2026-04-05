"""
测试数据工厂

提供 PathwayFactory、EventFactory 等工厂类，简化测试用例创建。
所有工厂类支持链式调用和关键字参数覆盖。
"""
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

from src.models.pathway import (
    PathwayDefinition,
    PathwayStep,
    PathwayStatus,
    EventType,
    ClinicalEvent,
    PatientPathwayInstance,
    DeviationEvent,
)


# ---------------------------------------------------------------------------
# 计数器（用于生成唯一 ID）
# ---------------------------------------------------------------------------
_patient_counter = [0]
_event_counter = [0]
_deviation_counter = [0]
_pathway_counter = [0]


def _reset_counters() -> None:
    """重置所有计数器（用于测试隔离）"""
    _patient_counter[0] = 0
    _event_counter[0] = 0
    _deviation_counter[0] = 0
    _pathway_counter[0] = 0


def _next_patient_id() -> str:
    _patient_counter[0] += 1
    return f"P{_patient_counter[0]:05d}"


def _next_event_id() -> str:
    _event_counter[0] += 1
    return f"EVT{_event_counter[0]:06d}"


def _next_deviation_id() -> str:
    _deviation_counter[0] += 1
    return f"DEV{_deviation_counter[0]:06d}"


def _next_pathway_id() -> str:
    _pathway_counter[0] += 1
    return f"PATH{_pathway_counter[0]:04d}"


# ---------------------------------------------------------------------------
# PathwayFactory
# ---------------------------------------------------------------------------

class PathwayFactory:
    """
    临床路径定义工厂

    用法示例::

        pathway = PathwayFactory.build(
            name="急性阑尾炎",
            steps=[
                {"step_id": "S1", "name": "入院", "expected_duration_hours": 4},
            ]
        )
    """

    @classmethod
    def build(
        cls,
        pathway_id: Optional[str] = None,
        name: str = "测试路径",
        disease_code: str = "K35.9",
        version: str = "1.0",
        description: str = "自动化测试路径",
        steps: Optional[List[Dict[str, Any]]] = None,
    ) -> PathwayDefinition:
        """
        构建路径定义

        Args:
            pathway_id: 路径 ID，默认自动生成
            name: 路径名称
            disease_code: ICD-10 编码
            version: 版本号
            description: 路径描述
            steps: 步骤列表，每项为 dict

        Returns:
            PathwayDefinition 实例
        """
        if pathway_id is None:
            pathway_id = _next_pathway_id()

        if steps is None:
            steps = [
                {
                    "step_id": "S1",
                    "name": "步骤一",
                    "expected_duration_hours": 4.0,
                    "required_actions": ["操作A", "操作B"],
                    "optional_actions": [],
                    "max_delay_hours": 6.0,
                },
                {
                    "step_id": "S2",
                    "name": "步骤二",
                    "expected_duration_hours": 8.0,
                    "required_actions": ["操作C"],
                    "optional_actions": ["操作D"],
                    "max_delay_hours": 12.0,
                },
            ]

        pathway_steps = []
        for step_data in steps:
            step_data = dict(step_data)  # 复制，不修改原始
            if "step_id" not in step_data:
                step_data["step_id"] = f"S{len(pathway_steps)+1}"
            pathway_steps.append(PathwayStep(**step_data))

        return PathwayDefinition(
            pathway_id=pathway_id,
            name=name,
            disease_code=disease_code,
            version=version,
            steps=pathway_steps,
            description=description,
        )

    @classmethod
    def build_simple(cls, step_count: int = 3) -> PathwayDefinition:
        """
        构建简单路径（每步仅含必需操作）

        Args:
            step_count: 步骤数量

        Returns:
            PathwayDefinition 实例
        """
        steps = []
        for i in range(step_count):
            steps.append({
                "step_id": f"S{i+1}",
                "name": f"步骤{i+1}",
                "expected_duration_hours": 2.0,
                "required_actions": [f"操作{i+1}A", f"操作{i+1}B"],
                "optional_actions": [],
                "max_delay_hours": 3.0,
            })
        return cls.build(
            pathway_id=f"simple_{step_count}step",
            name=f"简单{step_count}步路径",
            steps=steps,
        )

    @classmethod
    def build_with_delays(cls) -> PathwayDefinition:
        """构建含不同延迟阈值的路径"""
        steps = [
            {
                "step_id": "S1",
                "name": "紧急步骤",
                "expected_duration_hours": 1.0,
                "required_actions": ["紧急操作"],
                "optional_actions": [],
                "max_delay_hours": 2.0,  # 短超时
            },
            {
                "step_id": "S2",
                "name": "常规步骤",
                "expected_duration_hours": 24.0,
                "required_actions": ["常规操作"],
                "optional_actions": [],
                "max_delay_hours": 48.0,  # 长超时
            },
        ]
        return cls.build(pathway_id="delayed_path", name="延迟测试路径", steps=steps)


# ---------------------------------------------------------------------------
# EventFactory
# ---------------------------------------------------------------------------

class EventFactory:
    """
    临床事件工厂

    用法示例::

        event = EventFactory.build(
            event_type=EventType.LAB_COMPLETED,
            step_id="S1",
        )
    """

    @classmethod
    def build(
        cls,
        event_id: Optional[str] = None,
        event_type: EventType = EventType.ORDER_PLACED,
        timestamp: Optional[datetime] = None,
        step_id: str = "S1",
        action: str = "测试操作",
        actor: str = "测试医生",
        notes: Optional[str] = None,
    ) -> ClinicalEvent:
        """
        构建临床事件

        Args:
            event_id: 事件 ID，默认自动生成
            event_type: 事件类型
            timestamp: 发生时间，默认当前时间
            step_id: 关联步骤 ID
            action: 操作名称
            actor: 执行人
            notes: 备注

        Returns:
            ClinicalEvent 实例
        """
        return ClinicalEvent(
            event_id=event_id or _next_event_id(),
            event_type=event_type,
            timestamp=timestamp or datetime.now(),
            step_id=step_id,
            action=action,
            actor=actor,
            notes=notes,
        )

    @classmethod
    def build_sequence(
        cls,
        step_ids: Sequence[str],
        event_types: Optional[Sequence[EventType]] = None,
        start_time: Optional[datetime] = None,
        interval_minutes: int = 30,
    ) -> List[ClinicalEvent]:
        """
        构建有序事件序列

        Args:
            step_ids: 步骤 ID 序列
            event_types: 事件类型序列，默认全为 ORDER_PLACED
            start_time: 起始时间，默认当前时间
            interval_minutes: 事件间隔（分钟）

        Returns:
            ClinicalEvent 列表
        """
        if event_types is None:
            event_types = [EventType.ORDER_PLACED] * len(step_ids)

        events = []
        current_time = start_time or datetime.now()

        for i, (step_id, event_type) in enumerate(zip(step_ids, event_types)):
            events.append(cls.build(
                event_id=f"SEQ{_event_counter[0]+i+1:06d}",
                event_type=event_type,
                timestamp=current_time - timedelta(minutes=interval_minutes * (len(step_ids) - i)),
                step_id=step_id,
                action=f"操作{step_id}",
                actor="测试执行人",
            ))
            _event_counter[0] += 1

        return events

    @classmethod
    def build_step_enter_exit(
        cls,
        step_id: str,
        enter_time: Optional[datetime] = None,
        exit_time: Optional[datetime] = None,
        gap_minutes: int = 60,
    ) -> List[ClinicalEvent]:
        """构建进入步骤和退出步骤事件对"""
        if enter_time is None:
            enter_time = datetime.now()
        if exit_time is None:
            exit_time = enter_time + timedelta(minutes=gap_minutes)

        return [
            cls.build(
                event_type=EventType.STEP_ENTER,
                timestamp=enter_time,
                step_id=step_id,
                action=f"进入步骤{step_id}",
                actor="护士",
            ),
            cls.build(
                event_type=EventType.STEP_EXIT,
                timestamp=exit_time,
                step_id=step_id,
                action=f"退出步骤{step_id}",
                actor="医生",
            ),
        ]


# ---------------------------------------------------------------------------
# PatientFactory
# ---------------------------------------------------------------------------

class PatientFactory:
    """
    病人路径实例工厂

    用法示例::

        patient = PatientFactory.build(
            pathway_id="acute_appendicitis",
            current_step_index=1,
        )
    """

    @classmethod
    def build(
        cls,
        patient_id: Optional[str] = None,
        patient_name: str = "测试患者",
        pathway_id: str = "test_pathway",
        current_step_index: int = 0,
        enrolled_at: Optional[datetime] = None,
        step_started_at: Optional[datetime] = None,
        events: Optional[List[ClinicalEvent]] = None,
        status: PathwayStatus = PathwayStatus.IN_PROGRESS,
        dept_code: str = "0101",
        dept_name: str = "测试科室",
        diagnosis: str = "测试诊断",
    ) -> PatientPathwayInstance:
        """
        构建病人路径实例

        Args:
            patient_id: 病人 ID，默认自动生成
            patient_name: 病人姓名
            pathway_id: 路径 ID
            current_step_index: 当前步骤索引
            enrolled_at: 入组时间
            step_started_at: 当前步骤开始时间
            events: 临床事件列表
            status: 路径状态
            dept_code: 科室编码
            dept_name: 科室名称
            diagnosis: 诊断信息

        Returns:
            PatientPathwayInstance 实例
        """
        now = datetime.now()
        if enrolled_at is None:
            enrolled_at = now - timedelta(hours=2)
        if step_started_at is None:
            step_started_at = now - timedelta(hours=1)

        return PatientPathwayInstance(
            patient_id=patient_id or _next_patient_id(),
            patient_name=patient_name,
            pathway_id=pathway_id,
            current_step_index=current_step_index,
            enrolled_at=enrolled_at,
            step_started_at=step_started_at,
            events=events or [],
            status=status,
            dept_code=dept_code,
            dept_name=dept_name,
            diagnosis=diagnosis,
        )

    @classmethod
    def build_with_events(
        cls,
        event_count: int = 5,
        pathway_id: str = "test_pathway",
        current_step_index: int = 1,
    ) -> PatientPathwayInstance:
        """
        构建带随机临床事件的病人实例

        Args:
            event_count: 事件数量
            pathway_id: 路径 ID
            current_step_index: 当前步骤索引

        Returns:
            PatientPathwayInstance 实例
        """
        events = EventFactory.build_sequence(
            step_ids=[f"S{(i%3)+1}" for i in range(event_count)],
            event_types=[EventType.ORDER_PLACED, EventType.LAB_COMPLETED, EventType.STEP_ENTER][:min(event_count, 3)]
            * (event_count // 3 + 1),
        )[:event_count]

        return cls.build(
            pathway_id=pathway_id,
            current_step_index=current_step_index,
            events=events,
        )

    @classmethod
    def build_batch(cls, count: int, **kwargs) -> List[PatientPathwayInstance]:
        """批量构建病人实例"""
        patients = []
        for i in range(count):
            kwargs_copy = dict(kwargs)
            if "patient_id" not in kwargs_copy:
                kwargs_copy["patient_id"] = f"P_BATCH_{i+1:03d}"
            if "patient_name" not in kwargs_copy:
                kwargs_copy["patient_name"] = f"批量患者{i+1}"
            patients.append(cls.build(**kwargs_copy))
        return patients


# ---------------------------------------------------------------------------
# DeviationFactory
# ---------------------------------------------------------------------------

class DeviationFactory:
    """
    偏离事件工厂

    用法示例::

        deviation = DeviationFactory.build(
            patient_id="P12345",
            pathway_id="acute_appendicitis",
            step_id="S1",
            deviation_type="DELAYED",
            spc_score=65.0,
        )
    """

    @classmethod
    def build(
        cls,
        event_id: Optional[str] = None,
        patient_id: str = "P12345",
        pathway_id: str = "test_pathway",
        step_id: str = "S1",
        deviation_type: str = "DELAYED",
        deviation_degree: str = "轻度",
        spc_score: float = 50.0,
        detected_at: Optional[datetime] = None,
        description: Optional[str] = None,
        suggested_action: Optional[str] = None,
    ) -> DeviationEvent:
        """
        构建偏离事件

        Args:
            event_id: 偏离事件 ID，默认自动生成
            patient_id: 病人 ID
            pathway_id: 路径 ID
            step_id: 步骤 ID
            deviation_type: 偏离类型
            deviation_degree: 偏离程度
            spc_score: SPC 分数
            detected_at: 检测时间
            description: 偏离描述
            suggested_action: 建议操作

        Returns:
            DeviationEvent 实例
        """
        if description is None:
            description = f"{deviation_type}偏离发生在步骤{step_id}"
        if suggested_action is None:
            suggested_action = f"建议对步骤{step_id}进行整改"

        return DeviationEvent(
            event_id=event_id or _next_deviation_id(),
            patient_id=patient_id,
            pathway_id=pathway_id,
            step_id=step_id,
            deviation_type=deviation_type,
            deviation_degree=deviation_degree,
            spc_score=spc_score,
            detected_at=detected_at or datetime.now(),
            description=description,
            suggested_action=suggested_action,
        )

    @classmethod
    def build_delayed(
        cls,
        patient_id: str = "P12345",
        pathway_id: str = "test_pathway",
        step_id: str = "S1",
        spc_score: float = 65.0,
    ) -> DeviationEvent:
        """构建延迟偏离"""
        return cls.build(
            patient_id=patient_id,
            pathway_id=pathway_id,
            step_id=step_id,
            deviation_type="DELAYED",
            deviation_degree="中度",
            spc_score=spc_score,
            description=f"步骤{step_id}执行超时",
            suggested_action="立即完成当前步骤操作",
        )

    @classmethod
    def build_skip_step(
        cls,
        patient_id: str = "P12345",
        pathway_id: str = "test_pathway",
        skipped_step_id: str = "S1",
        next_step_id: str = "S2",
        spc_score: float = 75.0,
    ) -> DeviationEvent:
        """构建跳步骤偏离"""
        return cls.build(
            patient_id=patient_id,
            pathway_id=pathway_id,
            step_id=skipped_step_id,
            deviation_type="SKIP_STEP",
            deviation_degree="重度",
            spc_score=spc_score,
            description=f"跳过了步骤{skipped_step_id}直接进入{next_step_id}",
            suggested_action=f"补做步骤{skipped_step_id}的必需操作",
        )

    @classmethod
    def build_batch(cls, count: int, **kwargs) -> List[DeviationEvent]:
        """批量构建偏离事件"""
        deviations = []
        for i in range(count):
            kwargs_copy = dict(kwargs)
            if "patient_id" not in kwargs_copy:
                kwargs_copy["patient_id"] = f"P{20000+i}"
            deviations.append(cls.build(**kwargs_copy))
        return deviations
