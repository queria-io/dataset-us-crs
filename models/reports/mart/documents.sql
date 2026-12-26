{{ config(alias='documents') }}

select
    report_number,
    type_id,
    title,
    summary,
    topics,
    list_min(list_transform(versions, lambda v: cast(v.published_date as date))) as first_published_date,
    list_max(list_transform(versions, lambda v: cast(v.published_date as date))) as latest_published_date,
    len(list_distinct(list_transform(versions, lambda v: v.version_id))) as version_count,
    is_active,
    page_url,
    source,
    source_url,
    file_url,
    file_format,
    sha256,
    asset_sha256,
    bytes,
    page_count,
    retrieved_at
from {{ ref('stg_report_files') }}
order by latest_published_date desc, report_number
