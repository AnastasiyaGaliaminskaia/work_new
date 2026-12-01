

import argparse
import statistics
import time

import psutil
from sqlalchemy import text

from prime.config import get_engine
from prime.reports import get_variant_params


SQL = text("""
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
            SUM(amount) FILTER (
                WHERE status = 'success'
            ), 0
        ) AS revenue_rubles
    FROM prime.payments
    WHERE paid_at >= (
        CAST(:first_day AS date) AT TIME ZONE 'UTC'
    )
      AND paid_at < (
        (CAST(:last_day AS date) + 1) AT TIME ZONE 'UTC'
    )
    GROUP BY 1
)
SELECT
    days.day,
    COALESCE(daily.attempts, 0) AS attempts,
    COALESCE(daily.successful, 0) AS successful,
    ROUND(
        COALESCE(daily.revenue_rubles, 0) * 100
    )::bigint AS revenue_kopecks
FROM days
LEFT JOIN daily ON days.day = daily.day
ORDER BY days.day
""")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", type=int, required=True)
    args = parser.parse_args()

    first_day, last_day, _ = get_variant_params(args.variant)

    params = {
        "first_day": first_day,
        "last_day": last_day,
    }

    engine = get_engine()
    process = psutil.Process()
    times = []

    try:
        with engine.connect() as conn:
            conn.execute(text("SET TIME ZONE 'UTC'"))

            conn.execute(SQL, params).fetchall()

            for i in range(3):
                start = time.perf_counter()

                rows = conn.execute(SQL, params).fetchall()

                elapsed = (time.perf_counter() - start) * 1000
                times.append(elapsed)

                print(f"Повтор {i + 1}: {elapsed:.2f} мс")

            print("Количество строк:", len(rows))

        print(
            "Медиана:",
            round(statistics.median(times), 2),
            "мс"
        )
        print(
            "Пиковая память:",
            round(
                process.memory_info().peak_wset / 2**20,
                2
            ),
            "МиБ"
        )

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
