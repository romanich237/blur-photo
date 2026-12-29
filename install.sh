#!/usr/bin/env bash
# Установка Blur Photo на Linux без Docker.
set -Eeuo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
SKIP_SYSTEM=0
WITH_OPENCV=1
WITH_PM2=1

# Выводит справку по параметрам установщика.
usage() {
    cat <<'HELP'
Использование: bash install.sh [--skip-system] [--without-opencv] [--no-pm2]
  --skip-system    Не устанавливать системные пакеты (нужен Python 3.10+).
  --without-opencv Установить только базовую обработку Pillow.
  --no-pm2         Только установить и настроить, не запускать через PM2.
  --help           Показать справку.
HELP
}

for arg in "$@"; do
    case "$arg" in
        --skip-system) SKIP_SYSTEM=1 ;;
        --without-opencv) WITH_OPENCV=0 ;;
        --no-pm2) WITH_PM2=0 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Неизвестный параметр: $arg" >&2; usage; exit 2 ;;
    esac
done

# Выводит сообщение об ошибке и завершает установку.
die() { printf 'Ошибка: %s\n' "$*" >&2; exit 1; }
# Проверяет наличие команды в PATH.
has() { command -v "$1" >/dev/null 2>&1; }

[[ "$(uname -s)" == Linux ]] || die 'Этот установщик предназначен для Linux.'
if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
fi
printf '\nBlur Photo %s — установка\nСистема: %s\n' "$(cat VERSION)" "${PRETTY_NAME:-Linux}"

# Выполняет команду с правами root через sudo или doas при необходимости.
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

# Ищет установленный интерпретатор Python версии 3.10 или новее.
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

# Устанавливает системные зависимости через доступный менеджер пакетов.
install_packages() {
    # Определяем менеджер пакетов, а не название дистрибутива.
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
        # Избегаем частичного обновления Arch: используем актуальные системные пакеты.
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

# Устанавливаем зависимости в окружение проекта, не затрагивая системный Python.
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if [[ $WITH_OPENCV -eq 1 ]]; then
    if ! .venv/bin/python -m pip install --only-binary=:all: -r requirements-opencv.txt; then
        printf 'OpenCV недоступен для этой архитектуры/Python. Используется Pillow.\n' >&2
    fi
fi

# Запрашиваем данные при первой установке, не перезаписывая существующий .env.
.venv/bin/python settings.py
.venv/bin/python -c 'import telegram, PIL; import image_processing; print("Обработка:", "OpenCV + Pillow" if image_processing.cv2 is not None else "Pillow")'

# Устанавливает Node.js и npm для работы PM2.
install_node() {
    if has apt-get; then
        as_root apt-get install -y nodejs npm
    elif has dnf; then
        as_root dnf install -y nodejs npm
    elif has yum; then
        as_root yum install -y nodejs npm
    elif has pacman; then
        as_root pacman -S --needed --noconfirm nodejs npm
    elif has zypper; then
        as_root zypper --non-interactive install nodejs-default npm-default
    elif has apk; then
        as_root apk add nodejs npm
    elif has xbps-install; then
        as_root xbps-install -Sy nodejs
    elif has eopkg; then
        as_root eopkg install -y nodejs
    elif has emerge; then
        as_root emerge --ask=n net-libs/nodejs
    elif has urpmi; then
        as_root urpmi --auto nodejs npm
    else
        return 1
    fi
}

if [[ $WITH_PM2 -eq 1 ]]; then
    # Используем имеющийся PM2 или устанавливаем его локально без глобальных изменений npm.
    if has pm2; then
        PM2_BIN="$(command -v pm2)"
    else
        PM2_BIN="$PWD/.pm2-runtime/node_modules/.bin/pm2"
        if ! has node || ! has npm; then
            if [[ $SKIP_SYSTEM -eq 0 ]]; then
                install_node || die 'Не удалось установить Node.js/npm. Установи их вручную или повтори с --no-pm2.'
            fi
        fi
        has node && has npm || die 'Для PM2 нужны Node.js и npm. Установи их вручную или используй --no-pm2.'
        if [[ ! -x "$PM2_BIN" ]]; then
            npm install --prefix "$PWD/.pm2-runtime" --no-save --no-audit --no-fund pm2@6
        fi
    fi
    # Не передаём секреты бота в окружение и сохранённый список процессов PM2.
    env -u BOT_TOKEN -u ALLOWED_USER_IDS -u MAX_FILE_MB -u MAX_IMAGE_PIXELS -u WORKERS \
        "$PM2_BIN" startOrRestart ecosystem.config.cjs --only blur-photo
    env -u BOT_TOKEN -u ALLOWED_USER_IDS -u MAX_FILE_MB -u MAX_IMAGE_PIXELS -u WORKERS "$PM2_BIN" save
    printf '\nУстановка завершена. Бот запущен через PM2.\nЛоги: %s logs blur-photo\n' "$PM2_BIN"
else
    printf '\nУстановка завершена. Ручной запуск: .venv/bin/python bot.py\n'
fi
