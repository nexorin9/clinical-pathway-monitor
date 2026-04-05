"""
HIS 数据适配层
"""
from src.adapters.his_adapter import (
    HisDataAdapter,
    MySQLHisAdapter,
    PostgreSQLHisAdapter,
    DBConnectionPool,
    DBConnectionError,
    DBConnectionPoolExhaustedError,
    ConnectionConfig,
    PollingState,
    HisEventPoller,
    MySQLEventPoller,
    PollingScheduler,
)
from src.adapters.mock_data_generator import (
    MockPatientGenerator,
    MockEventGenerator,
    MockScenarioGenerator,
)

__all__ = [
    "HisDataAdapter",
    "MySQLHisAdapter",
    "PostgreSQLHisAdapter",
    "DBConnectionPool",
    "DBConnectionError",
    "DBConnectionPoolExhaustedError",
    "ConnectionConfig",
    "PollingState",
    "HisEventPoller",
    "MySQLEventPoller",
    "PollingScheduler",
    "MockPatientGenerator",
    "MockEventGenerator",
    "MockScenarioGenerator",
]