#!/usr/bin/env bash
set -euo pipefail

MIGRATIONS_DIR="${MIGRATIONS_DIR:-/migrations}"
SERVICES="${SERVICES:-crm catalog pos wms}"
PSQL=(psql -X -q -v ON_ERROR_STOP=1)

for attempt in $(seq 1 60); do
    if "${PSQL[@]}" -d postgres -tAc 'SELECT 1' >/dev/null 2>&1; then
        break
    fi
    echo "migrate: waiting for ${PGHOST:-local socket}:${PGPORT:-5432} (attempt ${attempt})"
    sleep 2
done

echo "migrate: cluster roles and databases"
"${PSQL[@]}" -d postgres -f "${MIGRATIONS_DIR}/cluster/000_roles_and_databases.sql"

is_applied() {
    local has_journal
    has_journal="$("${PSQL[@]}" -d "$1" -tA -c "SELECT to_regclass('util.schema_migration') IS NOT NULL")" || return 1
    if [ "${has_journal}" = "f" ]; then
        echo 0
        return 0
    fi
    "${PSQL[@]}" -d "$1" -tA -c "SELECT count(*) FROM util.schema_migration WHERE version = '$2'"
}

for svc in ${SERVICES}; do
    db="${svc}_service_db"
    for file in "${MIGRATIONS_DIR}"/common/*.sql "${MIGRATIONS_DIR}/${svc}"/*.sql; do
        version="$(basename "$(dirname "${file}")")/$(basename "${file}")"
        applied="$(is_applied "${db}" "${version}")" || applied="error"
        case "${applied}" in
            0) ;;
            1)
                echo "migrate: ${db} ${version} - already applied"
                continue
                ;;
            *)
                echo "migrate: cannot read migration journal of ${db} for ${version}: '${applied}'" >&2
                exit 1
                ;;
        esac
        echo "migrate: ${db} ${version}"
        "${PSQL[@]}" -d "${db}" --single-transaction \
            -f "${file}" \
            -c "INSERT INTO util.schema_migration (version) VALUES ('${version}')"
    done
done

echo "migrate: done"
