-- One row per payment: what a bank could know at the moment it is made.
select
    t.txn_id,
    t.txn_ts,
    t.txn_date,
    t.sender_id,
    t.receiver_id,
    t.amount_usd,
    t.payment_format,
    t.payment_currency,
    t.is_self_transfer,
    t.is_cross_bank,
    t.is_cross_currency,
    extract(hour from t.txn_ts) as hour_of_day,
    coalesce(s.is_new_pair, false) as is_new_pair,
    coalesce(s.out_count_4d, 0) as sender_out_count_4d,
    coalesce(s.out_new_partners_4d, 0) as sender_out_new_partners_4d,
    coalesce(s.out_usd_4d, 0) as sender_out_usd_4d,
    coalesce(s.in_count_4d, 0) as sender_in_count_4d,
    coalesce(s.in_new_partners_4d, 0) as sender_in_new_partners_4d,
    coalesce(s.in_usd_4d, 0) as sender_in_usd_4d,
    coalesce(r.out_count_4d, 0) as receiver_out_count_4d,
    coalesce(r.out_new_partners_4d, 0) as receiver_out_new_partners_4d,
    coalesce(r.out_usd_4d, 0) as receiver_out_usd_4d,
    coalesce(r.in_count_4d, 0) as receiver_in_count_4d,
    coalesce(r.in_new_partners_4d, 0) as receiver_in_new_partners_4d,
    coalesce(r.in_usd_4d, 0) as receiver_in_usd_4d
from {{ ref('fct_transactions') }} t
left join {{ ref('ftr_account_events') }} s on s.txn_id = t.txn_id and s.direction = 'out'
left join {{ ref('ftr_account_events') }} r on r.txn_id = t.txn_id and r.direction = 'in'
