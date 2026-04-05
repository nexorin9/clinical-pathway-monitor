"""
HIS 模拟数据生成器
用于无真实 HIS 环境时的演示和测试
生成模拟病人、路径入组记录和临床事件
"""
import random
import uuid
import yaml
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayDefinition,
    PathwayStep,
    PathwayStatus,
    PatientPathwayInstance,
)
from src.logging_config import get_logger

logger = get_logger(__name__)


# 姓氏和名字池（用于生成随机姓名）
SURNAMES = [
    "王", "李", "张", "刘", "陈", "杨", "黄", "赵", "周", "吴",
    "徐", "孙", "马", "朱", "胡", "郭", "何", "高", "林", "罗",
]
NAMES = [
    "伟", "芳", "娜", "秀英", "敏", "静", "丽", "强", "磊", "军",
    "洋", "勇", "艳", "杰", "涛", "明", "超", "秀兰", "霞", "平",
    "刚", "桂英", "建华", "建国", "玲", "莉", "鹏", "辉", "波", "欢",
]


class MockPatientGenerator:
    """
    模拟病人生成器

    生成在院病人基本信息和路径入组记录
    """

    def __init__(self, random_seed: Optional[int] = None):
        """
        Args:
            random_seed: 随机种子，用于复现
        """
        if random_seed is not None:
            random.seed(random_seed)
        self._patient_counter = 0

    def generate_patient_id(self) -> str:
        """生成病人ID"""
        self._patient_counter += 1
        return f"P{self._patient_counter:06d}"

    def generate_patient_name(self) -> str:
        """生成随机姓名"""
        surname = random.choice(SURNAMES)
        name = random.choice(NAMES)
        return f"{surname}{name}"

    def generate_age(self, min_age: int = 18, max_age: int = 85) -> int:
        """生成随机年龄"""
        return random.randint(min_age, max_age)

    def generate_gender(self) -> str:
        """生成随机性别"""
        return random.choice(["男", "女"])

    def generate_department(self) -> tuple:
        """
        生成随机科室

        Returns:
            (dept_code, dept_name)
        """
        depts = [
            ("SURGERY_DEPT", "外科"),
            ("MEDICAL_DEPT", "内科"),
            ("OBSTETRICS_DEPT", "产科"),
            ("PEDIATRIC_DEPT", "儿科"),
            ("ICU_DEPT", "重症医学科"),
            ("EMERGENCY_DEPT", "急诊科"),
        ]
        return random.choice(depts)

    def generate_patient_instance(
        self,
        pathway_id: str,
        pathway_definition: Optional[PathwayDefinition] = None,
        enrolled_at: Optional[datetime] = None,
    ) -> PatientPathwayInstance:
        """
        生成单个病人路径实例

        Args:
            pathway_id: 路径ID
            pathway_definition: 路径定义对象
            enrolled_at: 入组时间

        Returns:
            PatientPathwayInstance 对象
        """
        patient_id = self.generate_patient_id()
        patient_name = self.generate_patient_name()
        age = self.generate_age()
        gender = self.generate_gender()
        dept_code, dept_name = self.generate_department()

        if enrolled_at is None:
            enrolled_at = datetime.now() - timedelta(hours=random.randint(1, 48))

        diagnosis = self._generate_diagnosis(pathway_id)

        instance = PatientPathwayInstance(
            patient_id=patient_id,
            patient_name=patient_name,
            pathway_id=pathway_id,
            current_step_index=0,
            enrolled_at=enrolled_at,
            step_started_at=enrolled_at,
            events=[],
            status=PathwayStatus.ENROLLED,
            dept_code=dept_code,
            dept_name=dept_name,
            diagnosis=diagnosis,
        )

        logger.debug(f"生成病人: {patient_id} {patient_name}, 路径: {pathway_id}, 科室: {dept_name}")
        return instance

    def generate_patients(
        self,
        pathway_id: str,
        count: int,
        pathway_definition: Optional[PathwayDefinition] = None,
        start_time: Optional[datetime] = None,
    ) -> List[PatientPathwayInstance]:
        """
        批量生成病人

        Args:
            pathway_id: 路径ID
            count: 生成数量
            pathway_definition: 路径定义对象
            start_time: 起始时间（从该时间往前推算入组时间）

        Returns:
            病人路径实例列表
        """
        patients = []
        base_time = start_time or datetime.now()

        for i in range(count):
            # 均匀分布在最近 72 小时内
            enrolled_at = base_time - timedelta(hours=random.uniform(0, 72))
            patient = self.generate_patient_instance(
                pathway_id=pathway_id,
                pathway_definition=pathway_definition,
                enrolled_at=enrolled_at,
            )
            patients.append(patient)

        return patients

    def _generate_diagnosis(self, pathway_id: str) -> str:
        """根据路径生成诊断"""
        diagnoses = {
            "acute_appendicitis": "急性阑尾炎",
            "natural_delivery": "孕39周临产",
            "coronary_intervention": "急性心肌梗死",
        }
        return diagnoses.get(pathway_id, "待诊断")


class MockEventGenerator:
    """
    模拟事件生成器

    生成医嘱/检验/检查事件，覆盖正常场景和偏离场景
    """

    def __init__(
        self,
        pathway_definition: PathwayDefinition,
        random_seed: Optional[int] = None,
    ):
        """
        Args:
            pathway_definition: 路径定义
            random_seed: 随机种子
        """
        if random_seed is not None:
            random.seed(random_seed)
        self.pathway = pathway_definition

    def _get_step(self, step_index: int) -> Optional[PathwayStep]:
        """获取指定索引的步骤"""
        if 0 <= step_index < len(self.pathway.steps):
            return self.pathway.steps[step_index]
        return None

    def _generate_event_id(self) -> str:
        """生成事件ID"""
        return f"EVT{uuid.uuid4().hex[:12].upper()}"

    def _generate_action(
        self,
        step: PathwayStep,
        event_type: EventType,
        is_required: bool = True,
    ) -> str:
        """
        为指定步骤生成动作

        Args:
            step: 步骤对象
            event_type: 事件类型
            is_required: 是否为必需操作

        Returns:
            动作名称
        """
        actions = step.required_actions if is_required else step.optional_actions
        if not actions:
            # 根据事件类型生成默认动作
            if event_type == EventType.LAB_COMPLETED:
                return "检验完成"
            elif event_type == EventType.EXAM_COMPLETED:
                return "检查完成"
            elif event_type == EventType.ORDER_PLACED:
                return "医嘱开具"
            elif event_type == EventType.ORDER_EXECUTED:
                return "医嘱执行"
            elif event_type == EventType.MEDICATION_GIVEN:
                return "给药"
            elif event_type == EventType.VITAL_RECORDED:
                return "生命体征记录"
            return "未知操作"
        return random.choice(actions)

    def generate_step_events(
        self,
        step_index: int,
        base_time: datetime,
        deviation_type: Optional[str] = None,
        delay_hours: float = 0,
    ) -> List[ClinicalEvent]:
        """
        为指定步骤生成事件序列

        Args:
            step_index: 步骤索引
            base_time: 基准时间（步骤开始时间）
            deviation_type: 偏离类型（如 "DELAYED", "SKIP_STEP"）
            delay_hours: 延迟小时数

        Returns:
            事件列表
        """
        step = self._get_step(step_index)
        if step is None:
            return []

        events = []
        current_time = base_time

        # STEP_ENTER 事件
        events.append(ClinicalEvent(
            event_id=self._generate_event_id(),
            event_type=EventType.STEP_ENTER,
            timestamp=current_time,
            step_id=step.step_id,
            action=f"进入步骤: {step.name}",
            actor="护士",
        ))

        if deviation_type == "SKIP_STEP":
            # 跳步骤：直接生成 STEP_EXIT
            events.append(ClinicalEvent(
                event_id=self._generate_event_id(),
                event_type=EventType.STEP_EXIT,
                timestamp=current_time + timedelta(minutes=1),
                step_id=step.step_id,
                action=f"跳过步骤: {step.name}",
                actor="系统",
                notes="检测到跳步骤偏离",
            ))
            return events

        # 为每个必需操作生成事件
        for action_name in step.required_actions:
            # ORDER_PLACED
            order_time = current_time + timedelta(minutes=random.randint(5, 30))
            events.append(ClinicalEvent(
                event_id=self._generate_event_id(),
                event_type=EventType.ORDER_PLACED,
                timestamp=order_time,
                step_id=step.step_id,
                action=action_name,
                actor="主治医师",
            ))

            # ORDER_EXECUTED
            exec_time = order_time + timedelta(minutes=random.randint(15, 120))
            events.append(ClinicalEvent(
                event_id=self._generate_event_id(),
                event_type=EventType.ORDER_EXECUTED,
                timestamp=exec_time,
                step_id=step.step_id,
                action=action_name,
                actor="护士",
            ))

            # 可能的 LAB_COMPLETED 或 EXAM_COMPLETED
            if any(keyword in action_name for keyword in ["血", "尿", "生化", "凝血", "免疫"]):
                events.append(ClinicalEvent(
                    event_id=self._generate_event_id(),
                    event_type=EventType.LAB_COMPLETED,
                    timestamp=exec_time + timedelta(minutes=random.randint(30, 120)),
                    step_id=step.step_id,
                    action=action_name,
                    actor="检验科",
                ))
            elif any(keyword in action_name for keyword in ["CT", "MRI", "B超", "心电图", "片"]):
                events.append(ClinicalEvent(
                    event_id=self._generate_event_id(),
                    event_type=EventType.EXAM_COMPLETED,
                    timestamp=exec_time + timedelta(minutes=random.randint(30, 180)),
                    step_id=step.step_id,
                    action=action_name,
                    actor="影像科",
                ))

        # 可选操作（随机选择部分）
        for action_name in random.sample(step.optional_actions, min(len(step.optional_actions), 2)):
            order_time = current_time + timedelta(minutes=random.randint(30, 120))
            events.append(ClinicalEvent(
                event_id=self._generate_event_id(),
                event_type=EventType.ORDER_PLACED,
                timestamp=order_time,
                step_id=step.step_id,
                action=action_name,
                actor="住院医师",
            ))

        # 应用延迟
        if delay_hours > 0:
            # 在最后的事件上添加延迟标记
            pass

        # STEP_EXIT 事件
        step_duration = timedelta(hours=step.expected_duration_hours + delay_hours)
        exit_time = current_time + step_duration
        events.append(ClinicalEvent(
            event_id=self._generate_event_id(),
            event_type=EventType.STEP_EXIT,
            timestamp=exit_time,
            step_id=step.step_id,
            action=f"完成步骤: {step.name}",
            actor="护士",
        ))

        # 按时间戳排序返回
        events.sort(key=lambda e: e.timestamp)
        return events

    def generate_normal_pathway_events(
        self,
        patient_instance: PatientPathwayInstance,
    ) -> List[ClinicalEvent]:
        """
        为病人生成正常路径事件（无偏离）

        Args:
            patient_instance: 病人路径实例

        Returns:
            事件列表
        """
        all_events = []
        current_time = patient_instance.enrolled_at
        skips = set()
        missing = set()

        return self._generate_events_internal(
            patient_instance.pathway_id,
            current_time,
            skips=skips,
            missing=missing,
            delay_per_step={},
        )

    def generate_delayed_pathway_events(
        self,
        patient_instance: PatientPathwayInstance,
        delay_per_step: Dict[int, float],
    ) -> List[ClinicalEvent]:
        """
        为病人生成延迟偏离路径事件

        Args:
            patient_instance: 病人路径实例
            delay_per_step: 每个步骤的延迟小时数字典 {step_index: delay_hours}

        Returns:
            事件列表
        """
        all_events = []
        current_time = patient_instance.enrolled_at
        skips = set()
        missing = set()

        return self._generate_events_internal(
            patient_instance.pathway_id,
            current_time,
            skips=skips,
            missing=missing,
            delay_per_step=delay_per_step,
        )

    def generate_skipped_pathway_events(
        self,
        patient_instance: PatientPathwayInstance,
        skip_steps: List[int],
    ) -> List[ClinicalEvent]:
        """
        为病人生成跳步骤偏离路径事件

        Args:
            patient_instance: 病人路径实例
            skip_steps: 要跳过的步骤索引列表

        Returns:
            事件列表
        """
        all_events = []
        current_time = patient_instance.enrolled_at
        skips = set(skip_steps)
        missing = set()

        return self._generate_events_internal(
            patient_instance.pathway_id,
            current_time,
            skips=skips,
            missing=missing,
            delay_per_step={},
        )

    def generate_mixed_pathway_events(
        self,
        patient_instance: PatientPathwayInstance,
        skip_steps: List[int],
        delay_per_step: Dict[int, float],
        missing_actions: Dict[int, str],
    ) -> List[ClinicalEvent]:
        """
        为病人生成混合偏离路径事件

        Args:
            patient_instance: 病人路径实例
            skip_steps: 要跳过的步骤索引列表
            delay_per_step: 每个步骤的延迟小时数
            missing_actions: 漏做的操作 {step_index: action_name}

        Returns:
            事件列表
        """
        all_events = []
        current_time = patient_instance.enrolled_at
        skips = set(skip_steps)
        missing = set(missing_actions.keys())

        return self._generate_events_internal(
            patient_instance.pathway_id,
            current_time,
            skips=skips,
            missing=missing,
            delay_per_step=delay_per_step,
            missing_actions=missing_actions,
        )

    def _generate_events_internal(
        self,
        pathway_id: str,
        start_time: datetime,
        skips: set,
        missing: set,
        delay_per_step: Dict[int, float],
        missing_actions: Optional[Dict[int, str]] = None,
    ) -> List[ClinicalEvent]:
        """内部方法：生成事件序列"""
        all_events = []
        current_time = start_time

        for step_index in range(len(self.pathway.steps)):
            step = self.pathway.steps[step_index]
            delay = delay_per_step.get(step_index, 0)

            if step_index in skips:
                # 生成跳步骤事件
                events = self.generate_step_events(
                    step_index, current_time, deviation_type="SKIP_STEP", delay_hours=0
                )
            elif step_index in missing:
                # 漏做：只生成 STEP_ENTER 和 STEP_EXIT，跳过必需操作
                events = self._generate_step_events_missing(
                    step_index, current_time, missing_actions or {}
                )
            else:
                events = self.generate_step_events(
                    step_index, current_time, delay_hours=delay
                )

            # 更新时间基准
            if events and step_index not in skips:
                last_event = max(events, key=lambda e: e.timestamp)
                current_time = last_event.timestamp
            else:
                current_time = current_time + timedelta(minutes=5)

            all_events.extend(events)

        # 按时间排序
        all_events.sort(key=lambda e: e.timestamp)
        return all_events

    def _generate_step_events_missing(
        self,
        step_index: int,
        base_time: datetime,
        missing_actions: Dict[int, str],
    ) -> List[ClinicalEvent]:
        """为漏做场景生成最小事件序列"""
        step = self._get_step(step_index)
        if step is None:
            return []

        events = []

        # STEP_ENTER
        events.append(ClinicalEvent(
            event_id=self._generate_event_id(),
            event_type=EventType.STEP_ENTER,
            timestamp=base_time,
            step_id=step.step_id,
            action=f"进入步骤: {step.name}",
            actor="护士",
        ))

        # 跳过某些必需操作（但不跳过 STEP_EXIT）
        skipped_action = missing_actions.get(step_index)

        for action_name in step.required_actions:
            if action_name == skipped_action:
                # 漏做该操作
                continue
            # 生成正常事件
            order_time = base_time + timedelta(minutes=random.randint(5, 30))
            events.append(ClinicalEvent(
                event_id=self._generate_event_id(),
                event_type=EventType.ORDER_PLACED,
                timestamp=order_time,
                step_id=step.step_id,
                action=action_name,
                actor="主治医师",
            ))

        # STEP_EXIT
        step_duration = timedelta(hours=step.expected_duration_hours)
        exit_time = base_time + step_duration
        events.append(ClinicalEvent(
            event_id=self._generate_event_id(),
            event_type=EventType.STEP_EXIT,
            timestamp=exit_time,
            step_id=step.step_id,
            action=f"完成步骤: {step.name}",
            actor="护士",
            notes=f"漏做操作: {skipped_action}" if skipped_action else None,
        ))

        # 按时间戳排序
        events.sort(key=lambda e: e.timestamp)
        return events


class MockScenarioGenerator:
    """
    场景生成器

    根据预定义场景配置批量生成病人和事件
    """

    def __init__(
        self,
        scenarios_config_path: Optional[str] = None,
        random_seed: Optional[int] = None,
    ):
        """
        Args:
            scenarios_config_path: 场景配置文件路径
            random_seed: 随机种子
        """
        if random_seed is not None:
            random.seed(random_seed)

        if scenarios_config_path is None:
            # 默认路径
            base_dir = Path(__file__).parent.parent.parent
            scenarios_config_path = base_dir / "configs" / "mock" / "mock_scenarios.yaml"

        self.config = self._load_config(str(scenarios_config_path))
        self.patient_generator = MockPatientGenerator(random_seed=random_seed)
        self._pathway_cache: Dict[str, PathwayDefinition] = {}
        self._event_generators: Dict[str, MockEventGenerator] = {}

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            logger.warning(f"配置文件未找到: {config_path}，使用默认配置")
            return {"scenarios": [], "pathways": {}}

    def _get_or_create_pathway(self, pathway_id: str) -> PathwayDefinition:
        """获取或创建路径定义"""
        if pathway_id in self._pathway_cache:
            return self._pathway_cache[pathway_id]

        # 从配置中构建路径定义
        pathways_config = self.config.get("pathways", {})
        if pathway_id not in pathways_config:
            raise ValueError(f"路径 {pathway_id} 未在配置中找到")

        pcfg = pathways_config[pathway_id]
        steps = [PathwayStep.from_dict(s) for s in pcfg.get("steps", [])]
        pathway = PathwayDefinition(
            pathway_id=pcfg["pathway_id"],
            name=pcfg["name"],
            disease_code=pcfg["disease_code"],
            version=pcfg.get("version", "1.0"),
            steps=steps,
        )
        self._pathway_cache[pathway_id] = pathway
        self._event_generators[pathway_id] = MockEventGenerator(pathway, random_seed=None)
        return pathway

    def generate_scenario(
        self,
        scenario_id: Optional[str] = None,
        scenario_type: Optional[str] = None,
    ) -> List[PatientPathwayInstance]:
        """
        根据场景ID或类型生成病人列表

        Args:
            scenario_id: 场景ID（如 "normal_execution", "delayed_execution"）
            scenario_type: 场景类型（如 "normal", "delay", "skip", "mixed"）

        Returns:
            包含完整事件列表的病人路径实例列表
        """
        # 查找场景配置
        scenario_config = None
        scenarios = self.config.get("scenarios", [])

        if scenario_id:
            for s in scenarios:
                if s.get("scenario_id") == scenario_id:
                    scenario_config = s
                    break
        elif scenario_type:
            # 根据类型匹配第一个场景
            type_mapping = {
                "normal": "normal_execution",
                "delay": "delayed_execution",
                "delayed": "delayed_execution",
                "skip": "skipped_step",
                "skipped": "skipped_step",
                "missing": "missing_action",
                "mixed": "mixed_deviation",
            }
            target_id = type_mapping.get(scenario_type)
            if target_id:
                for s in scenarios:
                    if s.get("scenario_id") == target_id:
                        scenario_config = s
                        break

        if scenario_config is None:
            logger.warning(f"场景配置未找到，使用默认正常场景")
            # 使用第一个正常场景
            for s in scenarios:
                if s.get("deviation_type") is None:
                    scenario_config = s
                    break
            if scenario_config is None and scenarios:
                scenario_config = scenarios[0]
            else:
                raise ValueError("无可用场景配置")

        return self._generate_from_config(scenario_config)

    def _generate_from_config(
        self,
        scenario_config: Dict[str, Any],
    ) -> List[PatientPathwayInstance]:
        """根据场景配置生成数据"""
        pathway_id = scenario_config["pathway_id"]
        pathway = self._get_or_create_pathway(pathway_id)
        event_gen = self._event_generators[pathway_id]

        patient_count = scenario_config.get("patient_count", 3)
        deviation_type = scenario_config.get("deviation_type")
        skip_steps_config = scenario_config.get("skip_steps", [])
        # 支持两种格式：[1, 2] 或 [{"step_index": 1}, {"step_index": 2}]
        if skip_steps_config and isinstance(skip_steps_config[0], dict):
            skip_steps = [s["step_index"] for s in skip_steps_config]
        else:
            skip_steps = list(skip_steps_config)
        missing_actions_config = scenario_config.get("missing_actions", [])

        # 解析 steps_override
        steps_override = {
            s["step_index"]: s.get("expected_delay_hours", 0)
            for s in scenario_config.get("steps_override", [])
        }

        # 解析 missing_actions
        missing_actions = {
            m["step_index"]: m["action"]
            for m in missing_actions_config
        }

        patients = self.patient_generator.generate_patients(
            pathway_id=pathway_id,
            count=patient_count,
            pathway_definition=pathway,
        )

        for patient in patients:
            # 根据偏离类型生成事件
            if deviation_type is None:
                events = event_gen.generate_normal_pathway_events(patient)
            elif deviation_type == "DELAYED":
                events = event_gen.generate_delayed_pathway_events(patient, steps_override)
            elif deviation_type == "SKIP_STEP":
                events = event_gen.generate_skipped_pathway_events(patient, skip_steps)
            elif deviation_type == "MISSING_ACTION":
                events = event_gen.generate_mixed_pathway_events(
                    patient, [], {}, missing_actions
                )
            elif deviation_type == "MIXED":
                events = event_gen.generate_mixed_pathway_events(
                    patient, skip_steps, steps_override, missing_actions
                )
            else:
                events = event_gen.generate_normal_pathway_events(patient)

            patient.events = events

            # 更新当前步骤索引（根据事件）
            step_exit_events = [e for e in events if e.event_type == EventType.STEP_EXIT]
            if step_exit_events:
                # 统计非跳过步骤的退出事件
                non_skipped = [
                    e for e in step_exit_events
                    if e.notes is None or "跳过" not in (e.notes or "")
                ]
                patient.current_step_index = min(
                    len(pathway.steps) - 1, len(non_skipped)
                )

            logger.info(
                f"生成病人 {patient.patient_id} {patient.patient_name}: "
                f"路径 {pathway_id}, 事件数 {len(events)}, 偏离类型 {deviation_type}"
            )

        return patients

    def generate_all_scenarios(self) -> Dict[str, List[PatientPathwayInstance]]:
        """
        生成所有预定义场景的数据

        Returns:
            {scenario_id: [病人列表]} 的字典
        """
        results = {}
        for scenario in self.config.get("scenarios", []):
            scenario_id = scenario["scenario_id"]
            try:
                patients = self._generate_from_config(scenario)
                results[scenario_id] = patients
            except Exception as e:
                logger.error(f"生成场景 {scenario_id} 失败: {e}")
                results[scenario_id] = []
        return results

    def stream_events(
        self,
        patients: List[PatientPathwayInstance],
        interval_seconds: float = 0.1,
    ) -> Iterator[ClinicalEvent]:
        """
        按时间顺序流式生成事件（模拟实时事件流）

        Args:
            patients: 病人列表
            interval_seconds: 事件间隔时间（用于模拟）

        Yields:
            按时间顺序排列的 ClinicalEvent 对象
        """
        # 收集所有事件并按时间排序
        all_events = []
        for patient in patients:
            for event in patient.events:
                all_events.append((event.timestamp, event))

        all_events.sort(key=lambda x: x[0])

        prev_time = None
        for timestamp, event in all_events:
            # 模拟时间间隔
            if prev_time is not None:
                delta = (timestamp - prev_time).total_seconds()
                if delta > 0:
                    pass  # 实际使用时可在此添加延时
            prev_time = timestamp
            yield event

    def get_scenario_summary(self) -> List[Dict[str, Any]]:
        """
        获取所有场景的摘要信息

        Returns:
            场景摘要列表
        """
        summaries = []
        for scenario in self.config.get("scenarios", []):
            summaries.append({
                "scenario_id": scenario.get("scenario_id"),
                "name": scenario.get("name"),
                "description": scenario.get("description"),
                "pathway_id": scenario.get("pathway_id"),
                "deviation_type": scenario.get("deviation_type"),
                "patient_count": scenario.get("patient_count", 0),
            })
        return summaries
