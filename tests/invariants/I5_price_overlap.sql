INSERT INTO catalog.manufacturer (manufacturer_bk, manufacturer_name, country)
VALUES ('MFR-9900', 'Тест Фарма', 'RU');

INSERT INTO catalog.sku (sku, manufacturer_id, form_code, pack_qty)
SELECT 'SKU-990001', manufacturer_id, 'tablet', 20
  FROM catalog.manufacturer
 WHERE manufacturer_bk = 'MFR-9900';

INSERT INTO catalog.price (sku_id, price_scope, scope_bk, price, currency, valid_from, valid_to)
SELECT sku_id, 'chain', 'ALL', 100.00, 'RUB',
       TIMESTAMPTZ '2026-01-01 00:00:00+00', TIMESTAMPTZ '2026-03-01 00:00:00+00'
  FROM catalog.sku
 WHERE sku = 'SKU-990001';

INSERT INTO catalog.price (sku_id, price_scope, scope_bk, price, currency, valid_from, valid_to)
SELECT sku_id, 'chain', 'ALL', 110.00, 'RUB',
       TIMESTAMPTZ '2026-02-01 00:00:00+00', NULL
  FROM catalog.sku
 WHERE sku = 'SKU-990001';
