INSERT INTO catalog.manufacturer (manufacturer_bk, manufacturer_name, country)
VALUES ('MFR-9900', 'Тест Фарма', 'RU');

INSERT INTO catalog.sku (sku, manufacturer_id, form_code, pack_qty)
SELECT 'SKU-990001', manufacturer_id, 'tablet', 20
  FROM catalog.manufacturer
 WHERE manufacturer_bk = 'MFR-9900';

INSERT INTO catalog.sku (sku, manufacturer_id, form_code, pack_qty)
SELECT 'SKU-990001', manufacturer_id, 'capsule', 10
  FROM catalog.manufacturer
 WHERE manufacturer_bk = 'MFR-9900';
