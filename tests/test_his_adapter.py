"""
HIS 适配器测试
"""
import threading
import time
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from src.adapters.his_adapter import (
    HisDataAdapter,
    MySQLHisAdapter,
    PostgreSQLHisAdapter,
    DBConnectionPool,
    DBConnectionError,
    DBConnectionPoolExhaustedError,
    ConnectionConfig,
)


class TestConnectionConfig:
    """测试连接配置"""

    def test_connection_config_creation(self):
        """测试连接配置创建"""
        config = ConnectionConfig(
            host="localhost",
            port=3306,
            user="test_user",
            password="test_pass",
            database="test_db",
        )
        assert config.host == "localhost"
        assert config.port == 3306
        assert config.user == "test_user"
        assert config.password == "test_pass"
        assert config.database == "test_db"
        assert config.charset == "utf8mb4"
        assert config.connect_timeout == 10

    def test_connection_config_custom_timeouts(self):
        """测试自定义超时配置"""
        config = ConnectionConfig(
            host="localhost",
            port=3306,
            user="test_user",
            password="test_pass",
            database="test_db",
            connect_timeout=30,
            read_timeout=60,
            write_timeout=60,
        )
        assert config.connect_timeout == 30
        assert config.read_timeout == 60
        assert config.write_timeout == 60


class MockConnection:
    """模拟数据库连接"""

    def __init__(self, alive=True):
        self._alive = alive
        self._closed = False
        self.in_transaction = False

    def ping(self, reconnect=False):
        if not self._alive:
            raise Exception("Connection dead")

    def cursor(self):
        return MagicMock()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self._closed = True


class TestDBConnectionPool:
    """测试数据库连接池"""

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
            mock_conn = MockConnection()
            mock.connect.return_value = mock_conn
            yield mock

    def test_pool_initialization(self, mock_config, mock_pymysql):
        """测试连接池初始化"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=3,
            max_overflow=5,
        )
        assert pool.pool_size == 3
        assert pool.max_overflow == 5
        assert len(pool._pool) == 3  # 初始化了3个连接
        pool.close_all()

    def test_pool_acquire_and_release(self, mock_config, mock_pymysql):
        """测试连接获取和归还"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=2,
            max_overflow=2,
        )

        # 获取连接
        conn = pool.acquire(timeout=5.0)
        assert conn is not None
        assert len(pool._in_use) == 1
        assert len(pool._pool) == 1  # 剩下1个空闲

        # 归还连接
        pool.release(conn)
        assert len(pool._in_use) == 0
        assert len(pool._pool) == 2  # 回到2个空闲

        pool.close_all()

    def test_pool_connection_context_manager(self, mock_config, mock_pymysql):
        """测试连接上下文管理器"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=2,
            max_overflow=2,
        )

        with pool.connection() as conn:
            assert conn is not None
            assert len(pool._in_use) == 1

        # 退出上下文后连接自动归还
        assert len(pool._in_use) == 0
        assert len(pool._pool) == 2

        pool.close_all()

    def test_pool_overflow_creation(self, mock_config, mock_pymysql):
        """测试溢出连接创建"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=1,
            max_overflow=2,
        )

        # 获取所有池中连接
        conn1 = pool.acquire()
        assert len(pool._pool) == 0
        assert len(pool._in_use) == 1

        # 再次获取，触发溢出连接
        conn2 = pool.acquire()
        assert pool._overflow_count == 1

        # 归还
        pool.release(conn1)
        pool.release(conn2)

        pool.close_all()

    def test_pool_exhausted_error(self, mock_config, mock_pymysql):
        """测试连接池耗尽异常"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=1,
            max_overflow=0,  # 不允许溢出
            pool_timeout=0.5,
        )

        # 获取唯一连接
        conn = pool.acquire()

        # 尝试获取第二个连接，应该超时
        with pytest.raises(DBConnectionPoolExhaustedError):
            pool.acquire(timeout=0.5)

        pool.release(conn)
        pool.close_all()

    def test_connection_health_check(self, mock_config, mock_pymysql):
        """测试连接健康检查"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=2,
        )

        # 健康检查应该通过
        assert pool.health_check() is True

        pool.close_all()

    def test_release_invalid_connection(self, mock_config, mock_pymysql):
        """测试归还失效连接"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=1,
        )

        # 创建一个失效连接并获取
        conn = pool.acquire()

        # 模拟连接失效
        conn._alive = False

        # 归还失效连接
        pool.release(conn)

        # 池应该创建新连接补充
        assert len(pool._pool) == 1

        pool.close_all()


class TestHisDataAdapter:
    """测试 HIS 数据适配器基类"""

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

    def test_abstract_class_cannot_instantiate(self, mock_config):
        """测试抽象类不能直接实例化"""
        with pytest.raises(TypeError):
            HisDataAdapter(mock_config)

    def test_subclass_must_implement_abstract_methods(self, mock_config):
        """测试子类必须实现抽象方法"""

        class IncompleteAdapter(HisDataAdapter):
            def connect(self):
                pass

        with pytest.raises(TypeError):
            IncompleteAdapter(mock_config)


class TestMySQLHisAdapter:
    """测试 MySQL HIS 适配器"""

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
            mock_conn.cursor.return_value = MagicMock(
                __enter__=MagicMock(return_value=MagicMock(
                    fetchall=MagicMock(return_value=[]),
                    fetchone=MagicMock(return_value=(1,)),
                    execute=MagicMock(),
                    close=MagicMock(),
                )),
                __exit__=MagicMock(return_value=False),
            )
            mock.connect.return_value = mock_conn
            yield mock

    def test_adapter_initialization(self, mock_config, mock_pymysql):
        """测试适配器初始化"""
        adapter = MySQLHisAdapter(mock_config)
        assert adapter.config == mock_config
        assert adapter._connected is True
        assert adapter.db_pool is not None

    def test_is_connected(self, mock_config, mock_pymysql):
        """测试连接状态检查"""
        adapter = MySQLHisAdapter(mock_config)
        # 初始应该已连接
        assert adapter.is_connected() is True

    def test_disconnect(self, mock_config, mock_pymysql):
        """测试断开连接"""
        adapter = MySQLHisAdapter(mock_config)
        adapter.disconnect()
        assert adapter.is_connected() is False

    def test_execute_query(self, mock_config, mock_pymysql):
        """测试执行查询"""
        adapter = MySQLHisAdapter(mock_config)

        # Mock cursor
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {"patient_id": "P001", "patient_name": "张三"},
        ]
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=MagicMock(
                cursor=MagicMock(return_value=mock_cursor)
            ))
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            result = adapter.execute_query("SELECT * FROM patients")

            assert len(result) == 1
            assert result[0]["patient_id"] == "P001"

    def test_execute_update(self, mock_config, mock_pymysql):
        """测试执行更新"""
        adapter = MySQLHisAdapter(mock_config)

        mock_cursor = MagicMock()
        mock_cursor.rowcount = 1
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            result = adapter.execute_update("UPDATE patients SET name='李四' WHERE id='P001'")

            assert result == 1
            mock_conn.commit.assert_called_once()

    def test_get_patient_pathway_instances(self, mock_config, mock_pymysql):
        """测试获取在院病人路径实例"""
        adapter = MySQLHisAdapter(mock_config)

        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {
                "patient_id": "P001",
                "patient_name": "张三",
                "pathway_id": "CP001",
                "current_step_index": 1,
                "enrolled_at": datetime.now(),
                "step_started_at": datetime.now(),
                "status": "IN_PROGRESS",
                "dept_code": "D001",
                "dept_name": "消化内科",
                "diagnosis": "急性阑尾炎",
            }
        ]
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            result = adapter.get_patient_pathway_instances()

            assert len(result) == 1
            assert result[0]["patient_id"] == "P001"
            assert result[0]["dept_code"] == "D001"

    def test_get_patient_pathway_instances_with_dept_filter(self, mock_config, mock_pymysql):
        """测试按科室筛选获取在院病人"""
        adapter = MySQLHisAdapter(mock_config)

        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            result = adapter.get_patient_pathway_instances(dept_code="D002")

            # 验证 SQL 包含科室筛选 (execute 被调用两次: health_check + 实际查询)
            assert mock_cursor.execute.call_count >= 1
            # 检查最后一次调用包含 dept_code 筛选
            last_call = mock_cursor.execute.call_args
            assert "dept_code = %s" in last_call[0][0]
            assert last_call[0][1] == ("D002",)

    def test_get_clinical_events(self, mock_config, mock_pymysql):
        """测试获取病人临床事件"""
        adapter = MySQLHisAdapter(mock_config)

        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {
                "event_id": "E001",
                "patient_id": "P001",
                "pathway_id": "CP001",
                "event_type": "ORDER_PLACED",
                "step_id": "S001",
                "action": "血常规",
                "actor": "王医生",
                "timestamp": datetime.now(),
                "notes": None,
            }
        ]
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)

        with patch.object(adapter._pool, 'connection') as mock_pool_conn:
            mock_conn = MagicMock()
            mock_conn.cursor.return_value = mock_cursor
            mock_pool_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
            mock_pool_conn.return_value.__exit__ = MagicMock(return_value=False)

            result = adapter.get_clinical_events(patient_id="P001")

            assert len(result) == 1
            assert result[0]["event_id"] == "E001"
            assert result[0]["action"] == "血常规"

    def test_health_check(self, mock_config, mock_pymysql):
        """测试健康检查"""
        adapter = MySQLHisAdapter(mock_config)

        with patch.object(adapter._pool, 'health_check', return_value=True):
            assert adapter.health_check() is True

        with patch.object(adapter._pool, 'health_check', return_value=False):
            assert adapter.health_check() is False


class TestPostgreSQLHisAdapter:
    """测试 PostgreSQL HIS 适配器"""

    @pytest.fixture
    def mock_config(self):
        """创建测试配置"""
        return ConnectionConfig(
            host="localhost",
            port=5432,
            user="test_user",
            password="test_pass",
            database="test_db",
            db_type="postgresql",
        )

    @pytest.fixture
    def mock_psycopg2(self):
        """Mock psycopg2 模块"""
        with patch("src.adapters.his_adapter.psycopg2") as mock:
            mock_conn = MagicMock()
            mock_conn.ping.return_value = None
            mock.connect.return_value = mock_conn
            yield mock

    def test_adapter_initialization(self, mock_config, mock_psycopg2):
        """测试适配器初始化"""
        adapter = PostgreSQLHisAdapter(mock_config)
        assert adapter.config.db_type == "postgresql"
        assert adapter._connected is True
        assert adapter.db_pool is not None

    def test_is_connected(self, mock_config, mock_psycopg2):
        """测试连接状态检查"""
        adapter = PostgreSQLHisAdapter(mock_config)
        assert adapter.is_connected() is True

    def test_disconnect(self, mock_config, mock_psycopg2):
        """测试断开连接"""
        adapter = PostgreSQLHisAdapter(mock_config)
        adapter.disconnect()
        assert adapter.is_connected() is False


class TestThreadSafety:
    """测试线程安全"""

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

    def test_concurrent_acquire_release(self, mock_config, mock_pymysql):
        """测试并发获取和归还"""
        pool = DBConnectionPool(
            config=mock_config,
            pool_size=5,
            max_overflow=20,
        )

        results = []
        errors = []

        def worker():
            try:
                conn = pool.acquire(timeout=5.0)
                time.sleep(0.1)  # 模拟使用
                pool.release(conn)
                results.append(True)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(20)]

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 20

        pool.close_all()