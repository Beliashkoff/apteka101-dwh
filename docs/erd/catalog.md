# catalog_service_db — номенклатура и цены

Обозначения — в [README](README.md). Технические колонки `created_at`, `updated_at`, `created_by` есть на каждой таблице и не нарисованы.

```mermaid
erDiagram
    category {
        text category_code PK "NN, rx|otc|supplement|device|cosmetics"
        text category_name "NN"
        timestamptz deleted_at "null, soft delete"
    }
    drug_form {
        text form_code PK "NN, ^[a-z_]+$"
        text form_name UK "NN"
        timestamptz deleted_at "null, soft delete"
    }
    manufacturer {
        bigint manufacturer_id PK "NN, identity"
        text manufacturer_bk UK "NN, MFR-NNNN"
        text manufacturer_name "NN"
        char(2) country "NN, ISO 3166-1"
        timestamptz deleted_at "null, soft delete"
    }
    inn {
        bigint inn_id PK "NN, identity"
        text inn_bk UK "NN, INN-NNNNN"
        text inn_name UK "NN, действующее вещество"
        timestamptz deleted_at "null, soft delete"
    }
    sku {
        bigint sku_id PK "NN, identity"
        text sku UK "NN, SKU-NNNNNN"
        bigint manufacturer_id FK "NN"
        text form_code FK "null, у изделий и части косметики формы нет"
        numeric pack_qty "NN, 10,2, > 0"
        boolean is_vital "NN, ЖНВЛП"
        numeric vital_price_cap "null, 12,2, только при is_vital"
        timestamptz deleted_at "null, снят с продажи"
    }
    sku_inn {
        bigint sku_id PK,FK "NN"
        bigint inn_id PK,FK "NN"
        smallint inn_position "NN, > 0, UK вместе с sku_id"
        text dosage "null"
    }
    sku_version {
        bigint sku_version_id PK "NN, identity"
        bigint sku_id FK "NN, UK вместе с valid_from"
        text sku_name "NN"
        text category_code FK "NN"
        boolean is_rx "NN, = (category_code = rx)"
        timestamptz valid_from "NN"
        timestamptz valid_to "null, открытый интервал"
        boolean is_current "gen, valid_to IS NULL"
    }
    price {
        bigint price_id PK "NN, identity"
        bigint sku_id FK "NN"
        text price_scope "NN, chain|region|pharmacy"
        text scope_bk "NN, ALL | RU-XXX | PH-NNNN"
        numeric price "NN, 12,2, > 0, <= vital_price_cap"
        char(3) currency "NN, ISO 4217, RUB"
        timestamptz valid_from "NN, UK вместе с sku_id, price_scope, scope_bk"
        timestamptz valid_to "null, открытый интервал"
        boolean is_current "gen, valid_to IS NULL"
    }
    EXT_pos_pharmacy {
        text pharmacy_bk "NN, PH-NNNN"
    }
    EXT_pos_receipt_line {
        text sku "NN"
    }
    EXT_wms_batch {
        text sku "NN"
    }
    EXT_wms_purchase_line {
        text sku "NN"
    }

    manufacturer ||--o{ sku : "производит"
    drug_form |o--o{ sku : "форма"
    sku ||--o{ sku_inn : "состав"
    inn ||--o{ sku_inn : "входит в"
    sku ||--o{ sku_version : "версии"
    category ||--o{ sku_version : "категория"
    sku ||--o{ price : "цены"
    EXT_pos_pharmacy |o..o{ price : "scope_bk при pharmacy, без FK"
    sku ||..o{ EXT_pos_receipt_line : "sku, без FK"
    sku ||..o{ EXT_wms_batch : "sku, без FK"
    sku ||..o{ EXT_wms_purchase_line : "sku, без FK"
```

## Ограничения, которых не видно на диаграмме

| таблица | ограничение |
|---|---|
| `sku_version` | `EXCLUDE USING gist` — интервалы версий одного SKU не пересекаются; partial unique — одна текущая версия; менять можно только `valid_to` |
| `price` | I5: `ex_price_i5_no_overlap` — интервалы по `(sku_id, price_scope, scope_bk)` не пересекаются; I6: `uq_price_i6_single_current` — одна текущая цена на область |
| `price` | `ck_price_scope`: формат `scope_bk` зависит от `price_scope`; триггер `tg_price_vital_cap` не даёт цене ЖНВЛП превысить предел (`DWX02`) |
| `sku`, `sku_inn`, `sku_version` | схема не требует, чтобы у SKU были состав и версия. В данных у каждого SKU есть хотя бы одна версия, а у лекарств — хотя бы одно МНН. SKU без текущей версии выпал бы из `v_sku`: там `JOIN` по текущей версии |
