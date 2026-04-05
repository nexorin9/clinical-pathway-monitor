"""
HIS 数据适配层基类和数据库连接
实现 HisDataAdapter 抽象基类、MySQL/PostgreSQL 具体实现、连接池管理
"""
import threading
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pymysql
import psycopg2

from src.logging_config import get_logger

logger = get_logger(__name__)


class DBConnectionError(Exception):
    """数据库连接异常"""
    pass


class DBConnectionPoolExhaustedError(Exception):
    """连接池耗尽异常"""
    pass


@dataclass
class ConnectionConfig:
    """连接配置"""
    host: str
    port: int
    user: str
    password: str
    database: str
    db_type: str = "mysql"  # mysql 或 postgresql
    charset: str = "utf8mb4"
    connect_timeout: int = 10
    read_timeout: int = 30
    write_timeout: int = 30


class DBConnectionPool:
    """
    数据库连接池

    管理数据库连接的租借/归还，支持超时处理和连接健康检查
    """

    def __init__(
        self,
        config: ConnectionConfig,
        pool_size: int = 5,
        max_overflow: int = 10,
        pool_timeout: float = 30.0,
        pool_recycle: int = 3600,
    ):
        self.config = config
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self.pool_timeout = pool_timeout
        self.pool_recycle = pool_recycle

        self._pool: List[Any] = []
        self._in_use: Dict[int, Any] = {}
        self._lock = threading.Lock()
        self._overflow_count = 0

        # 初始化连接池
        self._initialize_pool()

    def _initialize_pool(self) -> None:
        """初始化连接池，创建初始数量的连接"""
        for _ in range(self.pool_size):
            conn = self._create_connection()
            if conn:
                self._pool.append(conn)

    def _create_connection(self) -> Any:
        """创建新的数据库连接"""
        try:
            if isinstance(self.config, ConnectionConfig):
                if self.config.db_type == "mysql":
                    # 使用 pymysql 连接 MySQL
                    conn = pymysql.connect(
                        host=self.config.host,
                        port=self.config.port,
                        user=self.config.user,
                        password=self.config.password,
                        database=self.config.database,
                        charset=self.config.charset,
                        connect_timeout=self.config.connect_timeout,
                        read_timeout=self.config.read_timeout,
                        write_timeout=self.config.write_timeout,
                        autocommit=False,
                    )
                    logger.debug(f"创建新 MySQL 连接: {self.config.host}:{self.config.port}/{self.config.database}")
                    return conn
                elif self.config.db_type == "postgresql":
                    # 使用 psycopg2 连接 PostgreSQL
                    conn = psycopg2.connect(
                        host=self.config.host,
                        port=self.config.port,
                        user=self.config.user,
                        password=self.config.password,
                        dbname=self.config.database,
                        connect_timeout=self.config.connect_timeout,
                    )
                    logger.debug(f"创建新 PostgreSQL 连接: {self.config.host}:{self.config.port}/{self.config.database}")
                    return conn
                else:
                    raise DBConnectionError(f"不支持的数据库类型: {self.config.db_type}")
            else:
                raise DBConnectionError(f"不支持的配置类型: {type(self.config)}")
        except Exception as e:
            logger.error(f"创建数据库连接失败: {e}")
            raise DBConnectionError(f"创建连接失败: {e}")

    def acquire(self, timeout: Optional[float] = None) -> Any:
        """
        从池中获取一个连接

        Args:
            timeout: 获取超时时间（秒），None 表示使用池默认值

        Returns:
            数据库连接对象

        Raises:
            DBConnectionPoolExhaustedError: 连接池耗尽且溢出已达上限
            DBConnectionError: 获取连接超时
        """
        timeout = timeout or self.pool_timeout
        deadline = time.time() + timeout

        while True:
            with self._lock:
                # 尝试从空闲池获取连接
                if self._pool:
                    conn = self._pool.pop()
                    # 验证连接是否有效
                    if self._is_connection_alive(conn):
                        self._in_use[id(conn)] = conn
                        logger.debug(f"获取连接 from pool (空闲: {len(self._pool)}, 使用中: {len(self._in_use)})")
                        return conn
                    else:
                        # 连接已失效，关闭并创建新的
                        self._close_connection(conn)
                        conn = self._create_connection()
                        self._in_use[id(conn)] = conn
                        logger.debug(f"获取新连接替换失效连接")
                        return conn

                # 池为空，检查是否可以创建溢出连接
                if self._overflow_count < self.max_overflow:
                    try:
                        conn = self._create_connection()
                        self._in_use[id(conn)] = conn
                        self._overflow_count += 1
                        logger.debug(f"创建溢出连接 (溢出: {self._overflow_count}/{self.max_overflow})")
                        return conn
                    except DBConnectionError:
                        raise

                # 检查超时
                if time.time() >= deadline:
                    raise DBConnectionPoolExhaustedError(
                        f"获取连接超时 ({timeout}s)，池耗尽"
                    )

                # 等待并重试
                time.sleep(0.1)

    def release(self, conn: Any) -> None:
        """
        归还连接到池中

        Args:
            conn: 数据库连接对象
        """
        with self._lock:
            conn_id = id(conn)
            if conn_id in self._in_use:
                del self._in_use[conn_id]

                # 检查连接是否有效
                if self._is_connection_alive(conn):
                    # 检查是否为溢出连接，恢复到池中
                    if len(self._pool) < self.pool_size:
                        self._pool.append(conn)
                        logger.debug(f"归还连接到池 (空闲: {len(self._pool)}, 使用中: {len(self._in_use)})")
                    else:
                        # 池已满，关闭溢出连接
                        self._close_connection(conn)
                        self._overflow_count = max(0, self._overflow_count - 1)
                        logger.debug(f"关闭溢出连接 (溢出: {self._overflow_count})")
                else:
                    # 连接已失效，关闭并尝试创建新连接补充到池中
                    self._close_connection(conn)
                    self._overflow_count = max(0, self._overflow_count - 1)
                    logger.debug(f"关闭失效连接")

                    # 尝试创建新连接补充到池中
                    if len(self._pool) < self.pool_size:
                        try:
                            new_conn = self._create_connection()
                            self._pool.append(new_conn)
                            logger.debug(f"补充新连接到池")
                        except DBConnectionError:
                            logger.warning(f"无法补充新连接: {e}")

    @contextmanager
    def connection(self, timeout: Optional[float] = None):
        """
        上下文管理器，自动获取和归还连接

        Usage:
            with pool.connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                result = cursor.fetchone()
        """
        conn = self.acquire(timeout)
        try:
            yield conn
        finally:
            self.release(conn)

    def _is_connection_alive(self, conn: Any) -> bool:
        """检查连接是否有效"""
        try:
            conn.ping(reconnect=False)
            return True
        except Exception:
            return False

    def _close_connection(self, conn: Any) -> None:
        """关闭连接"""
        try:
            conn.close()
        except Exception as e:
            logger.debug(f"关闭连接时出错: {e}")

    def health_check(self) -> bool:
        """
        健康检查：尝试获取一个连接并执行简单查询

        Returns:
            True 表示健康，False 表示不健康
        """
        try:
            with self.connection(timeout=5.0) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                cursor.fetchone()
                cursor.close()
                return True
        except Exception as e:
            logger.warning(f"健康检查失败: {e}")
            return False

    def close_all(self) -> None:
        """关闭所有连接"""
        with self._lock:
            # 关闭所有空闲连接
            for conn in self._pool:
                self._close_connection(conn)
            self._pool.clear()

            # 关闭所有使用中的连接
            for conn in self._in_use.values():
                self._close_connection(conn)
            self._in_use.clear()

            self._overflow_count = 0
            logger.info("连接池已关闭")


class HisDataAdapter(ABC):
    """
    HIS 数据适配器抽象基类

    定义连接HIS数据库的标准接口
    """

    def __init__(self, config: ConnectionConfig, pool: Optional[DBConnectionPool] = None):
        self.config = config
        self._pool = pool
        self._connected = False
        self._lock = threading.Lock()

    @property
    def db_pool(self) -> Optional[DBConnectionPool]:
        """获取连接池"""
        return self._pool

    @abstractmethod
    def connect(self) -> None:
        """建立数据库连接"""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """断开数据库连接"""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """检查是否已连接"""
        pass

    @abstractmethod
    def execute_query(self, sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """
        执行查询SQL

        Args:
            sql: SQL 查询语句
            params: 查询参数

        Returns:
            查询结果列表（字典格式）
        """
        pass

    @abstractmethod
    def execute_update(self, sql: str, params: Optional[tuple] = None) -> int:
        """
        执行更新SQL（INSERT/UPDATE/DELETE）

        Args:
            sql: SQL 语句
            params: 参数

        Returns:
            影响行数
        """
        pass

    @abstractmethod
    def get_patient_pathway_instances(self, dept_code: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取在院病人路径实例

        Args:
            dept_code: 科室编码，None 表示所有科室

        Returns:
            病人路径实例列表
        """
        pass

    @abstractmethod
    def get_clinical_events(
        self,
        patient_id: str,
        pathway_id: Optional[str] = None,
        from_time: Optional[str] = None,
        to_time: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取病人临床事件

        Args:
            patient_id: 病人ID
            pathway_id: 路径ID，None 表示所有路径
            from_time: 开始时间（ISO格式）
            to_time: 结束时间（ISO格式）

        Returns:
            临床事件列表
        """
        pass

    def health_check(self) -> bool:
        """
        健康检查：检查数据库连接是否正常

        Returns:
            True 表示健康，False 表示不健康
        """
        if self._pool:
            return self._pool.health_check()
        return self.is_connected()


class MySQLHisAdapter(HisDataAdapter):
    """
    MySQL HIS 适配器

    实现连接 MySQL 数据库的具体逻辑
    """

    def __init__(self, config: ConnectionConfig, pool_size: int = 5):
        # 创建连接池
        pool = DBConnectionPool(
            config=config,
            pool_size=pool_size,
            max_overflow=10,
            pool_timeout=30.0,
        )
        super().__init__(config, pool)
        self._connected = True

    def connect(self) -> None:
        """建立数据库连接"""
        with self._lock:
            if self._pool:
                # 尝试获取一个连接来验证连接
                try:
                    with self._pool.connection(timeout=5.0) as conn:
                        cursor = conn.cursor()
                        cursor.execute("SELECT 1")
                        cursor.fetchone()
                        cursor.close()
                        self._connected = True
                        logger.info(f"MySQL 连接成功: {self.config.host}:{self.config.port}/{self.config.database}")
                except Exception as e:
                    self._connected = False
                    raise DBConnectionError(f"MySQL 连接失败: {e}")
            else:
                raise DBConnectionError("连接池未初始化")

    def disconnect(self) -> None:
        """断开数据库连接"""
        with self._lock:
            if self._pool:
                self._pool.close_all()
            self._connected = False
            logger.info("MySQL 连接已断开")

    def is_connected(self) -> bool:
        """检查是否已连接"""
        if not self._connected or not self._pool:
            return False
        return self._pool.health_check()

    def execute_query(self, sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """执行查询SQL"""
        if not self.is_connected():
            self.connect()

        try:
            with self._pool.connection() as conn:
                cursor = conn.cursor(pymysql.cursors.DictCursor)
                cursor.execute(sql, params or ())
                results = cursor.fetchall()
                cursor.close()
                return list(results)
        except Exception as e:
            logger.error(f"查询执行失败: {sql}, 错误: {e}")
            raise DBConnectionError(f"查询执行失败: {e}")

    def execute_update(self, sql: str, params: Optional[tuple] = None) -> int:
        """执行更新SQL"""
        if not self.is_connected():
            self.connect()

        try:
            with self._pool.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, params or ())
                conn.commit()
                affected = cursor.rowcount
                cursor.close()
                return affected
        except Exception as e:
            logger.error(f"更新执行失败: {sql}, 错误: {e}")
            if conn:
                conn.rollback()
            raise DBConnectionError(f"更新执行失败: {e}")

    def get_patient_pathway_instances(self, dept_code: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取在院病人路径实例

        TODO: 根据实际 HIS 数据库 schema 调整 SQL
        当前使用模拟表结构
        """
        sql = """
        SELECT
            patient_id,
            patient_name,
            pathway_id,
            current_step_index,
            enrolled_at,
            step_started_at,
            status,
            dept_code,
            dept_name,
            diagnosis
        FROM patient_pathway_instances
        WHERE status IN ('ENROLLED', 'IN_PROGRESS')
        """
        params = None

        if dept_code:
            sql += " AND dept_code = %s"
            params = (dept_code,)

        return self.execute_query(sql, params)

    def get_clinical_events(
        self,
        patient_id: str,
        pathway_id: Optional[str] = None,
        from_time: Optional[str] = None,
        to_time: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取病人临床事件

        TODO: 根据实际 HIS 数据库 schema 调整 SQL
        """
        sql = """
        SELECT
            event_id,
            patient_id,
            pathway_id,
            event_type,
            step_id,
            action,
            actor,
            timestamp,
            notes
        FROM clinical_events
        WHERE patient_id = %s
        """
        params = [patient_id]

        if pathway_id:
            sql += " AND pathway_id = %s"
            params.append(pathway_id)

        if from_time:
            sql += " AND timestamp >= %s"
            params.append(from_time)

        if to_time:
            sql += " AND timestamp <= %s"
            params.append(to_time)

        sql += " ORDER BY timestamp ASC"

        return self.execute_query(sql, tuple(params))


class PollingState:
    """轮询状态"""

    def __init__(self):
        self.last_poll_timestamp: Optional[str] = None
        self.events_since_last_poll: int = 0
        self.total_events_pulled: int = 0
        self.is_running: bool = False
        self._lock = threading.Lock()

    def update(self, timestamp: str, count: int) -> None:
        """更新轮询状态"""
        with self._lock:
            self.last_poll_timestamp = timestamp
            self.events_since_last_poll = count
            self.total_events_pulled += count

    def get_last_timestamp(self) -> Optional[str]:
        """获取上次轮询时间"""
        with self._lock:
            return self.last_poll_timestamp

    def set_running(self, running: bool) -> None:
        """设置运行状态"""
        with self._lock:
            self.is_running = running


class HisEventPoller(ABC):
    """
    HIS 事件轮询器抽象基类

    定义轮询 HIS 事件的标准接口
    """

    def __init__(self, adapter: HisDataAdapter):
        self.adapter = adapter

    @abstractmethod
    def poll_events(
        self, last_poll_timestamp: Optional[str] = None
    ) -> tuple[List[Dict[str, Any]], str]:
        """
        轮询新事件

        Args:
            last_poll_timestamp: 上次轮询时间（ISO格式），None 表示首次轮询

        Returns:
            (事件列表, 当前轮询时间戳)
        """
        pass

    @abstractmethod
    def get_new_events(
        self, last_poll_timestamp: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取自上次轮询以来的新事件（增量查询）

        Args:
            last_poll_timestamp: 上次轮询时间（ISO格式），None 表示首次轮询

        Returns:
            新事件列表
        """
        pass


class MySQLEventPoller(HisEventPoller):
    """
    MySQL 事件轮询器

    实现基于 MySQL 的增量事件查询
    """

    def __init__(self, adapter: MySQLHisAdapter):
        super().__init__(adapter)
        self._last_query_timestamp: Optional[str] = None

    def poll_events(
        self, last_poll_timestamp: Optional[str] = None
    ) -> tuple[List[Dict[str, Any]], str]:
        """
        轮询新事件（首次全量 + 后续增量）

        Args:
            last_poll_timestamp: 上次轮询时间（ISO格式），None 表示首次轮询

        Returns:
            (事件列表, 当前轮询时间戳)
        """
        from datetime import datetime

        current_timestamp = datetime.now().isoformat()

        if last_poll_timestamp is None:
            # 首次轮询，返回所有未处理事件（模拟：最近24小时）
            sql = """
            SELECT
                event_id,
                patient_id,
                pathway_id,
                event_type,
                step_id,
                action,
                actor,
                timestamp,
                notes
            FROM clinical_events
            WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
            ORDER BY timestamp ASC
            LIMIT 1000
            """
        else:
            # 增量查询：只获取自上次轮询以来的新事件
            sql = """
            SELECT
                event_id,
                patient_id,
                pathway_id,
                event_type,
                step_id,
                action,
                actor,
                timestamp,
                notes
            FROM clinical_events
            WHERE timestamp > %s
            ORDER BY timestamp ASC
            LIMIT 1000
            """

        try:
            if last_poll_timestamp:
                events = self.adapter.execute_query(sql, (last_poll_timestamp,))
            else:
                events = self.adapter.execute_query(sql, None)
            return events, current_timestamp
        except Exception as e:
            logger.error(f"轮询事件失败: {e}")
            return [], current_timestamp

    def get_new_events(
        self, last_poll_timestamp: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取自上次轮询以来的新事件（增量查询）

        Args:
            last_poll_timestamp: 上次轮询时间（ISO格式），None 表示首次轮询

        Returns:
            新事件列表
        """
        events, _ = self.poll_events(last_poll_timestamp)
        return events


class PollingScheduler:
    """
    HIS 事件轮询调度器

    管理轮询间隔、心跳、超时、优雅停止
    支持 Ctrl+C (SIGINT) 和 SIGTERM 优雅退出
    """

    def __init__(
        self,
        poller: HisEventPoller,
        poll_interval_seconds: float = 30.0,
        heartbeat_interval_seconds: float = 60.0,
        timeout_seconds: Optional[float] = None,
        on_events_callback: Optional[callable] = None,
        on_heartbeat_callback: Optional[callable] = None,
        on_stop_callback: Optional[callable] = None,
    ):
        """
        初始化轮询调度器

        Args:
            poller: 事件轮询器实例
            poll_interval_seconds: 轮询间隔（秒）
            heartbeat_interval_seconds: 心跳间隔（秒）
            timeout_seconds: 总体超时时间（秒），None 表示不超时
            on_events_callback: 事件回调函数，签名: (events: List[Dict], polling_state: PollingState) -> None
            on_heartbeat_callback: 心跳回调函数，签名: (polling_state: PollingState) -> None
            on_stop_callback: 停止回调函数，签名: (polling_state: PollingState, reason: str) -> None
        """
        self.poller = poller
        self.poll_interval = poll_interval_seconds
        self.heartbeat_interval = heartbeat_interval_seconds
        self.timeout = timeout_seconds
        self.on_events_callback = on_events_callback
        self.on_heartbeat_callback = on_heartbeat_callback
        self.on_stop_callback = on_stop_callback

        self._state = PollingState()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._heartbeat_counter: int = 0
        self._poll_count: int = 0

        # 注册信号处理器（仅在主线程有效）
        self._setup_signal_handlers()

    def _setup_signal_handlers(self) -> None:
        """设置信号处理器"""
        import signal

        def sigint_handler(signum, frame):
            logger.info("收到 SIGINT (Ctrl+C)，准备优雅停止...")
            self.stop("SIGINT received")

        def sigterm_handler(signum, frame):
            logger.info("收到 SIGTERM，准备优雅停止...")
            self.stop("SIGTERM received")

        try:
            signal.signal(signal.SIGINT, sigint_handler)
            signal.signal(signal.SIGTERM, sigterm_handler)
        except (ValueError, OSError):
            # 非主线程或Windows环境不支持信号
            logger.debug("信号处理器设置失败（非主线程或Windows环境）")

    def poll_once(self) -> List[Dict[str, Any]]:
        """
        执行一次轮询

        Returns:
            轮询到的新事件列表
        """
        last_ts = self._state.get_last_timestamp()
        events, current_ts = self.poller.poll_events(last_ts)

        self._state.update(current_ts, len(events))
        self._poll_count += 1

        if events:
            logger.info(
                f"第 {self._poll_count} 次轮询: 获取 {len(events)} 个新事件 "
                f"(累计: {self._state.total_events_pulled})"
            )
        else:
            logger.debug(f"第 {self._poll_count} 次轮询: 无新事件")

        return events

    def poll_until_stop(self) -> None:
        """
        持续轮询直到收到停止信号

        每次轮询后等待 poll_interval 秒，
        每 heartbeat_interval 秒触发一次心跳回调
        """
        import time
        from datetime import datetime

        logger.info(
            f"启动轮询调度器: 间隔={self.poll_interval}s, "
            f"心跳={self.heartbeat_interval}s, 超时={'无' if self.timeout is None else f'{self.timeout}s'}"
        )

        self._state.set_running(True)
        start_time = time.time()
        last_heartbeat_time = start_time

        while not self._stop_event.is_set():
            # 检查超时
            if self.timeout is not None:
                elapsed = time.time() - start_time
                if elapsed >= self.timeout:
                    logger.info(f"轮询超时 ({elapsed:.1f}s)，停止")
                    self.stop("Timeout")
                    break

            try:
                # 执行一次轮询
                events = self.poll_once()

                # 触发事件回调
                if events and self.on_events_callback:
                    try:
                        self.on_events_callback(events, self._state)
                    except Exception as e:
                        logger.error(f"事件回调执行失败: {e}")

                # 检查是否需要心跳
                current_time = time.time()
                if current_time - last_heartbeat_time >= self.heartbeat_interval:
                    logger.debug(f"心跳: 累计轮询 {self._poll_count} 次, 总事件 {self._state.total_events_pulled}")
                    if self.on_heartbeat_callback:
                        try:
                            self.on_heartbeat_callback(self._state)
                        except Exception as e:
                            logger.error(f"心跳回调执行失败: {e}")
                    last_heartbeat_time = current_time
                    self._heartbeat_counter += 1

                # 等待下一个轮询间隔
                # 使用 poll_until_stop 会阻塞，使用 poll_once 不会
                # 这里检查停止事件，允许快速响应
                if not self._stop_event.is_set():
                    self._stop_event.wait(timeout=self.poll_interval)

            except Exception as e:
                logger.error(f"轮询循环异常: {e}")
                if self._stop_event.is_set():
                    break
                time.sleep(1)  # 异常时短暂等待

        self._state.set_running(False)
        stop_reason = "Completed" if self._stop_event.is_set() else "Unknown"
        logger.info(f"轮询调度器已停止: {stop_reason}")

        if self.on_stop_callback:
            try:
                self.on_stop_callback(self._state, stop_reason)
            except Exception as e:
                logger.error(f"停止回调执行失败: {e}")

    def pause(self) -> None:
        """暂停轮询"""
        if not self._pause_event.is_set():
            logger.info("暂停轮询")
            self._pause_event.set()

    def resume(self) -> None:
        """恢复轮询"""
        if self._pause_event.is_set():
            logger.info("恢复轮询")
            self._pause_event.clear()

    def stop(self, reason: str = "Manual") -> None:
        """
        停止轮询

        Args:
            reason: 停止原因
        """
        logger.info(f"停止轮询调度器: {reason}")
        self._stop_event.set()

    def is_running(self) -> bool:
        """检查是否正在运行"""
        return self._state.is_running and not self._stop_event.is_set()

    def get_state(self) -> PollingState:
        """获取当前轮询状态"""
        return self._state


class PostgreSQLHisAdapter(HisDataAdapter):
    """
    PostgreSQL HIS 适配器

    实现连接 PostgreSQL 数据库的具体逻辑
    """

    def __init__(self, config: ConnectionConfig, pool_size: int = 5):
        # 确保配置使用 PostgreSQL 类型
        if not hasattr(config, 'db_type') or config.db_type != "postgresql":
            config = ConnectionConfig(
                host=config.host,
                port=config.port,
                user=config.user,
                password=config.password,
                database=config.database,
                db_type="postgresql",
                charset="utf8",
                connect_timeout=config.connect_timeout,
                read_timeout=config.read_timeout,
                write_timeout=config.write_timeout,
            )
        # 创建连接池
        pool = DBConnectionPool(
            config=config,
            pool_size=pool_size,
            max_overflow=10,
            pool_timeout=30.0,
        )
        super().__init__(config, pool)
        self._connected = True

    def connect(self) -> None:
        """建立数据库连接"""
        with self._lock:
            if self._pool:
                try:
                    with self._pool.connection(timeout=5.0) as conn:
                        cursor = conn.cursor()
                        cursor.execute("SELECT 1")
                        cursor.fetchone()
                        cursor.close()
                        self._connected = True
                        logger.info(f"PostgreSQL 连接成功: {self.config.host}:{self.config.port}/{self.config.database}")
                except Exception as e:
                    self._connected = False
                    raise DBConnectionError(f"PostgreSQL 连接失败: {e}")
            else:
                raise DBConnectionError("连接池未初始化")

    def disconnect(self) -> None:
        """断开数据库连接"""
        with self._lock:
            if self._pool:
                self._pool.close_all()
            self._connected = False
            logger.info("PostgreSQL 连接已断开")

    def is_connected(self) -> bool:
        """检查是否已连接"""
        if not self._connected or not self._pool:
            return False
        return self._pool.health_check()

    def execute_query(self, sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """执行查询SQL"""
        if not self.is_connected():
            self.connect()

        try:
            with self._pool.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, params or ())
                # 获取列名
                columns = [desc[0] for desc in cursor.description]
                results = cursor.fetchall()
                cursor.close()
                # 转换为字典列表
                return [dict(zip(columns, row)) for row in results]
        except Exception as e:
            logger.error(f"查询执行失败: {sql}, 错误: {e}")
            raise DBConnectionError(f"查询执行失败: {e}")

    def execute_update(self, sql: str, params: Optional[tuple] = None) -> int:
        """执行更新SQL"""
        if not self.is_connected():
            self.connect()

        try:
            with self._pool.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, params or ())
                conn.commit()
                affected = cursor.rowcount
                cursor.close()
                return affected
        except Exception as e:
            logger.error(f"更新执行失败: {sql}, 错误: {e}")
            if conn:
                conn.rollback()
            raise DBConnectionError(f"更新执行失败: {e}")

    def get_patient_pathway_instances(self, dept_code: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取在院病人路径实例

        TODO: 根据实际 HIS 数据库 schema 调整 SQL
        """
        sql = """
        SELECT
            patient_id,
            patient_name,
            pathway_id,
            current_step_index,
            enrolled_at,
            step_started_at,
            status,
            dept_code,
            dept_name,
            diagnosis
        FROM patient_pathway_instances
        WHERE status IN ('ENROLLED', 'IN_PROGRESS')
        """
        params = None

        if dept_code:
            sql += " AND dept_code = %s"
            params = (dept_code,)

        return self.execute_query(sql, params)

    def get_clinical_events(
        self,
        patient_id: str,
        pathway_id: Optional[str] = None,
        from_time: Optional[str] = None,
        to_time: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取病人临床事件

        TODO: 根据实际 HIS 数据库 schema 调整 SQL
        """
        sql = """
        SELECT
            event_id,
            patient_id,
            pathway_id,
            event_type,
            step_id,
            action,
            actor,
            timestamp,
            notes
        FROM clinical_events
        WHERE patient_id = %s
        """
        params = [patient_id]

        if pathway_id:
            sql += " AND pathway_id = %s"
            params.append(pathway_id)

        if from_time:
            sql += " AND timestamp >= %s"
            params.append(from_time)

        if to_time:
            sql += " AND timestamp <= %s"
            params.append(to_time)

        sql += " ORDER BY timestamp ASC"

        return self.execute_query(sql, tuple(params))