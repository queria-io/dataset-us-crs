-- 1 レポートの 1 ページに 1 行
select report_number, page
from {{ ref('pages') }}
group by all
having count(*) > 1
