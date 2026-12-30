-- US dollars for one unit of each currency, taken from the exchanges in the data itself.
-- The median ignores the odd strange exchange.
with exchanges as (
    select payment_currency as currency, amount_received / amount_paid as usd_per_unit
    from {{ ref('stg_transactions') }}
    where receiving_currency = 'US Dollar' and payment_currency <> 'US Dollar' and amount_paid >= 1 and amount_received >= 1
    union all
    select receiving_currency, amount_paid / amount_received
    from {{ ref('stg_transactions') }}
    where payment_currency = 'US Dollar' and receiving_currency <> 'US Dollar' and amount_paid >= 1 and amount_received >= 1
)
select currency, median(cast(usd_per_unit as double)) as usd_per_unit, count(*) as exchanges
from exchanges
group by currency
union all
select 'US Dollar', 1.0, 0
