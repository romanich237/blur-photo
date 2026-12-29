#!/usr/bin/env bash
# Install Blur Photo on Linux without Docker.
set -Eeuo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
SKIP_SYSTEM=0
WITH_OPENCV=1

usage() {
    cat <<'HELP'
Использование: bash install.sh [--skip-system] [--without-opencv]
  --skip-system    Не устанавливать системные пакеты (нужен Python 3.10+).
  --without-opencv Установить только базовую обработку Pillow.
  --help           Показать справку.
HELP
}

for arg in "$@"; do
    case "$arg" in
        --skip-system) SKIP_SYSTEM=1 ;;
        --without-opencv) WITH_OPENCV=0 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Неизвестный параметр: $arg" >&2; usage; exit 2 ;;
    esac
done

die() { printf 'Ошибка: %s\n' "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }

[[ "$(uname -s)" == Linux ]] || die 'Этот установщик предназначен для Linux.'
if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
fi
printf '\nBlur Photo %s — установка\nСистема: %s\n' "$(cat VERSION)" "${PRETTY_NAME:-Linux}"

as_root() {
    if [[ $EUID -eq 0 ]]; then
        "$@"
    elif has sudo; then
        sudo "$@"
    elif has doas; then
        doas "$@"
    else
        die 'Требуются root-права для системных пакетов. Установи Python вручную и используй --skip-system.'
    fi
}

find_python() {
    local candidate
    for candidate in "${PYTHON_BIN:-python3}" python3.14 python3.13 python3.12 python3.11 python3.10; do
        if has "$candidate" && "$candidate" -c 'import sys; sys.exit(not (sys.version_info >= (3, 10)))'; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

install_packages() {
    # Detect the real package manager rather than rely on a list of distro names.
    if has apt-get; then
        as_root apt-get update
        as_root apt-get install -y python3 python3-venv python3-pip ca-certificates
    elif has dnf; then
        as_root dnf install -y python3 python3-pip ca-certificates
        if ! find_python >/dev/null; then
            as_root dnf install -y python3.11 python3.11-pip || die 'Нужен Python 3.10+ (например, Python 3.11).'
        fi
    elif has yum; then
        as_root yum install -y python3 python3-pip ca-certificates
        if ! find_python >/dev/null; then
            as_root yum install -y python3.11 python3.11-pip || die 'Нужен Python 3.10+ из поддерживаемого репозитория.'
        fi
    elif has pacman; then
        # Avoid partial upgrades on Arch; use an already up-to-date system.
        as_root pacman -S --needed --noconfirm python python-pip ca-certificates
    elif has zypper; then
        as_root zypper --non-interactive install python3 python3-pip ca-certificates
        if ! find_python >/dev/null; then
            as_root zypper --non-interactive install python311 python311-pip || die 'Нужен Python 3.10+.'
        fi
    elif has apk; then
        as_root apk add python3 py3-pip py3-virtualenv ca-certificates
    elif has xbps-install; then
        as_root xbps-install -Sy python3 python3-pip ca-certificates
    elif has eopkg; then
        as_root eopkg install -y python3 pip ca-certs
    elif has emerge; then
        as_root emerge --ask=n dev-lang/python dev-python/pip app-misc/ca-certificates
    elif has urpmi; then
        as_root urpmi --auto python3 python3-pip ca-certificates
    elif has nix; then
        die 'NixOS: запусти nix shell nixpkgs#python312 nixpkgs#python312Packages.pip, затем bash install.sh --skip-system --without-opencv.'
    else
        die 'Неизвестный менеджер пакетов: установи Python 3.10+, pip и venv и запусти с --skip-system.'
    fi
}

if [[ $SKIP_SYSTEM -eq 0 ]]; then
    install_packages
fi
PYTHON="$(find_python)" || die 'Не найден Python 3.10+. Установи поддерживаемую версию и повтори запуск.'
printf 'Python: %s\n' "$("$PYTHON" --version)"

if [[ ! -x .venv/bin/python ]]; then
    if ! "$PYTHON" -m venv .venv; then
        if ! "$PYTHON" -m virtualenv .venv; then
            die 'Не удалось создать виртуальное окружение. Установи venv/virtualenv для выбранного Python.'
        fi
    fi
fi
.venv/bin/python -c 'import sys; sys.exit(not (sys.version_info >= (3, 10)))' ||
    die 'Существующее .venv использует старый Python. Переименуй .venv и запусти установщик снова.'

# Packages are installed only to the project venv, not system Python.
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if [[ $WITH_OPENCV -eq 1 ]]; then
    if ! .venv/bin/python -m pip install --only-binary=:all: -r requirements-opencv.txt; then
        printf 'OpenCV недоступен для этой архитектуры/Python. Используется Pillow.\n' >&2
    fi
fi

if [[ ! -e config.json ]]; then
    (umask 077; cp config.example.json config.json)
fi

.venv/bin/python -c 'import telegram, PIL; import image_processing; print("Обработка:", "OpenCV + Pillow" if image_processing.cv2 is not None else "Pillow")'
printf '\nУстановка завершена.\n1. Укажи токен BotFather в config.json.\n2. Запусти: .venv/bin/python bot.py\n'
