CREATE TABLE dim_product AS SELECT DISTINCT sku, name, department, supplier, price,cost,pack,lead,cap FROM dim_item;
ALTER TABLE dim_product ADD PRIMARY KEY(sku);
CREATE TABLE dim_store AS SELECT DISTINCT store FROM dim_item;
ALTER TABLE dim_store ADD PRIMARY KEY(store);
CREATE TABLE dim_supplier AS SELECT DISTINCT supplier FROM dim_item;
ALTER TABLE dim_supplier ADD PRIMARY KEY(supplier);
CREATE TABLE dim_date AS SELECT DISTINCT day, year(day) AS yr, month(day) AS mo, isodow(day) AS weekday FROM fact_day;
ALTER TABLE dim_date ADD PRIMARY KEY(day);
CREATE VIEW inventory AS
SELECT day,id,sku,store,supplier,department,active,opening,received,closing,
       closing*cost AS investment, sold,returned, (sold-returned)*cost AS cogs,
       (sold-returned)*price AS revenue, (sold-returned)*(price-cost) AS margin,
       CASE WHEN active=1 AND opening+received=sold THEN 1 ELSE 0 END AS exhausted
FROM fact_day JOIN dim_item USING(id);
CREATE VIEW deliveries AS
SELECT o.*, i.sku,i.store,i.supplier,i.lead, o.arrival-o.ordered AS elapsed,
       (o.arrival-o.ordered<=i.lead) AS on_time
FROM fact_order o JOIN dim_item i USING(id);
CREATE VIEW qa AS
SELECT 'stock_and_receipts' AS test,count(*) AS violations FROM exceptions
UNION ALL SELECT 'item_domain',count(*) FROM dim_item WHERE pack<1 OR cost<1 OR lead<0 OR cap<0 OR price<cost OR name IS NULL OR store IS NULL OR supplier IS NULL
UNION ALL SELECT 'unique_assortment',count(*) FROM (SELECT store,sku FROM dim_item GROUP BY ALL HAVING COUNT(*)<>1)
UNION ALL SELECT 'daily_domain',count(*) FROM fact_day WHERE returned>sold OR active NOT IN (0,1) OR promo NOT IN (0,1)
UNION ALL SELECT 'calendar',count(*) FROM (SELECT id FROM fact_day GROUP BY id HAVING count(*)<>max(day)-min(day)+1);
