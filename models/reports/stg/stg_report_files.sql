{# 配布元が題名の分からないレポートに付けた番号 (ZZZ…) も、そのまま番号として使う #}

select
    report_number,
    type_id,
    title,
    nullif(trim(summary), '') as summary,
    source,
    source_url,
    is_active,
    topics,
    versions,
    page_url,
    file_url,
    file_format,
    sha256,
    asset_sha256,
    bytes,
    page_count,
    cast(retrieved_at as timestamptz) as retrieved_at,
    pages
from {{ ref('raw_report_files') }}
