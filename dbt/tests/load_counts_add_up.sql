-- Loaded plus rejected must equal the rows in each file, and match what is in the tables.
with t as (select load_date, count(*) n from {{ source('raw', 'transactions') }} group by 1),
j as (select load_date, count(*) n from {{ source('raw', 'rejects') }} group by 1)
select l.*
from {{ source('raw', 'load_runs') }} l
left join t using (load_date)
left join j using (load_date)
where l.rows_in_file <> l.rows_loaded + l.rows_rejected
    or l.rows_loaded <> coalesce(t.n, 0)
    or l.rows_rejected <> coalesce(j.n, 0)
