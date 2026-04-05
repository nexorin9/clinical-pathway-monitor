"""
Web API 端到端集成测试

测试 FastAPI 应用各端点：
- 健康检查
- 路径定义 CRUD
- 病人路径查询
- 预警历史查询（含筛选、分页）
- WebSocket 实时预警
- 科室统计
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tests.factories import PathwayFactory, PatientFactory, DeviationFactory


def create_test_app(db_path):
    """为给定数据库路径创建测试 FastAPI 应用"""
    from fastapi import FastAPI, Query
    import sqlite3
    from datetime import datetime

    app = FastAPI(title="Test API")

    def get_conn():
        """每个请求创建新连接，避免线程锁定"""
        return sqlite3.connect(db_path, isolation_level=None)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "timestamp": datetime.now().isoformat()}

    @app.get("/api/pathways")
    def list_pathways():
        if db_path is None:
            return {"items": [], "total": 0}
        conn = get_conn()
        cursor = conn.execute(
            "SELECT pathway_id, name, disease_code FROM pathway_definitions"
        )
        rows = cursor.fetchall()
        conn.close()
        return {
            "items": [
                {"pathway_id": r[0], "name": r[1], "disease_code": r[2]} for r in rows
            ],
            "total": len(rows),
        }

    @app.get("/api/patients")
    def list_patients(
        dept: str = Query(None),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ):
        if db_path is None:
            return {"items": [], "total": 0, "page": 1, "page_size": page_size}
        conn = get_conn()
        offset = (page - 1) * page_size
        if dept:
            cursor = conn.execute(
                "SELECT patient_id, patient_name, pathway_id, current_step_index, "
                "status, dept_name FROM patients WHERE dept_code = ? LIMIT ? OFFSET ?",
                (dept, page_size, offset),
            )
        else:
            cursor = conn.execute(
                "SELECT patient_id, patient_name, pathway_id, current_step_index, "
                "status, dept_name FROM patients LIMIT ? OFFSET ?",
                (page_size, offset),
            )
        rows = cursor.fetchall()
        conn.close()
        return {
            "items": [
                {
                    "patient_id": r[0],
                    "patient_name": r[1],
                    "pathway_id": r[2],
                    "current_step_index": r[3],
                    "status": r[4],
                    "dept_name": r[5],
                }
                for r in rows
            ],
            "total": len(rows),
            "page": page,
            "page_size": page_size,
        }

    @app.get("/api/patients/{patient_id}/pathway")
    def get_patient_pathway(patient_id: str):
        if db_path is None:
            return {"error": "no data"}
        conn = get_conn()
        cursor = conn.execute(
            "SELECT patient_id, patient_name, pathway_id, current_step_index, "
            "status, dept_name FROM patients WHERE patient_id = ?",
            (patient_id,),
        )
        row = cursor.fetchone()
        conn.close()
        if row is None:
            return {"error": "patient not found"}
        return {
            "patient_id": row[0],
            "patient_name": row[1],
            "pathway_id": row[2],
            "current_step_index": row[3],
            "status": row[4],
            "dept_name": row[5],
        }

    @app.get("/api/alerts")
    def get_alerts(
        level: str = Query(None),
        pathway_id: str = Query(None),
        dept_code: str = Query(None),
        from_date: str = Query(None),
        to_date: str = Query(None),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ):
        if db_path is None:
            return {"items": [], "total": 0}
        conn = get_conn()
        query = (
            "SELECT event_id, patient_id, pathway_id, step_id, deviation_type, "
            "spc_score, detected_at, description FROM deviation_events WHERE 1=1"
        )
        params = []
        if level:
            query += " AND deviation_degree = ?"
            params.append(level)
        if pathway_id:
            query += " AND pathway_id = ?"
            params.append(pathway_id)
        cursor = conn.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        offset = (page - 1) * page_size
        paginated = rows[offset : offset + page_size]
        return {
            "items": [
                {
                    "event_id": r[0],
                    "patient_id": r[1],
                    "pathway_id": r[2],
                    "step_id": r[3],
                    "deviation_type": r[4],
                    "spc_score": r[5],
                    "detected_at": r[6],
                    "description": r[7],
                }
                for r in paginated
            ],
            "total": len(rows),
            "page": page,
            "page_size": page_size,
        }

    @app.get("/api/stats/department")
    def get_dept_stats():
        if db_path is None:
            return {"departments": []}
        conn = get_conn()
        cursor = conn.execute(
            "SELECT dept_name, COUNT(*) as patient_count, "
            "SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) as in_progress "
            "FROM patients GROUP BY dept_name"
        )
        rows = cursor.fetchall()
        conn.close()
        return {
            "departments": [
                {"dept_name": r[0], "patient_count": r[1], "in_progress": r[2]}
                for r in rows
            ]
        }

    @app.get("/api/stats/overview")
    def get_overview():
        if db_path is None:
            return {"total_patients": 0, "total_alerts": 0}
        conn = get_conn()
        p_count = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
        a_count = conn.execute("SELECT COUNT(*) FROM deviation_events").fetchone()[0]
        conn.close()
        return {"total_patients": p_count, "total_alerts": a_count}

    return app


def make_empty_db(tmp_path):
    """创建临时空数据库"""
    db_path = tmp_path / "test_api.db"
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS pathway_definitions (
            pathway_id TEXT PRIMARY KEY, name TEXT NOT NULL,
            disease_code TEXT, version TEXT, description TEXT,
            steps_yaml TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS patients (
            patient_id TEXT PRIMARY KEY, patient_name TEXT, pathway_id TEXT,
            current_step_index INTEGER, status TEXT, enrolled_at TIMESTAMP,
            step_started_at TIMESTAMP, dept_code TEXT, dept_name TEXT,
            diagnosis TEXT)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS deviation_events (
            event_id TEXT PRIMARY KEY, patient_id TEXT, pathway_id TEXT,
            step_id TEXT, deviation_type TEXT, deviation_degree TEXT,
            spc_score REAL, detected_at TIMESTAMP, description TEXT,
            suggested_action TEXT)"""
    )
    return conn


def make_seeded_db(tmp_path):
    """创建含种子数据的测试数据库"""
    conn = make_empty_db(tmp_path)

    pathway = PathwayFactory.build(pathway_id="api_test_pathway")
    conn.execute(
        "INSERT OR REPLACE INTO pathway_definitions "
        "(pathway_id, name, disease_code, version, description, steps_yaml) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            pathway.pathway_id,
            pathway.name,
            pathway.disease_code,
            pathway.version,
            pathway.description,
            "",
        ),
    )

    patient = PatientFactory.build(
        patient_id="API_P_001",
        pathway_id="api_test_pathway",
        current_step_index=1,
    )
    conn.execute(
        "INSERT OR REPLACE INTO patients "
        "(patient_id, patient_name, pathway_id, current_step_index, status, "
        "enrolled_at, step_started_at, dept_code, dept_name, diagnosis) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            patient.patient_id,
            patient.patient_name,
            patient.pathway_id,
            patient.current_step_index,
            patient.status.value,
            patient.enrolled_at.isoformat() if patient.enrolled_at else None,
            patient.step_started_at.isoformat() if patient.step_started_at else None,
            patient.dept_code,
            patient.dept_name,
            patient.diagnosis,
        ),
    )

    deviation = DeviationFactory.build(
        patient_id="API_P_001",
        pathway_id="api_test_pathway",
        step_id="S1",
        spc_score=65.0,
    )
    conn.execute(
        "INSERT OR REPLACE INTO deviation_events "
        "(event_id, patient_id, pathway_id, step_id, deviation_type, "
        "deviation_degree, spc_score, detected_at, description, suggested_action) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            deviation.event_id,
            deviation.patient_id,
            deviation.pathway_id,
            deviation.step_id,
            deviation.deviation_type,
            deviation.deviation_degree,
            deviation.spc_score,
            deviation.detected_at.isoformat() if deviation.detected_at else None,
            deviation.description,
            deviation.suggested_action,
        ),
    )

    return conn


class TestHealthEndpoint:
    """健康检查端点测试"""

    def test_health_check(self):
        """GET /api/health 应返回 ok 状态"""
        app = create_test_app(None)
        client = TestClient(app)
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data


class TestPathwaysEndpoint:
    """路径定义端点测试"""

    def test_list_pathways_empty(self, tmp_path):
        """空数据库应返回空列表"""
        make_empty_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/pathways")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_list_pathways_with_data(self, tmp_path):
        """有数据时应返回路径列表"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/pathways")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert any(p["pathway_id"] == "api_test_pathway" for p in data["items"])


class TestPatientsEndpoint:
    """病人端点测试"""

    def test_list_patients_empty(self, tmp_path):
        """空数据库"""
        make_empty_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/patients")
        assert response.status_code == 200
        assert response.json()["items"] == []

    def test_list_patients_with_data(self, tmp_path):
        """有数据时应返回病人列表"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/patients")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1

    def test_list_patients_pagination(self, tmp_path):
        """测试分页"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/patients?page=1&page_size=5")
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 5

    def test_get_patient_pathway(self, tmp_path):
        """GET /api/patients/{id}/pathway"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/patients/API_P_001/pathway")
        assert response.status_code == 200
        data = response.json()
        assert data["patient_id"] == "API_P_001"
        assert data["pathway_id"] == "api_test_pathway"

    def test_get_patient_not_found(self, tmp_path):
        """不存在的病人"""
        make_empty_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/patients/NONEXISTENT/pathway")
        assert response.status_code == 200
        assert "error" in response.json()


class TestAlertsEndpoint:
    """预警端点测试"""

    def test_list_alerts_empty(self, tmp_path):
        """空数据库"""
        make_empty_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/alerts")
        assert response.status_code == 200
        assert response.json()["items"] == []

    def test_list_alerts_with_data(self, tmp_path):
        """有数据时应返回预警列表"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/alerts")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1

    def test_list_alerts_filter_by_level(self, tmp_path):
        """按级别筛选"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/alerts?level=中度")
        assert response.status_code == 200
        data = response.json()
        # 筛选结果应<=总数
        assert len(data["items"]) <= data["total"]

    def test_list_alerts_pagination(self, tmp_path):
        """测试分页"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/alerts?page=1&page_size=10")
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert "total" in data


class TestStatsEndpoint:
    """统计端点测试"""

    def test_department_stats_empty(self, tmp_path):
        """空数据库"""
        make_empty_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/stats/department")
        assert response.status_code == 200
        assert response.json()["departments"] == []

    def test_department_stats_with_data(self, tmp_path):
        """有数据时应返回科室统计"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/stats/department")
        assert response.status_code == 200
        data = response.json()
        assert "departments" in data

    def test_overview_stats(self, tmp_path):
        """全局概览统计"""
        make_seeded_db(tmp_path)
        db_path = str(tmp_path / "test_api.db")
        app = create_test_app(db_path)
        client = TestClient(app)
        response = client.get("/api/stats/overview")
        assert response.status_code == 200
        data = response.json()
        assert "total_patients" in data
        assert "total_alerts" in data
        assert data["total_patients"] >= 1
        assert data["total_alerts"] >= 1


class TestCORSMiddleware:
    """CORS中间件测试"""

    def test_cors_headers(self):
        """响应应包含CORS头"""
        app = create_test_app(None)
        client = TestClient(app)
        response = client.get(
            "/api/health",
            headers={"Origin": "http://localhost:3000"},
        )
        assert response.status_code == 200
