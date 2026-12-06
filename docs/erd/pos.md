# pos_service_db — аптеки и кассовые документы

Обозначения — в [README](README.md). Технические колонки `created_at`, `updated_at`, `created_by` есть на каждой таблице и не нарисованы.

```mermaid
erDiagram
    pharmacy {
        bigint pharmacy_id PK "NN, identity"
        text pharmacy_bk UK "NN, PH-NNNN"
        text pharmacy_name "NN"
        text region "NN, RU-XXX"
        text city "NN"
        text address "NN"
        date opened_at "NN"
        date closed_at "null"
        timestamptz deleted_at "null, soft delete"
    }
    cash_register {
        bigint register_id PK "NN, identity"
        text register_bk UK "NN, KKT-<аптека>-NN"
        bigint pharmacy_id FK "NN"
        text serial_no UK "NN"
        date installed_at "NN"
        timestamptz deleted_at "null, soft delete"
    }
    cashier {
        bigint cashier_id PK "NN, identity"
        text cashier_bk UK "NN, EMP-NNNNN"
        bigint pharmacy_id FK "NN"
        text full_name "NN"
        date hired_at "NN"
        date fired_at "null"
        timestamptz deleted_at "null, soft delete"
    }
    shift {
        bigint shift_id PK "NN, identity"
        text shift_bk UK "NN, SHF-YYYYMMDD-<аптека>-NN"
        bigint register_id FK "NN"
        bigint cashier_id FK "NN"
        timestamptz opened_at "NN"
        timestamptz closed_at "null, смена открыта"
    }
    prescription {
        bigint prescription_id PK "NN, identity"
        text prescription_bk UK "NN, RX-NNNNNNNN"
        date issued_date "NN"
        date valid_until "NN"
    }
    receipt {
        bigint receipt_id PK "NN, identity"
        text receipt_bk UK "NN, RCPT-YYYYMMDD-NNNNNN"
        bigint shift_id FK "NN"
        text doc_type "NN, sale|refund"
        bigint parent_receipt_id FK "null, NN при refund"
        timestamptz receipt_dt "NN"
        text customer_bk "null, CUST-NNNNNNN"
        text loyalty_card_bk "null, CARD-NNNNNNNN, только с customer_bk"
        bigint prescription_id FK "null"
        numeric total_amount "NN, 14,2, >= 0"
        numeric discount_amount "NN, 14,2, >= 0"
        char(3) currency "NN, ISO 4217, RUB"
    }
    receipt_line {
        bigint receipt_id PK,FK "NN"
        smallint line_no PK "NN, > 0"
        text sku "NN, SKU-NNNNNN"
        text batch_bk "NN, BATCH-YYYY-NNNNN"
        numeric quantity "NN, 10,3, > 0"
        numeric unit_price "NN, 12,2, снимок цены"
        numeric line_discount "NN, 12,2"
        numeric line_amount "NN, 14,2, = quantity * unit_price - line_discount"
        boolean is_rx_snapshot "NN, снимок is_rx"
        text sku_name_snapshot "NN, снимок названия"
        date batch_expiry_date "NN, снимок срока годности партии"
    }
    payment {
        bigint receipt_id PK,FK "NN"
        smallint payment_no PK "NN, > 0"
        text payment_method "NN, cash|card|bonus|certificate"
        numeric amount "NN, 14,2, > 0"
        char(3) currency "NN, ISO 4217, как у чека"
    }
    EXT_crm_customer {
        text customer_bk "NN, CUST-NNNNNNN"
    }
    EXT_crm_loyalty_card {
        text card_bk "NN, CARD-NNNNNNNN"
    }
    EXT_catalog_sku {
        text sku "NN, SKU-NNNNNN"
    }
    EXT_wms_batch {
        text batch_bk "NN, BATCH-YYYY-NNNNN"
    }
    EXT_wms_location {
        text location_bk "NN, PH-NNNN при location_type = pharmacy"
    }

    pharmacy ||--o{ cash_register : "кассы"
    pharmacy ||--o{ cashier : "кассиры"
    cash_register ||--o{ shift : "смены"
    cashier ||--o{ shift : "работает"
    shift ||--o{ receipt : "документы смены"
    receipt |o--o{ receipt : "возврат ссылается на продажу"
    prescription |o--o{ receipt : "рецепт"
    receipt ||--|{ receipt_line : "позиции"
    receipt ||--o{ payment : "оплаты"
    EXT_crm_customer |o..o{ receipt : "customer_bk, без FK"
    EXT_crm_loyalty_card |o..o{ receipt : "loyalty_card_bk, без FK"
    EXT_catalog_sku ||..o{ receipt_line : "sku, без FK"
    EXT_wms_batch ||..o{ receipt_line : "batch_bk, без FK"
    EXT_wms_location |o..|| pharmacy : "тот же PH-NNNN, без FK"
```

## Ограничения, которых не видно на диаграмме

| таблица | ограничение |
|---|---|
| `shift` | одна открытая смена на кассу; `EXCLUDE USING gist` — смены одной кассы не пересекаются |
| `receipt` | `tg_receipt_validate`: чек внутри своей смены (`DWX04`); возврат ссылается на более раннюю продажу в той же валюте (`DWX05`) |
| `receipt` | I3 и I12: отложенные `CONSTRAINT TRIGGER` проверяют на `COMMIT`, что сумма позиций и сумма оплат совпадают с суммой чека. I3 требует хотя бы одну позицию, поэтому связь с позициями `||--|{`. I12 пропускает чек с `total_amount = 0` без оплат, поэтому связь с оплатами `||--o{` |
| `receipt_line` | I4: `CHECK` на знаки и арифметику; I8: продажа после `batch_expiry_date` запрещена (`DWI08`); I10: `is_rx_snapshot` без `receipt.prescription_id` запрещён (`DWI10`); I11: возвраты по продаже не превышают проданного по каждому SKU (`DWI11`) |
| `receipt`, `receipt_line`, `payment` | неизменяемые факты: любое `UPDATE`, кроме служебного `updated_at`, — `DWX03` |
