
"""Загрузка курсов валют Центрального банка РФ."""

import time
import xml.etree.ElementTree as ET

from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests

from prime.storage import init_db, get_rate, save_rate


CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOG_PATH = PROJECT_ROOT / "data" / "cbr_errors.log"


def log_cbr_error(request_date: str, message: str) -> None:
    """Записать ошибку загрузки курса в лог."""

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open(LOG_PATH, "a", encoding="utf-8") as file:
        timestamp = datetime.now().isoformat()
        file.write(f"{timestamp} | {request_date} | {message}\n")


def load_cbr_rate(
    request_day: date,
    currency: str = "CNY"
) -> Decimal | None:
    """Загрузить курс ЦБ и сохранить его в SQLite.

    Возвращает Decimal с курсом или None при ошибке.
    """

    request_date = request_day.isoformat()

    # Инициализируем локальную базу
    init_db()

    # 1. Проверяем, есть ли курс в базе
    existing = get_rate(request_date, currency)

    if existing is not None:
        print(f"{request_date}: курс уже есть — пропускаем")
        return existing["rate_rub"]

    # 2. Формируем запрос к ЦБ
    date_param = request_day.strftime("%d/%m/%Y")

    # 3. Делаем максимум три попытки
    for attempt in range(1, 4):

        try:
            response = requests.get(
                CBR_URL,
                params={"date_req": date_param},
                timeout=10
            )

        except requests.RequestException as error:

            if attempt < 3:
                print(
                    f"{request_date}: ошибка связи, "
                    f"попытка {attempt}/3"
                )
                time.sleep(attempt)
                continue

            log_cbr_error(request_date, str(error))
            print(f"{request_date}: все попытки исчерпаны")
            return None

        # 403 — повторять запрос бессмысленно
        if response.status_code == 403:
            log_cbr_error(
                request_date,
                "HTTP 403: доступ запрещён"
            )
            print(f"{request_date}: HTTP 403")
            return None

        # 429 и 5xx — возможен временный сбой
        if (
            response.status_code == 429
            or 500 <= response.status_code < 600
        ):

            if attempt < 3:
                print(
                    f"{request_date}: HTTP {response.status_code}, "
                    f"повтор {attempt}/3"
                )
                time.sleep(attempt)
                continue

            log_cbr_error(
                request_date,
                f"HTTP {response.status_code}: попытки исчерпаны"
            )
            print(f"{request_date}: курс не получен")
            return None

        # Остальные HTTP-ошибки
        try:
            response.raise_for_status()

        except requests.HTTPError as error:
            log_cbr_error(request_date, str(error))
            print(f"{request_date}: {error}")
            return None

        # 4. Разбираем XML
        try:
            root = ET.fromstring(response.content)

            currency_node = next(
                (
                    item for item in root.findall("Valute")
                    if item.findtext("CharCode") == currency
                ),
                None
            )

            if currency_node is None:
                raise ValueError(
                    f"Валюта {currency} не найдена"
                )

            actual_date = datetime.strptime(
                root.attrib["Date"],
                "%d.%m.%Y"
            ).date()

            rate_text = currency_node.findtext("VunitRate")

            if not rate_text:
                raise ValueError("Не найдено значение курса")

            rate_value = Decimal(
                rate_text.replace(",", ".")
            )

        except (
            ET.ParseError,
            ValueError,
            KeyError,
            InvalidOperation
        ) as error:

            log_cbr_error(request_date, str(error))
            print(f"{request_date}: ошибка XML — {error}")
            return None

        # 5. Сохраняем результат через storage.py
        save_rate(
            request_date=request_date,
            currency=currency,
            rate_date=actual_date.isoformat(),
            rate_rub=rate_value
        )

        print(
            f"{request_date}: сохранён курс "
            f"{rate_value} руб. за {currency}"
        )

        return rate_value

    return None
