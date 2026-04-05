"""
临床路径状态机测试
测试状态转移、偏离检测、超时判断、边界情况
"""
import pytest
from datetime import datetime, timedelta

from src.engine.state_machine import (
    PathwayStateMachine,
    PathwayStateMachineManager,
    StepStatus,
    ProcessEventResult,
)
from src.engine.rules import (
    AlertLevel,
    DeviationRuleRegistry,
    DeviationType,
)
from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayDefinition,
    PathwayStep,
    PatientPathwayInstance,
    PathwayStatus,
)


def create_sample_pathway() -> PathwayDefinition:
    """创建示例路径定义"""
    steps = [
        PathwayStep(
            step_id="STEP_001",
            name="入院诊断",
            expected_duration_hours=2.0,
            required_actions=["血常规", "体格检查"],
            optional_actions=["心电图"],
            max_delay_hours=4.0,
        ),
        PathwayStep(
            step_id="STEP_002",
            name="术前检查",
            expected_duration_hours=4.0,
            required_actions=["凝血功能", "感染筛查"],
            optional_actions=["超声检查"],
            max_delay_hours=8.0,
        ),
        PathwayStep(
            step_id="STEP_003",
            name="手术治疗",
            expected_duration_hours=6.0,
            required_actions=["手术操作", "麻醉"],
            optional_actions=["输血"],
            max_delay_hours=10.0,
        ),
        PathwayStep(
            step_id="STEP_004",
            name="术后恢复",
            expected_duration_hours=24.0,
            required_actions=["术后观察", "换药"],
            optional_actions=["康复指导"],
            max_delay_hours=36.0,
        ),
    ]

    return PathwayDefinition(
        pathway_id="AP001",
        name="急性阑尾炎临床路径",
        disease_code="K35",
        version="1.0",
        steps=steps,
        description="急性阑尾炎标准临床路径",
    )


def create_sample_instance() -> PatientPathwayInstance:
    """创建示例路径实例"""
    return PatientPathwayInstance(
        patient_id="P001",
        patient_name="张三",
        pathway_id="AP001",
        current_step_index=0,
        enrolled_at=datetime.now(),
        step_started_at=datetime.now(),
        status=PathwayStatus.ENROLLED,
        dept_code="GENERAL_SURGERY",
        dept_name="普通外科",
    )


class TestPathwayStateMachineInit:
    """测试状态机初始化"""

    def test_state_machine_init(self):
        """测试状态机初始化"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)

        assert sm.pathway_def == pathway
        assert len(sm._step_contexts) == 0
        assert len(sm._completed_steps) == 0

    def test_state_machine_with_rule_registry(self):
        """测试带规则注册表的状态机"""
        pathway = create_sample_pathway()
        registry = DeviationRuleRegistry.create_default_rules()
        sm = PathwayStateMachine(pathway, registry)

        assert sm.rule_registry == registry
        assert len(registry.get_all_rules()) == 5


class TestStepEnter:
    """测试步骤进入事件"""

    def test_step_enter_updates_status(self):
        """测试进入步骤更新状态"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )

        result = sm.process_event(instance, event)

        assert result.instance.status == PathwayStatus.IN_PROGRESS
        assert result.instance.current_step_index == 0
        assert "STEP_001" in sm._step_contexts

    def test_step_enter_creates_context(self):
        """测试进入步骤创建执行上下文"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )

        sm.process_event(instance, event)

        ctx = sm._step_contexts["STEP_001"]
        assert ctx.step_id == "STEP_001"
        assert ctx.step_index == 0
        assert ctx.status == StepStatus.NORMAL

    def test_skip_step_detection(self):
        """测试跳步骤检测"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 直接进入第三步（跳过第二步）
        event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_003",
        )

        result = sm.process_event(instance, event)

        # 应该检测到跳步骤偏离
        skip_deviations = [d for d in result.deviations if d.deviation_type == DeviationType.SKIP_STEP.value]
        assert len(skip_deviations) >= 1
        assert skip_deviations[0].step_id in ["STEP_001", "STEP_002"]

    def test_wrong_sequence_detection(self):
        """测试顺序错误检测"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 先进入第一步
        event1 = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, event1)

        # 再进入第三步（此时会检测到跳步）
        event2 = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_003",
        )
        result = sm.process_event(instance, event2)

        # 应该检测到跳步骤
        skip_deviations = [d for d in result.deviations if d.deviation_type == DeviationType.SKIP_STEP.value]
        assert len(skip_deviations) >= 1


class TestStepExit:
    """测试步骤退出事件"""

    def test_step_exit_marks_completed(self):
        """测试退出步骤标记为完成"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 退出第一步
        exit_event = ClinicalEvent(
            event_type=EventType.STEP_EXIT,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        result = sm.process_event(instance, exit_event)

        assert 0 in sm._completed_steps
        assert result.step_status_changed

    def test_step_exit_missing_action(self):
        """测试退出步骤时检测漏做"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步（需要血常规和体格检查）
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 只完成一个必需操作就退出
        order_event = ClinicalEvent(
            event_type=EventType.ORDER_EXECUTED,
            timestamp=datetime.now(),
            step_id="STEP_001",
            action="血常规",
        )
        sm.process_event(instance, order_event)

        # 退出第一步
        exit_event = ClinicalEvent(
            event_type=EventType.STEP_EXIT,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        result = sm.process_event(instance, exit_event)

        # 应该检测到漏做偏离
        missing_deviations = [d for d in result.deviations if d.deviation_type == DeviationType.MISSING_ACTION.value]
        assert len(missing_deviations) >= 1

    def test_step_exit_auto_advance(self):
        """测试退出后自动进入下一步"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步并完成所有必需操作
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        for action in ["血常规", "体格检查"]:
            order_event = ClinicalEvent(
                event_type=EventType.ORDER_EXECUTED,
                timestamp=datetime.now(),
                step_id="STEP_001",
                action=action,
            )
            sm.process_event(instance, order_event)

        # 退出第一步
        exit_event = ClinicalEvent(
            event_type=EventType.STEP_EXIT,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        result = sm.process_event(instance, exit_event)

        # 应该自动进入第二步
        assert result.instance.current_step_index == 1


class TestOrderEvents:
    """测试医嘱事件"""

    def test_order_placed_extra_action(self):
        """测试检测额外操作"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 下达一个不在路径中的医嘱
        order_event = ClinicalEvent(
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="STEP_001",
            action="CT检查",  # 不在 required_actions 也不在 optional_actions
        )
        result = sm.process_event(instance, order_event)

        # 应该检测到额外操作偏离
        extra_deviations = [d for d in result.deviations if d.deviation_type == DeviationType.EXTRA_ACTION.value]
        assert len(extra_deviations) >= 1

    def test_order_executed_tracks_action(self):
        """测试执行医嘱追踪"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 执行必需操作
        order_event = ClinicalEvent(
            event_type=EventType.ORDER_EXECUTED,
            timestamp=datetime.now(),
            step_id="STEP_001",
            action="血常规",
        )
        sm.process_event(instance, order_event)

        ctx = sm._step_contexts["STEP_001"]
        assert "血常规" in ctx.required_actions_completed


class TestLabExamCompleted:
    """测试检验检查完成事件"""

    def test_lab_completed_updates_context(self):
        """测试检验完成更新上下文"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 检验完成
        lab_event = ClinicalEvent(
            event_type=EventType.LAB_COMPLETED,
            timestamp=datetime.now(),
            step_id="STEP_001",
            action="血常规",
        )
        sm.process_event(instance, lab_event)

        ctx = sm._step_contexts["STEP_001"]
        assert "血常规" in ctx.required_actions_completed


class TestTimeout:
    """测试超时检测"""

    def test_check_step_timeout_normal(self):
        """测试正常状态步骤不超时"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 检查超时（刚刚进入，不应该超时）
        result = sm.check_step_timeout(instance)
        assert result is None

    def test_check_step_timeout_overdue(self):
        """测试超时步骤检测"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步（期望2小时，最大4小时）
        enter_time = datetime.now() - timedelta(hours=5)  # 5小时前进入
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=enter_time,
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 检查超时（已超过最大4小时）
        result = sm.check_step_timeout(instance)
        assert result is not None
        assert result.deviation_type == DeviationType.DELAYED.value

    def test_get_pending_steps(self):
        """测试获取待处理步骤"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_time = datetime.now() - timedelta(hours=3)  # 3小时前进入（预期2小时，即将超时）
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=enter_time,
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        pending = sm.get_pending_steps(instance)
        assert len(pending) == 1
        assert pending[0]["step_id"] == "STEP_001"


class TestGetStepStatus:
    """测试获取步骤状态"""

    def test_get_step_status_normal(self):
        """测试获取正常步骤状态"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        status = sm.get_step_status(instance)
        assert status == StepStatus.NORMAL

    def test_get_step_status_completed(self):
        """测试获取已完成步骤状态"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        # 完成第一步
        sm._completed_steps.add(0)
        status = sm.get_step_status(instance)
        assert status == StepStatus.COMPLETED

    def test_get_all_step_statuses(self):
        """测试获取所有步骤状态"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 进入第一步
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)

        statuses = sm.get_all_step_statuses(instance)

        assert len(statuses) == 4
        assert statuses[0]["is_current"] is True
        assert statuses[0]["status"] == StepStatus.NORMAL.value


class TestPathwayStateMachineManager:
    """测试状态机管理器"""

    def test_get_or_create_machine(self):
        """测试获取或创建状态机"""
        manager = PathwayStateMachineManager()
        pathway = create_sample_pathway()
        instance = create_sample_instance()

        machine1 = manager.get_or_create_machine(instance, pathway)
        machine2 = manager.get_or_create_machine(instance, pathway)

        assert machine1 is machine2  # 同一个实例

    def test_remove_machine(self):
        """测试移除状态机"""
        manager = PathwayStateMachineManager()
        pathway = create_sample_pathway()
        instance = create_sample_instance()

        machine = manager.get_or_create_machine(instance, pathway)
        result = manager.remove_machine("P001", "AP001")

        assert result is True

    def test_reset_all(self):
        """测试重置所有状态机"""
        manager = PathwayStateMachineManager()
        pathway = create_sample_pathway()
        instance = create_sample_instance()

        machine = manager.get_or_create_machine(instance, pathway)
        machine._completed_steps.add(0)

        manager.reset_all()

        assert len(manager._machines) == 0


class TestEdgeCases:
    """测试边界情况"""

    def test_event_without_step_id(self):
        """测试没有步骤ID的事件"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        event = ClinicalEvent(
            event_type=EventType.ORDER_EXECUTED,
            timestamp=datetime.now(),
            action="血常规",
            # 没有 step_id
        )

        # 不应该崩溃
        result = sm.process_event(instance, event)
        assert result.instance == instance

    def test_invalid_step_id(self):
        """测试无效的步骤ID"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="INVALID_STEP",
        )

        # 应该正常处理，不会崩溃
        result = sm.process_event(instance, event)
        assert result.instance.status == PathwayStatus.IN_PROGRESS

    def test_pathway_complete(self):
        """测试路径完成"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 依次完成所有步骤
        for step_id in ["STEP_001", "STEP_002", "STEP_003", "STEP_004"]:
            enter_event = ClinicalEvent(
                event_type=EventType.STEP_ENTER,
                timestamp=datetime.now(),
                step_id=step_id,
            )
            sm.process_event(instance, enter_event)

            # 完成所有必需操作
            step = pathway.get_step(step_id)
            if step:
                for action in step.required_actions:
                    order_event = ClinicalEvent(
                        event_type=EventType.ORDER_EXECUTED,
                        timestamp=datetime.now(),
                        step_id=step_id,
                        action=action,
                    )
                    sm.process_event(instance, order_event)

            exit_event = ClinicalEvent(
                event_type=EventType.STEP_EXIT,
                timestamp=datetime.now(),
                step_id=step_id,
            )
            sm.process_event(instance, exit_event)

        # 最后应该标记为完成
        assert instance.status == PathwayStatus.COMPLETED

    def test_reset_state_machine(self):
        """测试重置状态机"""
        pathway = create_sample_pathway()
        sm = PathwayStateMachine(pathway)
        instance = create_sample_instance()

        # 添加一些状态
        enter_event = ClinicalEvent(
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="STEP_001",
        )
        sm.process_event(instance, enter_event)
        sm._completed_steps.add(0)

        # 重置
        sm.reset()

        assert len(sm._step_contexts) == 0
        assert len(sm._completed_steps) == 0
        assert len(sm._executed_actions) == 0
