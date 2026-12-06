# Лог внешних источников

| что взято | откуда | где используется |
|---|---|---|
| схема реплики: `pg_basebackup` в одноразовом контейнере, `PGDATA` для PostgreSQL 18, healthcheck | `week02/sem/demo2_automated_replication` (репозиторий курса) | `docker-compose.yml`: `pg-master`, `pg-replica-init`, `pg-replica` |
| параметры PgBouncer и образ `edoburu/pgbouncer` | `week02/sem/demo3_pgbouncer` (репозиторий курса) | `config/pgbouncer/pgbouncer.ini`, сервис `pgbouncer` |
| поведение `INSERT … ON CONFLICT` и `CHECK` | документация PostgreSQL, `INSERT` | `wms.tg_movement_apply_stock` |
| `EXCLUDE USING gist` с `btree_gist` | документация PostgreSQL, `btree_gist` и Exclusion Constraints | `catalog.price`, `catalog.sku_version`, `crm.*`, `pos.shift` |
| отложенные `CONSTRAINT TRIGGER` | документация PostgreSQL, `CREATE TRIGGER` | `pos.tg_i3_*`, `pos.tg_i11_*`, `pos.tg_i12_*` |

При подготовке кода использовалась LLM (Claude).
