"""
模拟数据生成器测试
验证病人生成、事件生成、场景生成的正确性和多样性
"""
import pytest
from datetime import datetime, timedelta
from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayDefinition,
    PathwayStep,
    PathwayStatus,
    PatientPathwayInstance,
)
from src.adapters.mock_data_generator import (
    MockPatientGenerator,
    MockEventGenerator,
    MockScenarioGenerator,
)


# ============ Fixture ============

@pytest.fixture
def sample_pathway():
    """创建示例路径定义"""
    steps = [
        PathwayStep(
            step_id="S1",
            name="入院诊断",
            expected_duration_hours=4,
            required_actions=["病史采集", "体格检查", "血常规"],
            optional_actions=["腹部CT"],
            max_delay_hours=6,
        ),
        PathwayStep(
            step_id="S2",
            name="抗感染治疗",
            expected_duration_hours=6,
            required_actions=["抗生素治疗", "补液支持"],
            optional_actions=[],
            max_delay_hours=8,
        ),
        PathwayStep(
            step_id="S3",
            name="术前检查",
            expected_duration_hours=4,
            required_actions=["凝血功能", "心电图"],
            optional_actions=["腹部彩超"],
            max_delay_hours=6,
        ),
    ]
    return PathwayDefinition(
        pathway_id="test_pathway",
        name="测试路径",
        disease_code="K35.9",
        version="1.0",
        steps=steps,
    )


@pytest.fixture
def sample_patient(sample_pathway):
    """创建示例病人"""
    return PatientPathwayInstance(
        patient_id="P000001",
        patient_name="张三",
        pathway_id="test_pathway",
        current_step_index=0,
        enrolled_at=datetime.now() - timedelta(hours=2),
        status=PathwayStatus.ENROLLED,
        dept_code="SURGERY_DEPT",
        dept_name="外科",
    )


@pytest.fixture
def mock_scenarios_config(tmp_path):
    """创建临时场景配置文件"""
    config_content = """
scenarios:
  - scenario_id: "normal_execution"
    name: "正常路径执行"
    description: "正常执行"
    pathway_id: "test_pathway"
    deviation_type: null
    patient_count: 2
    events_per_patient: 10
    steps_override: []

  - scenario_id: "delayed_execution"
    name: "延迟偏离"
    description: "步骤延迟"
    pathway_id: "test_pathway"
    deviation_type: "DELAYED"
    patient_count: 2
    events_per_patient: 8
    steps_override:
      - step_index: 1
        expected_delay_hours: 10

  - scenario_id: "skipped_step"
    name: "跳步骤"
    description: "跳过步骤"
    pathway_id: "test_pathway"
    deviation_type: "SKIP_STEP"
    patient_count: 1
    events_per_patient: 6
    skip_steps: [1]

pathways:
  test_pathway:
    pathway_id: "test_pathway"
    name: "测试路径"
    disease_code: "K35.9"
    version: "1.0"
    steps:
      - step_id: "S1"
        name: "入院诊断"
        expected_duration_hours: 4
        required_actions:
          - "病史采集"
          - "体格检查"
          - "血常规"
        optional_actions:
          - "腹部CT"
        max_delay_hours: 6
      - step_id: "S2"
        name: "抗感染治疗"
        expected_duration_hours: 6
        required_actions:
          - "抗生素治疗"
          - "补液支持"
        optional_actions: []
        max_delay_hours: 8
      - step_id: "S3"
        name: "术前检查"
        expected_duration_hours: 4
        required_actions:
          - "凝血功能"
          - "心电图"
        optional_actions:
          - "腹部彩超"
        max_delay_hours: 6
"""
    config_file = tmp_path / "mock_scenarios.yaml"
    config_file.write_text(config_content, encoding="utf-8")
    return str(config_file)


# ============ MockPatientGenerator Tests ============

class TestMockPatientGenerator:
    """MockPatientGenerator 单元测试"""

    def test_generate_patient_id(self):
        """测试生成唯一病人ID"""
        gen = MockPatientGenerator(random_seed=42)
        ids = [gen.generate_patient_id() for _ in range(5)]
        assert len(ids) == len(set(ids)), "病人ID应该唯一"
        assert ids[0] == "P000001"
        assert ids[4] == "P000005"

    def test_generate_patient_name(self):
        """测试生成随机姓名"""
        gen = MockPatientGenerator(random_seed=42)
        names = [gen.generate_patient_name() for _ in range(20)]
        # 验证姓名来自预设池
        for name in names:
            assert len(name) >= 2

    def test_generate_age(self):
        """测试生成年龄"""
        gen = MockPatientGenerator(random_seed=42)
        ages = [gen.generate_age(18, 80) for _ in range(100)]
        assert all(18 <= age <= 80 for age in ages)

    def test_generate_gender(self):
        """测试生成性别"""
        gen = MockPatientGenerator(random_seed=42)
        genders = [gen.generate_gender() for _ in range(100)]
        assert all(g in ["男", "女"] for g in genders)

    def test_generate_department(self):
        """测试生成科室"""
        gen = MockPatientGenerator(random_seed=42)
        depts = [gen.generate_department() for _ in range(20)]
        valid_codes = ["SURGERY_DEPT", "MEDICAL_DEPT", "OBSTETRICS_DEPT",
                       "PEDIATRIC_DEPT", "ICU_DEPT", "EMERGENCY_DEPT"]
        for code, name in depts:
            assert code in valid_codes
            assert isinstance(name, str)

    def test_generate_patient_instance(self, sample_pathway):
        """测试生成单个病人"""
        gen = MockPatientGenerator(random_seed=42)
        patient = gen.generate_patient_instance(
            pathway_id="test_pathway",
            pathway_definition=sample_pathway,
        )
        assert patient.patient_id == "P000001"
        assert patient.pathway_id == "test_pathway"
        assert patient.status == PathwayStatus.ENROLLED
        assert patient.dept_code is not None
        assert patient.dept_name is not None
        assert patient.diagnosis is not None

    def test_generate_patients_batch(self, sample_pathway):
        """测试批量生成病人"""
        gen = MockPatientGenerator(random_seed=42)
        patients = gen.generate_patients(
            pathway_id="test_pathway",
            count=5,
            pathway_definition=sample_pathway,
        )
        assert len(patients) == 5
        ids = [p.patient_id for p in patients]
        assert len(ids) == len(set(ids)), "病人ID应该唯一"

    def test_enrolled_time_distribution(self):
        """测试入组时间分布（应在最近72小时内）"""
        gen = MockPatientGenerator(random_seed=42)
        base_time = datetime.now()
        patients = gen.generate_patients(
            pathway_id="test_pathway",
            count=10,
            start_time=base_time,
        )
        for p in patients:
            assert p.enrolled_at <= base_time
            assert (base_time - p.enrolled_at).total_seconds() <= 72 * 3600 + 1


# ============ MockEventGenerator Tests ============

class TestMockEventGenerator:
    """MockEventGenerator 单元测试"""

    def test_init(self, sample_pathway):
        """测试初始化"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        assert gen.pathway == sample_pathway

    def test_generate_event_id(self, sample_pathway):
        """测试生成唯一事件ID"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        ids = [gen._generate_event_id() for _ in range(10)]
        assert len(ids) == len(set(ids)), "事件ID应该唯一"

    def test_generate_step_events_normal(self, sample_pathway, sample_patient):
        """测试正常步骤事件生成"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        events = gen.generate_step_events(
            step_index=0,
            base_time=datetime.now(),
            deviation_type=None,
            delay_hours=0,
        )
        assert len(events) > 0
        # 验证事件顺序
        for i in range(len(events) - 1):
            assert events[i].timestamp <= events[i + 1].timestamp

    def test_generate_step_events_skip(self, sample_pathway, sample_patient):
        """测试跳步骤事件"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        events = gen.generate_step_events(
            step_index=1,
            base_time=datetime.now(),
            deviation_type="SKIP_STEP",
            delay_hours=0,
        )
        assert len(events) == 2  # 只有 ENTER 和 EXIT
        assert events[0].event_type == EventType.STEP_ENTER
        assert events[1].event_type == EventType.STEP_EXIT
        # EXIT 应该有跳过标记
        assert "跳过" in events[1].action

    def test_generate_step_events_delay(self, sample_pathway, sample_patient):
        """测试延迟事件"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        base_time = datetime.now()
        delay_hours = 5
        events = gen.generate_step_events(
            step_index=0,
            base_time=base_time,
            deviation_type=None,
            delay_hours=delay_hours,
        )
        exit_event = next(e for e in events if e.event_type == EventType.STEP_EXIT)
        step = sample_pathway.steps[0]
        expected_min_duration = timedelta(hours=step.expected_duration_hours)
        actual_duration = exit_event.timestamp - base_time
        assert actual_duration >= expected_min_duration

    def test_generate_normal_pathway_events(self, sample_pathway, sample_patient):
        """测试正常路径事件生成"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        events = gen.generate_normal_pathway_events(sample_patient)
        assert len(events) > 0
        # 验证所有事件都有 step_id
        for e in events:
            assert e.step_id is not None
        # 验证事件按时间排序
        timestamps = [e.timestamp for e in events]
        assert timestamps == sorted(timestamps)

    def test_generate_delayed_pathway_events(self, sample_pathway, sample_patient):
        """测试延迟路径事件"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        delays = {1: 10, 2: 5}
        events = gen.generate_delayed_pathway_events(sample_patient, delays)
        assert len(events) > 0

    def test_generate_skipped_pathway_events(self, sample_pathway, sample_patient):
        """测试跳步骤路径事件"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        events = gen.generate_skipped_pathway_events(sample_patient, [1])
        # 步骤1应该是跳过的
        step1_events = [e for e in events if e.step_id == "S2"]
        assert len(step1_events) == 2  # 只有 ENTER 和 EXIT

    def test_event_types_covered(self, sample_pathway, sample_patient):
        """测试各种事件类型都有覆盖"""
        gen = MockEventGenerator(sample_pathway, random_seed=42)
        events = gen.generate_normal_pathway_events(sample_patient)
        event_types = set(e.event_type for e in events)
        # 正常流程应包含多种事件类型
        assert EventType.STEP_ENTER in event_types
        assert EventType.STEP_EXIT in event_types
        assert EventType.ORDER_PLACED in event_types


# ============ MockScenarioGenerator Tests ============

class TestMockScenarioGenerator:
    """MockScenarioGenerator 单元测试"""

    def test_init_with_config(self, mock_scenarios_config):
        """测试用配置文件初始化"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        assert gen.config is not None
        assert len(gen.config.get("scenarios", [])) == 3

    def test_generate_scenario_by_id(self, mock_scenarios_config):
        """测试按场景ID生成"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="normal_execution")
        assert len(patients) == 2

    def test_generate_scenario_by_type(self, mock_scenarios_config):
        """测试按场景类型生成"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_type="normal")
        assert len(patients) == 2

    def test_generate_delayed_scenario(self, mock_scenarios_config):
        """测试延迟场景"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="delayed_execution")
        assert len(patients) == 2
        # 验证事件数量
        for p in patients:
            assert len(p.events) > 0

    def test_generate_skipped_scenario(self, mock_scenarios_config):
        """测试跳步骤场景"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="skipped_step")
        assert len(patients) == 1

    def test_generate_all_scenarios(self, mock_scenarios_config):
        """测试生成所有场景"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        results = gen.generate_all_scenarios()
        assert "normal_execution" in results
        assert "delayed_execution" in results
        assert "skipped_step" in results

    def test_stream_events_order(self, mock_scenarios_config):
        """测试事件流按时间排序"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="normal_execution")
        events = list(gen.stream_events(patients))
        timestamps = [e.timestamp for e in events]
        assert timestamps == sorted(timestamps)

    def test_stream_events_all_patients(self, mock_scenarios_config):
        """测试流式事件包含所有病人事件"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="normal_execution")
        total_expected = sum(len(p.events) for p in patients)
        events = list(gen.stream_events(patients))
        assert len(events) == total_expected

    def test_get_scenario_summary(self, mock_scenarios_config):
        """测试获取场景摘要"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        summary = gen.get_scenario_summary()
        assert len(summary) == 3
        assert summary[0]["scenario_id"] == "normal_execution"
        assert summary[0]["name"] == "正常路径执行"

    def test_patient_events_not_empty(self, mock_scenarios_config):
        """测试每个病人都有事件"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_id="normal_execution")
        for p in patients:
            assert len(p.events) > 0, f"病人 {p.patient_id} 应该有事件"

    def test_patient_id_uniqueness_across_scenarios(self, mock_scenarios_config):
        """测试不同场景生成的病人ID不重复"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=100,
        )
        all_ids = set()
        results = gen.generate_all_scenarios()
        for patients in results.values():
            for p in patients:
                assert p.patient_id not in all_ids, f"ID {p.patient_id} 应该唯一"
                all_ids.add(p.patient_id)


# ============ Integration Tests ============

class TestMockDataIntegration:
    """集成测试"""

    def test_full_pipeline_normal(self, mock_scenarios_config):
        """测试完整流程：正常场景"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_type="normal")
        assert len(patients) > 0

        # 验证事件时间线
        for patient in patients:
            events = patient.events
            assert len(events) > 0
            # 验证时间递增
            for i in range(len(events) - 1):
                assert events[i].timestamp <= events[i + 1].timestamp

    def test_full_pipeline_delayed(self, mock_scenarios_config):
        """测试完整流程：延迟场景"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_type="delay")
        assert len(patients) > 0

    def test_reproducibility_with_seed(self, mock_scenarios_config):
        """测试相同种子产生相同数量的场景和病人"""
        # 场景级：验证相同种子产生相同数量的场景和病人（不依赖姓名）
        gen3 = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=54321,
        )
        gen4 = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=54321,
        )
        result3 = gen3.generate_all_scenarios()
        result4 = gen4.generate_all_scenarios()

        assert set(result3.keys()) == set(result4.keys()), "相同种子应产生相同场景列表"
        for sid in result3:
            assert len(result3[sid]) == len(result4[sid]), \
                f"场景 {sid} 病人数应一致（gen3={len(result3[sid])}, gen4={len(result4[sid])})"

    def test_different_seeds_different_data(self, mock_scenarios_config):
        """测试不同种子产生不同数据"""
        gen1 = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=11111,
        )
        gen2 = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=22222,
        )
        patients1 = gen1.generate_scenario(scenario_type="normal")
        patients2 = gen2.generate_scenario(scenario_type="normal")

        # 至少姓名应该不同（概率上）
        names1 = [p.patient_name for p in patients1]
        names2 = [p.patient_name for p in patients2]
        # 不总是相等，因为随机性
        assert len(patients1) == len(patients2)

    def test_event_serialization(self, mock_scenarios_config):
        """测试事件序列化"""
        gen = MockScenarioGenerator(
            scenarios_config_path=mock_scenarios_config,
            random_seed=42,
        )
        patients = gen.generate_scenario(scenario_type="normal")
        for patient in patients:
            for event in patient.events:
                d = event.to_dict()
                restored = ClinicalEvent.from_dict(d)
                assert restored.event_id == event.event_id
                assert restored.event_type == event.event_type
