{# 取得したレポートの書誌・バージョン・ページごとの本文 (us_crs._source.report_files) を、取得したままの形で読む #}

select * from {{ source('crs_source', 'report_files') }}
