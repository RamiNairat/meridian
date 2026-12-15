select * from {{ ref('monthly_stores') }} where depletion_rate not between 0 and 1 or coverage not between 0 and 1 or wape<0
