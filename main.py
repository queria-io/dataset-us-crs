"""米国議会調査局 (CRS) のレポートのデータパイプライン。

1. レポートの一覧から、新しいレポートと改訂を取得し、_source の表に入れる
2. dbt: dbt ビルド
"""

import logging

from dbt.cli.main import dbtRunner

from pipelines import crs_reports

logging.basicConfig(level=logging.INFO, format="%(message)s")


def dbt_build():
    dbt = dbtRunner()
    for command in (["deps"], ["build"], ["docs", "generate"]):
        if not dbt.invoke(command).success:
            raise SystemExit(f"dbt {' '.join(command)} failed")


def fetch():
    crs_reports.download_reports()


def main():
    fetch()
    dbt_build()


if __name__ == "__main__":
    main()
