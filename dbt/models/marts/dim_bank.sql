select bank_id, count(*) as accounts
from {{ ref('dim_account') }}
group by bank_id
