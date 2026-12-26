"""EveryCRSReport.com の一覧から、CRS のレポートの書誌・PDF・ページごとの本文を取り込む。

一覧 (reports.csv) は 1 行が 1 レポートで、最新のバージョンの PDF と HTML の場所を持つ。場所には日付と
SHA-1 が入っているので、場所が変わったレポートだけを取り直す。congress.gov は機械からの取得を断るので使わない。

出力: us_crs._source.report_files（1 行 = 1 レポート。バージョンの一覧とページごとの本文を持つ）
"""

import csv
import html
import io
import json
import logging
import os
import re
import time
import unicodedata
from collections.abc import Callable, Mapping
from contextlib import closing
from itertools import islice
from pathlib import Path
from urllib.error import HTTPError

from shared.council_materials import GRACE_MINUTES, Pace, Readers, transcribe
from shared.fetch import fetch, fetch_file
from shared.ingest import compact, ingest, write_rows

logger = logging.getLogger("pipelines")

SITE = "https://www.everycrsreport.com/"
USER_AGENT = "queria-dataset-us-crs (+https://queria.io/)"
TABLE = "us_crs._source.report_files"
ASSETS = Path("data/assets")
INTERVAL = 0.5
BATCH = 100
# これを超えたら次のレポートに進まず、残りを次の回に回す
MAX_MINUTES = int(os.environ.get("CRS_MAX_MINUTES", "180"))
# 本文の読み方を変えたら増やす。取り込み済みのレポートも読み直す
READING = 2
BLOCK = re.compile(r"</?(?:p|div|h[1-6]|li|ul|ol|tr|table|section|br|hr)\b[^>]*>", re.IGNORECASE)
HIDDEN = re.compile(r"<(script|style|head)\b.*?</\1>|<!--.*?-->", re.IGNORECASE | re.DOTALL)


def schema():
    import pyarrow as pa

    text = pa.string()
    version = [("version_id", text), ("published_date", text), ("title", text), ("summary", text), ("source", text), ("source_url", text)]
    page = [
        ("page", pa.int32()),
        ("page_label", text),
        ("text", text),
        ("transcription", text),
        ("cid_repaired_chars", pa.int32()),
    ]
    return pa.schema(
        [
            *((name, text) for name in ("report_number", "type_id", "title", "summary", "source", "source_url")),
            ("is_active", pa.bool_()),
            ("topics", pa.list_(text)),
            ("versions", pa.list_(pa.struct(version))),
            *((name, text) for name in ("page_url", "file_url", "file_format", "sha256", "asset_sha256")),
            ("bytes", pa.int64()),
            ("page_count", pa.int32()),
            ("retrieved_at", text),
            ("pages", pa.list_(pa.struct(page))),
        ]
    )


def report_list(body: str) -> dict[str, dict]:
    """レポートの番号 → 一覧の行。新しいレポートから並べる。"""
    rows = csv.DictReader(io.StringIO(body))
    return {row["number"]: row for row in sorted(rows, key=lambda row: row["latestPubDate"], reverse=True)}


def html_text(body: str) -> str:
    """HTML の本文。PDF の無いレポートで使う。"""
    joined = re.sub(r"\s+", " ", HIDDEN.sub("", body))
    text = html.unescape(re.sub(r"<[^>]+>", "", BLOCK.sub("\n", joined)))
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def describe(report: Mapping) -> dict:
    """レポートの JSON の書誌。最新のバージョンの題名・要約・元の掲載ページを代表にする。"""
    latest = report["versions"][0]
    return {
        "report_number": report["number"],
        "type_id": report["typeId"],
        "title": latest["title"],
        "summary": latest["summary"],
        "source": latest["source"],
        "source_url": latest.get("sourceLink"),
        "is_active": report["active"],
        "topics": report.get("topics") or [],
        "versions": [
            {
                # EveryCRSReport.com が付けた古い ID は数値
                "version_id": str(version["id"]),
                "published_date": version["date"][:10],
                "title": version["title"],
                "summary": version["summary"],
                "source": version["source"],
                "source_url": version.get("sourceLink"),
            }
            for version in report["versions"]
        ],
    }


def fetch_file_or_none(url: str, path: Path, access: Callable) -> dict | None:
    """一覧にあるのに無いファイル (403・404) は None。"""
    try:
        with access():
            return fetch_file(url, path, user_agent=USER_AGENT)
    except HTTPError as error:
        if error.code not in (403, 404, 410):
            raise
        logger.info("  HTTP %d: %s", error.code, url)
        return None


def embedded_pages(path: Path) -> list | None:
    """PDF に入っている文字（pdf_text.Page）。開けない PDF と、パスワードの要る PDF は None。

    shared の embedded_pages は日本語の PDF のための部品で、「President Erdoğan」のような短い太字や斜体を
    Adobe-Japan1 の CID とみなし、別の文字に置き換える。英語のレポートでは使わない。
    """
    import pymupdf
    from shared.pdf_text import Page

    try:
        with pymupdf.open(path, filetype="pdf") as document:
            if document.needs_pass:
                return None
            return [
                Page(number, page.get_label() or None, unicodedata.normalize("NFKC", page.get_text().rstrip("\n")), 0)
                for number, page in enumerate(document, 1)
            ]
    except (pymupdf.FileDataError, pymupdf.EmptyFileError):
        return None


def read_pdf(url: str, partial: Path, access: Callable, run: Callable) -> dict:
    source = fetch_file_or_none(url, partial, access)
    embedded = source and run(embedded_pages, [(partial,)])[0]
    if not embedded:
        return {}
    pages = transcribe(partial, embedded, run)
    ASSETS.mkdir(parents=True, exist_ok=True)
    partial.replace(ASSETS / f"{source['sha256']}.pdf")
    return {"file_format": "pdf", "asset_sha256": source["sha256"], "page_count": len(pages), "pages": pages, "file": source}


def read_html(url: str, partial: Path, access: Callable) -> dict:
    source = fetch_file_or_none(url, partial, access)
    text = source and html_text(partial.read_text("utf-8", errors="replace"))
    if not text:
        return {}
    return {
        "file_format": "html",
        "pages": [{"page": 1, "text": text, "transcription": "html"}],
        "file": source,
    }


def fetch_report(row: Mapping, out: Path, access: Callable, run: Callable) -> list[dict]:
    """レポートを 1 つ取得して out に 1 行の Parquet を書き、取得元のファイルの記録を返す。"""
    with access():
        report = json.loads(fetch(SITE + row["url"], user_agent=USER_AGENT))
    described = describe(report)
    page_url = f"{SITE}reports/{row['number']}.html"
    partial = out / "file.part"
    try:
        read = (row["latestPDF"] and read_pdf(SITE + row["latestPDF"], partial, access, run)) or (
            row["latestHTML"] and read_html(SITE + row["latestHTML"], partial, access)
        )
    finally:
        partial.unlink(missing_ok=True)
    file = read.pop("file") if read else {}
    write_rows(
        [
            {
                **described,
                "page_url": page_url,
                "file_url": file.get("url"),
                "sha256": file.get("sha256"),
                "bytes": file.get("bytes"),
                "retrieved_at": file.get("retrieved_at"),
                **(read or {}),
            }
        ],
        out,
        schema(),
    )
    return [{**file, "page_url": page_url}] if file else []


def download_reports() -> None:
    reports = report_list(fetch(SITE + "reports.csv", user_agent=USER_AGENT).decode("utf-8"))
    # 読み方の番号も入れて、前の読み方で取り込んだレポートを読み直す
    units = {number: f"{row['latestPDF'] or row['latestHTML']}#{READING}" for number, row in reports.items()}
    if not os.environ.get("FDL_WORKING"):
        # PR のビルド確認では ingest が後ろの単位から取る。古いレポートはスキャンで時間がかかるので、新しいものだけを渡す
        units = dict(islice(units.items(), 3))
    pace = Pace(INTERVAL)
    with closing(Readers(time.monotonic() + (MAX_MINUTES + GRACE_MINUTES) * 60)) as run:
        ingest(
            TABLE,
            units,
            lambda number, out: fetch_report(reports[number], out, pace.access, run),
            max_minutes=MAX_MINUTES,
            # 原本は fdl commit が最後に 1 度だけ上げるので、原本の無い行を途中で保存しない
            save_minutes=None,
            # 本文を読むのを待つスレッドの分だけ、CPU の数より多くする
            workers=2 + 2 * (os.cpu_count() or 1),
            batch=BATCH,
        )
    compact(TABLE)
