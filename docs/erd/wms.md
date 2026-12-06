# wms_service_db — склад, партии и движения

Обозначения — в [README](README.md). Технические колонки `created_at`, `updated_at`, `created_by` есть на каждой таблице и не нарисованы.

```mermaid
erDiagram
    supplier {
        bigint supplier_id PK "NN, identity"
        text supplier_bk UK "NN, SUP-NNN"
        text supplier_name "NN"
        char(2) country "NN, ISO 3166-1"
        text tax_id "null, ИНН"
        timestamptz deleted_at "null, soft delete"
    }
    location {
        bigint location_id PK "NN, identity, UK вместе с location_type"
        text location_type "NN, dc|pharmacy"
        text location_bk UK "NN, DC-NN | PH-NNNN"
        text location_name "NN"
        text region "NN, RU-XXX"
        text city "NN"
        text address "null"
        date opened_at "NN"
        date closed_at "null"
        timestamptz deleted_at "null, soft delete"
    }
    batch {
        bigint batch_id PK "NN, identity"
        text batch_bk UK "NN, BATCH-YYYY-NNNNN"
        text sku "NN, SKU-NNNNNN, UK вместе с series_no"
        text series_no "NN, серия производителя"
        date manufactured_date "NN"
        date expiry_date "NN, > manufactured_date"
        timestamptz received_at "NN, срок не истёк на дату приёмки"
    }
    purchase_order {
        bigint purchase_id PK "NN, identity"
        text purchase_bk UK "NN, PO-YYYY-NNNNN"
        bigint supplier_id FK "NN"
        bigint dc_location_id FK "NN, вместе с dc_location_type"
        text dc_location_type "NN, всегда dc"
        timestamptz ordered_at "NN"
        timestamptz expected_at "null"
        text status "NN, ordered|partially_received|received|cancelled"
        char(3) currency "NN, ISO 4217, RUB"
    }
    purchase_line {
        bigint purchase_id PK,FK "NN"
        smallint line_no PK "NN, > 0"
        text sku "NN, SKU-NNNNNN"
        numeric quantity "NN, 12,3, > 0"
        numeric unit_cost "NN, 12,2, >= 0"
        numeric line_cost "NN, 14,2, = quantity * unit_cost"
        bigint batch_id FK "null до приёмки"
        timestamptz received_at "null до приёмки, вместе с batch_id"
    }
    transfer_order {
        bigint transfer_order_id PK "NN, identity"
        text transfer_order_bk UK "NN, TO-YYYYMMDD-NNNN"
        bigint src_location_id FK "NN, РЦ"
        text src_location_type "NN, всегда dc"
        bigint dst_location_id FK "NN, аптека"
        text dst_location_type "NN, всегда pharmacy"
        timestamptz ordered_at "NN"
        timestamptz planned_arrival_at "NN"
    }
    movement {
        bigint movement_id PK "NN, identity"
        text movement_bk UK "NN, MOV-YYYYMMDD-NNNNNN"
        text movement_type "NN, receipt|transfer|sale_writeoff|return|writeoff"
        bigint batch_id FK "NN"
        numeric qty "NN, 12,3, > 0"
        text src_type "null в DDL, но ck_movement_shape требует у всех типов, dc|pharmacy|supplier"
        bigint src_location_id FK "null, NN при src_type dc|pharmacy"
        bigint supplier_id FK "null, только receipt и return"
        text dst_type "null, dc|pharmacy|customer"
        bigint dst_location_id FK "null, NN при dst_type dc|pharmacy"
        bigint transfer_order_id FK "null"
        text source_doc_bk "null, RCPT-... у sale_writeoff, PO-... у receipt"
        text writeoff_reason "null, expired|damaged|recall, NN у writeoff"
        timestamptz dispatched_at "null, момент отгрузки"
        timestamptz moved_at "NN, момент приёмки получателем"
    }
    stock {
        bigint location_id PK,FK "NN"
        bigint batch_id PK,FK "NN"
        numeric qty_on_hand "NN, 12,3, >= 0"
        bigint last_movement_id FK "null"
    }
    EXT_catalog_sku {
        text sku "NN, SKU-NNNNNN"
    }
    EXT_pos_pharmacy {
        text pharmacy_bk "NN, PH-NNNN"
    }
    EXT_pos_receipt {
        text receipt_bk "NN, RCPT-YYYYMMDD-NNNNNN"
    }
    EXT_pos_receipt_line {
        text batch_bk "NN"
    }

    supplier ||--o{ purchase_order : "заказы"
    location ||--o{ purchase_order : "РЦ-получатель"
    purchase_order ||--o{ purchase_line : "строки"
    batch |o--o{ purchase_line : "партия приёмки"
    location ||--o{ transfer_order : "откуда, РЦ"
    location ||--o{ transfer_order : "куда, аптека"
    batch ||--o{ movement : "движения партии"
    location |o--o{ movement : "src_location_id"
    location |o--o{ movement : "dst_location_id"
    supplier |o--o{ movement : "поставщик"
    transfer_order |o--o{ movement : "по заказу на перемещение"
    location ||--o{ stock : "остатки в локации"
    batch ||--o{ stock : "остатки партии"
    movement |o--o{ stock : "последнее движение"
    EXT_catalog_sku ||..o{ batch : "sku, без FK"
    EXT_catalog_sku ||..o{ purchase_line : "sku, без FK"
    EXT_pos_pharmacy |o..|| location : "тот же PH-NNNN, без FK"
    EXT_pos_receipt |o..o{ movement : "source_doc_bk, без FK"
    batch ||..o{ EXT_pos_receipt_line : "batch_bk, без FK"
```

## Ограничения, которых не видно на диаграмме

| таблица | ограничение |
|---|---|
| `purchase_order`, `transfer_order`, `movement` | ссылки на `location` — составной FK `(location_id, location_type)` на `uq_location_id_type`: заказ поставщику идёт только на РЦ, перемещение по заказу — только из РЦ в аптеку |
| `movement` | `ck_movement_shape` задаёт допустимые маршруты: `receipt` поставщик → РЦ, `transfer` РЦ/аптека → РЦ/аптека, `sale_writeoff` аптека → покупатель, `return` аптека → РЦ или РЦ → поставщик, `writeoff` из РЦ или аптеки в никуда с причиной |
| `movement` | движение просроченной партии (`receipt`, `transfer`, `sale_writeoff`) запрещено (`DWX07`); строки неизменяемы (`DWX03`) |
| `stock` | ведётся триггером `AFTER INSERT` на `movement`; прямая запись ролью `app` технически не запрещена (ADR-0003); I7: `CHECK (qty_on_hand >= 0)` |
| `batch` | I9: `CHECK (expiry_date >= (received_at AT TIME ZONE 'UTC')::date)`; серия уникальна в рамках SKU |
| `purchase_line` | `batch_id` и `received_at` заполняются одновременно при приёмке, SKU партии совпадает с SKU строки (`DWX06`); остальные колонки после вставки не меняются |
