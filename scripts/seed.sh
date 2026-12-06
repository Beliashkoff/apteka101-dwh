#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-}"
if [ -z "${PY}" ]; then
    for candidate in python3 python; do
        if command -v "${candidate}" >/dev/null 2>&1 \
            && "${candidate}" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
            PY="${candidate}"
            break
        fi
    done
fi
if [ -z "${PY}" ]; then
    echo "seed: Python 3.8+ not found, set PYTHON=/path/to/python" >&2
    exit 1
fi

exec "${PY}" -c 'import sys; sys.path.insert(0, "generator"); from apteka_gen.__main__ import main; sys.exit(main())' "$@"
