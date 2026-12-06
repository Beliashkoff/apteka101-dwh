INSERT INTO catalog.manufacturer (manufacturer_bk, manufacturer_name, country)
VALUES ('MFR-9900', 'Тест Фарма', 'RU');

INSERT INTO catalog.sku (sku, manufacturer_id, form_code, pack_qty)
SELECT 'SKU-990001', manufacturer_id, 'tablet', 20
  FROM catalog.manufacturer
 WHERE manufacturer_bk = 'MFR-9900';

CREATE TEMP TABLE p1_before AS
SELECT sku_id, updated_at
  FROM catalog.sku
 WHERE sku = 'SKU-990001';

UPDATE catalog.sku
   SET pack_qty = pack_qty + 10
 WHERE sku = 'SKU-990001';

SELECT (s.updated_at > b.updated_at) AS ok
  FROM catalog.sku s
  JOIN p1_before b USING (sku_id);
