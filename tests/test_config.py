"""
配置加载模块单元测试
"""
import os
import pytest
import tempfile
from pathlib import Path

# 确保 src 目录在 Python 路径中
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import (
    AppConfig,
    ConfigValidationError,
    DatabaseConfig,
    load_config,
    _load_yaml_file,
    _load_yaml_directory,
    _apply_env_overrides,
    _validate_required_fields,
)


class TestDatabaseConfig:
    """数据库配置测试"""

    def test_default_values(self):
        """测试默认配置"""
        db_config = DatabaseConfig()
        assert db_config.host == "localhost"
        assert db_config.port == 3306
        assert db_config.user == "his_user"
        assert db_config.password == ""
        assert db_config.name == "his_database"
        assert db_config.type == "mysql"


class TestYAMLLoading:
    """YAML 加载测试"""

    def test_load_yaml_file(self, tmp_path):
        """测试加载单个 YAML 文件"""
        yaml_file = tmp_path / "test.yaml"
        yaml_content = """
database:
  host: test-db
  port: 5432
  user: testuser
  name: testdb
"""
        yaml_file.write_text(yaml_content, encoding="utf-8")

        data = _load_yaml_file(yaml_file)
        assert data["database"]["host"] == "test-db"
        assert data["database"]["port"] == 5432
        assert data["database"]["user"] == "testuser"
        assert data["database"]["name"] == "testdb"

    def test_load_yaml_file_not_found(self, tmp_path):
        """测试文件不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            _load_yaml_file(tmp_path / "nonexistent.yaml")

    def test_load_yaml_directory(self, tmp_path):
        """测试批量加载 YAML 目录"""
        # 创建多个 YAML 文件
        (tmp_path / "file1.yaml").write_text("name: pathway1\nversion: 1.0", encoding="utf-8")
        (tmp_path / "file2.yaml").write_text("name: pathway2\nversion: 2.0", encoding="utf-8")
        (tmp_path / "file3.txt").write_text("not a yaml", encoding="utf-8")

        results = _load_yaml_directory(tmp_path)
        assert len(results) == 2
        names = [r["name"] for r in results]
        assert "pathway1" in names
        assert "pathway2" in names

    def test_load_yaml_directory_not_found(self, tmp_path):
        """测试目录不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            _load_yaml_directory(tmp_path / "nonexistent_dir")


class TestEnvOverrides:
    """环境变量覆盖测试"""

    def test_env_override_database(self, monkeypatch, tmp_path):
        """测试数据库配置的环境变量覆盖"""
        # 创建临时 .env 文件
        env_file = tmp_path / ".env"
        env_file.write_text("""
HIS_DB_HOST=env-host
HIS_DB_PORT=5433
HIS_DB_USER=env-user
HIS_DB_PASSWORD=env-pass
HIS_DB_NAME=env-db
""", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))

        config = AppConfig()
        _apply_env_overrides(config)

        assert config.database.host == "env-host"
        assert config.database.port == 5433
        assert config.database.user == "env-user"
        assert config.database.password == "env-pass"
        assert config.database.name == "env-db"


class TestConfigValidation:
    """配置校验测试"""

    def test_validate_required_fields_missing_host(self):
        """测试缺少数据库主机时抛出异常"""
        config = AppConfig()
        config.database.host = ""

        with pytest.raises(ConfigValidationError) as exc_info:
            _validate_required_fields(config)

        assert "HIS_DB_HOST" in exc_info.value.missing_fields

    def test_validate_required_fields_missing_user(self):
        """测试缺少数据库用户时抛出异常"""
        config = AppConfig()
        config.database.user = ""

        with pytest.raises(ConfigValidationError) as exc_info:
            _validate_required_fields(config)

        assert "HIS_DB_USER" in exc_info.value.missing_fields

    def test_validate_required_fields_invalid_port(self):
        """测试无效端口范围时抛出异常"""
        config = AppConfig()
        config.database.port = 99999  # 无效端口

        with pytest.raises(ConfigValidationError) as exc_info:
            _validate_required_fields(config)

        assert any("HIS_DB_PORT" in field for field in exc_info.value.missing_fields)

    def test_validate_required_fields_valid(self):
        """测试有效配置时校验通过"""
        config = AppConfig()
        # 设置必需字段
        config.database.host = "localhost"
        config.database.user = "his_user"
        config.database.name = "his_db"

        # 不应抛出异常
        _validate_required_fields(config)


class TestLoadConfig:
    """load_config 主函数测试"""

    def test_load_config_with_defaults(self, monkeypatch, tmp_path):
        """测试使用默认配置"""
        # 隔离：确保不使用任何 .env 文件
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        # 清除所有可能影响配置的 HIS_ 环境变量
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        config = load_config(load_definitions=False)

        assert config.database.host == "localhost"
        assert config.database.port == 3306
        assert config.polling.interval_seconds == 30
        assert config.logging.level == "INFO"

    def test_load_config_cli_overrides(self, monkeypatch, tmp_path):
        """测试 CLI 参数覆盖"""
        # 隔离：确保不使用任何 .env 文件
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        config = load_config(
            load_definitions=False,
            db_host="cli-host",
            db_port=5432,
            db_user="cli-user",
            db_password="cli-pass",
            db_name="cli-db",
            poll_interval=60,
            log_level="DEBUG",
        )

        assert config.database.host == "cli-host"
        assert config.database.port == 5432
        assert config.database.user == "cli-user"
        assert config.database.password == "cli-pass"
        assert config.database.name == "cli-db"
        assert config.polling.interval_seconds == 60
        assert config.logging.level == "DEBUG"

    def test_load_config_yaml_override(self, monkeypatch, tmp_path):
        """测试 YAML 配置文件覆盖"""
        # 隔离环境变量
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        yaml_file = tmp_path / "config.yaml"
        yaml_content = """
database:
  host: yaml-host
  port: 3307
polling:
  interval_seconds: 45
logging:
  level: WARNING
"""
        yaml_file.write_text(yaml_content, encoding="utf-8")

        config = load_config(config_file=str(yaml_file), load_definitions=False)

        assert config.database.host == "yaml-host"
        assert config.database.port == 3307
        assert config.polling.interval_seconds == 45
        assert config.logging.level == "WARNING"

    def test_load_config_priority_order(self, monkeypatch, tmp_path):
        """测试配置优先级：CLI > .env > YAML > 默认值"""
        # 创建 .env 文件
        env_file = tmp_path / ".env"
        env_file.write_text("""
HIS_DB_HOST=env-host
HIS_DB_PORT=5432
""", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))

        # 创建 YAML 文件
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("""
database:
  host: yaml-host
""", encoding="utf-8")

        # CLI 参数覆盖所有
        config = load_config(
            config_file=str(yaml_file),
            load_definitions=False,
            db_host="cli-host",
        )

        # CLI 优先级最高
        assert config.database.host == "cli-host"
        # .env 覆盖 YAML
        assert config.database.port == 5432

    def test_load_config_missing_required_field(self, monkeypatch, tmp_path):
        """测试缺失必需字段时抛出 ConfigValidationError"""
        # 隔离：创建空 .env 文件并清除相关环境变量
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        # 手动清空必需字段后应该抛出异常
        config = AppConfig()
        config.database.host = ""
        config.database.user = ""
        config.database.name = ""

        with pytest.raises(ConfigValidationError) as exc_info:
            _validate_required_fields(config)

        assert "HIS_DB_HOST" in exc_info.value.missing_fields
        assert "HIS_DB_USER" in exc_info.value.missing_fields
        assert "HIS_DB_NAME" in exc_info.value.missing_fields

    def test_load_config_api_port_override(self, monkeypatch, tmp_path):
        """测试 API 端口 CLI 覆盖"""
        # 隔离环境变量
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        config = load_config(
            load_definitions=False,
            api_port=9000,
        )
        assert config.api.port == 9000

    def test_load_config_alert_settings(self, monkeypatch, tmp_path):
        """测试预警配置"""
        # 隔离环境变量
        env_file = tmp_path / ".env"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ENV_FILE", str(env_file))
        for key in ["HIS_DB_HOST", "HIS_DB_PORT", "HIS_DB_USER", "HIS_DB_PASSWORD", "HIS_DB_NAME"]:
            monkeypatch.delenv(key, raising=False)

        config = load_config(
            load_definitions=False,
            alert_webhook="https://example.com/webhook",
            alert_enabled=True,
        )
        assert config.alert.webhook_url == "https://example.com/webhook"
        assert config.alert.enabled is True


class TestConfigValidationError:
    """ConfigValidationError 异常测试"""

    def test_error_message_format(self):
        """测试异常消息格式"""
        error = ConfigValidationError(
            missing_fields=["FIELD1", "FIELD2"],
            message="测试错误"
        )
        assert "测试错误" in str(error)
        assert "FIELD1" in str(error)
        assert "FIELD2" in str(error)
        assert error.missing_fields == ["FIELD1", "FIELD2"]

    def test_error_message_empty_fields(self):
        """测试空字段列表"""
        error = ConfigValidationError(missing_fields=[])
        assert "缺失必需字段" in str(error)
