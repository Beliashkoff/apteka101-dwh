INSERT INTO crm.customer (customer_bk, last_name, first_name, middle_name, birth_date, sex,
                          phone, email, city, region, registered_at)
VALUES ('CUST-9900001', 'Тестов', 'Пётр', 'Иванович', DATE '1990-05-17', 'M',
        '+79990000001', 'p2.test@example.com', 'Москва', 'RU-MOW', TIMESTAMPTZ '2025-01-10 10:00:00+00');

UPDATE crm.customer
   SET deleted_at = now()
 WHERE customer_bk = 'CUST-9900001';

SELECT
    NOT EXISTS (SELECT 1 FROM contract.v_customer WHERE customer_bk = 'CUST-9900001')
    AND EXISTS (SELECT 1 FROM crm.customer WHERE customer_bk = 'CUST-9900001' AND deleted_at IS NOT NULL)
    AND EXISTS (
        SELECT 1
          FROM crm.customer
         WHERE customer_bk = 'CUST-9900001'
           AND phone IS NULL
           AND email IS NULL
           AND last_name IS NULL
           AND first_name IS NULL
           AND middle_name IS NULL
           AND birth_date IS NULL
    ) AS ok;
