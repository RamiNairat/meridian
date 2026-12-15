select day,store,sku from {{ ref('daily_performance') }} group by all having count(*)<>1
