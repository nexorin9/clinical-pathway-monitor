"""
CLI query 命令测试
实现：Task #17
"""
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(project_root))

from src.cli.commands.query_cmd import (
    do_list_patients,
    do_query_patient,
    get_database_path,
    get_project_root,
    list_patients_from_db,
    print_pathway_status,
    query_patient_from_db,
)


class TestGetProjectRoot:
    """测试项目根目录获取"""

    def test_get_project_root_returns_path(self):
        """验证返回的是有效路径对象"""
        result = get_project_root()
        assert isinstance(result, Path)

    def test_get_project_root_has_src(self):
        """验证项目根目录包含 src 目录"""
        result = get_project_root()
        assert (result / "src").exists()


class TestGetDatabasePath:
    """测试数据库路径获取"""

    def test_get_database_path(self, tmp_path):
        """验证数据库路径生成"""
        db_path = get_database_path(tmp_path)
        assert db_path == tmp_path / "data" / "pathways.db"


class TestQueryPatientFromDb:
    """测试从数据库查询指定病人"""

    def test_query_patient_not_found(self, tmp_path):
        """验证查询不存在的病人返回 None"""
        db_path = tmp_path / "data" / "test.db"
        db_path.parent.mkdir()

        # 创建完整数据库结构
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP,
                instance_json TEXT
            )
        """)
        conn.close()

        result = query_patient_from_db(db_path, "NONEXISTENT")
        assert result is None

    def test_query_patient_found(self, tmp_path):
        """验证查询存在的病人"""
        db_path = tmp_path / "data" / "test.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 创建表
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP,
                instance_json TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT,
                disease_code TEXT,
                version TEXT,
                description TEXT,
                steps_json TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT,
                pathway_id TEXT,
                step_id TEXT,
                deviation_type TEXT,
                deviation_degree TEXT,
                spc_score REAL,
                detected_at TIMESTAMP,
                description TEXT,
                suggested_action TEXT,
                alert_level TEXT
            )
        """)

        # 插入测试数据
        cursor.execute("""
            INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "P001", "张三", "acute_appendicitis", 1, "in_progress",
            "SURGERY", "外科", "急性阑尾炎",
            datetime.now().isoformat(),
            datetime.now().isoformat(),
            None
        ))

        cursor.execute("""
            INSERT INTO pathway_definitions VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "acute_appendicitis",
            "急性阑尾炎临床路径",
            "K35.9",
            "1.0",
            "腹腔镜手术治疗",
            json.dumps([
                {"step_id": "S1", "name": "入院诊断"},
                {"step_id": "S2", "name": "抗感染治疗"},
            ], ensure_ascii=False)
        ))

        # 插入偏离事件
        cursor.execute("""
            INSERT INTO deviation_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "DEV001",
            "P001",
            "acute_appendicitis",
            "S1",
            "DELAYED",
            "轻度",
            45.5,
            datetime.now().isoformat(),
            "步骤执行延迟",
            "加快处理",
            "WARNING"
        ))

        conn.commit()
        conn.close()

        result = query_patient_from_db(db_path, "P001")

        assert result is not None
        assert result["patient_id"] == "P001"
        assert result["patient_name"] == "张三"
        assert result["pathway_id"] == "acute_appendicitis"
        assert result["status"] == "in_progress"
        assert result["dept_name"] == "外科"

        # 验证路径定义被加载
        assert result["pathway_definition"] is not None
        assert result["pathway_definition"]["name"] == "急性阑尾炎临床路径"

        # 验证偏离事件被加载
        assert len(result["deviation_events"]) == 1
        assert result["deviation_events"][0]["deviation_type"] == "DELAYED"
        assert result["deviation_events"][0]["spc_score"] == 45.5

    def test_query_patient_no_database(self, tmp_path):
        """验证数据库不存在返回 None"""
        db_path = tmp_path / "nonexistent.db"
        result = query_patient_from_db(db_path, "P001")
        assert result is None


class TestListPatientsFromDb:
    """测试从数据库列出病人"""

    def test_list_patients_empty(self, tmp_path):
        """验证空数据库返回空列表"""
        db_path = tmp_path / "data" / "test.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        # 创建完整表结构
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT
            )
        """)
        conn.close()

        result = list_patients_from_db(db_path)
        assert result == []

    def test_list_patients_with_data(self, tmp_path):
        """验证列出病人"""
        db_path = tmp_path / "data" / "test.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 创建表
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT
            )
        """)

        # 插入测试数据，使用不同时间戳确保排序确定性
        now = datetime.now()
        for i in range(3):
            # 每个病人间隔1秒
            enrolled_time = now - timedelta(seconds=3-i)
            cursor.execute("""
                INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                f"P00{i+1}",
                f"病人{i+1}",
                "acute_appendicitis",
                0,
                "in_progress",
                "SURGERY",
                "外科",
                "急性阑尾炎",
                enrolled_time.isoformat(),
                enrolled_time.isoformat()
            ))

        # 插入偏离事件
        cursor.execute("INSERT INTO deviation_events VALUES (?, ?)", ("DEV001", "P001"))
        cursor.execute("INSERT INTO deviation_events VALUES (?, ?)", ("DEV002", "P001"))

        # 插入路径定义
        cursor.execute("INSERT INTO pathway_definitions VALUES (?, ?)",
                       ("acute_appendicitis", "急性阑尾炎临床路径"))

        conn.commit()
        conn.close()

        result = list_patients_from_db(db_path)

        assert len(result) == 3
        assert result[0]["patient_id"] == "P003"  # 最新入组的在前
        assert result[0]["pathway_name"] == "急性阑尾炎临床路径"
        assert result[0]["deviation_count"] == 0  # P003 没有偏离事件

        # P001 有2条偏离事件
        p001 = next(p for p in result if p["patient_id"] == "P001")
        assert p001["deviation_count"] == 2

    def test_list_patients_filter_by_dept(self, tmp_path):
        """验证按科室筛选"""
        db_path = tmp_path / "data" / "test.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT
            )
        """)

        now = datetime.now()
        cursor.execute("""
            INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, ("P001", "病人1", "acute_appendicitis", 0, "in_progress",
              "SURGERY", "外科", "急性阑尾炎", now.isoformat(), now.isoformat()))
        cursor.execute("""
            INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, ("P002", "病人2", "natural_delivery", 0, "in_progress",
              "OBGY", "妇产科", "顺产", now.isoformat(), now.isoformat()))

        conn.commit()
        conn.close()

        # 按科室代码筛选
        result = list_patients_from_db(db_path, "SURGERY")
        assert len(result) == 1
        assert result[0]["patient_id"] == "P001"

        # 按科室名称筛选
        result = list_patients_from_db(db_path, "妇产科")
        assert len(result) == 1
        assert result[0]["patient_id"] == "P002"

    def test_list_patients_no_database(self, tmp_path):
        """验证数据库不存在返回空列表"""
        db_path = tmp_path / "nonexistent.db"
        result = list_patients_from_db(db_path)
        assert result == []


class TestDoQueryPatient:
    """测试 do_query_patient 函数"""

    def test_do_query_patient_not_found(self, tmp_path):
        """验证查询不存在的病人"""
        # Mock get_project_root to use tmp_path
        with patch('src.cli.commands.query_cmd.get_project_root', return_value=tmp_path):
            result = do_query_patient("NONEXISTENT")
            assert result is False

    def test_do_query_patient_found(self, tmp_path):
        """验证查询存在的病人"""
        # 创建测试数据库
        db_path = tmp_path / "data" / "pathways.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP,
                instance_json TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT,
                disease_code TEXT,
                version TEXT,
                description TEXT,
                steps_json TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT,
                pathway_id TEXT,
                step_id TEXT,
                deviation_type TEXT,
                deviation_degree TEXT,
                spc_score REAL,
                detected_at TIMESTAMP,
                description TEXT,
                suggested_action TEXT,
                alert_level TEXT
            )
        """)

        cursor.execute("""
            INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "P001", "张三", "acute_appendicitis", 1, "in_progress",
            "SURGERY", "外科", "急性阑尾炎",
            datetime.now().isoformat(),
            datetime.now().isoformat(),
            None
        ))
        cursor.execute("""
            INSERT INTO pathway_definitions VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "acute_appendicitis",
            "急性阑尾炎临床路径",
            "K35.9",
            "1.0",
            "腹腔镜手术治疗",
            json.dumps([
                {"step_id": "S1", "name": "入院诊断"},
                {"step_id": "S2", "name": "抗感染治疗"},
            ], ensure_ascii=False)
        ))

        conn.commit()
        conn.close()

        with patch('src.cli.commands.query_cmd.get_project_root', return_value=tmp_path):
            result = do_query_patient("P001")
            assert result is True


class TestDoListPatients:
    """测试 do_list_patients 函数"""

    def test_do_list_patients_empty(self, tmp_path):
        """验证列出空病人列表"""
        db_path = tmp_path / "data" / "pathways.db"
        db_path.parent.mkdir()

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        # 创建完整表结构
        cursor.execute("""
            CREATE TABLE patients (
                patient_id TEXT PRIMARY KEY,
                patient_name TEXT,
                pathway_id TEXT,
                current_step_index INTEGER DEFAULT 0,
                status TEXT,
                dept_code TEXT,
                dept_name TEXT,
                diagnosis TEXT,
                enrolled_at TIMESTAMP,
                step_started_at TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE deviation_events (
                event_id TEXT PRIMARY KEY,
                patient_id TEXT
            )
        """)
        conn.close()

        with patch('src.cli.commands.query_cmd.get_project_root', return_value=tmp_path):
            result = do_list_patients()
            assert result is True  # 成功执行，即使没有数据


if __name__ == "__main__":
    pytest.main([__file__, "-v"])