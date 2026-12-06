# crm_service_db — клиенты и лояльность

Обозначения — в [README](README.md). Технические колонки `created_at`, `updated_at`, `created_by` есть на каждой таблице и не нарисованы.

```mermaid
erDiagram
    loyalty_level {
        text level_code PK "NN, ^[a-z]+$, засеяны basic|silver|gold|platinum"
        text level_name "NN"
        smallint rank_no UK "NN"
        numeric discount_pct "NN, 5,2, 0..100"
        numeric min_annual_spend "NN, 14,2, >= 0"
        char(3) currency "NN, ISO 4217, RUB"
        timestamptz deleted_at "null, soft delete"
    }
    customer {
        bigint customer_id PK "NN, identity"
        text customer_bk UK "NN, CUST-NNNNNNN"
        text last_name "null, PII"
        text first_name "null, PII"
        text middle_name "null, PII"
        date birth_date "null, PII"
        char(1) sex "null, M|F"
        text phone "null, PII, +7XXXXXXXXXX, UK среди неудалённых"
        text email "null, PII"
        text city "null"
        text region "null, RU-XXX"
        timestamptz registered_at "NN"
        timestamptz deleted_at "null, удаление по запросу: PII обнуляются триггером"
    }
    customer_change_log {
        bigint change_id PK "NN, identity"
        bigint customer_id FK "NN"
        text attr_name "NN, city|region"
        text old_value "null"
        text new_value "null"
        timestamptz changed_at "NN"
    }
    customer_level_history {
        bigint level_hist_id PK "NN, identity"
        bigint customer_id FK "NN, UK вместе с valid_from"
        text level_code FK "NN"
        timestamptz valid_from "NN"
        timestamptz valid_to "null, открытый интервал"
        boolean is_current "gen, valid_to IS NULL"
    }
    consent {
        bigint consent_id PK "NN, identity"
        text consent_bk UK "NN, CONS-NNNNNNNN"
        bigint customer_id FK "NN"
        text consent_type "NN, personal_data|marketing"
        text channel "NN, pharmacy|web|app"
        timestamptz granted_at "NN"
        timestamptz revoked_at "null, действует, пока NULL"
    }
    loyalty_card {
        bigint card_id PK "NN, identity"
        text card_bk UK "NN, CARD-NNNNNNNN"
        bigint customer_id FK "NN"
        timestamptz issued_at "NN"
        timestamptz closed_at "null, NN при status = closed"
        text status "NN, active|blocked|closed"
        numeric bonus_balance "NN, 12,2, >= 0"
    }
    EXT_pos_receipt {
        text customer_bk "null"
        text loyalty_card_bk "null"
    }

    customer ||--o{ customer_change_log : "журнал city, region"
    customer ||--o{ customer_level_history : "история уровня"
    loyalty_level ||--o{ customer_level_history : "уровень"
    customer ||--o{ consent : "согласия"
    customer ||--o{ loyalty_card : "карты"
    customer |o..o{ EXT_pos_receipt : "customer_bk, без FK"
    loyalty_card |o..o{ EXT_pos_receipt : "loyalty_card_bk, без FK"
```

## Ограничения, которых не видно на диаграмме

| таблица | ограничение |
|---|---|
| `customer` | `ck_customer_erased_contacts`: при `deleted_at IS NOT NULL` все PII пустые; триггер `tg_customer_erase` обнуляет их сам и запрещает восстановление (`DWX08`) |
| `customer` | `uq_customer_phone_active`: телефон уникален среди неудалённых клиентов |
| `customer_change_log` | заполняется триггером `AFTER UPDATE OF city, region`; строки неизменяемы (`DWX03`) |
| `customer_level_history` | `EXCLUDE USING gist` — интервалы клиента не пересекаются; partial unique — одна текущая версия; менять можно только `valid_to` |
| `consent` | `EXCLUDE USING gist` по `(customer_id, consent_type, интервал)`; одно активное согласие каждого типа; менять можно только `revoked_at` |
| `loyalty_card` | одна активная карта на клиента (`uq_loyalty_card_one_active`); `closed_at` заполнен тогда и только тогда, когда `status = 'closed'` |
