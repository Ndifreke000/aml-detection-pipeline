-- If the answer leaks into a table the detectors or the model can read, the results mean nothing.
-- depends_on: {{ ref('ftr_transactions') }}
select table_schema, table_name, column_name
from information_schema.columns
where table_schema in ('marts', 'features', 'intermediate') and column_name ilike '%launder%'
