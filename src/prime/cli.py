
import argparse


def main():
    parser = argparse.ArgumentParser(
        prog="prime-monitor",
        description="Мониторинг платежей ПРАЙМ"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True
    )

    report_parser = subparsers.add_parser(
        "weekly-report",
        help="Сформировать недельный отчёт"
    )
    report_parser.add_argument(
        "--variant",
        type=int,
        required=True
    )

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Сравнить PostgreSQL и ClickHouse"
    )
    benchmark_parser.add_argument(
        "--variant",
        type=int,
        required=True
    )

    args = parser.parse_args()

    if args.command == "weekly-report":
        from prime.reports import build_weekly_report

        report = build_weekly_report(args.variant)
        print("\nИтоговый недельный отчёт:")
        print(report.to_string(index=False))

    elif args.command == "benchmark":
        from prime.benchmark import run_benchmark

        run_benchmark(args.variant)


if __name__ == "__main__":
    main()
