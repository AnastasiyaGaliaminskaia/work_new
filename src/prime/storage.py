
"""Локальное хранилище курсов валют ЦБ."""

import sqlite3

from decimal import Decimal
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"


DB_PATH = DATA_DIR / "currency_rates.sqlite"


def get_connection() -> sqlite3.Connection:
    """Создать подключение к локальной SQLite."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    return sqlite3.connect(DB_PATH)


def init_db() -> None:
    """Создать таблицу курсов, если её ещё нет."""

    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS currency_rates (
                request_date TEXT NOT NULL,
                currency TEXT NOT NULL,
                rate_date TEXT NOT NULL,
                rate_rub TEXT NOT NULL,

                PRIMARY KEY (request_date, currency)
            )
        """)


def get_rate(request_date: str, currency: str):
    """Получить сохранённый курс."""

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT rate_date, rate_rub
            FROM currency_rates
            WHERE request_date = ? AND currency = ?
            """,
            (request_date, currency)
        ).fetchone()

    if row is None:
        return None

    return {
        "rate_date": row[0],
        "rate_rub": Decimal(row[1])
    }


def save_rate(
    request_date: str,
    currency: str,
    rate_date: str,
    rate_rub: Decimal
) -> None:
    """Сохранить курс без создания дубликатов."""

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO currency_rates (
                request_date,
                currency,
                rate_date,
                rate_rub
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(request_date, currency)
            DO NOTHING
            """,
            (
                request_date,
                currency,
                rate_date,
                str(rate_rub)
            )
        )
