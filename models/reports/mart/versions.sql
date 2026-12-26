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
order by report_number, published_date desc, version_id
