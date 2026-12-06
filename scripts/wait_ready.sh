#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

TIMEOUT="${WAIT_TIMEOUT:-300}"
DEADLINE=$((SECONDS + TIMEOUT))
DATABASES="crm_service_db catalog_service_db pos_service_db wms_service_db"

fail() {
    echo "wait_ready: $*" >&2
    docker compose ps -a >&2 || true
    exit 1
}

contract_views() {
    case "$1" in
        crm_service_db)     echo 2 ;;
        catalog_service_db) echo 2 ;;
        pos_service_db)     echo 4 ;;
        wms_service_db)     echo 6 ;;
    esac
}

container_state() {
    local id
    id="$(docker compose ps -aq "$1" 2>/dev/null | head -n 1)"
    if [ -z "${id}" ]; then
        echo "absent"
    else
        docker inspect -f '{{.State.Status}}:{{.State.ExitCode}}' "${id}"
    fi
}

query_equals() {
    local expected="$1"
    shift
    [ "$("$@" 2>/dev/null | tr -d '[:space:]')" = "${expected}" ]
}

wait_for() {
    local what="$1"
    shift
    until "$@" >/dev/null 2>&1; do
        if (( SECONDS >= DEADLINE )); then
            fail "timeout ${TIMEOUT}s while waiting for: ${what}"
        fi
        sleep 2
    done
    echo "wait_ready: ${what} - ok"
}

while true; do
    state="$(container_state migrate)"
    case "${state}" in
        exited:0)
            echo "wait_ready: migrations - ok"
            break
            ;;
        exited:*)
            docker compose logs --no-color migrate >&2 || true
            fail "migrate container failed (${state})"
            ;;
    esac
    if (( SECONDS >= DEADLINE )); then
        fail "timeout ${TIMEOUT}s while waiting for migrations (state ${state})"
    fi
    sleep 2
done

for db in ${DATABASES}; do
    n="$(contract_views "${db}")"
    wait_for "contract views in ${db} via pgbouncer" \
        query_equals "${n}" docker compose exec -T pg-master \
        psql -X -tA "postgresql://checker:checker@pgbouncer:6432/${db}" \
        -c "SELECT count(*) FROM pg_views WHERE schemaname = 'contract'"
done

wait_for "replica wal receiver is streaming (as checker)" \
    query_equals "streaming" docker compose exec -T pg-replica \
    psql -X -tA "postgresql://checker:checker@127.0.0.1:5432/pos_service_db" \
    -c "SELECT status FROM pg_stat_wal_receiver"

for db in ${DATABASES}; do
    n="$(contract_views "${db}")"
    wait_for "contract views in ${db} on replica" \
        query_equals "${n}" docker compose exec -T pg-replica \
        psql -X -tA -U postgres -d "${db}" \
        -c "SELECT count(*) FROM pg_views WHERE schemaname = 'contract'"
done

echo "wait_ready: all databases are ready"
