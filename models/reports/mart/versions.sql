{{ config(alias='versions') }}

with versions as (
    select report_number, unnest(versions, recursive := true)
    from {{ ref('stg_report_files') }}
)

select
    report_number,
    version_id,
    cast(published_date as date) as published_date,
    title,
    nullif(trim(summary), '') as summary,
    source,
    source_url
from versions
-- 配布元の一覧には、同じ ID が 2 回載ったレポートがある。発行日が新しいほうを使う
qualify row_number() over (partition by report_number, version_id order by published_date desc, title, summary, source_url) = 1
order by report_number, published_date desc, version_id
