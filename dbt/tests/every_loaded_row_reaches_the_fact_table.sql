-- Rows and money must match between the raw table and the fact table.
with r as (select count(*) n, sum(amount_paid) paid from {{ source('raw', 'transactions') }}),
f as (select count(*) n, sum(amount_paid) paid from {{ ref('fct_transactions') }})
select r.n as raw_rows, f.n as fact_rows, r.paid as raw_paid, f.paid as fact_paid
from r, f
where r.n <> f.n or r.paid <> f.paid
