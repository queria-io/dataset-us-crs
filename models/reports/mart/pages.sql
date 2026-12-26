{{ config(alias='pages') }}

with pages as (
    select report_number, file_url, unnest(pages, recursive := true)
    from {{ ref('stg_report_files') }}
)

select
    report_number,
    page,
    page_label,
    text,
    transcription,
    if(transcription = 'html', file_url, file_url || '#page=' || page) as page_url
from pages
order by report_number, page
