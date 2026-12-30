-- One row per payment, with readable names. The laundering label is left out on purpose:
-- everything built from here, detectors included, works without knowing the answer.
select
    txn_id,
    txn_ts,
    cast(txn_ts as date) as txn_date,
    from_bank || '-' || from_account as sender_id,
    to_bank || '-' || to_account as receiver_id,
    from_bank as sender_bank,
    to_bank as receiver_bank,
    amount_paid,
    payment_currency,
    amount_received,
    receiving_currency,
    payment_format,
    from_bank = to_bank and from_account = to_account as is_self_transfer
from {{ source('raw', 'transactions') }}
