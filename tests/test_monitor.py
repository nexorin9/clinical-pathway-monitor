"""
CLI Monitor 集成测试
测试监控模式的完整生命周期：启动 → 模拟事件 → 预警输出 → 优雅退出
"""
import threading
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.adapters.mock_data_generator import MockScenarioGenerator
from src.cli.monitor.colored_output import (
    format_alert_header,
    format_deviation_detail,
    format_event_line,
    format_patient_banner,
    format_summary_line,
    format_divider,
    get_color_for_level,
    supports_color,
)
from src.cli.monitor.monitor_session import (
    MonitorSession,
    MonitorStats,
    MockPoller,
    create_monitor_session,
)
from src.engine.rules import AlertLevel, DeviationType
from src.models.pathway import (
    ClinicalEvent,
    DeviationEvent,
    EventType,
    PathwayStatus,
    PatientPathwayInstance,
)


class TestMonitorStats:
    """MonitorStats 单元测试"""

    def test_record_event(self):
        stats = MonitorStats()
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.LAB_COMPLETED,
        )
        stats.record_event(event)
        assert stats.total_events == 1
        assert stats.events_by_type["LAB_COMPLETED"] == 1

    def test_record_deviation(self):
        stats = MonitorStats()
        deviation = DeviationEvent(
            event_id="D001",
            patient_id="P001",
            deviation_type="DELAYED",
            spc_score=55.0,
        )
        stats.record_deviation(deviation)
        assert stats.total_deviations == 1

    def test_running_seconds(self):
        stats = MonitorStats(start_time=datetime.now())
        time.sleep(0.1)
        assert stats.get_running_seconds() >= 0.1


class TestColoredOutput:
    """彩色输出格式化器测试"""

    def test_format_alert_header(self):
        header = format_alert_header("WARNING", "DELAYED", "P001")
        assert "WARNING" in header
        assert "DELAYED" in header
        assert "P001" in header

    def test_format_patient_banner(self):
        banner = format_patient_banner(
            patient_id="P001",
            patient_name="张三",
            pathway_name="急性阑尾炎",
            dept_name="内科",
            status="in_progress",
        )
        assert "P001" in banner
        assert "张三" in banner
        assert "急性阑尾炎" in banner

    def test_format_deviation_detail(self):
        detail = format_deviation_detail(
            step_id="S1",
            step_name="入院诊断",
            deviation_degree="中度",
            spc_score=55.0,
            description="测试偏离",
        )
        assert "S1" in detail
        assert "入院诊断" in detail
        assert "中度" in detail
        assert "55.0" in detail

    def test_format_event_line(self):
        line = format_event_line(
            event_type="LAB_COMPLETED",
            action="血常规",
            step_name="入院检查",
            actor="护士李四",
        )
        assert "LAB_COMPLETED" in line
        assert "血常规" in line
        assert "入院检查" in line

    def test_format_summary_line(self):
        line = format_summary_line(
            total_events=10,
            total_deviations=3,
            active_patients=5,
            running_time_seconds=60.0,
        )
        assert "事件: 10" in line
        assert "偏离: 3" in line
        assert "在院: 5" in line

    def test_get_color_for_level(self):
        assert get_color_for_level("WARNING") is not None
        assert get_color_for_level("CRITICAL") is not None
        assert get_color_for_level("INFO") is not None


class TestMockPoller:
    """MockPoller 单元测试"""

    def test_poll_once_no_events(self):
        """无事件时 poll_once 返回空列表"""
        poller = MockPoller(
            patients=[],
            event_generator=None,
            poll_interval=1.0,
        )
        # 立即返回（无事件）
        result = poller.poll_once()
        assert isinstance(result, list)

    def test_poll_once_with_patients(self):
        """有病人时 poll_once 返回事件"""
        patient = PatientPathwayInstance(
            patient_id="P001",
            patient_name="测试病人",
            pathway_id="test_pathway",
            enrolled_at=datetime.now(),
        )
        event = ClinicalEvent(
            event_id="E001",
            event_type=EventType.STEP_ENTER,
            timestamp=datetime.now(),
            step_id="S1",
            action="入院",
        )
        patient.events = [event]

        poller = MockPoller(
            patients=[patient],
            event_generator=None,
            poll_interval=1.0,
        )
        result = poller.poll_once()
        # 有事件流时应该返回
        assert isinstance(result, list)

    def test_stop(self):
        """stop 方法设置停止事件"""
        poller = MockPoller(
            patients=[],
            event_generator=None,
            poll_interval=1.0,
        )
        poller.stop()
        assert poller._stop_event.is_set()


class TestMonitorSession:
    """MonitorSession 单元测试"""

    def test_session_init_dry_run(self):
        """测试 dry_run 模式初始化"""
        session = MonitorSession(
            poll_interval=5,
            dry_run=True,
            verbose=False,
        )
        assert session.poll_interval == 5
        assert session.dry_run is True
        assert session.verbose is False

    def test_session_init_true_his_falls_back_to_mock(self):
        """测试真实 HIS 模式会回退到模拟数据"""
        session = MonitorSession(
            poll_interval=5,
            dry_run=False,  # 真实 HIS 模式
            verbose=False,
        )
        # 初始化（应回退到 dry_run）
        result = session._initialize()
        assert result is True
        assert session.dry_run is True  # 回退到模拟数据

    def test_monitor_stats_recording(self):
        """测试统计信息记录"""
        stats = MonitorStats()

        event1 = ClinicalEvent(event_id="E001", event_type=EventType.LAB_COMPLETED)
        event2 = ClinicalEvent(event_id="E002", event_type=EventType.ORDER_PLACED)

        stats.record_event(event1)
        stats.record_event(event2)

        assert stats.total_events == 2
        assert stats.events_by_type["LAB_COMPLETED"] == 1
        assert stats.events_by_type["ORDER_PLACED"] == 1

        deviation = DeviationEvent(
            event_id="D001",
            patient_id="P001",
            deviation_type="DELAYED",
            spc_score=55.0,
        )
        stats.record_deviation(deviation)
        assert stats.total_deviations == 1


class TestMonitorSessionIntegration:
    """MonitorSession 集成测试"""

    def test_full_session_lifecycle_dry_run(self):
        """测试完整会话生命周期（dry-run 模式）"""
        session = MonitorSession(
            poll_interval=1,
            dry_run=True,
            verbose=False,
        )

        # 初始化
        init_result = session._initialize()
        assert init_result is True
        assert session._etl_pipeline is not None
        assert session._state_machine_manager is not None
        assert len(session._pathway_definitions) > 0

        # 停止
        session.stop()

    def test_session_registers_patients(self):
        """测试会话初始化时注册病人"""
        session = MonitorSession(
            poll_interval=1,
            dry_run=True,
            verbose=False,
        )
        session._initialize()

        # 应该有已注册的病人（来自模拟数据）
        instances = session._etl_pipeline.instance_manager.get_all_instances()
        assert len(instances) > 0

        session.stop()

    def test_session_with_no_mock_data_continues(self):
        """测试没有模拟数据时会话能继续运行"""
        session = MonitorSession(
            poll_interval=1,
            dry_run=True,
            verbose=False,
        )
        # 即使没有配置也能初始化
        result = session._initialize()
        assert result is True
        session.stop()


class TestCreateMonitorSession:
    """create_monitor_session 工厂函数测试"""

    def test_create_and_initialize(self):
        """测试创建并初始化"""
        session = create_monitor_session(
            poll_interval=5,
            dry_run=True,
            verbose=False,
        )
        assert session is not None
        assert session.poll_interval == 5
        assert session._etl_pipeline is not None


class TestMonitorEndToEnd:
    """端到端测试"""

    def test_monitor_startup_and_shutdown(self):
        """测试监控启动和关闭"""
        session = MonitorSession(
            poll_interval=1,
            dry_run=True,
            verbose=False,
        )
        session._initialize()

        # 启动主循环（设置停止标志立即停止）
        stop_event = threading.Event()

        def stop_after_delay():
            time.sleep(0.5)
            session._stop_event.set()

        stop_thread = threading.Thread(target=stop_after_delay)
        stop_thread.start()

        # 运行主循环（应该快速退出）
        try:
            session.run()
        except Exception as e:
            pytest.fail(f"Monitor run raised exception: {e}")

        stop_thread.join(timeout=5)

    def test_monitor_session_graceful_stop(self):
        """测试优雅停止"""
        session = MonitorSession(
            poll_interval=1,
            dry_run=True,
            verbose=False,
        )
        session._initialize()

        # 请求停止
        session.stop()
        assert session._stop_event.is_set()
