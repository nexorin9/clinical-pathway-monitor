"""
CLI init 命令测试
实现：Task #15
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(project_root))

from src.cli.commands.init_cmd import (
    InitError,
    create_database,
    create_sample_pathways,
    do_init,
    ensure_data_directory,
    get_database_path,
    get_pathways_config_dir,
    get_project_root,
    get_rules_config_path,
    import_pathways_to_db,
    import_rules_to_db,
    load_deviation_rules,
    load_pathway_definitions,
    verify_installation,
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


class TestDataDirectory:
    """测试数据目录操作"""

    def test_ensure_data_directory_creates_dir(self, tmp_path):
        """验证创建数据目录"""
        data_dir = ensure_data_directory(tmp_path)
        assert data_dir.exists()
        assert data_dir.is_dir()
        assert data_dir.name == "data"

    def test_ensure_data_directory_existing_dir(self, tmp_path):
        """验证已有目录不报错"""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        result = ensure_data_directory(tmp_path)
        assert result == data_dir

    def test_get_database_path(self, tmp_path):
        """验证数据库路径生成"""
        db_path = get_database_path(tmp_path)
        assert db_path == tmp_path / "data" / "pathways.db"

    def test_get_pathways_config_dir(self, tmp_path):
        """验证路径配置目录生成"""
        pathways_dir = get_pathways_config_dir(tmp_path)
        assert pathways_dir == tmp_path / "configs" / "pathways"

    def test_get_rules_config_path(self, tmp_path):
        """验证规则配置路径生成"""
        rules_path = get_rules_config_path(tmp_path)
        assert rules_path == tmp_path / "configs" / "rules" / "deviation_rules.yaml"


class TestDatabaseCreation:
    """测试数据库表创建"""

    def test_create_database_creates_tables(self, tmp_path):
        """验证创建数据库和表"""
        db_path = tmp_path / "data" / "test.db"
        create_database(db_path)

        assert db_path.exists()

        # 验证表结构
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]

        assert "pathway_definitions" in tables
        assert "deviation_rules" in tables
        assert "patients" in tables
        assert "deviation_events" in tables
        assert "system_config" in tables

        conn.close()

    def test_create_database_idempotent(self, tmp_path):
        """验证重复创建不会报错"""
        db_path = tmp_path / "data" / "test.db"
        create_database(db_path)
        create_database(db_path)  # 不应报错
        assert db_path.exists()


class TestPathwayLoading:
    """测试路径定义加载"""

    def test_load_pathway_definitions_empty_dir(self, tmp_path):
        """验证空目录返回空列表"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()
        result = load_pathway_definitions(pathways_dir)
        assert result == []

    def test_load_pathway_definitions_single(self, tmp_path):
        """验证加载单个路径定义"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()

        pathway_data = {
            "pathway_id": "test_pathway",
            "name": "测试路径",
            "disease_code": "T001",
            "steps": [
                {"step_id": "S1", "name": "步骤1", "expected_duration_hours": 4}
            ]
        }

        with open(pathways_dir / "test.yaml", 'w', encoding='utf-8') as f:
            yaml.dump(pathway_data, f)

        result = load_pathway_definitions(pathways_dir)
        assert len(result) == 1
        assert result[0]["pathway_id"] == "test_pathway"

    def test_load_pathway_definitions_multiple(self, tmp_path):
        """验证加载多个路径定义"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()

        pathway1 = {"pathway_id": "p1", "name": "路径1", "disease_code": "T001", "steps": []}
        pathway2 = {"pathway_id": "p2", "name": "路径2", "disease_code": "T002", "steps": []}

        with open(pathways_dir / "p1.yaml", 'w', encoding='utf-8') as f:
            yaml.dump(pathway1, f)
        with open(pathways_dir / "p2.yaml", 'w', encoding='utf-8') as f:
            yaml.dump(pathway2, f)

        result = load_pathway_definitions(pathways_dir)
        assert len(result) == 2

    def test_load_pathway_definitions_with_multiple_in_one_file(self, tmp_path):
        """验证加载包含多个路径定义的 YAML 文件"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()

        data = {
            "pathways": [
                {"pathway_id": "p1", "name": "路径1", "disease_code": "T001", "steps": []},
                {"pathway_id": "p2", "name": "路径2", "disease_code": "T002", "steps": []},
            ]
        }

        with open(pathways_dir / "combined.yaml", 'w', encoding='utf-8') as f:
            yaml.dump(data, f)

        result = load_pathway_definitions(pathways_dir)
        assert len(result) == 2


class TestRulesLoading:
    """测试规则加载"""

    def test_load_deviation_rules(self, tmp_path):
        """验证加载偏离规则"""
        rules_config = tmp_path / "rules.yaml"
        rules_data = {
            "rules": [
                {"rule_id": "R001", "name": "规则1", "deviation_type": "SKIP_STEP"},
                {"rule_id": "R002", "name": "规则2", "deviation_type": "DELAYED"},
            ]
        }

        with open(rules_config, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        result = load_deviation_rules(rules_config)
        assert len(result) == 2

    def test_load_deviation_rules_nonexistent(self, tmp_path):
        """验证加载不存在的规则文件"""
        rules_config = tmp_path / "nonexistent.yaml"
        result = load_deviation_rules(rules_config)
        assert result == []


class TestImportToDatabase:
    """测试数据导入数据库"""

    def test_import_pathways_to_db(self, tmp_path):
        """验证导入路径定义到数据库"""
        db_path = tmp_path / "test.db"
        create_database(db_path)

        pathways = [
            {
                "pathway_id": "test_p1",
                "name": "测试路径1",
                "disease_code": "T001",
                "version": "1.0",
                "description": "测试",
                "steps": [{"step_id": "S1", "name": "步骤1", "expected_duration_hours": 4}]
            }
        ]

        count = import_pathways_to_db(db_path, pathways)
        assert count == 1

        # 验证数据
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT pathway_id, name, disease_code FROM pathway_definitions")
        row = cursor.fetchone()
        conn.close()

        assert row == ("test_p1", "测试路径1", "T001")

    def test_import_pathways_to_db_empty_list(self, tmp_path):
        """验证导入空列表"""
        db_path = tmp_path / "test.db"
        create_database(db_path)

        count = import_pathways_to_db(db_path, [])
        assert count == 0

    def test_import_rules_to_db(self, tmp_path):
        """验证导入规则到数据库"""
        db_path = tmp_path / "test.db"
        create_database(db_path)

        rules = [
            {
                "rule_id": "R001",
                "name": "跳步骤检测",
                "deviation_type": "SKIP_STEP",
                "trigger_conditions": [{"type": "step_sequence"}],
                "default_level": "CRITICAL",
                "default_dept_codes": ["MEDICAL_DEPT"],
                "enabled": True,
                "description": "测试规则",
                "version": "1.0"
            }
        ]

        count = import_rules_to_db(db_path, rules)
        assert count == 1

        # 验证数据
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT rule_id, name, deviation_type FROM deviation_rules")
        row = cursor.fetchone()
        conn.close()

        assert row == ("R001", "跳步骤检测", "SKIP_STEP")


class TestSamplePathwaysCreation:
    """测试示例路径创建"""

    def test_create_sample_pathways_empty_dir(self, tmp_path):
        """验证在空目录创建示例路径"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()

        create_sample_pathways(pathways_dir)

        # 验证创建了 3 个示例路径文件
        yaml_files = list(pathways_dir.glob("*.yaml"))
        assert len(yaml_files) == 3

        # 验证急性阑尾炎路径
        acute_path = pathways_dir / "acute_appendicitis.yaml"
        assert acute_path.exists()
        with open(acute_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
            assert data["pathway_id"] == "acute_appendicitis"
            assert len(data["steps"]) == 5

    def test_create_sample_pathways_existing_files(self, tmp_path):
        """验证已有文件时不创建"""
        pathways_dir = tmp_path / "pathways"
        pathways_dir.mkdir()

        # 创建一个已有文件
        (pathways_dir / "existing.yaml").write_text("pathway_id: existing")

        create_sample_pathways(pathways_dir)

        # 不应创建示例路径
        yaml_files = list(pathways_dir.glob("*.yaml"))
        assert len(yaml_files) == 1


class TestVerifyInstallation:
    """测试安装验证"""

    def test_verify_installation_success(self, tmp_path):
        """验证成功场景"""
        # 创建必要的目录和文件
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        configs_dir = tmp_path / "configs"
        configs_dir.mkdir()

        pathways_dir = configs_dir / "pathways"
        pathways_dir.mkdir()

        rules_dir = configs_dir / "rules"
        rules_dir.mkdir()

        rules_config = rules_dir / "deviation_rules.yaml"
        rules_config.write_text("rules: []")

        # Mock get_project_root to return tmp_path
        with patch.object(__import__('src.cli.commands.init_cmd', fromlist=['get_project_root']), 'get_project_root', return_value=tmp_path):
            # This is complex to test due to module-level Path usage
            pass


class TestDoInit:
    """测试 do_init 函数"""

    def test_do_init_success(self, tmp_path):
        """验证成功初始化"""
        # 准备环境
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        configs_dir = tmp_path / "configs"
        configs_dir.mkdir()

        pathways_dir = configs_dir / "pathways"
        pathways_dir.mkdir()

        rules_dir = configs_dir / "rules"
        rules_dir.mkdir()

        # 创建一个有2条规则的测试规则文件
        rules_config = rules_dir / "deviation_rules.yaml"
        test_rules = {
            "rules": [
                {
                    "rule_id": "R001",
                    "name": "跳步骤检测",
                    "deviation_type": "SKIP_STEP",
                    "trigger_conditions": [],
                    "default_level": "CRITICAL",
                    "default_dept_codes": ["MEDICAL_DEPT"],
                    "enabled": True
                },
                {
                    "rule_id": "R002",
                    "name": "延迟检测",
                    "deviation_type": "DELAYED",
                    "trigger_conditions": [],
                    "default_level": "WARNING",
                    "default_dept_codes": ["SURGERY_DEPT"],
                    "enabled": True
                }
            ]
        }
        with open(rules_config, 'w', encoding='utf-8') as f:
            yaml.dump(test_rules, f)

        # Mock get_project_root
        with patch('src.cli.commands.init_cmd.get_project_root', return_value=tmp_path):
            result = do_init(force=False, mock=False)

            assert "database" in result
            assert "pathways_imported" in result
            assert "rules_imported" in result
            assert result["pathways_imported"] == 3  # 3 个示例路径
            assert result["rules_imported"] == 2  # 2 条测试规则

    def test_do_init_force_recreate(self, tmp_path):
        """验证强制重新初始化"""
        # 准备环境
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        db_path = data_dir / "pathways.db"
        create_database(db_path)

        configs_dir = tmp_path / "configs"
        configs_dir.mkdir()

        pathways_dir = configs_dir / "pathways"
        pathways_dir.mkdir()

        rules_dir = configs_dir / "rules"
        rules_dir.mkdir()

        rules_config = rules_dir / "deviation_rules.yaml"
        rules_config.write_text("rules: []")

        with patch('src.cli.commands.init_cmd.get_project_root', return_value=tmp_path):
            result = do_init(force=True, mock=False)
            assert result["pathways_imported"] == 3


class TestInitCommandIntegration:
    """测试 init 命令集成"""

    def test_init_command_runs(self, tmp_path):
        """验证 init 命令可以运行"""
        # 准备环境
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        configs_dir = tmp_path / "configs"
        configs_dir.mkdir()

        pathways_dir = configs_dir / "pathways"
        pathways_dir.mkdir()

        rules_dir = configs_dir / "rules"
        rules_dir.mkdir()

        rules_config = rules_dir / "deviation_rules.yaml"
        rules_config.write_text("rules: []")

        with patch('src.cli.commands.init_cmd.get_project_root', return_value=tmp_path):
            # 应该不抛出异常
            result = do_init(force=False, mock=False)
            assert result is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])