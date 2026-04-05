"""
轮询调度器测试
"""
import threading
import time
import pytest
from unittest.mock import MagicMock, patch, call
from datetime import datetime
from typing import Optional

from src.adapters.his_adapter import (
    PollingState,
    HisEventPoller,
    MySQLEventPoller,
    PollingScheduler,
    MySQLHisAdapter,
    ConnectionConfig,
)


class TestPollingState:
    """测试轮询状态"""

    def test_initial_state(self):
        """测试初始状态"""
        state = PollingState()
        assert state.last_poll_timestamp is None
        assert state.events_since_last_poll == 0
        assert state.total_events_pulled == 0
        assert state.is_running is False

    def test_update_state(self):
        """测试状态更新"""
        state = PollingState()
        state.update("2024-01-01T10:00:00", 5)

        assert state.last_poll_timestamp == "2024-01-01T10:00:00"
        assert state.events_since_last_poll == 5
        assert state.total_events_pulled == 5

    def test_update_accumulates_total(self):
        """测试状态更新累积总数"""
        state = PollingState()
        state.update("2024-01-01T10:00:00", 5)
        state.update("2024-01-01T10:01:00", 3)

        assert state.events_since_last_poll == 3
        assert state.total_events_pulled == 8  # 5 + 3

    def test_get_last_timestamp(self):
        """测试获取上次时间戳"""
        state = PollingState()
        assert state.get_last_timestamp() is None

        state.update("2024-01-01T10:00:00", 0)
        assert state.get_last_timestamp() == "2024-01-01T10:00:00"

    def test_set_running(self):
        """测试设置运行状态"""
        state = PollingState()
        state.set_running(True)
        assert state.is_running is True

        state.set_running(False)
        assert state.is_running is False

    def test_thread_safety(self):
        """测试线程安全"""
        state = PollingState()

        def update_worker():
            for _ in range(100):
                state.update("2024-01-01T10:00:00", 1)

        threads = [threading.Thread(target=update_worker) for _ in range(5)]

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        # 5 线程 x 100 次更新 x 每次 +1 = 500
        assert state.total_events_pulled == 500


class MockHisEventPoller(HisEventPoller):
    """Mock 事件轮询器"""

    def __init__(self, adapter=None, events_to_return=None, call_delay=0):
        super().__init__(adapter)
        self.events_to_return = events_to_return or []
        self.call_delay = call_delay
        self.poll_call_count = 0
        self.last_poll_timestamp_received: Optional[str] = None

    def poll_events(
        self, last_poll_timestamp: Optional[str] = None
    ) -> tuple:
        """Mock 轮询"""
        self.poll_call_count += 1
        self.last_poll_timestamp_received = last_poll_timestamp

        if self.call_delay:
            time.sleep(self.call_delay)

        current_ts = datetime.now().isoformat()
        return self.events_to_return, current_ts

    def get_new_events(
        self, last_poll_timestamp: Optional[str] = None
    ):
        """Mock 获取新事件"""
        events, _ = self.poll_events(last_poll_timestamp)
        return events


class TestHisEventPoller:
    """测试事件轮询器基类"""

    def test_abstract_class_cannot_instantiate(self):
        """测试抽象类不能直接实例化"""
        with pytest.raises(TypeError):
            HisEventPoller(None)

    def test_subclass_must_implement_abstract_methods(self):
        """测试子类必须实现抽象方法"""

        class IncompletePoller(HisEventPoller):
            pass

        with pytest.raises(TypeError):
            IncompletePoller(None)


class TestMySQLEventPoller:
    """测试 MySQL 事件轮询器"""

    @pytest.fixture
    def mock_config(self):
        """创建测试配置"""
        return ConnectionConfig(
            host="localhost",
            port=3306,
            user="test_user",
            password="test_pass",
            database="test_db",
        )

    @pytest.fixture
    def mock_pymysql(self):
        """Mock pymysql 模块"""
        with patch("src.adapters.his_adapter.pymysql") as mock:
            mock_conn = MagicMock()
            mock_conn.ping.return_value = None
            mock.connect.return_value = mock_conn
            yield mock

    def test_poll_events_first_time(self, mock_config, mock_pymysql):
        """测试首次轮询（无 last_poll_timestamp）"""
        adapter = MySQLHisAdapter(mock_config)
        poller = MySQLEventPoller(adapter)

        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {"event_id": "E001", "patient_id": "P001", "event_type": "ORDER_PLACED"},
            {"event_id": "E002", "patient_id": "P001", "event_type": "LAB_COMPLETED"},
        ]
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            events, current_ts = poller.poll_events(None)

            assert len(events) == 2
            assert events[0]["event_id"] == "E001"
            assert current_ts is not None

    def test_poll_events_incremental(self, mock_config, mock_pymysql):
        """测试增量轮询（有 last_poll_timestamp）"""
        adapter = MySQLHisAdapter(mock_config)
        poller = MySQLEventPoller(adapter)

        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {"event_id": "E003", "patient_id": "P001", "event_type": "ORDER_EXECUTED"},
        ]
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            events, current_ts = poller.poll_events("2024-01-01T10:00:00")

            assert len(events) == 1
            assert events[0]["event_id"] == "E003"
            # 验证增量查询被调用（可能有 health_check 调用 + 实际查询调用）
            assert mock_cursor.execute.call_count >= 1
            # 检查最后一次调用包含时间戳参数
            last_call = mock_cursor.execute.call_args
            assert "timestamp > %s" in last_call[0][0]
            assert last_call[0][1] == ("2024-01-01T10:00:00",)

    def test_get_new_events(self, mock_config, mock_pymysql):
        """测试获取新事件方法"""
        adapter = MySQLHisAdapter(mock_config)
        poller = MySQLEventPoller(adapter)

        with patch.object(poller, 'poll_events', return_value=([], "2024-01-01T12:00:00")):
            events = poller.get_new_events("2024-01-01T10:00:00")
            assert events == []


class TestPollingScheduler:
    """测试轮询调度器"""

    def test_scheduler_initialization(self):
        """测试调度器初始化"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=5.0,
            heartbeat_interval_seconds=30.0,
            timeout_seconds=300.0,
        )

        assert scheduler.poll_interval == 5.0
        assert scheduler.heartbeat_interval == 30.0
        assert scheduler.timeout == 300.0
        assert scheduler.is_running() is False

    def test_poll_once(self):
        """测试单次轮询"""
        mock_adapter = MagicMock()
        mock_events = [
            {"event_id": "E001", "patient_id": "P001"},
            {"event_id": "E002", "patient_id": "P002"},
        ]
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=mock_events)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=5.0,
        )

        events = scheduler.poll_once()

        assert len(events) == 2
        assert scheduler._poll_count == 1
        assert scheduler._state.total_events_pulled == 2
        assert scheduler._state.last_poll_timestamp is not None

    def test_poll_once_no_events(self):
        """测试无新事件时的轮询"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=[])

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=5.0,
        )

        events = scheduler.poll_once()

        assert len(events) == 0
        assert scheduler._poll_count == 1
        assert scheduler._state.events_since_last_poll == 0

    def test_events_callback(self):
        """测试事件回调 - 通过 poll_until_stop 验证"""
        mock_adapter = MagicMock()
        mock_events = [{"event_id": "E001"}]
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=mock_events)

        callback_events = []
        callback_state = []

        def on_events(events, state):
            callback_events.extend(events)
            callback_state.append(state)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=0.05,
            heartbeat_interval_seconds=60.0,  # 不触发心跳
            on_events_callback=on_events,
        )

        # 使用 poll_until_stop 验证回调被调用
        t = threading.Thread(target=scheduler.poll_until_stop)
        t.start()

        # 等待足够时间让轮询执行
        time.sleep(0.15)

        # 停止
        scheduler.stop()
        t.join(timeout=2.0)

        # 验证回调被触发
        assert len(callback_events) >= 1
        assert callback_events[0]["event_id"] == "E001"
        assert len(callback_state) >= 1

    def test_heartbeat_callback(self):
        """测试心跳回调 - 通过 poll_until_stop 验证"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=[])

        heartbeat_count = []

        def on_heartbeat(state):
            heartbeat_count.append(1)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=0.05,  # 快速轮询
            heartbeat_interval_seconds=0.15,  # 频繁心跳
            on_heartbeat_callback=on_heartbeat,
        )

        # 使用 poll_until_stop 验证心跳被触发
        t = threading.Thread(target=scheduler.poll_until_stop)
        t.start()

        # 等待足够时间让多次心跳触发（0.15s 间隔，0.5s 等待应该有 3 次）
        time.sleep(0.5)

        # 停止
        scheduler.stop()
        t.join(timeout=2.0)

        # 验证心跳被触发
        assert len(heartbeat_count) >= 1

    def test_stop(self):
        """测试停止调度器"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        scheduler.stop("Test stop")
        scheduler._stop_event.wait(timeout=1.0)

        assert scheduler._stop_event.is_set() is True

    def test_poll_until_stop_runs(self):
        """测试 poll_until_stop 基本运行"""
        mock_adapter = MagicMock()
        mock_events = [{"event_id": "E001"}]
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=mock_events)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=0.05,  # 快速轮询
            heartbeat_interval_seconds=60.0,  # 不触发心跳
        )

        # 在另一个线程运行
        import threading
        t = threading.Thread(target=scheduler.poll_until_stop)
        t.start()

        # 等待一段时间
        time.sleep(0.2)

        # 停止
        scheduler.stop()
        t.join(timeout=2.0)

        assert scheduler._poll_count >= 1
        assert scheduler._state.total_events_pulled >= 1

    def test_is_running(self):
        """测试运行状态检查"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter)

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        assert scheduler.is_running() is False

        scheduler._state.set_running(True)

        assert scheduler.is_running() is True

        scheduler.stop()
        assert scheduler.is_running() is False

    def test_get_state(self):
        """测试获取状态"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=[{"event_id": "E001"}])

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        scheduler.poll_once()

        state = scheduler.get_state()
        assert state.total_events_pulled == 1
        assert state.last_poll_timestamp is not None

    def test_multiple_polls_accumulate(self):
        """测试多次轮询累积"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(
            mock_adapter,
            events_to_return=[{"event_id": "E001"}]
        )

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        # 模拟每次轮询返回不同事件
        call_count = [0]
        original_poll = mock_poller.poll_events

        def mock_poll_with_varying_events(last_ts):
            call_count[0] += 1
            events = [{"event_id": f"E{str(call_count[0]).zfill(3)}"}]
            return original_poll(last_ts)

        mock_poller.poll_events = mock_poll_with_varying_events

        scheduler.poll_once()
        scheduler.poll_once()
        scheduler.poll_once()

        assert scheduler._poll_count == 3
        assert scheduler._state.total_events_pulled == 3

    def test_incremental_poll_passes_timestamp(self):
        """测试增量轮询传递时间戳"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=[])

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        # 首次轮询
        scheduler.poll_once()
        assert mock_poller.last_poll_timestamp_received is None

        # 再次轮询
        scheduler.poll_once()
        # 第二次应该传递上次时间戳
        assert mock_poller.last_poll_timestamp_received is not None


class TestPollingSchedulerConcurrency:
    """测试轮询调度器并发"""

    def test_concurrent_poll(self):
        """测试并发轮询"""
        mock_adapter = MagicMock()
        mock_poller = MockHisEventPoller(mock_adapter, events_to_return=[])

        scheduler = PollingScheduler(
            poller=mock_poller,
            poll_interval_seconds=60.0,
        )

        errors = []

        def worker():
            try:
                scheduler.poll_once()
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(5)]

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        assert len(errors) == 0
        assert scheduler._poll_count == 5
