select
    txn_date as date_day,
    dayname(txn_date) as day_name,
    isodow(txn_date) >= 6 as is_weekend,
    count(*) as payments
from {{ ref('stg_transactions') }}
group by txn_date
