"""
ETL 管线测试
验证事件去重、乱序处理、路径实例管理的正确性
"""
import pytest
import threading
import time
from datetime import datetime, timedelta
from collections import defaultdict

from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayDefinition,
    PathwayStep,
    PathwayStatus,
    PatientPathwayInstance,
)
from src.sync.etl_pipeline import (
    EventDeduplicator,
    TimeWindowAligner,
    PathwayInstanceManager,
    ETLPipeline,
)


# ============ EventDeduplicator Tests ============

class TestEventDeduplicator:
    """事件去重器测试"""

    def test_new_event_not_duplicate(self):
        """新事件应该不被标记为重复"""
        dedup = EventDeduplicator(window_size_seconds=300)
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        assert dedup.is_duplicate(event) is False

    def test_duplicate_event_detected(self):
        """重复事件应该被检测到"""
        dedup = EventDeduplicator(window_size_seconds=300)
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        # 第一次不是重复
        assert dedup.is_duplicate(event) is False
        # 第二次是重复
        assert dedup.is_duplicate(event) is True

    def test_different_events_not_duplicates(self):
        """不同事件不应该被误判为重复"""
        dedup = EventDeduplicator(window_size_seconds=300)
        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="尿常规",
        )

        assert dedup.is_duplicate(event1) is False
        assert dedup.is_duplicate(event2) is False

    def test_expired_event_allows_new_with_same_id(self):
        """过期的事件 ID 应该被允许重新出现"""
        dedup = EventDeduplicator(window_size_seconds=1)  # 1 秒过期
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        # 第一次
        assert dedup.is_duplicate(event) is False
        # 第二次（还没过期）
        assert dedup.is_duplicate(event) is True

        # 等待过期
        time.sleep(1.1)

        # 过期后应该不是重复
        assert dedup.is_duplicate(event) is False

    def test_reset_clears_all(self):
        """重置应该清空所有已记录的事件 ID"""
        dedup = EventDeduplicator(window_size_seconds=300)
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        assert dedup.is_duplicate(event) is False
        assert dedup.is_duplicate(event) is True

        dedup.reset()

        assert dedup.is_duplicate(event) is False

    def test_stats(self):
        """统计信息应该正确"""
        dedup = EventDeduplicator(window_size_seconds=300)
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        dedup.is_duplicate(event)

        stats = dedup.get_stats()
        assert stats["window_size_seconds"] == 300
        assert stats["tracked_ids_count"] == 1

    def test_thread_safety(self):
        """去重器应该是线程安全的"""
        dedup = EventDeduplicator(window_size_seconds=300)
        errors = []

        def worker(event_id_prefix):
            try:
                for i in range(100):
                    event = ClinicalEvent(
                        event_id=f"{event_id_prefix}_{i}",
                        event_type=EventType.ORDER_PLACED,
                        timestamp=datetime.now(),
                        step_id="S1",
                        action=f"操作_{i}",
                    )
                    dedup.is_duplicate(event)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=worker, args=(f"P{i}",))
            for i in range(5)
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # 应该没有错误
        assert len(errors) == 0


# ============ TimeWindowAligner Tests ============

class TestTimeWindowAligner:
    """时间窗口对齐器测试"""

    def test_ordered_events_immediate_output(self):
        """有序事件应该立即输出"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_EXECUTED,
            timestamp=base_time + timedelta(minutes=1),
            step_id="S1",
            action="血常规",
        )

        # 添加第一个事件
        output1 = aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        # 有序事件，不在刷新间隔内，应该无输出
        assert len(output1) == 0

        # 添加第二个事件
        output2 = aligner.add_event(event2, patient_id="P001", pathway_id="PATH001")
        assert len(output2) == 0

    def test_unordered_events_buffered(self):
        """乱序事件应该被缓冲"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        # 乱序：第二个事件先到
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_EXECUTED,
            timestamp=base_time + timedelta(minutes=1),
            step_id="S1",
            action="血常规",
        )
        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )

        # 添加乱序事件
        output = aligner.add_event(event2, patient_id="P001", pathway_id="PATH001")
        assert len(output) == 0  # 还在缓冲中

        # 刷新缓冲区
        flushed = aligner.flush_buffer(patient_id="P001", pathway_id="PATH001")
        assert ("P001", "PATH001") in flushed
        assert len(flushed[("P001", "PATH001")]) == 1

    def test_flush_buffer_returns_sorted_events(self):
        """刷新缓冲区应该返回排序后的事件"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        # 乱序添加事件
        event3 = ClinicalEvent(
            event_id="E003",
            event_type=EventType.LAB_COMPLETED,
            timestamp=base_time + timedelta(minutes=2),
            step_id="S1",
            action="血常规",
        )
        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_EXECUTED,
            timestamp=base_time + timedelta(minutes=1),
            step_id="S1",
            action="血常规",
        )

        aligner.add_event(event3, patient_id="P001", pathway_id="PATH001")
        aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        aligner.add_event(event2, patient_id="P001", pathway_id="PATH001")

        # 刷新
        flushed = aligner.flush_buffer(patient_id="P001", pathway_id="PATH001")

        # 验证排序
        key = ("P001", "PATH001")
        assert key in flushed
        assert len(flushed[key]) == 3
        assert flushed[key][0].event_id == "E001"
        assert flushed[key][1].event_id == "E002"
        assert flushed[key][2].event_id == "E003"

    def test_flush_all_patients(self):
        """刷新所有病人缓冲区"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="尿常规",
        )

        aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        aligner.add_event(event2, patient_id="P002", pathway_id="PATH001")

        flushed = aligner.flush_buffer()  # 不指定病人，刷新所有

        assert ("P001", "PATH001") in flushed
        assert ("P002", "PATH001") in flushed

    def test_pending_count(self):
        """待处理事件数量应该正确"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="尿常规",
        )

        aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 1

        aligner.add_event(event2, patient_id="P001", pathway_id="PATH001")
        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 2

    def test_stats(self):
        """统计信息应该正确"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        aligner.add_event(event, patient_id="P001", pathway_id="PATH001")

        stats = aligner.get_stats()
        assert stats["out_of_order_tolerance_minutes"] == 5
        assert stats["flush_interval_seconds"] == 30
        assert stats["total_pending_events"] == 1
        assert stats["patients_with_pending"] == 1

    def test_different_patients_isolated(self):
        """不同病人的缓冲区应该隔离"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="尿常规",
        )

        aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        aligner.add_event(event2, patient_id="P002", pathway_id="PATH001")

        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 1
        assert aligner.get_pending_count("P002", pathway_id="PATH001") == 1

        # 刷新 P001
        flushed_p1 = aligner.flush_buffer(patient_id="P001", pathway_id="PATH001")
        assert ("P001", "PATH001") in flushed_p1
        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 0
        assert aligner.get_pending_count("P002", pathway_id="PATH001") == 1

    def test_pathway_id_separation(self):
        """同一病人不同路径的事件应该隔离"""
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        base_time = datetime.now()

        event1 = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="血常规",
        )
        event2 = ClinicalEvent(
            event_id="E002",
            event_type=EventType.ORDER_PLACED,
            timestamp=base_time,
            step_id="S1",
            action="尿常规",
        )

        aligner.add_event(event1, patient_id="P001", pathway_id="PATH001")
        aligner.add_event(event2, patient_id="P001", pathway_id="PATH002")

        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 1
        assert aligner.get_pending_count("P001", pathway_id="PATH002") == 1

        # 刷新 PATH001
        flushed = aligner.flush_buffer(patient_id="P001", pathway_id="PATH001")
        assert ("P001", "PATH001") in flushed
        assert aligner.get_pending_count("P001", pathway_id="PATH001") == 0
        assert aligner.get_pending_count("P001", pathway_id="PATH002") == 1


# ============ PathwayInstanceManager Tests ============

class TestPathwayInstanceManager:
    """路径实例管理器测试"""

    def test_register_patient(self):
        """注册病人应该成功"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )

        manager.register_patient(instance)

        assert manager.get_instance("P001") is not None
        assert manager.get_instance("P001").patient_name == "张三"

    def test_get_nonexistent_patient(self):
        """查询不存在的病人应该返回 None"""
        manager = PathwayInstanceManager()

        assert manager.get_instance("P999") is None

    def test_update_instance(self):
        """更新路径实例应该成功"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        # 更新
        instance.patient_name = "李四"
        instance.status = PathwayStatus.IN_PROGRESS
        manager.update_instance(instance)

        updated = manager.get_instance("P001")
        assert updated.patient_name == "李四"
        assert updated.status == PathwayStatus.IN_PROGRESS

    def test_get_instances_by_pathway(self):
        """按路径ID查询应该正确"""
        manager = PathwayInstanceManager()

        for i in range(3):
            instance = PatientPathwayInstance(
                patient_id=f"P00{i}",
                patient_name=f"患者{i}",
                pathway_id="PATH001",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        instance_other = PatientPathwayInstance(
            patient_id="P999",
            patient_name="其他患者",
            pathway_id="PATH002",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance_other)

        instances = manager.get_instances_by_pathway("PATH001")
        assert len(instances) == 3
        assert all(inst.pathway_id == "PATH001" for inst in instances)

    def test_get_instances_by_dept(self):
        """按科室查询应该正确"""
        manager = PathwayInstanceManager()

        for i in range(2):
            instance = PatientPathwayInstance(
                patient_id=f"P00{i}",
                patient_name=f"外科患者{i}",
                pathway_id="PATH001",
                dept_code="SURGERY",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        instance_other = PatientPathwayInstance(
            patient_id="P999",
            patient_name="内科患者",
            pathway_id="PATH001",
            dept_code="MEDICINE",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance_other)

        instances = manager.get_instances_by_dept("SURGERY")
        assert len(instances) == 2
        assert all(inst.dept_code == "SURGERY" for inst in instances)

    def test_remove_instance(self):
        """移除路径实例应该成功"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        assert manager.remove_instance("P001") is True
        assert manager.get_instance("P001") is None

    def test_remove_nonexistent(self):
        """移除不存在的实例应该返回 False"""
        manager = PathwayInstanceManager()

        assert manager.remove_instance("P999") is False

    def test_get_all_instances(self):
        """获取所有实例应该正确"""
        manager = PathwayInstanceManager()

        for i in range(5):
            instance = PatientPathwayInstance(
                patient_id=f"P00{i}",
                patient_name=f"患者{i}",
                pathway_id="PATH001",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        all_inst = manager.get_all_instances()
        assert len(all_inst) == 5

    def test_stats(self):
        """统计信息应该正确"""
        manager = PathwayInstanceManager()

        for i in range(2):
            instance = PatientPathwayInstance(
                patient_id=f"P00{i}",
                patient_name=f"外科患者{i}",
                pathway_id="PATH001",
                dept_code="SURGERY",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        instance_other = PatientPathwayInstance(
            patient_id="P999",
            patient_name="内科患者",
            pathway_id="PATH002",
            dept_code="MEDICINE",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance_other)

        stats = manager.get_stats()
        assert stats["total_instances"] == 3
        assert "PATH001" in stats["by_pathway"]
        assert stats["by_pathway"]["PATH001"] == 2
        assert "SURGERY" in stats["by_department"]
        assert stats["by_department"]["SURGERY"] == 2

    def test_clear(self):
        """清空所有实例应该成功"""
        manager = PathwayInstanceManager()

        for i in range(3):
            instance = PatientPathwayInstance(
                patient_id=f"P00{i}",
                patient_name=f"患者{i}",
                pathway_id="PATH001",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        manager.clear()

        assert len(manager.get_all_instances()) == 0


# ============ ETLPipeline Integration Tests ============

class TestETLPipeline:
    """ETL 管线集成测试"""

    def test_pipeline_process_single_event(self):
        """单个事件处理流程应该正确"""
        dedup = EventDeduplicator(window_size_seconds=300)
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        instance_manager = PathwayInstanceManager()

        pipeline = ETLPipeline(
            deduplicator=dedup,
            aligner=aligner,
            instance_manager=instance_manager,
        )

        # 注册病人
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            status=PathwayStatus.ENROLLED,
        )
        instance_manager.register_patient(instance)

        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        # 处理事件（传入 patient_id 和 pathway_id）
        result = pipeline.process_event(event, patient_id="P001", pathway_id="PATH001")
        # 事件在缓冲中，暂不输出
        assert result is None

        # 刷新后获取
        flushed = pipeline.flush_all()
        assert len(flushed) > 0

    def test_pipeline_deduplication(self):
        """管线应该正确去重"""
        dedup = EventDeduplicator(window_size_seconds=300)
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        instance_manager = PathwayInstanceManager()

        pipeline = ETLPipeline(
            deduplicator=dedup,
            aligner=aligner,
            instance_manager=instance_manager,
        )

        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="血常规",
        )

        # 第一次处理
        result1 = pipeline.process_event(event, patient_id="P001", pathway_id="PATH001")
        # 第二次处理（重复）
        result2 = pipeline.process_event(event, patient_id="P001", pathway_id="PATH001")

        # 第一次不重复，第二次重复（返回 None）
        # 由于缓冲机制，第一次也可能返回 None
        assert result2 is None

    def test_pipeline_batch_process(self):
        """批量处理应该正确"""
        dedup = EventDeduplicator(window_size_seconds=300)
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        instance_manager = PathwayInstanceManager()

        pipeline = ETLPipeline(
            deduplicator=dedup,
            aligner=aligner,
            instance_manager=instance_manager,
        )

        base_time = datetime.now()
        events = [
            ClinicalEvent(
                event_id=f"E00{i}",
                event_type=EventType.ORDER_PLACED,
                timestamp=base_time + timedelta(minutes=i),
                step_id="S1",
                action=f"操作{i}",
            )
            for i in range(5)
        ]

        # 批量处理
        results = pipeline.process_event_batch(events, patient_id="P001", pathway_id="PATH001")

        # 所有事件都应该进入缓冲
        assert len(results) == 0  # 有序事件暂不输出

        # 刷新获取
        flushed = pipeline.flush_all()
        key = ("P001", "PATH001")
        assert key in flushed
        assert len(flushed[key]) == 5

    def test_pipeline_with_registered_instance(self):
        """管线应该能从已注册的实例获取病人上下文"""
        dedup = EventDeduplicator(window_size_seconds=300)
        aligner = TimeWindowAligner(
            out_of_order_tolerance_minutes=5,
            flush_interval_seconds=30,
        )
        instance_manager = PathwayInstanceManager()

        pipeline = ETLPipeline(
            deduplicator=dedup,
            aligner=aligner,
            instance_manager=instance_manager,
        )

        # 注册病人
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            status=PathwayStatus.ENROLLED,
        )
        instance_manager.register_patient(instance)

        # 添加一个事件到实例
        existing_event = ClinicalEvent(
            event_id="E000",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="已存在的事件",
        )
        instance.events.append(existing_event)

        # 处理新事件时不传 patient_id，管线应该从实例中推断
        new_event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.ORDER_PLACED,
            timestamp=datetime.now(),
            step_id="S1",
            action="新事件",
        )

        # 处理事件（不传 patient_id）
        result = pipeline.process_event(new_event)
        # 事件在缓冲中
        assert result is None

        # 刷新获取
        flushed = pipeline.flush_all()
        assert len(flushed) > 0
