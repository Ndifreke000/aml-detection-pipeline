-- One row per account, with its lifetime totals.
with sides as (
    select sender_id as account_id, sender_bank as bank_id, txn_ts, 1 as sent, 0 as received
    from {{ ref('stg_transactions') }}
    union all
    select receiver_id, receiver_bank, txn_ts, 0, 1
    from {{ ref('stg_transactions') }}
)
select
    account_id,
    any_value(bank_id) as bank_id,
    min(txn_ts) as first_seen_at,
    max(txn_ts) as last_seen_at,
    sum(sent) as payments_sent,
    sum(received) as payments_received
from sides
group by account_id
