"""
Pytest 测试配置和 fixtures
"""
import os
import sys
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from typing import Generator, List, Optional

import pytest

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.models.pathway import (
    PathwayDefinition,
    PathwayStep,
    PathwayStatus,
    EventType,
    ClinicalEvent,
    PatientPathwayInstance,
    DeviationEvent,
)
from src.adapters.mock_data_generator import MockScenarioGenerator


# ---------------------------------------------------------------------------
# 路径加载 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_pathway_definition() -> PathwayDefinition:
    """返回示例路径定义（急性阑尾炎）"""
    steps = [
        PathwayStep(
            step_id="S1",
            name="入院诊断与评估",
            expected_duration_hours=4.0,
            required_actions=["病史采集", "体格检查", "血常规", "尿常规", "腹部立位平片"],
            optional_actions=["腹部CT"],
            max_delay_hours=6.0,
        ),
        PathwayStep(
            step_id="S2",
            name="抗感染治疗",
            expected_duration_hours=24.0,
            required_actions=["抗生素治疗", "生命体征监测", "腹部体检"],
            optional_actions=["腹部超声"],
            max_delay_hours=36.0,
        ),
        PathwayStep(
            step_id="S3",
            name="术前检查",
            expected_duration_hours=8.0,
            required_actions=["凝血功能", "心电图", "胸片", "交叉配血"],
            optional_actions=[],
            max_delay_hours=12.0,
        ),
        PathwayStep(
            step_id="S4",
            name="腹腔镜手术",
            expected_duration_hours=2.0,
            required_actions=["手术室准备", "全身麻醉", "腹腔镜探查", "阑尾切除", "病理送检"],
            optional_actions=[],
            max_delay_hours=3.0,
        ),
        PathwayStep(
            step_id="S5",
            name="术后恢复",
            expected_duration_hours=48.0,
            required_actions=["术后监测", "抗感染治疗", "切口护理", "排气后进食"],
            optional_actions=["腹腔引流"],
            max_delay_hours=72.0,
        ),
    ]
    return PathwayDefinition(
        pathway_id="acute_appendicitis",
        name="急性阑尾炎临床路径",
        disease_code="K35.9",
        version="1.0",
        steps=steps,
        description="适用于急性阑尾炎诊断患者的腹腔镜手术治疗",
    )


@pytest.fixture
def simple_pathway_definition() -> PathwayDefinition:
    """返回简单路径定义（仅2步骤，用于快速测试）"""
    steps = [
        PathwayStep(
            step_id="S1",
            name="第一步",
            expected_duration_hours=2.0,
            required_actions=["操作A", "操作B"],
            optional_actions=[],
            max_delay_hours=3.0,
        ),
        PathwayStep(
            step_id="S2",
            name="第二步",
            expected_duration_hours=1.0,
            required_actions=["操作C"],
            optional_actions=["操作D"],
            max_delay_hours=2.0,
        ),
    ]
    return PathwayDefinition(
        pathway_id="simple_test",
        name="简单测试路径",
        disease_code="T00.0",
        version="1.0",
        steps=steps,
    )


# ---------------------------------------------------------------------------
# 路径实例 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_patient_instance(sample_pathway_definition: PathwayDefinition) -> PatientPathwayInstance:
    """返回示例病人路径实例（执行中状态）"""
    now = datetime.now()
    events = [
        ClinicalEvent(
            event_id="EVT001",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=2),
            step_id="S1",
            action="进入入院诊断步骤",
            actor="护士张三",
        ),
        ClinicalEvent(
            event_id="EVT002",
            event_type=EventType.ORDER_PLACED,
            timestamp=now - timedelta(hours=2),
            step_id="S1",
            action="血常规",
            actor="医生李四",
        ),
        ClinicalEvent(
            event_id="EVT003",
            event_type=EventType.LAB_COMPLETED,
            timestamp=now - timedelta(hours=1.5),
            step_id="S1",
            action="血常规",
            actor="检验科",
        ),
    ]
    return PatientPathwayInstance(
        patient_id="P12345",
        patient_name="张三",
        pathway_id="acute_appendicitis",
        current_step_index=1,
        enrolled_at=now - timedelta(hours=2),
        step_started_at=now - timedelta(hours=1),
        events=events,
        status=PathwayStatus.IN_PROGRESS,
        dept_code="0102",
        dept_name="普通外科",
        diagnosis="急性阑尾炎",
    )


@pytest.fixture
def patient_instance_normal(sample_pathway_definition: PathwayDefinition) -> PatientPathwayInstance:
    """返回正常执行中的病人实例（无偏离）"""
    now = datetime.now()
    events = [
        ClinicalEvent(
            event_id="EVT_N_001",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=3),
            step_id="S1",
            action="入院",
            actor="护士",
        ),
        ClinicalEvent(
            event_id="EVT_N_002",
            event_type=EventType.LAB_COMPLETED,
            timestamp=now - timedelta(hours=2),
            step_id="S1",
            action="血常规",
            actor="检验科",
        ),
        ClinicalEvent(
            event_id="EVT_N_003",
            event_type=EventType.STEP_EXIT,
            timestamp=now - timedelta(hours=1),
            step_id="S1",
            action="完成入院诊断",
            actor="医生",
        ),
        ClinicalEvent(
            event_id="EVT_N_004",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=1),
            step_id="S2",
            action="进入抗感染步骤",
            actor="护士",
        ),
    ]
    return PatientPathwayInstance(
        patient_id="P_N_001",
        patient_name="正常患者",
        pathway_id="acute_appendicitis",
        current_step_index=1,
        enrolled_at=now - timedelta(hours=3),
        step_started_at=now - timedelta(hours=1),
        events=events,
        status=PathwayStatus.IN_PROGRESS,
        dept_code="0102",
        dept_name="普通外科",
        diagnosis="急性阑尾炎",
    )


# ---------------------------------------------------------------------------
# 事件 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_clinical_event() -> ClinicalEvent:
    """返回示例临床事件"""
    return ClinicalEvent(
        event_id="EVT001",
        event_type=EventType.ORDER_PLACED,
        timestamp=datetime.now(),
        step_id="S1",
        action="血常规",
        actor="医生李四",
        notes="常规检查",
    )


@pytest.fixture
def sample_deviation_event() -> DeviationEvent:
    """返回示例偏离事件"""
    return DeviationEvent(
        event_id="DEV001",
        patient_id="P12345",
        pathway_id="acute_appendicitis",
        step_id="S1",
        deviation_type="DELAYED",
        deviation_degree="中度",
        spc_score=65.0,
        detected_at=datetime.now(),
        description="步骤超时：入院诊断超过预期时间",
        suggested_action="立即完成病史采集和体格检查，推进至下一阶段",
    )


# ---------------------------------------------------------------------------
# 数据库 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    """返回临时数据库路径"""
    return tmp_path / "test_pathways.db"


@pytest.fixture
def temp_db_connection(temp_db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """返回临时数据库连接（自动清理）"""
    conn = sqlite3.connect(str(temp_db_path))
    # 创建表结构
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pathway_definitions (
            pathway_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            disease_code TEXT,
            version TEXT,
            description TEXT,
            steps_yaml TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deviation_rules (
            rule_id TEXT PRIMARY KEY,
            pathway_id TEXT,
            deviation_type TEXT,
            alert_level TEXT,
            routing_config_yaml TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id TEXT PRIMARY KEY,
            patient_name TEXT,
            pathway_id TEXT,
            current_step_index INTEGER,
            status TEXT,
            enrolled_at TIMESTAMP,
            step_started_at TIMESTAMP,
            dept_code TEXT,
            dept_name TEXT,
            diagnosis TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deviation_events (
            event_id TEXT PRIMARY KEY,
            patient_id TEXT,
            pathway_id TEXT,
            step_id TEXT,
            deviation_type TEXT,
            deviation_degree TEXT,
            spc_score REAL,
            detected_at TIMESTAMP,
            description TEXT,
            suggested_action TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS system_config (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# 配置文件 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_config_dir(tmp_path: Path) -> Path:
    """返回临时配置目录"""
    config_dir = tmp_path / "configs"
    config_dir.mkdir()
    pathways_dir = config_dir / "pathways"
    pathways_dir.mkdir()
    rules_dir = config_dir / "rules"
    rules_dir.mkdir()
    return config_dir


@pytest.fixture
def sample_pathway_yaml(tmp_path: Path) -> Path:
    """返回示例路径 YAML 文件路径"""
    yaml_content = """
pathway_id: test_acute_appendicitis
name: 测试急性阑尾炎路径
disease_code: K35.9
version: '1.0'
description: 测试用急性阑尾炎路径
steps:
  - step_id: S1
    name: 入院诊断与评估
    expected_duration_hours: 4
    required_actions:
      - 病史采集
      - 体格检查
      - 血常规
    optional_actions:
      - 腹部CT
    max_delay_hours: 6
  - step_id: S2
    name: 抗感染治疗
    expected_duration_hours: 24
    required_actions:
      - 抗生素治疗
      - 生命体征监测
    optional_actions: []
    max_delay_hours: 36
"""
    yaml_file = tmp_path / "test_pathway.yaml"
    yaml_file.write_text(yaml_content, encoding="utf-8")
    return yaml_file


# ---------------------------------------------------------------------------
# Mock 数据 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_scenario_generator() -> MockScenarioGenerator:
    """返回模拟场景生成器"""
    return MockScenarioGenerator()


# ---------------------------------------------------------------------------
# 临时目录 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_data_dir(tmp_path: Path) -> Path:
    """返回临时数据目录"""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    return data_dir


# ---------------------------------------------------------------------------
# 模拟事件序列 fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def normal_event_sequence(sample_pathway_definition: PathwayDefinition) -> List[ClinicalEvent]:
    """返回正常执行的事件序列"""
    now = datetime.now()
    return [
        ClinicalEvent(
            event_id="SEQ001",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=4),
            step_id="S1",
            action="入院",
            actor="护士",
        ),
        ClinicalEvent(
            event_id="SEQ002",
            event_type=EventType.ORDER_PLACED,
            timestamp=now - timedelta(hours=4),
            step_id="S1",
            action="血常规",
            actor="医生",
        ),
        ClinicalEvent(
            event_id="SEQ003",
            event_type=EventType.LAB_COMPLETED,
            timestamp=now - timedelta(hours=3.5),
            step_id="S1",
            action="血常规",
            actor="检验科",
        ),
        ClinicalEvent(
            event_id="SEQ004",
            event_type=EventType.STEP_EXIT,
            timestamp=now - timedelta(hours=3),
            step_id="S1",
            action="完成",
            actor="医生",
        ),
        ClinicalEvent(
            event_id="SEQ005",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=3),
            step_id="S2",
            action="进入",
            actor="护士",
        ),
    ]


@pytest.fixture
def delayed_event_sequence(sample_pathway_definition: PathwayDefinition) -> List[ClinicalEvent]:
    """返回延迟偏离的事件序列"""
    now = datetime.now()
    return [
        ClinicalEvent(
            event_id="SEQ_D_001",
            event_type=EventType.STEP_ENTER,
            timestamp=now - timedelta(hours=10),  # 超时 6 小时
            step_id="S1",
            action="入院",
            actor="护士",
        ),
        ClinicalEvent(
            event_id="SEQ_D_002",
            event_type=EventType.ORDER_PLACED,
            timestamp=now - timedelta(hours=10),
            step_id="S1",
            action="血常规",
            actor="医生",
        ),
        # 延迟：入院 10 小时后才完成第一步
        ClinicalEvent(
            event_id="SEQ_D_003",
            event_type=EventType.LAB_COMPLETED,
            timestamp=now - timedelta(hours=9.5),
            step_id="S1",
            action="血常规",
            actor="检验科",
        ),
        ClinicalEvent(
            event_id="SEQ_D_004",
            event_type=EventType.STEP_EXIT,
            timestamp=now - timedelta(hours=9),
            step_id="S1",
            action="完成（超时）",
            actor="医生",
        ),
    ]


# ---------------------------------------------------------------------------
# 多病人 fixtures（用于集成测试）
# ---------------------------------------------------------------------------

@pytest.fixture
def multiple_patients(sample_pathway_definition: PathwayDefinition) -> List[PatientPathwayInstance]:
    """返回多个病人路径实例"""
    now = datetime.now()
    patients = []
    for i in range(5):
        patients.append(PatientPathwayInstance(
            patient_id=f"P{10000 + i}",
            patient_name=f"患者{i+1}",
            pathway_id="acute_appendicitis",
            current_step_index=i % 3,
            enrolled_at=now - timedelta(hours=i * 2),
            step_started_at=now - timedelta(hours=i),
            events=[],
            status=PathwayStatus.IN_PROGRESS,
            dept_code=f"010{2+i%3}",
            dept_name=["普通外科", "消化内科", "急诊科"][i % 3],
            diagnosis="急性阑尾炎" if i % 2 == 0 else "慢性阑尾炎",
        ))
    return patients
