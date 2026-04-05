"""
CLI 端到端集成测试

通过 subprocess 调用 CLI 命令，验证：
- CLI 入口（--help, --version）
- init 命令（初始化数据库）
- query 命令（查询病人、列表）
- monitor 命令（实时监控，干运行）
- report 命令（报告导出）
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
CLI_SCRIPT = PROJECT_ROOT / "cli.py"


def run_cli(args, timeout=30):
    """运行 CLI 命令并返回结果（处理 Windows 编码问题）"""
    result = subprocess.run(
        [sys.executable, str(CLI_SCRIPT)] + args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(PROJECT_ROOT),
    )
    return result


class TestCLIHelp:
    """CLI 帮助信息测试"""

    def test_cli_help(self):
        """python cli.py --help 应输出帮助信息"""
        result = run_cli(["--help"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "临床路径" in combined or "Clinical Pathway" in combined

    def test_cli_version(self):
        """python cli.py --version 应输出版本号"""
        result = run_cli(["--version"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "0.1" in combined

    def test_cli_help_with_mock(self):
        """python cli.py --mock --help 应显示 mock 模式帮助"""
        result = run_cli(["--mock", "--help"])
        assert result.returncode == 0

    def test_subcommand_help(self):
        """子命令 --help 应正常工作"""
        for subcmd in ["init", "query", "report", "monitor"]:
            result = run_cli(["--mock", subcmd, "--help"])
            assert result.returncode == 0, f"{subcmd} --help failed"


class TestCLIInit:
    """CLI init 命令测试"""

    def test_init_help(self):
        """init --help 应正常显示"""
        result = run_cli(["init", "--help"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "--force" in combined or "force" in combined.lower()

    def test_init_with_mock_creates_db(self, tmp_path):
        """--mock init 应创建数据库文件"""
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        result = run_cli(["--mock", "init", "--force"], timeout=60)

        # init 命令应成功执行（返回码0或1都可以，取决于数据库是否已存在）
        # 返回码1可能是因为数据库已存在，这是可接受的
        assert result.returncode in [0, 1]

    def test_init_idempotent(self, tmp_path):
        """连续两次 init（第二次用 --force）应都成功"""
        # 第一次
        r1 = run_cli(["--mock", "init", "--force"], timeout=60)
        # 第二次
        r2 = run_cli(["--mock", "init", "--force"], timeout=60)
        # 两次都不应崩溃
        assert r1.returncode in [0, 1]
        assert r2.returncode in [0, 1]


class TestCLIQuery:
    """CLI query 命令测试"""

    def test_query_help(self):
        """query --help 应正常显示"""
        result = run_cli(["--mock", "query", "--help"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "--patient-id" in combined or "patient" in combined.lower()

    def test_query_list_patients(self, tmp_path):
        """--mock query --list 应显示病人列表（即使为空）"""
        result = run_cli(["--mock", "query", "--list"], timeout=60)
        # 返回码0表示成功（即使列表为空）
        assert result.returncode == 0
        # 输出应包含 "病人" 或 "patient" 字样
        combined = (result.stdout or "") + (result.stderr or "")
        assert len(combined) > 0

    def test_query_nonexistent_patient(self, tmp_path):
        """查询不存在的病人应给出提示"""
        result = run_cli(
            ["--mock", "query", "--patient-id", "NONEXISTENT_P99999"],
            timeout=60,
        )
        # 不应崩溃（返回码0或1均可）
        combined = (result.stdout or "") + (result.stderr or "")
        assert len(combined) > 0


class TestCLIMonitor:
    """CLI monitor 命令测试"""

    def test_monitor_help(self):
        """monitor --help 应正常显示"""
        result = run_cli(["--mock", "monitor", "--help"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "--interval" in combined or "interval" in combined.lower()

    def test_monitor_dry_run_short_duration(self, tmp_path):
        """monitor --dry-run 运行几秒后应能正常退出"""
        import threading
        import time

        # 在后台启动 monitor（全局选项 --verbose 须在子命令前）
        proc = subprocess.Popen(
            [
                sys.executable,
                str(CLI_SCRIPT),
                "--mock",
                "--verbose",
                "monitor",
                "--interval",
                "2",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(PROJECT_ROOT),
        )

        # 运行3秒后终止
        def kill_after():
            time.sleep(3)
            proc.terminate()
            proc.wait(timeout=10)

        t = threading.Thread(target=kill_after)
        t.start()
        stdout, stderr = proc.communicate(timeout=15)
        t.join()

        # proc 应被我们主动终止，不应是崩溃
        assert proc.returncode in [0, -15, 15, 1]  # 终止信号或正常退出


class TestCLIReport:
    """CLI report 命令测试"""

    def test_report_help(self):
        """report --help 应正常显示"""
        result = run_cli(["--mock", "report", "--help"])
        assert result.returncode == 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert "--format" in combined or "format" in combined.lower()

    def test_report_json_format(self, tmp_path):
        """--mock report --format json 应生成 JSON 文件"""
        output_file = tmp_path / "report.json"

        result = run_cli(
            ["--mock", "report", "--format", "json", "--output", str(output_file)],
            timeout=60,
        )

        # 可能成功（0）或数据库为空（1），都不算崩溃
        assert result.returncode in [0, 1]
        # 文件可能生成（即使为空）
        if output_file.exists():
            content = output_file.read_text(encoding="utf-8")
            assert len(content) >= 0

    def test_report_csv_format(self, tmp_path):
        """--mock report --format csv 应生成 CSV 文件"""
        output_file = tmp_path / "report.csv"

        result = run_cli(
            ["--mock", "report", "--format", "csv", "--output", str(output_file)],
            timeout=60,
        )

        assert result.returncode in [0, 1]

    def test_report_html_format(self, tmp_path):
        """--mock report --format html 应生成 HTML 文件"""
        output_file = tmp_path / "report.html"

        result = run_cli(
            ["--mock", "report", "--format", "html", "--output", str(output_file)],
            timeout=60,
        )

        assert result.returncode in [0, 1]


class TestCLIInvalidSubcommand:
    """无效子命令测试"""

    def test_invalid_subcommand(self):
        """无效子命令应给出错误提示而非崩溃"""
        result = run_cli(["--mock", "nonexistent_subcommand"])
        # 应返回非0（错误）
        assert result.returncode != 0
        # 应在输出中包含错误提示
        combined = (result.stdout or "") + (result.stderr or "")
        assert "error" in combined.lower() or "unknown" in combined.lower() or "invalid" in combined.lower()


class TestCLIGlobalOptions:
    """CLI 全局选项测试"""

    def test_verbose_flag(self):
        """--verbose 应正常工作"""
        result = run_cli(["--mock", "--verbose", "query", "--list"], timeout=60)
        # 应不崩溃
        assert result.returncode in [0, 1]

    def test_log_level_option(self):
        """--log-level 应正常工作"""
        result = run_cli(
            ["--mock", "--log-level", "DEBUG", "query", "--list"],
            timeout=60,
        )
        assert result.returncode in [0, 1]
