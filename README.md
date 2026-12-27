# 米国議会調査局（CRS）のレポート

米国の議会調査局（Congressional Research Service）が連邦議会の議員のために書いたレポートを収録した Queria のデータセット（`queria/us_crs`）です。毎日、新しいレポートと改訂を取得します。

| テーブル | 内容 |
| --- | --- |
| `reports.documents` | 1 行が 1 レポート。番号・種類・題名・要約・分野・発行日・PDF の原本 |
| `reports.versions` | 1 行が 1 つの改訂。発行日と題名 |
| `reports.pages` | 1 行が最新のバージョンの 1 ページ。本文と、PDF の該当ページの URL |

```sql
-- 半導体に触れているページ
select d.title, d.latest_published_date, p.page, p.page_url
from us_crs.reports.pages as p
join us_crs.reports.documents as d using (report_number)
where p.text ilike '%semiconductor%'
order by d.latest_published_date desc
limit 20;
```

本文は PDF に入っている文字です。文字の入っていない古いスキャンは、国立国会図書館の NDLOCR-Lite（CC BY 4.0）で読んでいます。どちらかは `reports.pages` の `transcription` で分かります。

## 出典と利用条件

[EveryCRSReport.com](https://www.everycrsreport.com/) が集めて配布しているファイルから取得しています。CRS のレポートは米国政府の著作物で、米国では著作権の対象になりません（[2 U.S.C. § 166a](https://uscode.house.gov/us/usc/t2/s166a/)）。レポートに含まれる第三者の写真や図は、権利者の許可が要ることがあります。

## ビルド

```bash
git clone https://github.com/queria-io/dataset-shared.git shared  # 更新は git -C shared pull
uv sync
uv run python -m pytest -q tests
scripts/build.sh   # fdl checkout → python main.py → fdl commit
```

`pipelines/crs_reports.py` が、一覧（`reports.csv`）のファイルの場所を前回と比べ、変わったレポートだけを取り直します。1 回の取得は 180 分までで、残りは次の回に続けます。時間は環境変数 `CRS_MAX_MINUTES` で変えられます。

## ライセンス

このリポジトリのコードのライセンスは [MIT](LICENSE.md) です。データには適用されません。データの利用条件は、出典の説明を確認してください。
