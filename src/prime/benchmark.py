
import subprocess
import sys
from pathlib import Path


def run_benchmark(variant: int):
    project_root = Path(__file__).resolve().parents[2]

    for script in ("bench_pg.py", "bench_ch.py"):
        script_path = project_root / script

        if not script_path.exists():
            raise FileNotFoundError(
                f"Не найден файл замера: {script_path}"
            )

        print(f"\nЗапуск {script}, вариант {variant}")

        subprocess.run(
            [
                sys.executable,
                str(script_path),
                "--variant",
                str(variant),
            ],
            cwd=project_root,
            check=True,
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", type=int, required=True)
    args = parser.parse_args()

    run_benchmark(args.variant)
