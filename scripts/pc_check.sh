#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/.."

SECTIONS="${1:-all}"
PY="${PYTHON:-python3}"
mkdir -p out
LOG="out/run_$(date +%Y%m%d_%H%M%S).log"

run() {
    echo "== $(date '+%F %T') commit=$(git rev-parse --short HEAD 2>/dev/null || echo none) sections=${SECTIONS} skip_seed=${SKIP_SEED:-0} check_args=${CHECK_ARGS:-}"
    docker --version
    docker compose version

    echo "== docker compose down -v"
    docker compose down -v --remove-orphans

    echo "== docker compose up -d"
    if ! docker compose up -d; then
        docker compose ps -a
        docker compose logs --no-color --tail=100
        return 1
    fi

    echo "== wait_ready"
    if ! ./scripts/wait_ready.sh; then
        docker compose logs --no-color --tail=100
        return 1
    fi

    if [ "${SKIP_SEED:-0}" != "1" ]; then
        echo "== seed"
        time ./scripts/seed.sh --seed 42 || return 1
    fi

    echo "== checker"
    "${PY}" hw01_check.py --submission ./hw01_submission.yaml --sections "${SECTIONS}" ${CHECK_ARGS:-} -v --json out/report.json
    local rc=$?
    echo "== checker exit code: ${rc}"

    echo "== docker compose ps -a"
    docker compose ps -a
    echo "== migrate log"
    docker compose logs --no-color migrate | tail -n 80
    return "${rc}"
}

run 2>&1 | tee "${LOG}"
rc=${PIPESTATUS[0]}
echo "log saved to ${LOG} (exit code ${rc})"
exit "${rc}"
