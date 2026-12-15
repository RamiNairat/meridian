-- Source names are relations registered against the immutable Parquet files.
CREATE TEMP VIEW products AS SELECT id::INTEGER AS id, sku::VARCHAR AS sku,
    store::VARCHAR AS store, department::VARCHAR AS department, name::VARCHAR AS name,
    supplier::VARCHAR AS supplier, cost::INTEGER AS cost, price::INTEGER AS price,
    pack::INTEGER AS pack, lead::INTEGER AS lead, cap::INTEGER AS cap
FROM raw_products;
CREATE TEMP VIEW daily AS SELECT id::INTEGER AS id, day::DATE AS day,
    opening::INTEGER AS opening, received::INTEGER AS received,
    sold::INTEGER AS sold, returned::INTEGER AS returned, closing::INTEGER AS closing,
    promo::INTEGER AS promo, active::INTEGER AS active FROM raw_daily;
CREATE TEMP VIEW shipments AS SELECT id::INTEGER AS id, ordered::DATE AS ordered,
    arrival::DATE AS arrival, qty::INTEGER AS qty FROM raw_shipments;
