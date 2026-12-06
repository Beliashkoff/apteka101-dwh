# ER-диаграммы источников

Диаграммы построены по миграциям `migrations/<service>/010_*_schema.sql`, по одной на базу:

| база | диаграмма | схема |
|---|---|---|
| `crm_service_db` | [crm.md](crm.md) | `crm` |
| `catalog_service_db` | [catalog.md](catalog.md) | `catalog` |
| `pos_service_db` | [pos.md](pos.md) | `pos` |
| `wms_service_db` | [wms.md](wms.md) | `wms` |

## Обозначения

- `PK`, `FK`, `UK` — первичный, внешний и уникальный ключ внутри своей базы.
- Первое слово комментария — обязательность: `NN` — `NOT NULL`, `null` — колонка может быть пустой. Дальше — формат BK, домен значений или точность `numeric`.
- `gen` — генерируемая колонка (`GENERATED ALWAYS AS … STORED`), её нельзя записать.
- Сплошная линия — `FOREIGN KEY` внутри базы. Пунктир — логическая ссылка по business key в другую базу, без `FOREIGN KEY`.
- Сущности с префиксом `EXT_` живут в другой базе. У них показана только колонка связи: BK сущности или колонка, которая ссылается на BK этой базы.
- Технические колонки на всех таблицах не нарисованы, чтобы не загромождать: `created_at timestamptz NN`, `updated_at timestamptz NN` (ставится триггером `util.tg_touch_updated_at`), `created_by text NN`. `deleted_at` показан там, где он есть: это мягкое удаление.
- Во всех таблицах с BK есть триггер неизменяемости BK (I2) и запрет физического `DELETE` (`DWX01`).

## Ссылки между базами

Все связи между сервисами логические, по BK. Целостность обеспечивает приложение (генератор), проверяют её кросс-проверки чекера X01–X10.

```mermaid
flowchart LR
    subgraph CRM["crm_service_db"]
        crm_customer["customer<br/>CUST-NNNNNNN"]
        crm_card["loyalty_card<br/>CARD-NNNNNNNN"]
    end
    subgraph CAT["catalog_service_db"]
        cat_sku["sku<br/>SKU-NNNNNN"]
        cat_ver["sku_version<br/>название, категория, is_rx"]
        cat_price["price<br/>scope_bk"]
    end
    subgraph POS["pos_service_db"]
        pos_ph["pharmacy<br/>PH-NNNN"]
        pos_rcpt["receipt<br/>RCPT-YYYYMMDD-NNNNNN"]
        pos_line["receipt_line"]
    end
    subgraph WMS["wms_service_db"]
        wms_loc["location<br/>DC-NN / PH-NNNN"]
        wms_batch["batch<br/>BATCH-YYYY-NNNNN"]
        wms_pl["purchase_line"]
        wms_mov["movement<br/>MOV-YYYYMMDD-NNNNNN"]
    end

    pos_rcpt -.->|"customer_bk"| crm_customer
    pos_rcpt -.->|"loyalty_card_bk"| crm_card
    pos_line -.->|"sku"| cat_sku
    pos_line -.->|"batch_bk"| wms_batch
    pos_line -.->|"снимки sku_name_snapshot, is_rx_snapshot"| cat_ver
    pos_line -.->|"снимок unit_price"| cat_price
    wms_batch -.->|"sku"| cat_sku
    wms_pl -.->|"sku"| cat_sku
    cat_price -.->|"scope_bk при price_scope = pharmacy"| pos_ph
    wms_loc -.->|"location_bk = pharmacy_bk"| pos_ph
    wms_mov -.->|"source_doc_bk у sale_writeoff"| pos_rcpt
```

| откуда | колонка | куда | проверка чекера |
|---|---|---|---|
| `pos.receipt_line` | `sku` | `catalog.sku.sku` | X01 |
| `wms.purchase_line` | `sku` | `catalog.sku.sku` | X02 |
| `wms.batch` | `sku` | `catalog.sku.sku` | X03 |
| `pos.receipt` | `customer_bk` | `crm.customer.customer_bk` (только неудалённые) | X04 |
| `pos.receipt_line` | `batch_bk` | `wms.batch.batch_bk` | X05 |
| `wms.movement` (получатель-аптека) | `dst_bk` через `wms.location.location_bk` | `pos.pharmacy.pharmacy_bk` | X06 |
| `pos.receipt_line` | `batch_bk` и дата чека | `wms.batch.expiry_date`: продажа не позже срока годности | X07 |
| `pos.receipt_line` | `sku`, аптека и дата чека | `catalog.price`: на дату продажи действовала цена сети, региона или аптеки | X08 |
| `pos.receipt_line` | пара `sku`, `batch_bk` | `wms.batch.sku` | X09 |
| `pos.receipt_line` | `is_rx_snapshot` | текущий `is_rx` из `catalog.sku_version`, допуск 5% | X10 |
| `pos.receipt` | `loyalty_card_bk` | `crm.loyalty_card.card_bk` | — |
| `catalog.price` | `scope_bk` (`PH-NNNN`) | `pos.pharmacy.pharmacy_bk` | — |
| `wms.movement` | `source_doc_bk` (`RCPT-…`, `PO-…`) | `pos.receipt.receipt_bk`, `wms.purchase_order.purchase_bk` | — |

Коды регионов `RU-XXX` (ISO 3166-2) в `crm.customer`, `catalog.price`, `pos.pharmacy` и `wms.location` — общий домен значений, а не сущность: отдельного справочника регионов ни в одном сервисе нет.
