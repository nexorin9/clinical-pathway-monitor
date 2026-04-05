"""
临床路径状态机引擎
实现路径状态机核心逻辑：事件注入 → 步骤状态更新 → 规则判断 → 偏离检测
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayDefinition,
    PathwayStatus,
    PathwayStep,
    PatientPathwayInstance,
    DeviationEvent,
)
from src.engine.rules import (
    AlertLevel,
    DeviationRuleRegistry,
    DeviationType,
)


class StepStatus(str, Enum):
    """步骤执行状态"""
    NORMAL = "normal"           # 正常
    WARNING = "warning"         # 预警（即将超时）
    DEVIATION = "deviation"     # 偏离
    COMPLETED = "completed"     # 已完成
    SKIPPED = "skipped"         # 已跳过


@dataclass
class StepExecutionContext:
    """
    步骤执行上下文
    追踪步骤执行过程中的状态
    """
    step_id: str
    step_index: int
    started_at: datetime
    expected_end_at: datetime
    max_end_at: datetime
    required_actions_completed: List[str] = field(default_factory=list)
    all_required_actions_completed: bool = False
    status: StepStatus = StepStatus.NORMAL

    def update_status(self, now: datetime) -> None:
        """根据当前时间更新步骤状态"""
        if self.all_required_actions_completed:
            self.status = StepStatus.COMPLETED
        elif now > self.max_end_at:
            self.status = StepStatus.DEVIATION
        elif now > self.expected_end_at:
            self.status = StepStatus.WARNING


@dataclass
class ProcessEventResult:
    """
    事件处理结果
    """
    instance: PatientPathwayInstance
    deviations: List[DeviationEvent]
    step_status_changed: bool
    new_step_index: Optional[int] = None


class PathwayStateMachine:
    """
    临床路径状态机

    管理病人路径实例的状态转换，包括：
    - 事件注入与处理
    - 步骤状态更新
    - 偏离规则判断
    - 超时检测
    """

    def __init__(
        self,
        pathway_def: PathwayDefinition,
        rule_registry: Optional[DeviationRuleRegistry] = None,
    ):
        """
        初始化状态机

        Args:
            pathway_def: 路径定义
            rule_registry: 偏离规则注册表（默认创建空注册表）
        """
        self.pathway_def = pathway_def
        self.rule_registry = rule_registry or DeviationRuleRegistry()

        # 步骤执行上下文映射: step_id -> StepExecutionContext
        self._step_contexts: Dict[str, StepExecutionContext] = {}

        # 记录每个步骤的进入时间
        self._step_enter_times: Dict[str, datetime] = {}

        # 已完成的步骤索引集合
        self._completed_steps: set = set()

        # 追踪已执行的医嘱（action -> timestamp）
        self._executed_actions: Dict[str, datetime] = {}

    def reset(self) -> None:
        """重置状态机状态"""
        self._step_contexts.clear()
        self._step_enter_times.clear()
        self._completed_steps.clear()
        self._executed_actions.clear()

    def process_event(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> ProcessEventResult:
        """
        处理临床事件

        Args:
            instance: 病人路径实例
            event: 临床事件

        Returns:
            ProcessEventResult: 包含更新后的实例、偏离事件列表、状态是否变化
        """
        deviations: List[DeviationEvent] = []
        step_status_changed = False
        new_step_index = None

        # 添加事件到实例
        instance.add_event(event)

        # 根据事件类型处理
        if event.event_type == EventType.STEP_ENTER:
            step_status_changed, deviations = self._handle_step_enter(instance, event)
        elif event.event_type == EventType.STEP_EXIT:
            step_status_changed, deviations = self._handle_step_exit(instance, event)
        elif event.event_type == EventType.ORDER_PLACED:
            deviations = self._handle_order_placed(instance, event)
        elif event.event_type == EventType.ORDER_EXECUTED:
            deviations = self._handle_order_executed(instance, event)
        elif event.event_type in (EventType.LAB_COMPLETED, EventType.EXAM_COMPLETED):
            deviations = self._handle_lab_exam_completed(instance, event)

        # 检查当前步骤是否超时（产生延迟偏离）
        timeout_deviations = self._check_step_timeout(instance)
        deviations.extend(timeout_deviations)

        return ProcessEventResult(
            instance=instance,
            deviations=deviations,
            step_status_changed=step_status_changed,
            new_step_index=new_step_index,
        )

    def _handle_step_enter(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> Tuple[bool, List[DeviationEvent]]:
        """
        处理进入步骤事件

        Args:
            instance: 病人路径实例
            event: STEP_ENTER 事件

        Returns:
            (状态是否变化, 偏离事件列表)
        """
        deviations: List[DeviationEvent] = []
        step_status_changed = False

        # 获取目标步骤
        target_step_id = event.step_id or self._get_step_id_by_index(instance.current_step_index)
        target_index = instance.current_step_index

        # 如果事件指定了 step_id，需要找到对应的索引
        if event.step_id:
            target_index = self._get_step_index_by_id(event.step_id)
            if target_index is None:
                target_index = instance.current_step_index

        current_step = self.pathway_def.get_step_by_index(target_index)
        if current_step is None:
            return step_status_changed, deviations

        # 检查是否是跳过步骤（进入了比当前索引更后的步骤）
        if target_index > instance.current_step_index:
            # 检查是否跳过了中间步骤
            for skipped_idx in range(instance.current_step_index, target_index):
                skipped_step = self.pathway_def.get_step_by_index(skipped_idx)
                if skipped_step and skipped_idx not in self._completed_steps:
                    # 产生了跳步骤偏离
                    deviation = self._create_deviation(
                        instance=instance,
                        step_id=skipped_step.step_id,
                        deviation_type=DeviationType.SKIP_STEP,
                        description=f"跳过了步骤: {skipped_step.name}",
                    )
                    deviations.append(deviation)
                    self._completed_steps.add(skipped_idx)

            step_status_changed = True

        # 如果进入的是更前的步骤（回退），检查顺序错误
        if target_index < instance.current_step_index:
            deviation = self._create_deviation(
                instance=instance,
                step_id=current_step.step_id,
                deviation_type=DeviationType.WRONG_SEQUENCE,
                description=f"步骤执行顺序错误：从第{instance.current_step_index + 1}步回退到第{target_index + 1}步",
            )
            deviations.append(deviation)
            step_status_changed = True

        # 更新实例的当前步骤
        old_step_index = instance.current_step_index
        instance.current_step_index = target_index
        instance.step_started_at = event.timestamp or datetime.now()
        instance.status = PathwayStatus.IN_PROGRESS

        # 创建步骤执行上下文
        now = event.timestamp or datetime.now()
        expected_end = now + timedelta(hours=current_step.expected_duration_hours)
        max_end = now + timedelta(hours=current_step.max_delay_hours)

        ctx = StepExecutionContext(
            step_id=current_step.step_id,
            step_index=target_index,
            started_at=now,
            expected_end_at=expected_end,
            max_end_at=max_end,
        )
        self._step_contexts[current_step.step_id] = ctx
        self._step_enter_times[current_step.step_id] = now

        if target_index != old_step_index:
            step_status_changed = True

        return step_status_changed, deviations

    def _handle_step_exit(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> Tuple[bool, List[DeviationEvent]]:
        """
        处理退出步骤事件

        Args:
            instance: 病人路径实例
            event: STEP_EXIT 事件

        Returns:
            (状态是否变化, 偏离事件列表)
        """
        deviations: List[DeviationEvent] = []
        step_status_changed = False

        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return step_status_changed, deviations

        step_id = current_step.step_id

        # 检查必需操作是否全部完成
        ctx = self._step_contexts.get(step_id)
        if ctx:
            required_actions = current_step.required_actions or []
            for action in required_actions:
                if action not in ctx.required_actions_completed:
                    # 漏做必需操作
                    deviation = self._create_deviation(
                        instance=instance,
                        step_id=step_id,
                        deviation_type=DeviationType.MISSING_ACTION,
                        description=f"步骤 {current_step.name} 漏做必需操作: {action}",
                    )
                    deviations.append(deviation)

            ctx.all_required_actions_completed = True

        # 标记当前步骤为完成
        self._completed_steps.add(instance.current_step_index)

        # 自动推进到下一步（如果没有指定目标步骤）
        if not event.step_id or event.step_id == step_id:
            next_index = instance.current_step_index + 1
            if next_index < len(self.pathway_def.steps):
                instance.current_step_index = next_index
                instance.step_started_at = event.timestamp or datetime.now()
                step_status_changed = True
            else:
                # 路径完成
                instance.status = PathwayStatus.COMPLETED
                step_status_changed = True

        return step_status_changed, deviations

    def _handle_order_placed(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> List[DeviationEvent]:
        """
        处理医嘱下达事件

        Args:
            instance: 病人路径实例
            event: ORDER_PLACED 事件

        Returns:
            偏离事件列表
        """
        deviations: List[DeviationEvent] = []

        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return deviations

        action = event.action

        # 检查是否是多做的操作（不在必需和可选列表中）
        required_actions = current_step.required_actions or []
        optional_actions = current_step.optional_actions or []

        if action and action not in required_actions and action not in optional_actions:
            # 额外操作
            deviation = self._create_deviation(
                instance=instance,
                step_id=current_step.step_id,
                deviation_type=DeviationType.EXTRA_ACTION,
                description=f"步骤 {current_step.name} 执行了额外操作: {action}",
            )
            deviations.append(deviation)

        return deviations

    def _handle_order_executed(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> List[DeviationEvent]:
        """
        处理医嘱执行事件

        Args:
            instance: 病人路径实例
            event: ORDER_EXECUTED 事件

        Returns:
            偏离事件列表
        """
        deviations: List[DeviationEvent] = []

        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return deviations

        action = event.action

        # 记录已执行的操作
        if action:
            self._executed_actions[action] = event.timestamp or datetime.now()

        # 更新步骤执行上下文中的已完成操作
        ctx = self._step_contexts.get(current_step.step_id)
        if ctx and action:
            if action not in ctx.required_actions_completed:
                ctx.required_actions_completed.append(action)

            # 检查是否所有必需操作都已完成
            required_actions = current_step.required_actions or []
            ctx.all_required_actions_completed = all(
                a in ctx.required_actions_completed for a in required_actions
            )

        return deviations

    def _handle_lab_exam_completed(
        self,
        instance: PatientPathwayInstance,
        event: ClinicalEvent,
    ) -> List[DeviationEvent]:
        """
        处理检验/检查完成事件

        Args:
            instance: 病人路径实例
            event: LAB_COMPLETED 或 EXAM_COMPLETED 事件

        Returns:
            偏离事件列表
        """
        deviations: List[DeviationEvent] = []

        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return deviations

        action = event.action

        # 记录已完成的操作
        if action:
            self._executed_actions[action] = event.timestamp or datetime.now()

        # 更新步骤执行上下文
        ctx = self._step_contexts.get(current_step.step_id)
        if ctx and action:
            if action not in ctx.required_actions_completed:
                ctx.required_actions_completed.append(action)

        return deviations

    def _check_step_timeout(
        self,
        instance: PatientPathwayInstance,
    ) -> List[DeviationEvent]:
        """
        检查当前步骤是否超时

        Args:
            instance: 病人路径实例

        Returns:
            偏离事件列表（延迟偏离）
        """
        deviations: List[DeviationEvent] = []
        now = datetime.now()

        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return deviations

        ctx = self._step_contexts.get(current_step.step_id)
        if ctx is None:
            return deviations

        # 更新状态
        ctx.update_status(now)

        # 检查是否超时
        if ctx.status == StepStatus.DEVIATION:
            # 只有当还没有为这个步骤创建过延迟偏离时才创建
            delay_key = f"{instance.patient_id}_{current_step.step_id}_DELAYED"
            if not hasattr(self, '_reported_delays'):
                self._reported_delays = set()

            if delay_key not in self._reported_delays:
                deviation = self._create_deviation(
                    instance=instance,
                    step_id=current_step.step_id,
                    deviation_type=DeviationType.DELAYED,
                    description=f"步骤 {current_step.name} 执行超时（最大允许 {current_step.max_delay_hours} 小时）",
                )
                deviations.append(deviation)
                self._reported_delays.add(delay_key)

        return deviations

    def check_step_timeout(
        self,
        instance: PatientPathwayInstance,
    ) -> Optional[DeviationEvent]:
        """
        检测当前步骤是否超时

        Args:
            instance: 病人路径实例

        Returns:
            超时偏离事件，如果没有超时则返回 None
        """
        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return None

        ctx = self._step_contexts.get(current_step.step_id)
        if ctx is None:
            return None

        now = datetime.now()
        ctx.update_status(now)

        if ctx.status == StepStatus.DEVIATION:
            deviation = self._create_deviation(
                instance=instance,
                step_id=current_step.step_id,
                deviation_type=DeviationType.DELAYED,
                description=f"步骤 {current_step.name} 执行超时",
            )
            return deviation

        return None

    def get_pending_steps(
        self,
        instance: PatientPathwayInstance,
        warning_threshold_hours: float = 1.0,
    ) -> List[Dict[str, Any]]:
        """
        获取即将超时或已超时的步骤列表

        Args:
            instance: 病人路径实例
            warning_threshold_hours: 预警阈值（小时），超过此时间开始预警

        Returns:
            包含步骤信息和紧迫程度的字典列表
        """
        pending = []
        now = datetime.now()

        # 检查当前步骤
        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step:
            ctx = self._step_contexts.get(current_step.step_id)
            if ctx:
                ctx.update_status(now)
                urgency = "overdue" if ctx.status == StepStatus.DEVIATION else "warning"
                pending.append({
                    "step_id": current_step.step_id,
                    "step_name": current_step.name,
                    "step_index": instance.current_step_index,
                    "patient_id": instance.patient_id,
                    "status": ctx.status.value,
                    "urgency": urgency,
                    "started_at": ctx.started_at,
                    "expected_end_at": ctx.expected_end_at,
                    "max_end_at": ctx.max_end_at,
                    "overdue_minutes": max(0, (now - ctx.max_end_at).total_seconds() / 60),
                })

        return pending

    def get_step_status(
        self,
        instance: PatientPathwayInstance,
    ) -> StepStatus:
        """
        获取当前步骤状态

        Args:
            instance: 病人路径实例

        Returns:
            步骤状态
        """
        current_step = self.pathway_def.get_step_by_index(instance.current_step_index)
        if current_step is None:
            return StepStatus.NORMAL

        # 先检查是否已完成
        if instance.current_step_index in self._completed_steps:
            return StepStatus.COMPLETED

        ctx = self._step_contexts.get(current_step.step_id)
        if ctx is None:
            return StepStatus.NORMAL

        now = datetime.now()
        ctx.update_status(now)
        return ctx.status

    def get_all_step_statuses(
        self,
        instance: PatientPathwayInstance,
    ) -> List[Dict[str, Any]]:
        """
        获取所有步骤的执行状态

        Args:
            instance: 病人路径实例

        Returns:
            所有步骤的状态列表
        """
        statuses = []
        now = datetime.now()

        for idx, step in enumerate(self.pathway_def.steps):
            ctx = self._step_contexts.get(step.step_id)

            if idx == instance.current_step_index and ctx:
                ctx.update_status(now)
                status = ctx.status
                urgency = ctx.status.value
            elif idx in self._completed_steps:
                status = StepStatus.COMPLETED
                urgency = "completed"
            elif idx < instance.current_step_index:
                status = StepStatus.SKIPPED
                urgency = "skipped"
            else:
                status = StepStatus.NORMAL
                urgency = "pending"

            statuses.append({
                "step_id": step.step_id,
                "step_name": step.name,
                "step_index": idx,
                "status": status.value,
                "urgency": urgency,
                "is_current": idx == instance.current_step_index,
            })

        return statuses

    def _create_deviation(
        self,
        instance: PatientPathwayInstance,
        step_id: str,
        deviation_type: DeviationType,
        description: str,
        spc_score: float = 0.0,
    ) -> DeviationEvent:
        """
        创建偏离事件

        Args:
            instance: 病人路径实例
            step_id: 步骤ID
            deviation_type: 偏离类型
            description: 偏离描述
            spc_score: SPC 分数

        Returns:
            偏离事件
        """
        # 计算 SPC 分数（基于偏离类型权重）
        if spc_score == 0.0:
            spc_score = deviation_type.severity_weight * 10  # 权重 * 10 = 0-100

        return DeviationEvent(
            patient_id=instance.patient_id,
            pathway_id=instance.pathway_id,
            step_id=step_id,
            deviation_type=deviation_type.value,
            deviation_degree=self._get_deviation_degree(spc_score),
            spc_score=spc_score,
            description=description,
            suggested_action=self._get_suggested_action(deviation_type),
        )

    def _get_deviation_degree(self, spc_score: float) -> str:
        """根据 SPC 分数确定偏离程度"""
        if spc_score >= 80:
            return "重度"
        elif spc_score >= 60:
            return "中度"
        elif spc_score >= 40:
            return "轻度"
        else:
            return "轻微"

    def _get_suggested_action(self, deviation_type: DeviationType) -> str:
        """获取偏离类型的建议整改操作"""
        suggestions = {
            DeviationType.SKIP_STEP: "立即补做被跳过的步骤，并记录跳步原因",
            DeviationType.DELAYED: "加快执行进度，评估是否需要追加资源",
            DeviationType.MISSING_ACTION: "立即补做漏掉的必需操作",
            DeviationType.EXTRA_ACTION: "评估额外操作的必要性，必要时记录说明",
            DeviationType.WRONG_SEQUENCE: "纠正后续步骤顺序，确保按路径定义执行",
        }
        return suggestions.get(deviation_type, "请质控人员评估处理")

    def _get_step_id_by_index(self, index: int) -> Optional[str]:
        """根据索引获取步骤ID"""
        step = self.pathway_def.get_step_by_index(index)
        return step.step_id if step else None

    def _get_step_index_by_id(self, step_id: str) -> Optional[int]:
        """根据步骤ID获取索引"""
        for idx, step in enumerate(self.pathway_def.steps):
            if step.step_id == step_id:
                return idx
        return None


class PathwayStateMachineManager:
    """
    状态机管理器
    管理多个路径实例的状态机
    """

    def __init__(self):
        self._machines: Dict[str, PathwayStateMachine] = {}

    def get_or_create_machine(
        self,
        instance: PatientPathwayInstance,
        pathway_def: PathwayDefinition,
        rule_registry: Optional[DeviationRuleRegistry] = None,
    ) -> PathwayStateMachine:
        """
        获取或创建路径实例对应的状态机

        Args:
            instance: 病人路径实例
            pathway_def: 路径定义
            rule_registry: 偏离规则注册表

        Returns:
            状态机实例
        """
        key = f"{instance.patient_id}_{instance.pathway_id}"
        if key not in self._machines:
            self._machines[key] = PathwayStateMachine(pathway_def, rule_registry)
        return self._machines[key]

    def remove_machine(self, patient_id: str, pathway_id: str) -> bool:
        """
        移除状态机

        Args:
            patient_id: 病人ID
            pathway_id: 路径ID

        Returns:
            是否成功移除
        """
        key = f"{patient_id}_{pathway_id}"
        if key in self._machines:
            del self._machines[key]
            return True
        return False

    def reset_all(self) -> None:
        """重置所有状态机"""
        for machine in self._machines.values():
            machine.reset()
        self._machines.clear()
