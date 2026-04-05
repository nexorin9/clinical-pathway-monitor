"""
CLI 主入口测试
"""
import pytest
from click.testing import CliRunner

from cli import cli, __version__


class TestCliVersion:
    """测试 CLI 版本信息"""

    def test_version_number_format(self):
        """版本号应为语义化版本格式"""
        parts = __version__.split(".")
        assert len(parts) == 3, "版本号应为 X.Y.Z 格式"
        for part in parts:
            assert part.isdigit(), f"版本号部分应为数字: {part}"

    def test_version_option(self):
        """--version 选项应显示版本号"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert __version__ in result.output


class TestCliGlobalOptions:
    """测试 CLI 全局选项"""

    def test_help_shows_all_global_options(self):
        """--help 应显示所有全局选项"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "--config" in result.output
        assert "--mock" in result.output
        assert "--verbose" in result.output
        assert "--log-level" in result.output

    def test_help_shows_all_commands(self):
        """--help 应显示所有子命令"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "init" in result.output
        assert "monitor" in result.output
        assert "query" in result.output
        assert "report" in result.output

    def test_mock_flag_passed_to_context(self):
        """--mock 标志应正确传递到命令上下文"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--mock", "query", "--list"])
        assert result.exit_code == 0
        assert "mock=True" in result.output

    def test_config_option_passed_to_context(self):
        """--config 选项应正确传递到命令上下文"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--config", "myconfig.yaml", "query", "--list"])
        assert result.exit_code == 0
        assert "config=myconfig.yaml" in result.output

    def test_verbose_flag_passed_to_context(self):
        """--verbose 标志应正确传递到命令上下文（子命令可访问）"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--verbose", "query", "--list"])
        # verbose 在上下文中，应能正常运行（不报缺失 key 错误）
        assert result.exit_code == 0
        # 验证命令执行成功，未因访问 ctx.obj['verbose'] 而报错
        assert "query 命令" in result.output

    def test_log_level_passed_to_context(self):
        """--log-level 选项应正确传递到命令上下文"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--log-level", "DEBUG", "query", "--list"])
        # log_level 在上下文中，应能正常运行
        assert result.exit_code == 0
        assert "query 命令" in result.output

    def test_log_level_case_insensitive(self):
        """--log-level 应不区分大小写"""
        runner = CliRunner()
        result = runner.invoke(cli, ["--log-level", "debug", "query", "--list"])
        assert result.exit_code == 0


class TestCliSubcommands:
    """测试 CLI 子命令"""

    def test_init_command_help(self):
        """init 子命令 --help 应正常显示"""
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "--help"])
        assert result.exit_code == 0
        assert "初始化临床路径监控系统" in result.output

    def test_monitor_command_help(self):
        """monitor 子命令 --help 应正常显示"""
        runner = CliRunner()
        result = runner.invoke(cli, ["monitor", "--help"])
        assert result.exit_code == 0
        assert "启动实时监控模式" in result.output
        assert "--interval" in result.output

    def test_query_command_help(self):
        """query 子命令 --help 应正常显示"""
        runner = CliRunner()
        result = runner.invoke(cli, ["query", "--help"])
        assert result.exit_code == 0
        assert "查询在院病人路径状态" in result.output

    def test_report_command_help(self):
        """report 子命令 --help 应正常显示"""
        runner = CliRunner()
        result = runner.invoke(cli, ["report", "--help"])
        assert result.exit_code == 0
        assert "生成预警报告" in result.output
        assert "--format" in result.output

    def test_unknown_command_shows_error(self):
        """未知子命令应显示错误"""
        runner = CliRunner()
        result = runner.invoke(cli, ["unknown_cmd"])
        assert result.exit_code != 0
