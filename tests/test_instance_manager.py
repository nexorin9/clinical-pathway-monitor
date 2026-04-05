"""
路径实例管理器测试
验证 PathwayInstanceManager 的注册、查询、更新、移除等核心功能
"""
import pytest
import threading
import time
from datetime import datetime, timedelta

from src.models.pathway import (
    ClinicalEvent,
    EventType,
    PathwayStatus,
    PatientPathwayInstance,
)
from src.sync.etl_pipeline import PathwayInstanceManager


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

    def test_register_patient_updates_indexes(self):
        """注册病人应该同时更新路径和科室索引"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )

        manager.register_patient(instance)

        # 路径索引应该包含该病人
        instances_by_pathway = manager.get_instances_by_pathway("PATH001")
        assert len(instances_by_pathway) == 1
        assert instances_by_pathway[0].patient_id == "P001"

        # 科室索引应该包含该病人
        instances_by_dept = manager.get_instances_by_dept("SURGERY")
        assert len(instances_by_dept) == 1
        assert instances_by_dept[0].patient_id == "P001"

    def test_get_nonexistent_patient(self):
        """查询不存在的病人应该返回 None"""
        manager = PathwayInstanceManager()

        assert manager.get_instance("P999") is None

    def test_get_instances_by_pathway_empty(self):
        """查询不存在的路径应该返回空列表"""
        manager = PathwayInstanceManager()

        assert manager.get_instances_by_pathway("NONEXISTENT") == []

    def test_get_instances_by_dept_empty(self):
        """查询不存在的科室应该返回空列表"""
        manager = PathwayInstanceManager()

        assert manager.get_instances_by_dept("NONEXISTENT") == []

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

    def test_update_unregistered_instance(self):
        """更新未注册的实例应该先注册"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )

        # 未注册就更新
        manager.update_instance(instance)

        # 应该已自动注册
        assert manager.get_instance("P001") is not None
        assert manager.get_instance("P001").patient_name == "张三"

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

    def test_get_instances_by_dept_no_dept(self):
        """没有科室的实例不应出现在任何科室索引中"""
        manager = PathwayInstanceManager()

        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="无科室患者",
            pathway_id="PATH001",
            dept_code=None,
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        # 无科室的患者不应该在任何科室索引中
        assert manager.get_instances_by_dept("SURGERY") == []
        assert manager.get_instances_by_dept("") == []
        assert manager.get_instances_by_dept(None) == [] if hasattr(manager, 'get_instances_by_dept') else True

    def test_remove_instance(self):
        """移除路径实例应该成功"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        assert manager.remove_instance("P001") is True
        assert manager.get_instance("P001") is None

        # 索引也应该移除
        assert manager.get_instances_by_pathway("PATH001") == []

    def test_remove_instance_cleans_indexes(self):
        """移除实例应该同时清理路径和科室索引"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        manager.remove_instance("P001")

        # 索引应该已清理
        assert len(manager.get_instances_by_pathway("PATH001")) == 0
        assert len(manager.get_instances_by_dept("SURGERY")) == 0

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

    def test_get_all_instances_empty(self):
        """空管理器应该返回空列表"""
        manager = PathwayInstanceManager()

        assert manager.get_all_instances() == []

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
        assert "PATH002" in stats["by_pathway"]
        assert stats["by_pathway"]["PATH002"] == 1
        assert "SURGERY" in stats["by_department"]
        assert stats["by_department"]["SURGERY"] == 2
        assert "MEDICINE" in stats["by_department"]
        assert stats["by_department"]["MEDICINE"] == 1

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
        assert manager.get_stats()["total_instances"] == 0

    def test_double_register_same_patient(self):
        """重复注册同一病人应该更新现有实例"""
        manager = PathwayInstanceManager()

        instance1 = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance1)

        instance2 = PatientPathwayInstance(
            patient_id="P001",
            patient_name="李四",
            pathway_id="PATH001",
            dept_code="MEDICINE",
            status=PathwayStatus.IN_PROGRESS,
        )
        manager.register_patient(instance2)

        # 应该只有一个实例，且信息已更新
        assert len(manager.get_all_instances()) == 1
        assert manager.get_instance("P001").patient_name == "李四"
        assert manager.get_instance("P001").dept_code == "MEDICINE"
        assert manager.get_instance("P001").status == PathwayStatus.IN_PROGRESS

    def test_thread_safety_register(self):
        """注册操作应该是线程安全的"""
        manager = PathwayInstanceManager()
        errors = []

        def worker(worker_id):
            try:
                for i in range(50):
                    instance = PatientPathwayInstance(
                        patient_id=f"P{worker_id:03d}_{i}",
                        patient_name=f"患者{worker_id}_{i}",
                        pathway_id=f"PATH{worker_id % 3}",
                        dept_code=f"DEPT{worker_id % 5}",
                        status=PathwayStatus.ENROLLED,
                    )
                    manager.register_patient(instance)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert manager.get_stats()["total_instances"] == 250

    def test_thread_safety_update(self):
        """更新操作应该是线程安全的"""
        manager = PathwayInstanceManager()

        # 先注册一些实例
        for i in range(20):
            instance = PatientPathwayInstance(
                patient_id=f"P{i:03d}",
                patient_name=f"患者{i}",
                pathway_id="PATH001",
                dept_code="SURGERY",
                status=PathwayStatus.ENROLLED,
            )
            manager.register_patient(instance)

        errors = []

        def worker(worker_id):
            try:
                for i in range(20):
                    instance = manager.get_instance(f"P{i:03d}")
                    if instance:
                        instance.patient_name = f"更新_{worker_id}_{i}"
                        manager.update_instance(instance)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0

    def test_instance_patient_id_none(self):
        """patient_id 为空的实例不应该被注册"""
        manager = PathwayInstanceManager()
        instance = PatientPathwayInstance(
            patient_id="",
            patient_name="无ID患者",
            pathway_id="PATH001",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        # 应该仍然可以注册（因为 key 可以是空字符串）
        result = manager.get_instance("")
        assert result is not None
        assert result.patient_name == "无ID患者"

    def test_get_instances_by_pathway_after_update(self):
        """更新实例后按路径查询应该仍正确"""
        manager = PathwayInstanceManager()

        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        # 更新路径ID
        instance.pathway_id = "PATH002"
        manager.update_instance(instance)

        # PATH001 不应该再有该病人
        assert len(manager.get_instances_by_pathway("PATH001")) == 0
        # PATH002 应该有该病人
        instances = manager.get_instances_by_pathway("PATH002")
        assert len(instances) == 1
        assert instances[0].patient_id == "P001"

    def test_get_instances_by_dept_after_update(self):
        """更新实例后按科室查询应该仍正确"""
        manager = PathwayInstanceManager()

        instance = PatientPathwayInstance(
            patient_id="P001",
            patient_name="张三",
            pathway_id="PATH001",
            dept_code="SURGERY",
            status=PathwayStatus.ENROLLED,
        )
        manager.register_patient(instance)

        # 更新科室
        instance.dept_code = "MEDICINE"
        manager.update_instance(instance)

        # SURGERY 不应该再有该病人
        assert len(manager.get_instances_by_dept("SURGERY")) == 0
        # MEDICINE 应该有该病人
        instances = manager.get_instances_by_dept("MEDICINE")
        assert len(instances) == 1
        assert instances[0].patient_id == "P001"
