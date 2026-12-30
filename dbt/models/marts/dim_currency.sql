select currency, usd_per_unit, exchanges as exchanges_used_for_rate
from {{ ref('int_fx_rates') }}
