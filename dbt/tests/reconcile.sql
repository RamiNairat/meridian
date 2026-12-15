select 1 where abs((select sum(net_cad) from {{ ref('monthly_stores') }}) -
(select sum(revenue)/100 from read_parquet('{{ env_var("MERIDIAN_STAR") }}/FactSales.parquet')))>0.001
