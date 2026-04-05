"""
数据模型单元测试
"""
import pytest
from datetime import datetime, timedelta

from src.models.pathway import (
    PathwayDefinition,
    PathwayStep,
    PatientPathwayInstance,
    DeviationEvent,
    ClinicalEvent,
    PathwayStatus,
    EventType,
)


class TestPathwayStep:
    """PathwayStep 数据模型测试"""

    def test_create_step_with_defaults(self):
        """测试创建步骤（使用默认值）"""
        step = PathwayStep(
            step_id="step_001",
            name="入院检查",
            expected_duration_hours=4.0,
        )
        assert step.step_id == "step_001"
        assert step.name == "入院检查"
        assert step.expected_duration_hours == 4.0
        assert step.required_actions == []
        assert step.optional_actions == []
        assert step.max_delay_hours == 6.0  # 默认 1.5 倍

    def test_create_step_with_all_fields(self):
        """测试创建步骤（所有字段）"""
        step = PathwayStep(
            step_id="step_002",
            name="术前检查",
            expected_duration_hours=24.0,
            required_actions=["血常规", "凝血功能", "心电图"],
            optional_actions=["腹部B超"],
            max_delay_hours=36.0,
        )
        assert step.required_actions == ["血常规", "凝血功能", "心电图"]
        assert step.optional_actions == ["腹部B超"]
        assert step.max_delay_hours == 36.0

    def test_step_to_dict(self):
        """测试步骤序列化"""
        step = PathwayStep(
            step_id="step_001",
            name="入院检查",
            expected_duration_hours=4.0,
            required_actions=["血常规"],
            optional_actions=["尿常规"],
            max_delay_hours=6.0,
        )
        data = step.to_dict()
        assert data["step_id"] == "step_001"
        assert data["name"] == "入院检查"
        assert data["expected_duration_hours"] == 4.0
        assert data["required_actions"] == ["血常规"]
        assert data["optional_actions"] == ["尿常规"]
        assert data["max_delay_hours"] == 6.0

    def test_step_from_dict(self):
        """测试步骤反序列化"""
        data = {
            "step_id": "step_001",
            "name": "入院检查",
            "expected_duration_hours": 4.0,
            "required_actions": ["血常规"],
            "optional_actions": ["尿常规"],
            "max_delay_hours": 6.0,
        }
        step = PathwayStep.from_dict(data)
        assert step.step_id == "step_001"
        assert step.name == "入院检查"
        assert step.expected_duration_hours == 4.0

    def test_step_validate_empty_id(self):
        """测试步骤校验（空 ID）"""
        step = PathwayStep(
            step_id="",
            name="入院检查",
            expected_duration_hours=4.0,
        )
        errors = step.validate()
        assert "step_id 不能为空" in errors

    def test_step_validate_empty_name(self):
        """测试步骤校验（空名称）"""
        step = PathwayStep(
            step_id="step_001",
            name="",
            expected_duration_hours=4.0,
        )
        errors = step.validate()
        assert "name 不能为空" in errors

    def test_step_validate_negative_duration(self):
        """测试步骤校验（负持续时间）"""
        step = PathwayStep(
            step_id="step_001",
            name="入院检查",
            expected_duration_hours=-1.0,
        )
        errors = step.validate()
        assert "expected_duration_hours 必须大于0" in errors

    def test_step_validate_valid(self):
        """测试步骤校验（有效数据）"""
        step = PathwayStep(
            step_id="step_001",
            name="入院检查",
            expected_duration_hours=4.0,
        )
        errors = step.validate()
        assert errors == []


class TestPathwayDefinition:
    """PathwayDefinition 数据模型测试"""

    def test_create_pathway_definition(self):
        """测试创建路径定义"""
        steps = [
            PathwayStep("step_001", "入院检查", 4.0),
            PathwayStep("step_002", "术前准备", 24.0),
        ]
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            version="1.0",
            steps=steps,
            description="适用于急性阑尾炎患者",
        )
        assert pathway.pathway_id == "CP-APPEND-001"
        assert pathway.name == "急性阑尾炎临床路径"
        assert pathway.disease_code == "K35.9"
        assert len(pathway.steps) == 2

    def test_pathway_to_dict(self):
        """测试路径定义序列化"""
        steps = [PathwayStep("step_001", "入院检查", 4.0)]
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            steps=steps,
        )
        data = pathway.to_dict()
        assert data["pathway_id"] == "CP-APPEND-001"
        assert data["name"] == "急性阑尾炎临床路径"
        assert len(data["steps"]) == 1

    def test_pathway_from_dict(self):
        """测试路径定义反序列化"""
        data = {
            "pathway_id": "CP-APPEND-001",
            "name": "急性阑尾炎临床路径",
            "disease_code": "K35.9",
            "version": "1.0",
            "steps": [
                {"step_id": "step_001", "name": "入院检查", "expected_duration_hours": 4.0}
            ],
            "description": "测试路径",
        }
        pathway = PathwayDefinition.from_dict(data)
        assert pathway.pathway_id == "CP-APPEND-001"
        assert len(pathway.steps) == 1

    def test_pathway_validate_empty_steps(self):
        """测试路径校验（空步骤）"""
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            steps=[],
        )
        errors = pathway.validate()
        assert "steps 不能为空，至少需要包含一个步骤" in errors

    def test_pathway_validate_valid(self):
        """测试路径校验（有效数据）"""
        steps = [PathwayStep("step_001", "入院检查", 4.0)]
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            steps=steps,
        )
        errors = pathway.validate()
        assert errors == []

    def test_get_step(self):
        """测试获取步骤"""
        steps = [
            PathwayStep("step_001", "入院检查", 4.0),
            PathwayStep("step_002", "术前准备", 24.0),
        ]
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            steps=steps,
        )
        step = pathway.get_step("step_002")
        assert step is not None
        assert step.name == "术前准备"

        not_found = pathway.get_step("step_999")
        assert not_found is None

    def test_get_step_by_index(self):
        """测试按索引获取步骤"""
        steps = [
            PathwayStep("step_001", "入院检查", 4.0),
            PathwayStep("step_002", "术前准备", 24.0),
        ]
        pathway = PathwayDefinition(
            pathway_id="CP-APPEND-001",
            name="急性阑尾炎临床路径",
            disease_code="K35.9",
            steps=steps,
        )
        step = pathway.get_step_by_index(1)
        assert step.name == "术前准备"

        out_of_range = pathway.get_step_by_index(99)
        assert out_of_range is None


class TestClinicalEvent:
    """ClinicalEvent 数据模型测试"""

    def test_create_event(self):
        """测试创建临床事件"""
        event = ClinicalEvent(
            event_type=EventType.ORDER_PLACED,
            step_id="step_001",
            action="血常规",
            actor="张三",
        )
        assert event.event_type == EventType.ORDER_PLACED
        assert event.step_id == "step_001"
        assert event.action == "血常规"
        assert event.actor == "张三"
        assert event.event_id is not None

    def test_event_to_dict(self):
        """测试事件序列化"""
        event = ClinicalEvent(
            event_id="evt_001",
            event_type=EventType.LAB_COMPLETED,
            step_id="step_001",
            action="血常规",
        )
        data = event.to_dict()
        assert data["event_id"] == "evt_001"
        assert data["event_type"] == "LAB_COMPLETED"
        assert data["action"] == "血常规"

    def test_event_from_dict(self):
        """测试事件反序列化"""
        data = {
            "event_id": "evt_001",
            "event_type": "LAB_COMPLETED",
            "timestamp": "2024-01-15T10:30:00",
            "step_id": "step_001",
            "action": "血常规",
        }
        event = ClinicalEvent.from_dict(data)
        assert event.event_id == "evt_001"
        assert event.event_type == EventType.LAB_COMPLETED
        assert event.action == "血常规"


class TestPatientPathwayInstance:
    """PatientPathwayInstance 数据模型测试"""

    def test_create_instance(self):
        """测试创建路径实例"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
            dept_code=" Surgery",
            dept_name="外科",
        )
        assert instance.patient_id == "P001"
        assert instance.patient_name == "张三"
        assert instance.pathway_id == "CP-APPEND-001"
        assert instance.status == PathwayStatus.ENROLLED
        assert instance.current_step_index == 0

    def test_instance_to_dict(self):
        """测试实例序列化"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
            dept_code="Surgery",
            dept_name="外科",
        )
        data = instance.to_dict()
        assert data["patient_id"] == "P001"
        assert data["status"] == "enrolled"
        assert data["dept_code"] == "Surgery"

    def test_instance_from_dict(self):
        """测试实例反序列化"""
        data = {
            "patient_id": "P001",
            "patient_name": "张三",
            "pathway_id": "CP-APPEND-001",
            "current_step_index": 1,
            "status": "in_progress",
            "dept_code": "Surgery",
            "dept_name": "外科",
            "events": [],
        }
        instance = PatientPathwayInstance.from_dict(data)
        assert instance.patient_id == "P001"
        assert instance.status == PathwayStatus.IN_PROGRESS
        assert instance.current_step_index == 1

    def test_instance_validate_empty_patient_id(self):
        """测试实例校验（空病人ID）"""
        instance = PatientPathwayInstance(
            patient_id="",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
        )
        errors = instance.validate()
        assert "patient_id 不能为空" in errors

    def test_instance_validate_valid(self):
        """测试实例校验（有效数据）"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
        )
        errors = instance.validate()
        assert errors == []

    def test_add_event(self):
        """测试添加事件"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
        )
        event = ClinicalEvent(
            event_type=EventType.ORDER_PLACED,
            step_id="step_001",
            action="血常规",
        )
        instance.add_event(event)
        assert len(instance.events) == 1

    def test_get_events_by_step(self):
        """测试按步骤获取事件"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
        )
        event1 = ClinicalEvent(event_type=EventType.ORDER_PLACED, step_id="step_001", action="血常规")
        event2 = ClinicalEvent(event_type=EventType.LAB_COMPLETED, step_id="step_001", action="血常规")
        event3 = ClinicalEvent(event_type=EventType.ORDER_PLACED, step_id="step_002", action="尿常规")
        instance.events = [event1, event2, event3]

        step1_events = instance.get_events_by_step("step_001")
        assert len(step1_events) == 2

        step2_events = instance.get_events_by_step("step_002")
        assert len(step2_events) == 1

    def test_get_events_by_type(self):
        """测试按类型获取事件"""
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="CP-APPEND-001",
        )
        event1 = ClinicalEvent(event_type=EventType.ORDER_PLACED, step_id="step_001", action="血常规")
        event2 = ClinicalEvent(event_type=EventType.LAB_COMPLETED, step_id="step_001", action="血常规")
        instance.events = [event1, event2]

        order_events = instance.get_events_by_type(EventType.ORDER_PLACED)
        assert len(order_events) == 1


class TestDeviationEvent:
    """DeviationEvent 数据模型测试"""

    def test_create_deviation_event(self):
        """测试创建偏离事件"""
        deviation = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
            deviation_degree="中度",
            spc_score=65.0,
            description="步骤执行超过预期时间",
            suggested_action="加快后续步骤执行",
        )
        assert deviation.patient_id == "P001"
        assert deviation.deviation_type == "DELAYED"
        assert deviation.spc_score == 65.0
        assert deviation.event_id is not None

    def test_deviation_to_dict(self):
        """测试偏离事件序列化"""
        deviation = DeviationEvent(
            event_id="dev_001",
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
            spc_score=65.0,
        )
        data = deviation.to_dict()
        assert data["event_id"] == "dev_001"
        assert data["deviation_type"] == "DELAYED"
        assert data["spc_score"] == 65.0

    def test_deviation_from_dict(self):
        """测试偏离事件反序列化"""
        data = {
            "event_id": "dev_001",
            "patient_id": "P001",
            "pathway_id": "CP-APPEND-001",
            "step_id": "step_001",
            "deviation_type": "DELAYED",
            "deviation_degree": "中度",
            "spc_score": 65.0,
            "detected_at": "2024-01-15T14:30:00",
        }
        deviation = DeviationEvent.from_dict(data)
        assert deviation.event_id == "dev_001"
        assert deviation.deviation_type == "DELAYED"
        assert deviation.spc_score == 65.0

    def test_deviation_validate_empty_patient_id(self):
        """测试偏离事件校验（空病人ID）"""
        deviation = DeviationEvent(
            patient_id="",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
        )
        errors = deviation.validate()
        assert "patient_id 不能为空" in errors

    def test_deviation_validate_invalid_spc_score(self):
        """测试偏离事件校验（无效 SPC 分数）"""
        deviation = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
            spc_score=150.0,  # 超出范围
        )
        errors = deviation.validate()
        assert "spc_score 必须在 0-100 之间" in errors

    def test_deviation_validate_valid(self):
        """测试偏离事件校验（有效数据）"""
        deviation = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
            spc_score=65.0,
        )
        errors = deviation.validate()
        assert errors == []

    def test_deviation_alert_level(self):
        """测试偏离事件预警级别推断"""
        # CRITICAL: >= 80
        dev_critical = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="SKIP_STEP",
            spc_score=85.0,
        )
        assert dev_critical.alert_level == "CRITICAL"

        # WARNING: >= 60
        dev_warning = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="DELAYED",
            spc_score=65.0,
        )
        assert dev_warning.alert_level == "WARNING"

        # INFO: < 60
        dev_info = DeviationEvent(
            patient_id="P001",
            pathway_id="CP-APPEND-001",
            step_id="step_001",
            deviation_type="EXTRA_ACTION",
            spc_score=45.0,
        )
        assert dev_info.alert_level == "INFO"


class TestEnums:
    """枚举类型测试"""

    def test_pathway_status_values(self):
        """测试 PathwayStatus 枚举值"""
        assert PathwayStatus.ENROLLED.value == "enrolled"
        assert PathwayStatus.IN_PROGRESS.value == "in_progress"
        assert PathwayStatus.COMPLETED.value == "completed"
        assert PathwayStatus.SUSPENDED.value == "suspended"
        assert PathwayStatus.DISCHARGED.value == "discharged"

    def test_event_type_values(self):
        """测试 EventType 枚举值"""
        assert EventType.ORDER_PLACED.value == "ORDER_PLACED"
        assert EventType.ORDER_EXECUTED.value == "ORDER_EXECUTED"
        assert EventType.LAB_COMPLETED.value == "LAB_COMPLETED"
        assert EventType.EXAM_COMPLETED.value == "EXAM_COMPLETED"
        assert EventType.STEP_ENTER.value == "STEP_ENTER"
        assert EventType.STEP_EXIT.value == "STEP_EXIT"

    def test_pathway_status_from_string(self):
        """测试从字符串创建 PathwayStatus"""
        status = PathwayStatus("in_progress")
        assert status == PathwayStatus.IN_PROGRESS

    def test_event_type_from_string(self):
        """测试从字符串创建 EventType"""
        event_type = EventType("LAB_COMPLETED")
        assert event_type == EventType.LAB_COMPLETED


class TestRoundTripSerialization:
    """完整序列化/反序列化循环测试"""

    def test_pathway_definition_roundtrip(self):
        """测试路径定义序列化循环"""
        original = PathwayDefinition(
            pathway_id="CP-TEST-001",
            name="测试路径",
            disease_code="K35.9",
            version="2.0",
            steps=[
                PathwayStep("step_001", "步骤1", 4.0, required_actions=["操作A"]),
                PathwayStep("step_002", "步骤2", 8.0, optional_actions=["操作B"]),
            ],
            description="这是一个测试路径",
        )
        data = original.to_dict()
        restored = PathwayDefinition.from_dict(data)

        assert restored.pathway_id == original.pathway_id
        assert restored.name == original.name
        assert len(restored.steps) == len(original.steps)
        assert restored.steps[0].required_actions == ["操作A"]

    def test_patient_instance_roundtrip(self):
        """测试病人路径实例序列化循环"""
        original = PatientPathwayInstance(
            patient_id="P001",
            patient_name="李四",
            pathway_id="CP-TEST-001",
            current_step_index=1,
            status=PathwayStatus.IN_PROGRESS,
            events=[
                ClinicalEvent(event_type=EventType.STEP_ENTER, step_id="step_001"),
                ClinicalEvent(event_type=EventType.LAB_COMPLETED, step_id="step_001", action="血常规"),
            ],
        )
        data = original.to_dict()
        restored = PatientPathwayInstance.from_dict(data)

        assert restored.patient_id == original.patient_id
        assert restored.status == PathwayStatus.IN_PROGRESS
        assert len(restored.events) == 2
        assert restored.events[1].action == "血常规"

    def test_deviation_event_roundtrip(self):
        """测试偏离事件序列化循环"""
        original = DeviationEvent(
            event_id="dev_fixed",
            patient_id="P001",
            pathway_id="CP-TEST-001",
            step_id="step_002",
            deviation_type="DELAYED",
            deviation_degree="重度",
            spc_score=88.5,
            description="严重超时",
            suggested_action="立即处理",
        )
        data = original.to_dict()
        restored = DeviationEvent.from_dict(data)

        assert restored.event_id == "dev_fixed"
        assert restored.spc_score == 88.5
        assert restored.deviation_degree == "重度"
        assert restored.suggested_action == "立即处理"
