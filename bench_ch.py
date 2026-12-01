

import argparse
import os
import statistics
import time

import clickhouse_connect
import psutil
from dotenv import load_dotenv

from prime.reports import get_variant_params


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", type=int, required=True)
    args = parser.parse_args()

    first_day, last_day, _ = get_variant_params(args.variant)
    end_exclusive = last_day + __import__("datetime").timedelta(days=1)

    load_dotenv(override=True)

    ch = clickhouse_connect.get_client(
        host=os.environ["CH_HOST"],
        port=int(os.environ["CH_PORT"]),
        username=os.environ["CH_USER"],
        password=os.environ["CH_PASSWORD"],
        database=os.environ["CH_DATABASE"],
        secure=os.getenv("CH_SECURE", "1") == "1"
    )

    process = psutil.Process()
    times = []

    sql = """
    WITH
        days AS (
            SELECT toDate({first_day:Date}) + number AS day
            FROM numbers(7)
        ),
        daily AS (
            SELECT
                toDate(toTimeZone(paid_at, 'UTC')) AS day,
                count() AS attempts,
                countIf(status = 'success') AS successful,
                sumIf(amount, status = 'success') AS revenue_rubles
            FROM prime.payments
            WHERE paid_at >= toDateTime(
                concat(toString({first_day:Date}), ' 00:00:00'),
                'UTC'
            )
              AND paid_at < toDateTime(
                concat(toString({end_day:Date}), ' 00:00:00'),
                'UTC'
            )
            GROUP BY day
        )
    SELECT
        days.day,
        ifNull(daily.attempts, 0) AS attempts,
        ifNull(daily.successful, 0) AS successful,
        toInt64(round(ifNull(daily.revenue_rubles, 0) * 100))
            AS revenue_kopecks
    FROM days
    LEFT JOIN daily ON days.day = daily.day
    ORDER BY days.day
    """

    parameters = {
        "first_day": first_day,
        "end_day": end_exclusive,
    }

    try:
        ch.query(sql, parameters=parameters)

        for i in range(3):
            start = time.perf_counter()

            result = ch.query(sql, parameters=parameters)
            rows = result.result_rows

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
        ch.close()


if __name__ == "__main__":
    main()
