INSERT INTO pos.pharmacy (pharmacy_bk, pharmacy_name, region, city, address, opened_at)
VALUES ('PH-9900', 'Тестовая аптека', 'RU-MOW', 'Москва', 'ул. Тестовая, 1', DATE '2020-01-01');

INSERT INTO pos.cash_register (register_bk, pharmacy_id, serial_no, installed_at)
SELECT 'KKT-9900-01', pharmacy_id, 'TEST-KKT-9900-01', DATE '2020-01-01'
  FROM pos.pharmacy
 WHERE pharmacy_bk = 'PH-9900';

INSERT INTO pos.cashier (cashier_bk, pharmacy_id, full_name, hired_at)
SELECT 'EMP-99000', pharmacy_id, 'Тестовый Кассир', DATE '2020-01-01'
  FROM pos.pharmacy
 WHERE pharmacy_bk = 'PH-9900';

INSERT INTO pos.shift (shift_bk, register_id, cashier_id, opened_at, closed_at)
SELECT 'SHF-20260301-9900-01', k.register_id, c.cashier_id,
       TIMESTAMPTZ '2026-03-01 05:00:00+00', TIMESTAMPTZ '2026-03-01 19:00:00+00'
  FROM pos.cash_register k
 CROSS JOIN pos.cashier c
 WHERE k.register_bk = 'KKT-9900-01'
   AND c.cashier_bk = 'EMP-99000';

INSERT INTO pos.receipt (receipt_bk, shift_id, doc_type, receipt_dt, total_amount, discount_amount)
SELECT 'RCPT-20260301-990001', shift_id, 'sale', TIMESTAMPTZ '2026-03-01 10:00:00+00', 100.00, 0
  FROM pos.shift
 WHERE shift_bk = 'SHF-20260301-9900-01';

INSERT INTO pos.receipt_line (receipt_id, line_no, sku, batch_bk, quantity, unit_price, line_discount,
                              line_amount, is_rx_snapshot, sku_name_snapshot, batch_expiry_date)
SELECT receipt_id, 1, 'SKU-990001', 'BATCH-2026-99001', 1, 100.00, 0,
       100.00, false, 'Тестовый препарат', DATE '2027-12-31'
  FROM pos.receipt
 WHERE receipt_bk = 'RCPT-20260301-990001';

INSERT INTO pos.payment (receipt_id, payment_no, payment_method, amount)
SELECT receipt_id, 1, 'card', 100.00
  FROM pos.receipt
 WHERE receipt_bk = 'RCPT-20260301-990001';

INSERT INTO pos.receipt (receipt_bk, shift_id, doc_type, parent_receipt_id, receipt_dt, total_amount, discount_amount)
SELECT 'RCPT-20260301-990002', s.shift_id, 'refund', r.receipt_id, TIMESTAMPTZ '2026-03-01 11:00:00+00', 200.00, 0
  FROM pos.shift s
 CROSS JOIN pos.receipt r
 WHERE s.shift_bk = 'SHF-20260301-9900-01'
   AND r.receipt_bk = 'RCPT-20260301-990001';

INSERT INTO pos.receipt_line (receipt_id, line_no, sku, batch_bk, quantity, unit_price, line_discount,
                              line_amount, is_rx_snapshot, sku_name_snapshot, batch_expiry_date)
SELECT receipt_id, 1, 'SKU-990001', 'BATCH-2026-99001', 2, 100.00, 0,
       200.00, false, 'Тестовый препарат', DATE '2027-12-31'
  FROM pos.receipt
 WHERE receipt_bk = 'RCPT-20260301-990002';

INSERT INTO pos.payment (receipt_id, payment_no, payment_method, amount)
SELECT receipt_id, 1, 'card', 200.00
  FROM pos.receipt
 WHERE receipt_bk = 'RCPT-20260301-990002';
