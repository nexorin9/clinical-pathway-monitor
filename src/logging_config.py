"""
日志基础设施模块
支持 JSON 格式日志 + 标准文本双输出，多级别日志，按日期轮转
"""
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from logging.handlers import RotatingFileHandler


class JsonFormatter(logging.Formatter):
    """JSON 格式化器：将日志记录转换为 JSON 格式"""

    def __init__(self, include_extra: bool = True):
        super().__init__()
        self.include_extra = include_extra

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # 添加异常信息
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # 添加额外字段
        if self.include_extra and record.__dict__:
            extra_fields = {
                k: v for k, v in record.__dict__.items()
                if k not in (
                    "name", "msg", "args", "created", "filename", "funcName",
                    "levelname", "levelno", "lineno", "module", "msecs",
                    "message", "pathname", "process", "processName",
                    "relativeCreated", "stack_info", "exc_info", "exc_text",
                    "thread", "threadName", "taskName", "message", "asctime"
                )
            }
            if extra_fields:
                log_data["extra"] = extra_fields

        return json.dumps(log_data, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """标准文本格式化器"""

    def __init__(self, use_color: bool = False):
        super().__init__(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        self.use_color = use_color

    # ANSI color codes
    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[35m",  # Magenta
        "RESET": "\033[0m",
    }

    def format(self, record: logging.LogRecord) -> str:
        if self.use_color and record.levelname in self.COLORS:
            color = self.COLORS[record.levelname]
            reset = self.COLORS["RESET"]
            record.levelname = f"{color}{record.levelname}{reset}"
        return super().format(record)


def _ensure_log_dir(log_dir: str) -> Path:
    """确保日志目录存在"""
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    return log_path


def setup_logging(
    log_level: str = "INFO",
    log_dir: str = "logs",
    log_to_file: bool = True,
    log_to_console: bool = True,
    json_format: bool = True,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 7,
    use_color: bool = False,
) -> None:
    """
    配置日志系统

    Args:
        log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR)
        log_dir: 日志文件目录
        log_to_file: 是否输出到文件
        log_to_console: 是否输出到控制台
        json_format: 文件日志是否使用 JSON 格式
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的日志文件数量
        use_color: 控制台是否使用彩色输出
    """
    # 获取根 logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # 清除已有的处理器
    root_logger.handlers.clear()

    # 添加处理器
    if log_to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        if json_format:
            console_formatter = TextFormatter(use_color=use_color)
        else:
            console_formatter = TextFormatter(use_color=use_color)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    if log_to_file:
        log_path = _ensure_log_dir(log_dir)

        # JSON 文件处理器
        json_file_handler = RotatingFileHandler(
            filename=log_path / "app.json.log",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        json_file_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        json_file_handler.setFormatter(JsonFormatter(include_extra=True))
        root_logger.addHandler(json_file_handler)

        # 文本文件处理器
        text_file_handler = RotatingFileHandler(
            filename=log_path / "app.log",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        text_file_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        text_file_handler.setFormatter(TextFormatter())
        root_logger.addHandler(text_file_handler)


def get_logger(name: str, **kwargs) -> logging.Logger:
    """
    工厂函数：获取带上下文信息的 logger

    Args:
        name: logger 名称，通常使用 __name__
        **kwargs: 额外的上下文字段，会添加到每条日志中

    Returns:
        logging.Logger 实例
    """
    logger = logging.getLogger(name)

    # 如果有关联的上下文字段，通过 adapter 添加
    if kwargs:
        contextual_info = kwargs

        class ContextAdapter(logging.LoggerAdapter):
            def process(self, msg, kwargs):
                extra = kwargs.get("extra", {})
                extra.update(self.extra)
                kwargs["extra"] = extra
                return msg, kwargs

        adapter = ContextAdapter(logger, contextual_info)
        return adapter

    return logger


def set_log_level(logger_name: str, level: str) -> None:
    """
    动态设置指定 logger 的日志级别

    Args:
        logger_name: logger 名称
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR)
    """
    logger = logging.getLogger(logger_name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))


def add_file_handler(
    logger_name: str,
    filename: str,
    level: str = "INFO",
    json_format: bool = True,
    max_bytes: int = 10 * 1024 * 1024,
    backup_count: int = 7,
) -> None:
    """
    为指定 logger 添加额外的文件处理器

    Args:
        logger_name: logger 名称
        filename: 日志文件名（不含路径）
        level: 日志级别
        json_format: 是否使用 JSON 格式
        max_bytes: 单个文件最大字节数
        backup_count: 保留文件数量
    """
    logger = logging.getLogger(logger_name)

    log_path = Path("logs")
    log_path.mkdir(parents=True, exist_ok=True)

    if json_format:
        handler = RotatingFileHandler(
            filename=log_path / filename,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        handler.setFormatter(JsonFormatter())
    else:
        handler = RotatingFileHandler(
            filename=log_path / filename,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        handler.setFormatter(TextFormatter())

    handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.addHandler(handler)


# 默认日志级别映射
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def get_log_level_name(level: int) -> str:
    """将日志级别数字转换为名称"""
    return logging.getLevelName(level)
