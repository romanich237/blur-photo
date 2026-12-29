#!/usr/bin/env bash
# Ручной запуск проверки обновлений из GitHub.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then
    echo 'Сначала запусти bash install.sh.' >&2
    exit 1
fi
exec .venv/bin/python update.py "$@"
