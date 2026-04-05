"""
CLI Monitor 会话管理
封装 monitor 模式的完整生命周期：初始化、运行、优雅退出
"""
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import yaml

from src.adapters.mock_data_generator import (
    MockEventGenerator,
    MockPatientGenerator,
    MockScenarioGenerator,
)
from src.alerts.rules import AlertRuleEngine
from src.engine.rules import DeviationRuleRegistry
from src.engine.state_machine import PathwayStateMachineManager
from src.logging_config import get_logger
from src.models.pathway import (
    ClinicalEvent,
    DeviationEvent,
    PatientPathwayInstance,
    PathwayDefinition,
    PathwayStatus,
)
from src.sync.etl_pipeline import (
    ETLPipeline,
    EventDeduplicator,
    PathwayInstanceManager,
    TimeWindowAligner,
)

from .colored_output import (
    format_alert_header,
    format_deviation_detail,
    format_divider,
    format_event_line,
    format_patient_banner,
    format_step_status,
    format_summary_line,
    format_suggested_action,
    format_system_message,
    format_timestamp,
    supports_color,
)


logger = get_logger(__name__)


@dataclass
class MonitorStats:
    """监控统计信息"""
    total_events: int = 0
    total_deviations: int = 0
    events_by_type: Dict[str, int] = field(default_factory=dict)
    deviations_by_level: Dict[str, int] = field(default_factory=dict)
    start_time: datetime = field(default_factory=datetime.now)
    last_update: datetime = field(default_factory=datetime.now)

    def record_event(self, event: ClinicalEvent) -> None:
        self.total_events += 1
        event_type = event.event_type.value if event.event_type else "UNKNOWN"
        self.events_by_type[event_type] = self.events_by_type.get(event_type, 0) + 1
        self.last_update = datetime.now()

    def record_deviation(self, deviation: DeviationEvent) -> None:
        self.total_deviations += 1
        level = getattr(deviation, "alert_level", "WARNING")
        self.deviations_by_level[level] = self.deviations_by_level.get(level, 0) + 1
        self.last_update = datetime.now()

    def get_running_seconds(self) -> float:
        return (datetime.now() - self.start_time).total_seconds()


class MockPoller:
    """
    模拟轮询器（用于 --dry-run 模式）

    从模拟数据生成器获取事件流，模拟实时事件到达
    """

    def __init__(
        self,
        patients: List[PatientPathwayInstance],
        event_generator: MockEventGenerator,
        poll_interval: float = 5.0,
    ):
        self.patients = patients
        self.event_generator = event_generator
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._events_generated = 0
        self._event_stream = self._build_event_stream()

    def _build_event_stream(self):
        """构建事件流生成器"""
        # 按时间顺序收集所有事件
        all_events = []
        for patient in self.patients:
            for event in patient.events:
                all_events.append((event.timestamp, event, patient.patient_id, patient.pathway_id))

        # 按时间排序
        all_events.sort(key=lambda x: x[0])

        for _, event, patient_id, pathway_id in all_events:
            yield (event, patient_id, pathway_id)

    def poll_once(self) -> List[tuple]:
        """
        单次轮询

        Returns:
            List[Tuple[ClinicalEvent, patient_id, pathway_id]]
        """
        if self._stop_event.is_set():
            return []

        try:
            # 从事件流获取下一个事件
            items = []
            for _ in range(3):  # 每次轮询返回最多3个事件，模拟真实场景
                try:
                    item = next(self._event_stream)
                    items.append(item)
                except StopIteration:
                    break

            if items:
                with self._lock:
                    self._events_generated += len(items)
                # 模拟轮询间隔
                time.sleep(0.1)  # 小延迟模拟处理时间
                return items
            else:
                # 无事件时等待
                self._stop_event.wait(timeout=self.poll_interval)
                return []

        except Exception as e:
            logger.error(f"轮询异常: {e}")
            return []

    def poll_until_stop(self, stop_event: threading.Event) -> None:
        """持续轮询直到收到停止信号"""
        while not stop_event.is_set():
            self.poll_once()
            if not self._stop_event.is_set():
                self._stop_event.wait(timeout=self.poll_interval)

    def stop(self) -> None:
        self._stop_event.set()

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "events_generated": self._events_generated,
                "poll_interval": self.poll_interval,
            }


class MonitorSession:
    """
    监控会话管理

    封装 monitor 模式的完整生命周期

    Attributes:
        poll_interval: 轮询间隔（秒）
        dry_run: 是否使用模拟数据
        verbose: 详细输出模式
    """

    def __init__(
        self,
        poll_interval: int = 30,
        dry_run: bool = False,
        verbose: bool = False,
        scenario_type: str = "mixed",
    ):
        self.poll_interval = poll_interval
        self.dry_run = dry_run
        self.verbose = verbose
        self.scenario_type = scenario_type

        # 组件
        self._poller: Optional[MockPoller] = None
        self._etl_pipeline: Optional[ETLPipeline] = None
        self._state_machine_manager: Optional[PathwayStateMachineManager] = None
        self._alert_engine: Optional[AlertRuleEngine] = None
        self._rule_registry: Optional[DeviationRuleRegistry] = None
        self._pathway_definitions: Dict[str, PathwayDefinition] = {}
        self._stats = MonitorStats()
        self._stop_event = threading.Event()
        self._print_lock = threading.Lock()

        # 信号处理
        self._original_sigint = None
        self._original_sigterm = None

    def _load_configurations(self) -> None:
        """加载配置：路径定义、偏离规则"""
        project_root = Path(__file__).parent.parent.parent.parent

        # 加载路径定义
        pathways_dir = project_root / "configs" / "pathways"
        if pathways_dir.exists():
            yaml_files = list(pathways_dir.glob("*.yaml")) + list(pathways_dir.glob("*.yml"))
            for yaml_file in yaml_files:
                try:
                    with open(yaml_file, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                        if data:
                            if "pathway_id" in data:
                                pathways = [data]
                            elif "pathways" in data:
                                pathways = data["pathways"]
                            else:
                                pathways = []

                            for pw_data in pathways:
                                pathway_id = pw_data.get("pathway_id")
                                if pathway_id:
                                    pathway_def = PathwayDefinition.from_dict(pw_data)
                                    self._pathway_definitions[pathway_id] = pathway_def
                except Exception as e:
                    logger.warning(f"加载路径定义失败 {yaml_file}: {e}")

        # 加载偏离规则
        rules_path = project_root / "configs" / "rules" / "deviation_rules.yaml"
        self._rule_registry = DeviationRuleRegistry()
        if rules_path.exists():
            try:
                with open(rules_path, "r", encoding="utf-8") as f:
                    rules_data = yaml.safe_load(f)
                if rules_data:
                    self._rule_registry.load_from_yaml(rules_data)
            except Exception as e:
                logger.warning(f"加载偏离规则失败 {rules_path}: {e}")

        # 初始化预警引擎
        routing_rules_path = project_root / "configs" / "alerts" / "routing_rules.yaml"
        self._alert_engine = AlertRuleEngine(
            routing_config_path=str(routing_rules_path) if routing_rules_path.exists() else None,
        )

        # 初始化状态机管理器
        self._state_machine_manager = PathwayStateMachineManager()

    def _setup_mock_data(self) -> List[PatientPathwayInstance]:
        """设置模拟数据"""
        scenario_gen = MockScenarioGenerator(random_seed=42)

        # 使用混合场景生成模拟病人（含正常和偏离场景）
        patients = scenario_gen.generate_scenario(scenario_type=self.scenario_type)
        return patients

    def _on_deviation(
        self,
        deviation: DeviationEvent,
        instance: Optional[PatientPathwayInstance] = None,
    ) -> None:
        """偏离事件回调：输出彩色预警"""
        with self._print_lock:
            # 格式化预警输出
            level = getattr(deviation, "alert_level", "WARNING")
            print(format_divider())
            print(
                format_alert_header(
                    level=level,
                    deviation_type=deviation.deviation_type or "UNKNOWN",
                    patient_id=deviation.patient_id or "N/A",
                )
            )

            # 获取路径和步骤信息
            pathway_name = "Unknown"
            step_name = "Unknown"
            if instance and self._pathway_definitions:
                pathway_def = self._pathway_definitions.get(instance.pathway_id)
                if pathway_def:
                    pathway_name = pathway_def.name
                    step = pathway_def.get_step(deviation.step_id)
                    if step:
                        step_name = step.name

            if instance:
                print(format_patient_banner(
                    patient_id=instance.patient_id,
                    patient_name=instance.patient_name,
                    pathway_name=pathway_name,
                    dept_name=instance.dept_name,
                    status=instance.status.value if isinstance(instance.status, PathwayStatus) else instance.status,
                ))

            print(
                format_deviation_detail(
                    step_id=deviation.step_id or "N/A",
                    step_name=step_name,
                    deviation_degree=deviation.deviation_degree or "未知",
                    spc_score=deviation.spc_score or 0.0,
                    description=deviation.description or "",
                )
            )
            print(format_suggested_action(deviation.suggested_action))
            print()

    def _on_event_processed(
        self,
        event: ClinicalEvent,
        instance: PatientPathwayInstance,
        deviations: List[DeviationEvent],
    ) -> None:
        """事件处理完成回调"""
        self._stats.record_event(event)

        # 记录偏离
        for dev in deviations:
            self._stats.record_deviation(dev)
            self._on_deviation(dev, instance)

        # 如果是 verbose 模式，输出所有事件
        if self.verbose and event.event_type:
            pathway_def = self._pathway_definitions.get(instance.pathway_id)
            step_name = ""
            if pathway_def and event.step_id:
                step = pathway_def.get_step(event.step_id)
                if step:
                    step_name = step.name

            print(
                format_event_line(
                    event_type=event.event_type.value,
                    action=event.action or "N/A",
                    step_name=step_name,
                    actor=event.actor,
                )
            )

    def _print_status_line(self) -> None:
        """打印状态行（覆盖式）"""
        with self._print_lock:
            stats = self._stats
            running_secs = stats.get_running_seconds()
            active = len([p for p in self._etl_pipeline.instance_manager.get_all_instances()]) if self._etl_pipeline else 0

            summary = format_summary_line(
                total_events=stats.total_events,
                total_deviations=stats.total_deviations,
                active_patients=active,
                running_time_seconds=running_secs,
            )

            line = f"\r{summary} "
            if supports_color():
                # 清除整行并回到行首
                sys.stdout.write("\033[2K\r")
            sys.stdout.write(line)
            sys.stdout.flush()

    def _print_banner(self) -> None:
        """打印启动横幅"""
        from .colored_output import format_banner, format_system_message

        print()
        print(format_banner("=" * 60))
        print(format_banner("  临床路径偏离实时监控系统  -  实时监控模式"))
        print(format_banner("=" * 60))
        print()
        print(
            format_system_message(
                f"轮询间隔: {self.poll_interval}秒 | 模式: {'模拟数据' if self.dry_run else '真实HIS'} | "
                f"详细输出: {'开启' if self.verbose else '关闭'}"
            )
        )
        print(format_system_message(f"已加载 {len(self._pathway_definitions)} 个路径定义"))
        if self._rule_registry:
            print(format_system_message(f"已加载 {len(self._rule_registry.get_all_rules())} 条偏离规则"))
        print(format_divider())
        print()

    def _print_shutdown_summary(self) -> None:
        """打印关闭汇总"""
        from .colored_output import format_banner, format_system_message

        stats = self._stats
        running_secs = stats.get_running_seconds()

        print()
        print(format_divider())
        print(format_banner("  监控会话结束"))
        print(format_divider())
        print(format_system_message(f"运行时长: {running_secs:.1f} 秒"))
        print(format_system_message(f"处理事件: {stats.total_events} 个"))
        print(format_system_message(f"检测偏离: {stats.total_deviations} 个"))

        if stats.events_by_type:
            print(format_system_message("事件类型分布:"))
            for event_type, count in sorted(stats.events_by_type.items()):
                print(f"    {event_type}: {count}")

        if stats.deviations_by_level:
            print(format_system_message("预警级别分布:"))
            for level, count in sorted(stats.deviations_by_level.items()):
                print(f"    {level}: {count}")

        print(format_divider())
        print()

    def _setup_signal_handlers(self) -> None:
        """设置信号处理器"""

        def signal_handler(signum, frame):
            self._stop_event.set()

        # 保存原始处理器
        try:
            self._original_sigint = signal.signal(signal.SIGINT, signal_handler)
        except (ValueError, OSError):
            pass

        try:
            self._original_sigterm = signal.signal(signal.SIGTERM, signal_handler)
        except (ValueError, OSError):
            pass

    def _restore_signal_handlers(self) -> None:
        """恢复信号处理器"""
        try:
            if self._original_sigint is not None:
                signal.signal(signal.SIGINT, self._original_sigint)
        except (ValueError, OSError):
            pass

        try:
            if self._original_sigterm is not None:
                signal.signal(signal.SIGTERM, self._original_sigterm)
        except (ValueError, OSError):
            pass

    def _initialize(self) -> bool:
        """
        初始化会话

        加载配置、初始化组件、设置模拟数据（如果需要）
        """
        self._load_configurations()

        # 初始化 ETL 管线组件
        deduplicator = EventDeduplicator(window_size_seconds=300)
        aligner = TimeWindowAligner(out_of_order_tolerance_minutes=5, flush_interval_seconds=30)
        instance_manager = PathwayInstanceManager()

        self._etl_pipeline = ETLPipeline(
            deduplicator=deduplicator,
            aligner=aligner,
            instance_manager=instance_manager,
        )

        if self.dry_run:
            # 使用模拟数据
            patients = self._setup_mock_data()
            logger.info(f"使用模拟数据模式，生成 {len(patients)} 个模拟病人")

            # 为每个病人注册到实例管理器
            for patient in patients:
                self._etl_pipeline.instance_manager.register_patient(patient)

            # 创建模拟事件生成器
            if patients and patients[0].pathway_id:
                pathway_def = self._pathway_definitions.get(patients[0].pathway_id)
                if pathway_def:
                    event_gen = MockEventGenerator(pathway_def, random_seed=42)
                    self._poller = MockPoller(
                        patients=patients,
                        event_generator=event_gen,
                        poll_interval=float(self.poll_interval),
                    )
            else:
                # 创建默认轮询器
                self._poller = MockPoller(
                    patients=patients,
                    event_generator=None,
                    poll_interval=float(self.poll_interval),
                )
        else:
            # TODO: 使用真实 HIS 适配器
            # 暂时使用模拟数据
            logger.warning("真实 HIS 模式暂未实现，切换到模拟数据模式")
            self.dry_run = True
            return self._initialize()

        return True

    def run(self) -> None:
        """
        运行监控会话主循环

        支持 Ctrl+C 优雅退出
        """
        self._setup_signal_handlers()

        try:
            self._print_banner()

            # 主循环
            while not self._stop_event.is_set():
                try:
                    # 轮询事件
                    raw_events = self._poller.poll_once() if self._poller else []

                    if raw_events:
                        # 处理每个事件
                        for event, patient_id, pathway_id in raw_events:
                            self._process_single_event(event, patient_id, pathway_id)

                        # 刷新缓冲区
                        flushed = self._etl_pipeline.flush_all()
                        for (pid, pwid), events in flushed.items():
                            instance = self._etl_pipeline.instance_manager.get_instance(pid)
                            if instance:
                                pathway_def = self._pathway_definitions.get(instance.pathway_id)
                                if pathway_def and self._state_machine_manager:
                                    sm = self._state_machine_manager.get_or_create_machine(
                                        instance, pathway_def, self._rule_registry
                                    )
                                    for evt in events:
                                        result = sm.process_event(instance, evt)
                                        self._etl_pipeline.instance_manager.update_instance(result.instance)
                                        for dev in result.deviations:
                                            self._stats.record_deviation(dev)
                                            self._on_deviation(dev, result.instance)

                        # 更新状态行
                        self._print_status_line()

                    # 检查停止信号
                    if self._stop_event.is_set():
                        break

                    # 等待下一个轮询周期
                    self._stop_event.wait(timeout=self.poll_interval)

                except Exception as e:
                    logger.error(f"监控循环异常: {e}")
                    if self.verbose:
                        import traceback
                        traceback.print_exc()
                    self._stop_event.wait(timeout=5.0)

        finally:
            self._cleanup()

    def _process_single_event(
        self,
        event: ClinicalEvent,
        patient_id: str,
        pathway_id: str,
    ) -> None:
        """处理单个事件"""
        # 获取实例
        instance = self._etl_pipeline.instance_manager.get_instance(patient_id)
        if instance is None:
            logger.warning(f"未找到病人实例: {patient_id}")
            return

        # 获取路径定义
        pathway_def = self._pathway_definitions.get(instance.pathway_id)
        if pathway_def is None:
            logger.warning(f"未找到路径定义: {instance.pathway_id}")
            return

        # 获取或创建状态机
        sm = self._state_machine_manager.get_or_create_machine(
            instance, pathway_def, self._rule_registry
        )

        # 处理事件
        result = sm.process_event(instance, event)

        # 更新实例
        self._etl_pipeline.instance_manager.update_instance(result.instance)

        # 记录事件和偏离
        self._stats.record_event(event)
        for dev in result.deviations:
            self._stats.record_deviation(dev)
            self._on_deviation(dev, result.instance)

        # 触发回调
        self._on_event_processed(event, result.instance, result.deviations)

    def _cleanup(self) -> None:
        """清理资源"""
        self._restore_signal_handlers()

        if self._poller:
            self._poller.stop()

        self._print_shutdown_summary()

    def stop(self) -> None:
        """请求停止监控"""
        self._stop_event.set()


def create_monitor_session(
    poll_interval: int = 30,
    dry_run: bool = False,
    verbose: bool = False,
) -> MonitorSession:
    """创建并初始化监控会话"""
    session = MonitorSession(
        poll_interval=poll_interval,
        dry_run=dry_run,
        verbose=verbose,
    )
    session._initialize()
    return session
