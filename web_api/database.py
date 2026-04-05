"""
Web API 数据库连接管理
"""
import sqlite3
from pathlib import Path
from typing import Optional

# 数据库路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "pathways.db"


def get_db_connection() -> sqlite3.Connection:
    """
    获取数据库连接

    Returns:
        SQLite 数据库连接
    """
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_db_path() -> Path:
    """获取数据库路径"""
    return DB_PATH