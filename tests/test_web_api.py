"""
Web API 测试
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# 设置项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestHealthAPI:
    """健康检查 API 测试"""

    def test_health_check(self, client):
        """测试健康检查接口"""
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "database" in data
        assert "version" in data

    def test_liveness_check(self, client):
        """测试存活检查接口"""
        response = client.get("/api/health/live")
        assert response.status_code == 200
        assert response.json()["alive"] is True

    def test_readiness_check_not_initialized(self, client, tmp_db_path):
        """测试就绪检查（数据库未初始化）"""
        response = client.get("/api/health/ready")
        # 如果数据库不存在，返回 not ready
        assert response.status_code == 200


class TestPathwaysAPI:
    """路径定义 API 测试"""

    def test_list_pathways_empty(self, client):
        """测试获取空路径列表"""
        response = client.get("/api/pathways")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_get_pathway_not_found(self, client):
        """测试获取不存在的路径"""
        response = client.get("/api/pathways/nonexistent")
        assert response.status_code == 404

    def test_create_pathway(self, client):
        """测试创建路径定义"""
        pathway_data = {
            "pathway_id": "test_pathway_1",
            "name": "测试路径",
            "disease_code": "T001",
            "version": "1.0",
            "description": "测试用路径定义",
            "steps": [
                {
                    "step_id": "S1",
                    "name": "步骤1",
                    "expected_duration_hours": 4,
                    "required_actions": ["操作1"],
                    "max_delay_hours": 6,
                }
            ],
        }
        response = client.post("/api/pathways", json=pathway_data)
        assert response.status_code == 200
        assert response.json()["pathway_id"] == "test_pathway_1"

    def test_create_pathway_without_id(self, client):
        """测试创建路径定义（无 pathway_id）"""
        pathway_data = {
            "name": "测试路径",
            "steps": [],
        }
        response = client.post("/api/pathways", json=pathway_data)
        assert response.status_code == 400

    def test_get_pathway_after_create(self, client):
        """测试获取创建后的路径"""
        # 先创建
        pathway_data = {
            "pathway_id": "test_get_pathway",
            "name": "测试获取路径",
            "disease_code": "T002",
            "steps": [
                {
                    "step_id": "S1",
                    "name": "步骤1",
                    "expected_duration_hours": 2,
                }
            ],
        }
        client.post("/api/pathways", json=pathway_data)

        # 再获取
        response = client.get("/api/pathways/test_get_pathway")
        assert response.status_code == 200
        data = response.json()
        assert data["pathway_id"] == "test_get_pathway"
        assert data["name"] == "测试获取路径"
        assert len(data["steps"]) == 1

    def test_delete_pathway(self, client):
        """测试删除路径定义"""
        # 先创建
        pathway_data = {
            "pathway_id": "test_delete_pathway",
            "name": "测试删除路径",
            "steps": [],
        }
        client.post("/api/pathways", json=pathway_data)

        # 删除
        response = client.delete("/api/pathways/test_delete_pathway")
        assert response.status_code == 200

        # 确认已删除
        response = client.get("/api/pathways/test_delete_pathway")
        assert response.status_code == 404


class TestPatientsAPI:
    """病人路径 API 测试"""

    def test_list_patients_empty(self, client):
        """测试获取空病人列表"""
        response = client.get("/api/patients")
        assert response.status_code == 200
        data = response.json()
        assert "patients" in data
        assert "total" in data

    def test_get_patient_not_found(self, client):
        """测试获取不存在的病人"""
        response = client.get("/api/patients/nonexistent/pathway")
        assert response.status_code == 404

    def test_list_patients_with_pagination(self, client):
        """测试病人列表分页"""
        response = client.get("/api/patients?limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert data["limit"] == 10
        assert data["offset"] == 0


class TestAlertsAPI:
    """预警管理 API 测试"""

    def test_list_alerts_empty(self, client):
        """测试获取空预警列表"""
        response = client.get("/api/alerts")
        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert "total" in data
        assert "page" in data

    def test_list_alerts_with_pagination(self, client):
        """测试预警列表分页"""
        response = client.get("/api/alerts?page=1&page_size=10")
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 10

    def test_list_alerts_filter_by_level(self, client):
        """测试按预警级别筛选"""
        response = client.get("/api/alerts?level=CRITICAL")
        assert response.status_code == 200

    def test_list_alerts_filter_by_date_range(self, client):
        """测试按日期范围筛选"""
        response = client.get("/api/alerts?from_date=2024-01-01&to_date=2024-12-31")
        assert response.status_code == 200

    def test_get_alerts_stats(self, client):
        """测试预警统计"""
        response = client.get("/api/alerts/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "by_level" in data
        assert "by_type" in data


class TestStatsAPI:
    """统计概览 API 测试"""

    def test_department_stats(self, client):
        """测试科室统计"""
        response = client.get("/api/stats/department")
        assert response.status_code == 200
        data = response.json()
        assert "total_departments" in data
        assert "departments" in data

    def test_overview_stats(self, client):
        """测试全局统计"""
        response = client.get("/api/stats/overview")
        assert response.status_code == 200
        data = response.json()
        assert "patients" in data
        assert "pathways" in data
        assert "alerts" in data

    def test_trends_stats(self, client):
        """测试趋势统计"""
        response = client.get("/api/stats/trends?days=7")
        assert response.status_code == 200
        data = response.json()
        assert "days" in data
        assert "trends" in data

    def test_trends_stats_invalid_days(self, client):
        """测试趋势统计（无效天数）"""
        response = client.get("/api/stats/trends?days=0")
        assert response.status_code == 422  # Validation error


class TestRootAPI:
    """根路径 API 测试"""

    def test_root(self, client):
        """测试 API 根路径"""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data


# =====================
# Pytest Fixtures
# =====================


@pytest.fixture
def tmp_db_path(monkeypatch):
    """创建临时数据库用于测试"""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "test_pathways.db"

        # 创建表结构
        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE pathway_definitions (
                pathway_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                disease_code TEXT,
                version TEXT DEFAULT '1.0',
                description TEXT,
                steps_json TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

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
                instance_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
                alert_level TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()
        conn.close()

        # 修改数据库路径
        import web_api.database
        monkeypatch.setattr(web_api.database, "DB_PATH", tmp_db)

        yield tmp_db


@pytest.fixture
def client(tmp_db_path):
    """创建 FastAPI 测试客户端"""
    # 添加项目根目录到 sys.path
    import sys
    sys.path.insert(0, str(PROJECT_ROOT))

    from web_api.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client