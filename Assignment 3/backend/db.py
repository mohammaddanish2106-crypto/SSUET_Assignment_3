"""Database connection helper (MySQL) — pool is created on first use."""
import os
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv

load_dotenv()

_pool = None


def _create_pool():
    return pooling.MySQLConnectionPool(
        pool_name="ssuet_pool",
        pool_size=5,
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "university_library"),
        autocommit=False,
    )


def get_conn():
    global _pool
    if _pool is None:
        _pool = _create_pool()  # raises DatabaseError if MySQL is unreachable
    return _pool.get_connection()
