INSERT INTO wms.supplier (supplier_bk, supplier_name, country)
VALUES ('SUP-990', 'Тест Дистрибьютор', 'RU');

INSERT INTO wms.location (location_type, location_bk, location_name, region, city, address, opened_at)
VALUES ('dc', 'DC-99', 'Тестовый РЦ', 'RU-MOW', 'Москва', 'Тестовый пр., 1', DATE '2020-01-01');

INSERT INTO wms.batch (batch_bk, sku, series_no, manufactured_date, expiry_date, received_at)
VALUES ('BATCH-2026-99001', 'SKU-990001', 'TEST-I7', DATE '2026-01-01', DATE '2028-01-01',
        TIMESTAMPTZ '2026-02-01 10:00:00+00');

INSERT INTO wms.movement (movement_bk, movement_type, batch_id, qty, src_type, supplier_id,
                          dst_type, dst_location_id, dispatched_at, moved_at)
SELECT 'MOV-20260201-990001', 'receipt', b.batch_id, 10, 'supplier', s.supplier_id,
       'dc', l.location_id, TIMESTAMPTZ '2026-01-30 10:00:00+00', TIMESTAMPTZ '2026-02-01 10:00:00+00'
  FROM wms.batch b, wms.supplier s, wms.location l
 WHERE b.batch_bk = 'BATCH-2026-99001'
   AND s.supplier_bk = 'SUP-990'
   AND l.location_bk = 'DC-99';

INSERT INTO wms.movement (movement_bk, movement_type, batch_id, qty, src_type, src_location_id,
                          dst_type, writeoff_reason, moved_at)
SELECT 'MOV-20260210-990002', 'writeoff', b.batch_id, 15, 'dc', l.location_id,
       NULL, 'damaged', TIMESTAMPTZ '2026-02-10 10:00:00+00'
  FROM wms.batch b, wms.location l
 WHERE b.batch_bk = 'BATCH-2026-99001'
   AND l.location_bk = 'DC-99';
