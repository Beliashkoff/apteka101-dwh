INSERT INTO wms.supplier (supplier_bk, supplier_name, country)
VALUES ('SUP-990', 'Тест Дистрибьютор', 'RU');

INSERT INTO wms.location (location_type, location_bk, location_name, region, city, address, opened_at)
VALUES ('dc', 'DC-99', 'Тестовый РЦ', 'RU-MOW', 'Москва', 'Тестовый пр., 1', DATE '2020-01-01');

INSERT INTO wms.batch (batch_bk, sku, series_no, manufactured_date, expiry_date, received_at)
VALUES ('BATCH-2026-99001', 'SKU-990001', 'TEST-I9', DATE '2024-01-01', DATE '2026-02-01',
        TIMESTAMPTZ '2026-03-01 10:00:00+00');
