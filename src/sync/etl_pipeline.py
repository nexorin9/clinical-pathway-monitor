"""
ETL 管线核心模块
提供事件去重、乱序处理、路径实例管理等功能
"""
import signal
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from src.models.pathway import ClinicalEvent, PatientPathwayInstance, DeviationEvent


class EventDeduplicator:
    """
    事件去重器

    基于 event_id 的滑动窗口去重机制，避免重复处理同一事件。

    Attributes:
        window_size: 滑动窗口大小（秒），超过此时间的事件 ID 将从缓存中移除
    """

    def __init__(self, window_size_seconds: int = 300):
        """
        初始化事件去重器

        Args:
            window_size_seconds: 滑动窗口大小（秒），默认 300 秒（5 分钟）
        """
        self.window_size_seconds = window_size_seconds
        self._seen_ids: Dict[str, datetime] = {}  # event_id -> 首次出现时间
        self._lock = threading.Lock()

    def is_duplicate(self, event: ClinicalEvent) -> bool:
        """
        检查事件是否为重复事件

        Args:
            event: 待检查的临床事件

        Returns:
            True 如果事件已见过（重复），False 如果是新事件
        """
        with self._lock:
            event_id = event.event_id
            now = datetime.now()

            # 清理过期的事件 ID
            self._cleanup_expired(now)

            # 检查是否已见过
            if event_id in self._seen_ids:
                return True

            # 记录新事件 ID
            self._seen_ids[event_id] = now
            return False

    def _cleanup_expired(self, now: datetime) -> None:
        """
        清理已过期的事件 ID

        Args:
            now: 当前时间
        """
        expired_ids = [
            eid for eid, seen_at in self._seen_ids.items()
            if (now - seen_at).total_seconds() > self.window_size_seconds
        ]
        for eid in expired_ids:
            del self._seen_ids[eid]

    def reset(self) -> None:
        """重置去重器状态，清空所有已记录的事件 ID"""
        with self._lock:
            self._seen_ids.clear()

    def get_stats(self) -> Dict[str, Any]:
        """
        获取去重器统计信息

        Returns:
            包含统计信息的字典
        """
        with self._lock:
            return {
                "window_size_seconds": self.window_size_seconds,
                "tracked_ids_count": len(self._seen_ids),
            }


class TimeWindowAligner:
    """
    时间窗口对齐器

    对乱序事件按 timestamp 重排序，可配置容忍乱序分钟数。
    事件在窗口期内被缓冲，超时后强制输出。

    Note:
        由于 ClinicalEvent 不直接包含 patient_id，缓冲区按 (patient_id, pathway_id)
        组合作为 key 进行隔离。

    Attributes:
        out_of_order_tolerance_minutes: 容忍乱序的时间窗口（分钟）
        flush_interval_seconds: 强制刷新间隔（秒）
    """

    def __init__(
        self,
        out_of_order_tolerance_minutes: int = 5,
        flush_interval_seconds: int = 30,
    ):
        """
        初始化时间窗口对齐器

        Args:
            out_of_order_tolerance_minutes: 容忍乱序的时间窗口（分钟），默认 5 分钟
            flush_interval_seconds: 强制刷新间隔（秒），默认 30 秒
        """
        self.out_of_order_tolerance_minutes = out_of_order_tolerance_minutes
        self.flush_interval_seconds = flush_interval_seconds

        # 按 (patient_id, pathway_id) 分组的事件缓冲
        self._buffers: Dict[Tuple[str, str], List[tuple]] = defaultdict(list)
        # 每个病人的最后输出时间戳
        self._last_output_times: Dict[Tuple[str, str], datetime] = {}
        # 每个病人的最早未刷新事件时间
        self._oldest_pending: Dict[Tuple[str, str], datetime] = {}
        # 锁
        self._lock = threading.Lock()

    def add_event(
        self,
        event: ClinicalEvent,
        patient_id: str,
        pathway_id: Optional[str] = None,
    ) -> List[ClinicalEvent]:
        """
        添加事件到对齐缓冲区

        Args:
            event: 待处理的临床事件
            patient_id: 病人ID
            pathway_id: 路径ID（可选）

        Returns:
            可以输出的已排序事件列表（可能为空）
        """
        key = (patient_id, pathway_id or "default")
        now = datetime.now()

        with self._lock:
            # 添加到缓冲区
            self._buffers[key].append((event.timestamp, event))

            # 更新最早未刷新时间
            if key not in self._oldest_pending:
                self._oldest_pending[key] = event.timestamp
            else:
                self._oldest_pending[key] = min(
                    self._oldest_pending[key], event.timestamp
                )

            # 检查是否需要强制刷新
            return self._check_flush(key, now)

    def _check_flush(self, key: Tuple[str, str], now: datetime) -> List[ClinicalEvent]:
        """
        检查是否需要强制刷新缓冲区

        Args:
            key: (patient_id, pathway_id) 元组
            now: 当前时间

        Returns:
            需要输出的事件列表
        """
        if key not in self._buffers or not self._buffers[key]:
            return []

        # 检查最早事件是否超过刷新间隔
        oldest = self._oldest_pending.get(key)
        if oldest is None:
            return []

        # 计算距离最早事件过去的时间
        elapsed = (now - oldest).total_seconds()

        if elapsed >= self.flush_interval_seconds:
            return self._flush_buffer(key)

        return []

    def _flush_buffer(self, key: Tuple[str, str]) -> List[ClinicalEvent]:
        """
        刷新指定病人的缓冲区，输出所有事件

        Args:
            key: (patient_id, pathway_id) 元组

        Returns:
            按时间排序的事件列表
        """
        if key not in self._buffers:
            return []

        # 取出所有事件并清空缓冲区
        buffered = self._buffers.pop(key)
        self._oldest_pending.pop(key, None)
        self._last_output_times[key] = datetime.now()

        # 按时间排序
        buffered.sort(key=lambda x: x[0])

        return [event for _, event in buffered]

    def flush_buffer(
        self,
        patient_id: Optional[str] = None,
        pathway_id: Optional[str] = None,
    ) -> Dict[Tuple[str, str], List[ClinicalEvent]]:
        """
        强制刷新缓冲区

        Args:
            patient_id: 可选的病人ID，如果为 None 则刷新所有病人的缓冲区
            pathway_id: 可选的路径ID

        Returns:
            (patient_id, pathway_id) -> 事件列表的字典
        """
        with self._lock:
            result: Dict[Tuple[str, str], List[ClinicalEvent]] = {}

            if patient_id is not None:
                # 刷新指定病人
                key = (patient_id, pathway_id or "default")
                if key in self._buffers:
                    result[key] = self._flush_buffer(key)
            else:
                # 刷新所有病人
                for key in list(self._buffers.keys()):
                    flushed = self._flush_buffer(key)
                    if flushed:
                        result[key] = flushed

            return result

    def get_pending_count(self, patient_id: str, pathway_id: Optional[str] = None) -> int:
        """
        获取指定病人的待处理事件数量

        Args:
            patient_id: 病人ID
            pathway_id: 路径ID（可选）

        Returns:
            待处理事件数量
        """
        key = (patient_id, pathway_id or "default")
        with self._lock:
            return len(self._buffers.get(key, []))

    def get_stats(self) -> Dict[str, Any]:
        """
        获取对齐器统计信息

        Returns:
            包含统计信息的字典
        """
        with self._lock:
            total_pending = sum(len(buf) for buf in self._buffers.values())
            return {
                "out_of_order_tolerance_minutes": self.out_of_order_tolerance_minutes,
                "flush_interval_seconds": self.flush_interval_seconds,
                "total_pending_events": total_pending,
                "patients_with_pending": len(self._buffers),
            }


@dataclass
class PathwayInstanceManager:
    """
    路径实例管理器

    管理所有在院路径实例的内存缓存，支持动态添加/更新/查询/删除，
    按 pathway_id/patient_id/dept_code 多维索引。

    Attributes:
        _instances: 病人ID -> 路径实例的映射
        _by_pathway: 路径ID -> 病人ID集合的映射
        _by_dept: 科室编码 -> 病人ID集合的映射
        _lock: 线程安全锁
    """

    _instances: Dict[str, PatientPathwayInstance] = field(default_factory=dict)
    _by_pathway: Dict[str, Set[str]] = field(default_factory=lambda: defaultdict(set))
    _by_dept: Dict[str, Set[str]] = field(default_factory=lambda: defaultdict(set))
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def register_patient(self, instance: PatientPathwayInstance) -> None:
        """
        入组病人，初始化路径实例

        Args:
            instance: 病人路径实例
        """
        with self._lock:
            patient_id = instance.patient_id

            # 深拷贝实例，防止外部修改影响内部状态
            stored_instance = PatientPathwayInstance(
                patient_id=instance.patient_id,
                patient_name=instance.patient_name,
                pathway_id=instance.pathway_id,
                current_step_index=instance.current_step_index,
                enrolled_at=instance.enrolled_at,
                step_started_at=instance.step_started_at,
                events=list(instance.events),  # 浅拷贝事件列表
                status=instance.status,
                dept_code=instance.dept_code,
                dept_name=instance.dept_name,
                diagnosis=instance.diagnosis,
            )

            # 保存实例
            self._instances[patient_id] = stored_instance

            # 更新路径索引
            if stored_instance.pathway_id:
                self._by_pathway[stored_instance.pathway_id].add(patient_id)

            # 更新科室索引
            if stored_instance.dept_code:
                self._by_dept[stored_instance.dept_code].add(patient_id)

    def update_instance(self, instance: PatientPathwayInstance) -> None:
        """
        更新路径实例状态

        Args:
            instance: 更新的病人路径实例（必须已注册）
        """
        with self._lock:
            patient_id = instance.patient_id
            if patient_id not in self._instances:
                # 未注册的实例，先注册
                self.register_patient(instance)
            else:
                # 获取旧实例，用于清理旧索引
                old_instance = self._instances[patient_id]

                # 在修改 instance 之前捕获旧值（避免同一对象引用导致的问题）
                old_pathway_id = old_instance.pathway_id
                old_dept_code = old_instance.dept_code
                new_pathway_id = instance.pathway_id
                new_dept_code = instance.dept_code

                # 清理旧路径索引（如果路径ID变了）
                if old_pathway_id and new_pathway_id and old_pathway_id != new_pathway_id:
                    self._by_pathway[old_pathway_id].discard(patient_id)
                    # defaultdict[key] 会自动创建空 set，需要先检查 key 是否存在
                    if old_pathway_id in self._by_pathway and not self._by_pathway[old_pathway_id]:
                        del self._by_pathway[old_pathway_id]

                # 清理旧科室索引（如果科室编码变了）
                if old_dept_code and new_dept_code and old_dept_code != new_dept_code:
                    self._by_dept[old_dept_code].discard(patient_id)
                    if old_dept_code in self._by_dept and not self._by_dept[old_dept_code]:
                        del self._by_dept[old_dept_code]

                # 深拷贝实例，防止外部修改影响内部状态
                stored_instance = PatientPathwayInstance(
                    patient_id=instance.patient_id,
                    patient_name=instance.patient_name,
                    pathway_id=instance.pathway_id,
                    current_step_index=instance.current_step_index,
                    enrolled_at=instance.enrolled_at,
                    step_started_at=instance.step_started_at,
                    events=list(instance.events),
                    status=instance.status,
                    dept_code=instance.dept_code,
                    dept_name=instance.dept_name,
                    diagnosis=instance.diagnosis,
                )

                # 更新现有实例
                self._instances[patient_id] = stored_instance

                # 添加新路径索引
                if new_pathway_id:
                    self._by_pathway[new_pathway_id].add(patient_id)

                # 添加新科室索引
                if new_dept_code:
                    self._by_dept[new_dept_code].add(patient_id)

    def get_instance(self, patient_id: str) -> Optional[PatientPathwayInstance]:
        """
        按病人ID查询

        Args:
            patient_id: 病人ID

        Returns:
            路径实例，如果不存在则返回 None
        """
        with self._lock:
            return self._instances.get(patient_id)

    def get_instances_by_pathway(self, pathway_id: str) -> List[PatientPathwayInstance]:
        """
        按路径ID查询所有在院路径实例

        Args:
            pathway_id: 路径定义ID

        Returns:
            路径实例列表
        """
        with self._lock:
            patient_ids = self._by_pathway.get(pathway_id, set())
            return [self._instances[pid] for pid in patient_ids if pid in self._instances]

    def get_instances_by_dept(self, dept_code: str) -> List[PatientPathwayInstance]:
        """
        按科室查询所有在院路径实例

        Args:
            dept_code: 科室编码

        Returns:
            路径实例列表
        """
        with self._lock:
            patient_ids = self._by_dept.get(dept_code, set())
            return [self._instances[pid] for pid in patient_ids if pid in self._instances]

    def remove_instance(self, patient_id: str) -> bool:
        """
        移除路径实例

        Args:
            patient_id: 病人ID

        Returns:
            是否成功移除
        """
        with self._lock:
            if patient_id not in self._instances:
                return False

            instance = self._instances[patient_id]

            # 从所有索引中移除
            if instance.pathway_id and instance.pathway_id in self._by_pathway:
                self._by_pathway[instance.pathway_id].discard(patient_id)

            if instance.dept_code and instance.dept_code in self._by_dept:
                self._by_dept[instance.dept_code].discard(patient_id)

            # 删除实例
            del self._instances[patient_id]
            return True

    def get_all_instances(self) -> List[PatientPathwayInstance]:
        """
        获取所有在院路径实例

        Returns:
            所有路径实例列表
        """
        with self._lock:
            return list(self._instances.values())

    def get_stats(self) -> Dict[str, Any]:
        """
        获取管理器统计信息

        Returns:
            包含统计信息的字典
        """
        with self._lock:
            return {
                "total_instances": len(self._instances),
                "by_pathway": {pid: len(sids) for pid, sids in self._by_pathway.items()},
                "by_department": {dept: len(sids) for dept, sids in self._by_dept.items()},
            }

    def clear(self) -> None:
        """清空所有缓存的路径实例"""
        with self._lock:
            self._instances.clear()
            self._by_pathway.clear()
            self._by_dept.clear()


@dataclass
class ETLPipeline:
    """
    ETL 管线

    整合去重、对齐、实例管理的事件处理管线。

    Attributes:
        deduplicator: 事件去重器
        aligner: 时间窗口对齐器
        instance_manager: 路径实例管理器
    """

    deduplicator: EventDeduplicator
    aligner: TimeWindowAligner
    instance_manager: PathwayInstanceManager

    def process_event(
        self,
        event: ClinicalEvent,
        patient_id: Optional[str] = None,
        pathway_id: Optional[str] = None,
    ) -> Optional[ClinicalEvent]:
        """
        处理单个事件

        Args:
            event: 临床事件
            patient_id: 病人ID（可选，如果事件已关联实例可从实例获取）
            pathway_id: 路径ID（可选）

        Returns:
            处理后的事件（如果通过去重和对齐可以输出），否则返回 None
        """
        # 去重检查
        if self.deduplicator.is_duplicate(event):
            return None

        # 如果没有提供 patient_id，尝试从实例管理器获取
        if patient_id is None:
            # 遍历查找包含此事件的实例（效率较低，仅用于兼容）
            for instance in self.instance_manager.get_all_instances():
                for evt in instance.events:
                    if evt.event_id == event.event_id:
                        patient_id = instance.patient_id
                        pathway_id = instance.pathway_id
                        break
                if patient_id:
                    break

        # 如果仍然没有 patient_id，使用默认值
        if patient_id is None:
            patient_id = "unknown"

        # 时间对齐
        output_events = self.aligner.add_event(event, patient_id, pathway_id)

        # 只返回与输入事件匹配的那个
        for evt in output_events:
            if evt.event_id == event.event_id:
                return evt

        return None

    def process_event_batch(
        self,
        events: List[ClinicalEvent],
        patient_id: Optional[str] = None,
        pathway_id: Optional[str] = None,
    ) -> List[ClinicalEvent]:
        """
        批量处理事件

        Args:
            events: 事件列表
            patient_id: 病人ID
            pathway_id: 路径ID

        Returns:
            处理后的事件列表
        """
        output = []
        for event in events:
            result = self.process_event(event, patient_id, pathway_id)
            if result:
                output.append(result)
        return output

    def flush_all(self) -> Dict[Tuple[str, str], List[ClinicalEvent]]:
        """
        刷新所有缓冲区

        Returns:
            (patient_id, pathway_id) -> 事件列表的字典
        """
        return self.aligner.flush_buffer()

    def run_pipeline(
        self,
        poller: Any,
        pathway_definitions: Dict[str, Any],
        state_machine_manager: Any,
        alert_callback: Optional[Callable[[DeviationEvent], None]] = None,
        poll_interval_seconds: float = 30.0,
        on_event_processed: Optional[Callable[[ClinicalEvent, PatientPathwayInstance, List[DeviationEvent]], None]] = None,
    ) -> None:
        """
        运行 ETL 主循环

        轮询 → 去重 → 对齐 → 状态机处理 → 缓存更新 → 预警推送

        Args:
            poller: 事件轮询器（实现 poll_once() 方法，返回 List[Tuple[ClinicalEvent, str, str]]）
            pathway_definitions: pathway_id -> PathwayDefinition 映射
            state_machine_manager: PathwayStateMachineManager 实例
            alert_callback: 偏离事件回调函数，接收 DeviationEvent
            poll_interval_seconds: 轮询间隔（秒）
            on_event_processed: 事件处理完成回调 (event, instance, deviations) -> None
        """
        stop_event = threading.Event()
        deviations_buffer: List[DeviationEvent] = []

        def signal_handler(signum, frame):
            logger = get_logger(__name__) if 'get_logger' in globals() else None
            if logger:
                logger.info("接收到停止信号，正在优雅退出...")
            stop_event.set()

        # 注册信号处理器（支持 Ctrl+C 优雅退出）
        try:
            signal.signal(signal.SIGINT, signal_handler)
            signal.signal(signal.SIGTERM, signal_handler)
        except (ValueError, OSError):
            # Windows 不支持某些信号，跳过
            pass

        logger_info = None
        try:
            from src.logging_config import get_logger
            logger_info = get_logger(__name__)
        except ImportError:
            pass

        if logger_info:
            logger_info.info(f"ETL 管线启动，轮询间隔 {poll_interval_seconds} 秒")

        while not stop_event.is_set():
            try:
                # 1. 轮询事件
                raw_events = poller.poll_once()

                if raw_events:
                    if logger_info:
                        logger_info.debug(f"轮询到 {len(raw_events)} 个事件")
                else:
                    # 无事件时等待后继续
                    stop_event.wait(timeout=poll_interval_seconds)
                    continue

                # 2. 处理每个事件
                for event, patient_id, pathway_id in raw_events:
                    # 去重检查
                    if self.deduplicator.is_duplicate(event):
                        if logger_info:
                            logger_info.debug(f"事件 {event.event_id} 被去重")
                        continue

                    # 时间对齐
                    aligned_events = self.aligner.add_event(event, patient_id, pathway_id)

                    # 如果对齐后没有可输出的事件，说明在缓冲中等待
                    if not aligned_events:
                        continue

                    for aligned_event in aligned_events:
                        # 获取或创建路径实例
                        instance = self.instance_manager.get_instance(patient_id)
                        if instance is None:
                            # 尝试从 poller 获取新病人信息
                            continue

                        # 获取路径定义和状态机
                        pathway_def = pathway_definitions.get(instance.pathway_id)
                        if pathway_def is None:
                            if logger_info:
                                logger_info.warning(f"未找到路径定义: {instance.pathway_id}")
                            continue

                        state_machine = state_machine_manager.get_or_create_machine(
                            instance, pathway_def
                        )

                        # 3. 状态机处理
                        result = state_machine.process_event(instance, aligned_event)

                        # 4. 缓存更新
                        self.instance_manager.update_instance(result.instance)

                        # 5. 预警推送
                        if result.deviations:
                            deviations_buffer.extend(result.deviations)
                            for deviation in result.deviations:
                                if alert_callback:
                                    try:
                                        alert_callback(deviation)
                                    except Exception as e:
                                        if logger_info:
                                            logger_info.error(f"预警回调失败: {e}")

                        # 回调
                        if on_event_processed:
                            try:
                                on_event_processed(aligned_event, result.instance, result.deviations)
                            except Exception as e:
                                if logger_info:
                                    logger_info.error(f"事件处理回调失败: {e}")

                # 定期刷新缓冲区（防止事件卡在缓冲中）
                flushed = self.flush_all()
                for (pid, pwid), events in flushed.items():
                    instance = self.instance_manager.get_instance(pid)
                    if instance is None:
                        continue

                    pathway_def = pathway_definitions.get(instance.pathway_id)
                    if pathway_def is None:
                        continue

                    state_machine = state_machine_manager.get_or_create_machine(
                        instance, pathway_def
                    )

                    for evt in events:
                        result = state_machine.process_event(instance, evt)
                        self.instance_manager.update_instance(result.instance)
                        if result.deviations:
                            deviations_buffer.extend(result.deviations)
                            for deviation in result.deviations:
                                if alert_callback:
                                    try:
                                        alert_callback(deviation)
                                    except Exception as e:
                                        if logger_info:
                                            logger_info.error(f"预警回调失败: {e}")

                # 等待轮询间隔
                stop_event.wait(timeout=poll_interval_seconds)

            except Exception as e:
                if logger_info:
                    logger_info.error(f"ETL 管线异常: {e}")
                # 发生异常时短暂等待后重试
                stop_event.wait(timeout=5.0)

        if logger_info:
            logger_info.info(f"ETL 管线已停止，共处理 {len(deviations_buffer)} 个偏离事件")

    def run_pipeline_step(
        self,
        event: ClinicalEvent,
        patient_id: str,
        pathway_id: str,
        state_machine: Any,
        alert_callback: Optional[Callable[[DeviationEvent], None]] = None,
    ) -> Tuple[PatientPathwayInstance, List[DeviationEvent]]:
        """
        执行单步 ETL 处理（用于单元测试和单独调用）

        Args:
            event: 临床事件
            patient_id: 病人ID
            pathway_id: 路径ID
            state_machine: PathwayStateMachine 实例
            alert_callback: 偏离事件回调

        Returns:
            (更新后的实例, 偏离事件列表)
        """
        deviations: List[DeviationEvent] = []

        # 去重
        if self.deduplicator.is_duplicate(event):
            return self.instance_manager.get_instance(patient_id) or PatientPathwayInstance(
                patient_id=patient_id, patient_name="", pathway_id=pathway_id
            ), []

        # 时间对齐
        aligned_events = self.aligner.add_event(event, patient_id, pathway_id)
        if not aligned_events:
            return self.instance_manager.get_instance(patient_id) or PatientPathwayInstance(
                patient_id=patient_id, patient_name="", pathway_id=pathway_id
            ), []

        for aligned_event in aligned_events:
            # 获取实例
            instance = self.instance_manager.get_instance(patient_id)
            if instance is None:
                return PatientPathwayInstance(
                    patient_id=patient_id, patient_name="", pathway_id=pathway_id
                ), []

            # 状态机处理
            result = state_machine.process_event(instance, aligned_event)

            # 更新缓存
            self.instance_manager.update_instance(result.instance)

            # 预警
            if result.deviations:
                deviations.extend(result.deviations)
                if alert_callback:
                    for deviation in result.deviations:
                        alert_callback(deviation)

        return self.instance_manager.get_instance(patient_id), deviations
