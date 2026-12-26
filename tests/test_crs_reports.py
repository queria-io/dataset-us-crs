from pathlib import Path

from pipelines.crs_reports import describe, fetch_report, html_text, report_list

LIST = """number,url,sha1,latestPubDate,title,latestPDF,latestHTML
R1,reports/R1.json,a,2020-01-02,Old,files/2020-01-02_R1_a.pdf,
IF2,reports/IF2.json,b,2026-12-23,"New, revised",,files/2026-12-23_IF2_b.html
"""


def version(date: str, **extra) -> dict:
    return {"id": f"IF2_{date}", "date": date, "title": f"Title {date}", "summary": None, "source": "Congress.gov", **extra}


REPORT = {
    "number": "IF2",
    "typeId": "IF",
    "active": True,
    "topics": ["Economic Policy"],
    "versions": [version("2026-12-23", sourceLink="https://www.congress.gov/crs-product/IF2"), {**version("2026-01-20"), "id": 440564}],
}


def test_newest_report_first():
    assert list(report_list(LIST)) == ["IF2", "R1"]


def test_describe_uses_latest_version():
    described = describe(REPORT)
    assert described["title"] == "Title 2026-12-23"
    assert described["source_url"] == "https://www.congress.gov/crs-product/IF2"
    assert [v["published_date"] for v in described["versions"]] == ["2026-12-23", "2026-01-20"]
    assert described["versions"][1]["source_url"] is None
    assert described["versions"][1]["version_id"] == "440564"


def test_html_text():
    body = "<style>p{}</style><h2>Back&shy;ground</h2><p>U.S. <b>pass</b>port\n services</p><table><tr><td>a</td></tr></table>"
    assert html_text(body).replace("\xad", "") == "Background\nU.S. passport services\na"


def test_report_without_pdf_is_read_from_html(tmp_path: Path, monkeypatch):
    import contextlib
    import json

    import pyarrow.parquet as pq

    from pipelines import crs_reports

    def save(url, path, access):
        path.write_text("<p>Text of the report</p>")
        return {"url": url, "sha256": "b", "bytes": 9, "retrieved_at": "2026-12-26T00:00:00+00:00"}

    monkeypatch.setattr(crs_reports, "fetch", lambda url, **_: json.dumps(REPORT).encode())
    monkeypatch.setattr(crs_reports, "fetch_file_or_none", save)
    fetch_report(report_list(LIST)["IF2"], tmp_path, contextlib.nullcontext, None)
    (row,) = pq.read_table(tmp_path / "rows.parquet").to_pylist()
    assert row["file_format"] == "html"
    assert row["asset_sha256"] is None
    assert [(page["page"], page["text"], page["transcription"]) for page in row["pages"]] == [(1, "Text of the report", "html")]


def test_embedded_pages_keeps_letters_outside_latin1(monkeypatch):
    import contextlib
    from types import SimpleNamespace

    import pymupdf

    from pipelines import crs_reports

    class Document(list):
        needs_pass = False

    page = SimpleNamespace(get_label=lambda: "", get_text=lambda: "President Erdoğan\nα = 0.05\n")
    monkeypatch.setattr(pymupdf, "open", lambda *_, **__: contextlib.nullcontext(Document([page])))
    (read,) = crs_reports.embedded_pages(Path("report.pdf"))
    assert (read.page, read.label, read.text) == (1, None, "President Erdoğan\nα = 0.05")
