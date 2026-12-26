-- 1 レポートの 1 バージョンに 1 行
select report_number, version_id
from {{ ref('versions') }}
group by all
having count(*) > 1
