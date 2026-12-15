select store,date_trunc('month',day) as month_start,sum(revenue)/100 as net_cad,
sum(margin)/nullif(sum(revenue),0) as margin_rate,
sum(exhausted)/nullif(sum(active),0) as depletion_rate,
sum(absolute_error)/nullif(sum(actual),0) as wape,avg(covered) as coverage
from {{ ref('daily_performance') }} group by all
