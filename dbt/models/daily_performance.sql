select s.day, s.store, s.sku, s.revenue, s.margin, s.units, i.investment, i.exhausted, i.active,
       f.absolute_error, f.actual, f.covered
from read_parquet('{{ env_var("MERIDIAN_STAR") }}/FactSales.parquet') s
join read_parquet('{{ env_var("MERIDIAN_STAR") }}/FactStock.parquet') i using (day,store,sku)
left join read_parquet('{{ env_var("MERIDIAN_STAR") }}/FactForecast.parquet') f using (day,store,sku)
