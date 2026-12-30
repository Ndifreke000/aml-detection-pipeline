-- Each payment seen from both sides, with what that account did in the four days before it.
-- Every window stops one minute before the payment. A feature that includes the payment itself,
-- or anything later, would look brilliant in testing and be useless in a bank.
with payments as (
    select
        txn_id, txn_ts, sender_id, receiver_id, amount_usd,
        row_number() over (partition by sender_id, receiver_id order by txn_ts, txn_id) = 1 as is_new_pair
    from {{ ref('fct_transactions') }}
    where not is_self_transfer
),
events as (
    select txn_id, txn_ts, sender_id as account_id, 'out' as direction, amount_usd, is_new_pair from payments
    union all
    select txn_id, txn_ts, receiver_id, 'in', amount_usd, is_new_pair from payments
)
select
    txn_id,
    account_id,
    direction,
    txn_ts,
    amount_usd,
    is_new_pair,
    count(*) filter (direction = 'out') over last4 as out_count_4d,
    count(*) filter (direction = 'out' and is_new_pair) over last4 as out_new_partners_4d,
    coalesce(sum(amount_usd) filter (direction = 'out') over last4, 0) as out_usd_4d,
    count(*) filter (direction = 'in') over last4 as in_count_4d,
    count(*) filter (direction = 'in' and is_new_pair) over last4 as in_new_partners_4d,
    coalesce(sum(amount_usd) filter (direction = 'in') over last4, 0) as in_usd_4d
from events
window last4 as (
    partition by account_id order by txn_ts
    range between interval 4 days preceding and interval 1 minute preceding
)
