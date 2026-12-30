-- The answer key. Used for training and for scoring results, never for detection.
select txn_id, cast(txn_ts as date) as txn_date, is_laundering
from {{ source('raw', 'transactions') }}
