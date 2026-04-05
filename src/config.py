"""
配置加载模块
支持三层配置：YAML 路径定义文件 + .env 数据库配置 + CLI 参数
"""
import os
import yaml
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

from dotenv import load_dotenv

import click


class ConfigValidationError(Exception):
    """配置校验异常"""
    def __init__(self, missing_fields: List[str], message: str = "配置校验失败"):
        self.missing_fields = missing_fields
        super().__init__(f"{message}，缺失必需字段: {', '.join(missing_fields)}")


@dataclass
class DatabaseConfig:
    """数据库配置"""
    host: str = "localhost"
    port: int = 3306
    user: str = "his_user"
    password: str = ""
    name: str = "his_database"
    type: str = "mysql"  # mysql 或 postgresql


@dataclass
class PollingConfig:
    """轮询配置"""
    interval_seconds: int = 30


@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"
    log_dir: str = "logs"


@dataclass
class APIConfig:
    """API 服务配置"""
    host: str = "0.0.0.0"
    port: int = 8000


@dataclass
class PathwayConfig:
    """临床路径配置"""
    pathways_dir: str = "configs/pathways"
    rules_dir: str = "configs/rules"


@dataclass
class AlertConfig:
    """预警配置"""
    webhook_url: str = ""
    enabled: bool = True


@dataclass
class AppConfig:
    """应用配置（所有配置的集合）"""
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    polling: PollingConfig = field(default_factory=PollingConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    api: APIConfig = field(default_factory=APIConfig)
    pathway: PathwayConfig = field(default_factory=PathwayConfig)
    alert: AlertConfig = field(default_factory=AlertConfig)

    # 原始 YAML 配置（路径定义等）
    pathway_definitions: List[Dict[str, Any]] = field(default_factory=list)
    deviation_rules: List[Dict[str, Any]] = field(default_factory=list)


def _load_yaml_file(file_path: Path) -> Dict[str, Any]:
    """加载单个 YAML 文件"""
    if not file_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {file_path}")
    with open(file_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def _load_yaml_directory(dir_path: Path, pattern: str = "*.yaml") -> List[Dict[str, Any]]:
    """
    批量加载 YAML 目录下的所有文件

    Args:
        dir_path: YAML 文件目录
        pattern: 文件匹配模式

    Returns:
        YAML 配置字典列表
    """
    if not dir_path.exists():
        raise FileNotFoundError(f"配置目录不存在: {dir_path}")

    results = []
    for yaml_file in sorted(dir_path.glob(pattern)):
        if yaml_file.is_file():
            try:
                data = _load_yaml_file(yaml_file)
                results.append(data)
            except Exception as e:
                click.echo(f"警告: 加载 {yaml_file} 失败: {e}", err=True)
    return results


def _apply_env_overrides(config: AppConfig) -> None:
    """从环境变量和应用 .env 文件覆盖配置"""
    # 加载 .env 文件
    env_file = os.getenv("ENV_FILE", ".env")
    # 只有当 .env 文件明确存在时才加载，避免测试环境干扰
    if env_file and os.path.exists(env_file):
        load_dotenv(env_file, override=True)

    # 数据库配置
    if os.getenv("HIS_DB_HOST"):
        config.database.host = os.getenv("HIS_DB_HOST")
    if os.getenv("HIS_DB_PORT"):
        config.database.port = int(os.getenv("HIS_DB_PORT"))
    if os.getenv("HIS_DB_USER"):
        config.database.user = os.getenv("HIS_DB_USER")
    if os.getenv("HIS_DB_PASSWORD"):
        config.database.password = os.getenv("HIS_DB_PASSWORD")
    if os.getenv("HIS_DB_NAME"):
        config.database.name = os.getenv("HIS_DB_NAME")
    if os.getenv("HIS_DB_TYPE"):
        config.database.type = os.getenv("HIS_DB_TYPE")

    # 轮询配置
    if os.getenv("POLL_INTERVAL_SECONDS"):
        config.polling.interval_seconds = int(os.getenv("POLL_INTERVAL_SECONDS"))

    # 日志配置
    if os.getenv("LOG_LEVEL"):
        config.logging.level = os.getenv("LOG_LEVEL")
    if os.getenv("LOG_DIR"):
        config.logging.log_dir = os.getenv("LOG_DIR")

    # API 配置
    if os.getenv("API_HOST"):
        config.api.host = os.getenv("API_HOST")
    if os.getenv("API_PORT"):
        config.api.port = int(os.getenv("API_PORT"))

    # 路径配置
    if os.getenv("PATHWAYS_CONFIG_DIR"):
        config.pathway.pathways_dir = os.getenv("PATHWAYS_CONFIG_DIR")
    if os.getenv("RULES_CONFIG_DIR"):
        config.pathway.rules_dir = os.getenv("RULES_CONFIG_DIR")

    # 预警配置
    if os.getenv("ALERT_WEBHOOK_URL"):
        config.alert.webhook_url = os.getenv("ALERT_WEBHOOK_URL")
    if os.getenv("ALERT_ENABLED"):
        config.alert.enabled = os.getenv("ALERT_ENABLED").lower() in ('true', '1', 'yes')


def _apply_cli_overrides(config: AppConfig, cli_params: Dict[str, Any]) -> None:
    """从 CLI 参数覆盖配置"""
    # 数据库配置
    if cli_params.get("db_host") is not None:
        config.database.host = cli_params["db_host"]
    if cli_params.get("db_port") is not None:
        config.database.port = cli_params["db_port"]
    if cli_params.get("db_user") is not None:
        config.database.user = cli_params["db_user"]
    if cli_params.get("db_password") is not None:
        config.database.password = cli_params["db_password"]
    if cli_params.get("db_name") is not None:
        config.database.name = cli_params["db_name"]
    if cli_params.get("db_type") is not None:
        config.database.type = cli_params["db_type"]

    # 轮询配置
    if cli_params.get("poll_interval") is not None:
        config.polling.interval_seconds = cli_params["poll_interval"]

    # 日志配置
    if cli_params.get("log_level") is not None:
        config.logging.level = cli_params["log_level"]

    # API 配置
    if cli_params.get("api_host") is not None:
        config.api.host = cli_params["api_host"]
    if cli_params.get("api_port") is not None:
        config.api.port = cli_params["api_port"]

    # 预警配置
    if cli_params.get("alert_webhook") is not None:
        config.alert.webhook_url = cli_params["alert_webhook"]
    if cli_params.get("alert_enabled") is not None:
        config.alert.enabled = cli_params["alert_enabled"]


def _load_pathway_definitions(config: AppConfig) -> None:
    """加载临床路径定义 YAML 文件"""
    pathways_dir = Path(config.pathway.pathways_dir)
    if pathways_dir.exists():
        config.pathway_definitions = _load_yaml_directory(pathways_dir)
    else:
        config.pathway_definitions = []


def _load_deviation_rules(config: AppConfig) -> None:
    """加载偏离规则 YAML 文件"""
    rules_dir = Path(config.pathway.rules_dir)
    rules_file = rules_dir / "deviation_rules.yaml"
    if rules_file.exists():
        config.deviation_rules = _load_yaml_file(rules_file).get("rules", [])
    else:
        config.deviation_rules = []


def _validate_required_fields(config: AppConfig) -> None:
    """校验必需配置字段"""
    missing = []

    # 数据库必需字段
    if not config.database.host:
        missing.append("HIS_DB_HOST")
    if not config.database.user:
        missing.append("HIS_DB_USER")
    if not config.database.name:
        missing.append("HIS_DB_NAME")

    # 端口范围校验
    if not (1 <= config.database.port <= 65535):
        missing.append("HIS_DB_PORT (无效范围 1-65535)")
    if not (1 <= config.api.port <= 65535):
        missing.append("API_PORT (无效范围 1-65535)")
    if not (1 <= config.polling.interval_seconds <= 3600):
        missing.append("POLL_INTERVAL_SECONDS (无效范围 1-3600)")

    if missing:
        raise ConfigValidationError(missing)


def load_config(
    config_file: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[int] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
    db_name: Optional[str] = None,
    db_type: Optional[str] = None,
    poll_interval: Optional[int] = None,
    log_level: Optional[str] = None,
    api_host: Optional[str] = None,
    api_port: Optional[int] = None,
    alert_webhook: Optional[str] = None,
    alert_enabled: Optional[bool] = None,
    load_definitions: bool = True,
) -> AppConfig:
    """
    加载应用配置

    加载顺序（后者覆盖前者）：
    1. 默认值
    2. YAML 配置文件（可选）
    3. .env 环境变量
    4. CLI 参数

    Args:
        config_file: YAML 配置文件路径
        db_host: CLI 数据库主机
        db_port: CLI 数据库端口
        db_user: CLI 数据库用户名
        db_password: CLI 数据库密码
        db_name: CLI 数据库名称
        db_type: CLI 数据库类型 (mysql/postgresql)
        poll_interval: CLI 轮询间隔
        log_level: CLI 日志级别
        api_host: CLI API 主机
        api_port: CLI API 端口
        alert_webhook: CLI 预警 Webhook URL
        alert_enabled: CLI 预警启用状态
        load_definitions: 是否加载路径定义和规则文件

    Returns:
        AppConfig 实例
    """
    # 1. 默认配置
    config = AppConfig()

    # 2. YAML 配置文件覆盖
    if config_file:
        yaml_config = _load_yaml_file(Path(config_file))
        # 简化处理：YAML 只覆盖顶层字段
        for section in ["database", "polling", "logging", "api", "pathway", "alert"]:
            if section in yaml_config:
                section_data = yaml_config[section]
                if isinstance(section_data, dict):
                    for key, value in section_data.items():
                        if hasattr(getattr(config, section), key):
                            setattr(getattr(config, section), key, value)

    # 3. .env 环境变量覆盖
    _apply_env_overrides(config)

    # 4. CLI 参数覆盖
    cli_params = {
        "db_host": db_host,
        "db_port": db_port,
        "db_user": db_user,
        "db_password": db_password,
        "db_name": db_name,
        "db_type": db_type,
        "poll_interval": poll_interval,
        "log_level": log_level,
        "api_host": api_host,
        "api_port": api_port,
        "alert_webhook": alert_webhook,
        "alert_enabled": alert_enabled,
    }
    _apply_cli_overrides(config, cli_params)

    # 5. 加载路径定义和规则
    if load_definitions:
        _load_pathway_definitions(config)
        _load_deviation_rules(config)

    # 6. 校验必需字段
    _validate_required_fields(config)

    return config


# Click CLI 上下文配置
CONTEXT_SETTINGS = {
    "ignore_unknown_options": True,
    "allow_interspersed_args": True,
}


def add_config_options(cmd):
    """为 Click 命令添加配置选项装饰器"""
    options = [
        click.option("--config", type=str, help="YAML 配置文件路径"),
        click.option("--db-host", type=str, help="数据库主机"),
        click.option("--db-port", type=int, help="数据库端口"),
        click.option("--db-user", type=str, help="数据库用户名"),
        click.option("--db-password", type=str, help="数据库密码"),
        click.option("--db-name", type=str, help="数据库名称"),
        click.option("--db-type", type=click.Choice(["mysql", "postgresql"]), help="数据库类型"),
        click.option("--poll-interval", type=int, help="轮询间隔（秒）"),
        click.option("--log-level", type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"]), help="日志级别"),
        click.option("--api-host", type=str, help="API 服务主机"),
        click.option("--api-port", type=int, help="API 服务端口"),
        click.option("--alert-webhook", type=str, help="预警 Webhook URL"),
        click.option("--alert-enabled/--no-alert-enabled", default=None, help="启用/禁用预警"),
    ]
    for opt in reversed(options):
        cmd = opt(cmd)
    return cmd
