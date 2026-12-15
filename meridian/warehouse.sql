CREATE TABLE dim_item AS SELECT * FROM products;
ALTER TABLE dim_item ADD PRIMARY KEY (id);
CREATE TABLE fact_day AS SELECT * FROM daily;
ALTER TABLE fact_day ADD PRIMARY KEY (id, day);
CREATE TABLE fact_order AS SELECT * FROM shipments;
ALTER TABLE fact_order ADD PRIMARY KEY (id, ordered);
CREATE VIEW sales AS
SELECT day, id, sku, department, store, name, sold, returned,
       sold-returned AS units, (sold-returned)*price AS revenue,
       (sold-returned)*(price-cost) AS margin
FROM fact_day JOIN dim_item USING(id);
CREATE VIEW exceptions AS
WITH ledger AS (
    SELECT *, lag(closing) OVER (PARTITION BY id ORDER BY day) AS prev FROM fact_day
), drops AS (
    SELECT id, arrival AS day, sum(qty) AS qty FROM fact_order GROUP BY ALL
)
SELECT id, day FROM ledger LEFT JOIN drops USING(id,day) LEFT JOIN dim_item USING(id)
WHERE sku IS NULL OR closing<0 OR opening<0 OR sold<0 OR returned<0
   OR opening<>prev OR received<>coalesce(qty,0)
   OR opening+received-sold+returned<>closing
UNION ALL
SELECT id,ordered FROM fact_order LEFT JOIN dim_item USING(id)
WHERE sku IS NULL OR qty<=0 OR qty%pack<>0 OR arrival<=ordered;
