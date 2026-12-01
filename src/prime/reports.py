
"""Формирование недельного отчёта по платежам и курсам ЦБ."""

from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
from sqlalchemy import text

from prime.config import get_engine
from prime.cbr import load_cbr_rate
from prime.storage import init_db, get_rate


BASE_DATE = date(2025, 4, 7)
CURRENCIES = ["USD", "CNY", "JPY"]



def get_variant_params(variant: int):
    """Получить даты и валюту варианта из учебной PostgreSQL."""

    if variant < 1:
        raise ValueError("Номер варианта должен быть положительным")

    sql = text("""
        SELECT
            variant,
            DATE '2025-04-07' + (variant::int - 1) AS first_day,
            DATE '2025-04-07' + (variant::int + 5) AS last_day,
            (ARRAY['USD', 'CNY', 'JPY'])
                [(variant::int - 1) % 3 + 1] AS currency
        FROM prime.hw3_variants
        WHERE login = current_user
          AND variant::int = :variant
    """)

    engine = get_engine()

    try:
        with engine.connect() as conn:
            row = conn.execute(
                sql,
                {"variant": variant}
            ).mappings().one_or_none()
    finally:
        engine.dispose()

    if row is None:
        raise ValueError(
            f"Вариант {variant} не найден для текущего пользователя"
        )

    return row["first_day"], row["last_day"], row["currency"]


def get_weekly_payments(
    first_day: date,
    last_day: date
) -> pd.DataFrame:
    """Получить ежедневные показатели платежей из PostgreSQL."""

    sql = text("""
        WITH days AS (
            SELECT generate_series(
                CAST(:first_day AS date),
                CAST(:last_day AS date),
                INTERVAL '1 day'
            )::date AS day
        ),
        daily AS (
            SELECT
                (paid_at AT TIME ZONE 'UTC')::date AS day,
                COUNT(*) AS attempts,
                COUNT(*) FILTER (
                    WHERE status = 'success'
                ) AS successful,
                COALESCE(
                    ROUND(
                        SUM(amount) FILTER (
                            WHERE status = 'success'
                        ) * 100
                    ),
                    0
                )::bigint AS revenue_kopecks
            FROM prime.payments
            WHERE
                (paid_at AT TIME ZONE 'UTC')::date
                BETWEEN CAST(:first_day AS date)
                AND CAST(:last_day AS date)
            GROUP BY 1
        )
        SELECT
            days.day::text AS day,
            COALESCE(daily.attempts, 0) AS attempts,
            COALESCE(daily.successful, 0) AS successful,
            COALESCE(daily.revenue_kopecks, 0)
                AS revenue_kopecks
        FROM days
        LEFT JOIN daily ON days.day = daily.day
        ORDER BY days.day
    """)

    engine = get_engine()

    try:
        with engine.connect() as conn:
            payments = pd.read_sql_query(
                sql,
                conn,
                params={
                    "first_day": first_day,
                    "last_day": last_day
                }
            )
    finally:
        engine.dispose()

    return payments


def get_weekly_rates(
    first_day: date,
    last_day: date,
    currency: str
) -> pd.DataFrame:
    """Получить курсы валют за каждый день недели."""

    init_db()

    rates = []

    current_day = first_day

    while current_day <= last_day:

        # Получаем курс или загружаем его с сайта ЦБ
        load_cbr_rate(current_day, currency)

        saved = get_rate(
            current_day.isoformat(),
            currency
        )

        if saved is not None:
            rates.append({
                "day": current_day.isoformat(),
                "currency": currency,
                "rate_date": saved["rate_date"],
                "rate_rub": saved["rate_rub"],
                "rate_error": None
            })
        else:
            rates.append({
                "day": current_day.isoformat(),
                "currency": currency,
                "rate_date": None,
                "rate_rub": None,
                "rate_error": "Курс не получен"
            })

        current_day += timedelta(days=1)

    return pd.DataFrame(rates)


def build_weekly_report(variant: int) -> pd.DataFrame:
    """Сформировать итоговый недельный отчёт."""

    first_day, last_day, currency = get_variant_params(variant)

    print(f"Вариант: {variant}")
    print(f"Период: {first_day} — {last_day}")
    print(f"Валюта: {currency}")

    # 1. Получаем платежи
    payments = get_weekly_payments(
        first_day,
        last_day
    )

    # 2. Получаем курсы ЦБ
    rates = get_weekly_rates(
        first_day,
        last_day,
        currency
    )

    # 3. Объединяем таблицы по дате
    report = payments.merge(
        rates,
        on="day",
        how="left"
    )

    # 4. Пересчитываем выручку в выбранную валюту
    def convert_revenue(row):
        if pd.isna(row["rate_rub"]):
            return None

        revenue_rub = (
            Decimal(int(row["revenue_kopecks"])) / Decimal("100")
        )

        rate = Decimal(str(row["rate_rub"]))

        return float(
            (revenue_rub / rate).quantize(Decimal("0.01"))
        )

    report[f"revenue_{currency.lower()}"] = report.apply(
        convert_revenue,
        axis=1
    )

    return report
