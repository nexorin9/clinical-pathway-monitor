"""
CLI 主入口
临床路径偏离实时预警系统命令行工具

用法:
    python cli.py --help
    python cli.py --version
    python cli.py --mock init
    python cli.py --mock monitor --interval 30
    python cli.py --mock query --list
"""
import sys
import os

import click

# 添加项目根目录到 Python 路径，以便导入 src 模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

__version__ = "0.1.0"
APP_NAME = "临床路径偏离实时预警系统"


@click.group(context_settings={"ignore_unknown_options": True})
@click.version_option(version=__version__, prog_name=APP_NAME)
@click.option("--config", type=str, help="YAML 配置文件路径")
@click.option("--mock", is_flag=True, help="使用模拟数据而非真实 HIS 数据库")
@click.option("--verbose", is_flag=True, help="详细输出模式")
@click.option(
    "--log-level",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    default="INFO",
    help="日志级别"
)
@click.pass_context
def cli(ctx, config, mock, verbose, log_level):
    """
    临床路径偏离实时预警系统 (Clinical Pathway Monitor)

    将临床路径建模为状态机，对在院病人每一次医嘱/检查事件实时判断是否偏离，
    用 SPC（统计过程控制）量化偏离程度，触发分级预警，把质控从事后查核变为事中干预。
    """
    # 将全局参数存入上下文，供子命令使用
    ctx.ensure_object(dict)
    ctx.obj["config"] = config
    ctx.obj["mock"] = mock
    ctx.obj["verbose"] = verbose
    ctx.obj["log_level"] = log_level.upper() if log_level else "INFO"

    # 初始化日志
    _setup_cli_logging(ctx.obj["log_level"], verbose)


def _setup_cli_logging(log_level: str, verbose: bool) -> None:
    """根据 CLI 参数配置日志"""
    try:
        from src.logging_config import setup_logging
        # CLI 模式下使用标准文本输出（带颜色），不写文件
        use_color = sys.stdout.isatty()
        setup_logging(
            log_level=log_level,
            log_to_file=False,  # CLI 默认不写文件
            log_to_console=True,
            use_color=use_color,
        )
    except Exception:
        # 日志配置失败不影响 CLI 使用
        pass


# 导入并注册子命令
def _import_subcommands():
    """延迟导入子命令，避免循环导入"""
    # 这些模块会在各自的任务中实现
    # 这里仅做占位，确保命令结构存在
    pass


# ---------------------------------------------------------------------------
# 子命令注册
# ---------------------------------------------------------------------------
# 注意：以下子命令的具体实现在后续任务中完成
# 这里注册的空命令确保 --help 输出完整的命令结构

from src.cli.commands.init_cmd import init
from src.cli.commands.query_cmd import query
from src.cli.commands.report_cmd import report
from src.cli.monitor import monitor

cli.add_command(init)
cli.add_command(monitor)
cli.add_command(query)
cli.add_command(report)


if __name__ == "__main__":
    cli()
