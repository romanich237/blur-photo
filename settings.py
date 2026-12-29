"""Чтение и безопасное создание локальных настроек без выполнения команд из .env."""
import getpass
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
TOKEN_RE = re.compile(r"[0-9]+:[A-Za-z0-9_-]+")
LIMITS = {
    "MAX_FILE_MB": (10, 1, 19),
    "MAX_IMAGE_PIXELS": (16000000, 10000, 25000000),
    "WORKERS": (2, 1, 4),
}


def valid_token(token):
    """Проверяет формат токена Telegram без обращения к сети."""
    return isinstance(token, str) and TOKEN_RE.fullmatch(token) is not None


def parse_ids(value):
    """Разбирает список разрешённых Telegram ID; звёздочка означает общий доступ."""
    if value == "*":
        return []
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\s*,\s*[0-9]+)*", value.strip()):
        raise ValueError("ALLOWED_USER_IDS: укажи положительные ID через запятую или * для публичного доступа.")
    ids = list(dict.fromkeys(int(part.strip()) for part in value.split(",")))
    if any(uid <= 0 for uid in ids):
        raise ValueError("Telegram ID должны быть положительными.")
    return ids


def legacy_values(root):
    """Читает параметры старой конфигурации JSON для переноса в .env."""
    path = root / "config.json"
    if not path.exists():
        return {}
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("Некорректный старый config.json.")
    result = {}
    if valid_token(cfg.get("bot_token")):
        result["BOT_TOKEN"] = cfg["bot_token"]
    if "allowed_user_ids" in cfg:
        ids = cfg["allowed_user_ids"]
        if not isinstance(ids, list) or any(type(uid) is not int or uid <= 0 for uid in ids):
            raise ValueError("Некорректные allowed_user_ids в config.json.")
        if ids or "BOT_TOKEN" in result:
            result["ALLOWED_USER_IDS"] = ",".join(map(str, ids)) or "*"
    for key in LIMITS:
        if key.lower() in cfg:
            result[key] = str(cfg[key.lower()])
    return result


def read_config(root=ROOT, environ=None):
    """Объединяет источники настроек и проверяет допустимые значения."""
    environ = os.environ if environ is None else environ
    env_path = root / ".env"
    # Настройки из .env имеют приоритет над устаревшими переменными PM2.
    values = {} if env_path.exists() else legacy_values(root)
    values.update({key: environ[key] for key in ("BOT_TOKEN", "ALLOWED_USER_IDS", *LIMITS) if key in environ})
    if env_path.exists():
        values.update(dotenv_values(env_path, interpolate=False))
    token = values.get("BOT_TOKEN")
    if not valid_token(token):
        raise ValueError("Укажи корректный BOT_TOKEN в .env.")
    cfg = {"bot_token": token, "allowed_user_ids": parse_ids(values.get("ALLOWED_USER_IDS"))}
    for key, (default, low, high) in LIMITS.items():
        raw = values.get(key, str(default))
        try:
            value = int(raw)
        except (ValueError, TypeError):
            raise ValueError(f"{key}: ожидается целое число.") from None
        if not low <= value <= high:
            raise ValueError(f"{key}: допустимое значение от {low} до {high}.")
        cfg[key.lower()] = value
    return cfg


def write_env(root, cfg):
    """Создаёт защищённый файл .env без перезаписи существующей конфигурации."""
    lines = [
        "# Blur Photo — локальная конфигурация (не публикуй этот файл).",
        f"BOT_TOKEN={cfg['bot_token']}",
        f"ALLOWED_USER_IDS={','.join(map(str, cfg['allowed_user_ids'])) or '*'}",
        *(f"{key}={cfg[key.lower()]}" for key in LIMITS),
        "AUTO_UPDATE=true",
        "UPDATE_INTERVAL_MIN=60",
        "",
    ]
    # Создаём файл атомарно, не предоставляя доступ другим пользователям.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, prefix=".env.",
                                     delete=False) as temp:
        path = Path(temp.name)
        try:
            temp.write("\n".join(lines))
            temp.flush()
            os.fsync(temp.fileno())
            os.link(path, root / ".env")
        finally:
            path.unlink(missing_ok=True)


def configure(root=ROOT):
    """Сохраняет текущие настройки или запрашивает данные для первоначальной установки."""
    env_path = root / ".env"
    if env_path.exists():
        # Не перезаписываем существующие настройки при повторной установке.
        read_config(root, {})
        env_path.chmod(0o600)
        print("Существующий .env сохранён.")
        return
    values = legacy_values(root)
    values.update({key: os.environ[key] for key in ("BOT_TOKEN", "ALLOWED_USER_IDS", *LIMITS) if key in os.environ})
    token = values.get("BOT_TOKEN")
    if not valid_token(token):
        if not sys.stdin.isatty():
            raise ValueError("Для автоматической установки заранее создай .env из .env.example.")
        while not valid_token(token):
            token = getpass.getpass("Токен Telegram-бота (ввод скрыт): ").strip()
            if not valid_token(token):
                print("Неверный формат токена. Получи его у @BotFather.")
    ids = values.get("ALLOWED_USER_IDS")
    if ids is None:
        if not sys.stdin.isatty():
            raise ValueError("Укажи ALLOWED_USER_IDS в .env.")
        while True:
            ids = input("Твой Telegram ID (несколько через запятую, * — публичный доступ): ").strip()
            try:
                parse_ids(ids)
                break
            except ValueError as exc:
                print(exc)
    values["BOT_TOKEN"] = token
    values["ALLOWED_USER_IDS"] = ids
    cfg = read_config(root, values)
    write_env(root, cfg)
    print(".env создан с правами 600.")
    if (root / "config.json").exists():
        print("Настройки перенесены из config.json. Старый файл оставлен; после проверки его можно удалить.")


if __name__ == "__main__":
    try:
        configure()
    except (ValueError, OSError, EOFError, KeyboardInterrupt) as exc:
        # Не выводим текст исключения: в конфигурации может находиться токен.
        print(f"Не удалось настроить .env ({type(exc).__name__}). Проверь формат и права файла; для неинтерактивной установки создай .env из .env.example.", file=sys.stderr)
        sys.exit(1)
