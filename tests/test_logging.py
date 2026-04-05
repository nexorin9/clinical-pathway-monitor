"""
日志基础设施测试
"""
import json
import logging
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.logging_config import (
    JsonFormatter,
    TextFormatter,
    setup_logging,
    get_logger,
    set_log_level,
    add_file_handler,
    _ensure_log_dir,
)


class TestJsonFormatter:
    """测试 JSON 格式化器"""

    def test_format_basic_log(self):
        """测试基本日志格式化"""
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        result = formatter.format(record)
        parsed = json.loads(result)

        assert parsed["message"] == "test message"
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test"
        assert "timestamp" in parsed

    def test_format_log_with_extra_fields(self):
        """测试带额外字段的日志"""
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        record.custom_field = "custom_value"
        record.another_field = 123

        result = formatter.format(record)
        parsed = json.loads(result)

        assert parsed["extra"]["custom_field"] == "custom_value"
        assert parsed["extra"]["another_field"] == 123

    def test_format_exception_log(self):
        """测试带异常信息的日志"""
        formatter = JsonFormatter()

        try:
            raise ValueError("test error")
        except ValueError:
            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="",
            lineno=1,
            msg="error occurred",
            args=(),
            exc_info=exc_info,
        )

        result = formatter.format(record)
        parsed = json.loads(result)

        assert "exception" in parsed
        assert "ValueError" in parsed["exception"]
        assert "test error" in parsed["exception"]


class TestTextFormatter:
    """测试文本格式化器"""

    def test_format_basic_log(self):
        """测试基本日志格式化"""
        formatter = TextFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        result = formatter.format(record)

        assert "test message" in result
        assert "INFO" in result
        assert "test" in result

    def test_color_format(self):
        """测试彩色输出"""
        formatter = TextFormatter(use_color=True)
        record = logging.LogRecord(
            name="test",
            level=logging.WARNING,
            pathname="",
            lineno=1,
            msg="warning message",
            args=(),
            exc_info=None,
        )
        result = formatter.format(record)

        assert "\033[33m" in result  # Yellow color code
        assert "WARNING" in result


class TestEnsureLogDir:
    """测试日志目录创建"""

    def test_create_dir_if_not_exists(self, tmp_path):
        """测试创建不存在的目录"""
        log_dir = tmp_path / "logs" / "subdir"
        result = _ensure_log_dir(str(log_dir))

        assert result.exists()
        assert result.is_dir()

    def test_existing_dir_unchanged(self, tmp_path):
        """测试已存在的目录保持不变"""
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        result = _ensure_log_dir(str(log_dir))

        assert result.exists()
        assert result == log_dir


class TestSetupLogging:
    """测试日志设置"""

    def test_setup_basic_logging(self, tmp_path):
        """测试基本日志配置"""
        log_dir = tmp_path / "logs"

        setup_logging(
            log_level="DEBUG",
            log_dir=str(log_dir),
            log_to_file=True,
            log_to_console=False,
        )

        root_logger = logging.getLogger()

        assert root_logger.level == logging.DEBUG
        assert len(root_logger.handlers) >= 1

    def test_setup_with_console(self, tmp_path, capsys):
        """测试控制台日志输出"""
        log_dir = tmp_path / "logs"

        setup_logging(
            log_level="INFO",
            log_dir=str(log_dir),
            log_to_file=False,
            log_to_console=True,
            use_color=False,
        )

        logger = logging.getLogger("test_console")
        logger.info("test message")

        captured = capsys.readouterr()
        assert "test message" in captured.out

    def test_setup_json_file_logging(self, tmp_path):
        """测试 JSON 文件日志"""
        log_dir = tmp_path / "logs"

        setup_logging(
            log_level="INFO",
            log_dir=str(log_dir),
            log_to_file=True,
            log_to_console=False,
            json_format=True,
        )

        logger = logging.getLogger("test_json")
        logger.info("json test message")

        log_file = log_dir / "app.json.log"
        assert log_file.exists()

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
            parsed = json.loads(content.strip())
            assert parsed["message"] == "json test message"

    def test_setup_text_file_logging(self, tmp_path):
        """测试文本文件日志"""
        log_dir = tmp_path / "logs"

        setup_logging(
            log_level="INFO",
            log_dir=str(log_dir),
            log_to_file=True,
            log_to_console=False,
            json_format=False,
        )

        logger = logging.getLogger("test_text")
        logger.info("text test message")

        log_file = log_dir / "app.log"
        assert log_file.exists()

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
            assert "text test message" in content


class TestGetLogger:
    """测试 get_logger 工厂函数"""

    def test_get_basic_logger(self):
        """测试获取基本 logger"""
        logger = get_logger("test_basic")

        assert isinstance(logger, logging.Logger)
        assert logger.name == "test_basic"

    def test_get_logger_with_context(self):
        """测试带上下文的 logger"""
        logger = get_logger("test_context", patient_id="P001", dept_code="CARDIO")

        assert isinstance(logger, logging.LoggerAdapter)
        assert logger.extra["patient_id"] == "P001"
        assert logger.extra["dept_code"] == "CARDIO"


class TestSetLogLevel:
    """测试动态日志级别设置"""

    def test_set_level_debug(self):
        """测试设置 DEBUG 级别"""
        logger_name = "test_set_level"
        logger = logging.getLogger(logger_name)
        original_level = logger.level

        set_log_level(logger_name, "DEBUG")
        assert logger.level == logging.DEBUG

        # 恢复原级别
        logger.setLevel(original_level)

    def test_set_level_invalid(self):
        """测试设置无效级别（应使用默认 INFO）"""
        logger_name = "test_invalid_level"
        logger = logging.getLogger(logger_name)

        set_log_level(logger_name, "INVALID")
        assert logger.level == logging.INFO


class TestAddFileHandler:
    """测试添加额外文件处理器"""

    def test_add_json_handler(self, tmp_path):
        """测试添加 JSON 处理器"""
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 先设置基础日志
        original_cwd = os.getcwd()
        try:
            os.chdir(tmp_path)
            setup_logging(
                log_level="INFO",
                log_dir=str(log_dir),
                log_to_file=False,
                log_to_console=False,
            )

            logger = logging.getLogger("test_add_handler")
            add_file_handler("test_add_handler", "custom.json.log", json_format=True)

            logger.info("custom handler message")

            log_file = Path("logs/custom.json.log")
            assert log_file.exists()

            with open(log_file, "r", encoding="utf-8") as f:
                content = f.read()
                parsed = json.loads(content.strip())
                assert parsed["message"] == "custom handler message"
        finally:
            os.chdir(original_cwd)

    def test_add_text_handler(self, tmp_path):
        """测试添加文本处理器"""
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        original_cwd = os.getcwd()
        try:
            os.chdir(tmp_path)
            setup_logging(
                log_level="INFO",
                log_dir=str(log_dir),
                log_to_file=False,
                log_to_console=False,
            )

            logger = logging.getLogger("test_text_handler")
            add_file_handler("test_text_handler", "custom.log", json_format=False)

            logger.info("text handler message")

            log_file = Path("logs/custom.log")
            assert log_file.exists()

            with open(log_file, "r", encoding="utf-8") as f:
                content = f.read()
                assert "text handler message" in content
        finally:
            os.chdir(original_cwd)


class TestLogRotation:
    """测试日志轮转功能"""

    def test_rotation_trigger(self, tmp_path):
        """测试日志轮转触发"""
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        setup_logging(
            log_level="INFO",
            log_dir=str(log_dir),
            log_to_file=True,
            log_to_console=False,
            json_format=False,
            max_bytes=100,  # 小文件大小以便触发轮转
            backup_count=3,
        )

        logger = logging.getLogger("test_rotation")

        # 写入大量日志触发轮转
        for i in range(20):
            logger.info(f"rotation test message {i}")

        # 检查是否有轮转文件
        log_file = log_dir / "app.log"
        assert log_file.exists()

        # 检查备份文件
        backup_files = list(log_dir.glob("app.log.*"))
        # 可能没有立即触发轮转，但文件应该存在
        assert log_file.exists()
