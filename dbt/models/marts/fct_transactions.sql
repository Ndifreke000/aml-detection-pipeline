-- One row per payment.
select
    t.txn_id,
    t.txn_ts,
    t.txn_date,
    t.sender_id,
    t.receiver_id,
    t.payment_currency,
    t.receiving_currency,
    t.payment_format,
    t.amount_paid,
    t.amount_received,
    cast(t.amount_paid as double) * fx.usd_per_unit as amount_usd,
    t.is_self_transfer,
    t.sender_bank <> t.receiver_bank as is_cross_bank,
    t.payment_currency <> t.receiving_currency as is_cross_currency
from {{ ref('stg_transactions') }} t
left join {{ ref('int_fx_rates') }} fx on fx.currency = t.payment_currency
