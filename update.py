"""Безопасное ручное и периодическое обновление из GitHub."""
import argparse
import fcntl
import importlib.util
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
ORIGIN_URLS = {
    "https://github.com/romanich237/blur-photo.git",
    "https://github.com/romanich237/blur-photo",
    "git@github.com:romanich237/blur-photo.git",
    "ssh://git@github.com/romanich237/blur-photo.git",
}
LOG = logging.getLogger("обновление")
DEPENDENCIES = {"requirements.txt", "requirements-opencv.txt"}


class UpdateError(Exception):
    """Ошибка обновления, безопасная для вывода в журнал."""


def run(*args, timeout=120, input_text=None):
    """Выполняет команду без интерактивного запроса Git и без вывода секретов."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    for key in ("BOT_TOKEN", "ALLOWED_USER_IDS"):
        env.pop(key, None)
    try:
        result = subprocess.run(args, cwd=ROOT, env=env, input=input_text,
                                text=True, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateError(f"Не удалось выполнить {Path(args[0]).name}: {type(exc).__name__}.") from None
    if result.returncode:
        raise UpdateError(f"Команда {Path(args[0]).name} завершилась с кодом {result.returncode}.")
    return result.stdout.strip()


def git(*args):
    """Выполняет операцию Git в каталоге проекта."""
    return run("git", *args)


def clean_tree():
    """Проверяет отсутствие незакоммиченных и новых неигнорируемых файлов."""
    return not git("status", "--porcelain", "--untracked-files=normal")


def update_options():
    """Читает параметры автообновления, не выполняя содержимое .env."""
    values = dotenv_values(ROOT / ".env", interpolate=False)
    enabled = str(values.get("AUTO_UPDATE", "true")).lower()
    if enabled not in {"true", "false", "1", "0"}:
        raise UpdateError("AUTO_UPDATE должен быть true или false.")
    try:
        interval = int(values.get("UPDATE_INTERVAL_MIN", "60"))
    except (ValueError, TypeError):
        raise UpdateError("UPDATE_INTERVAL_MIN должен быть целым числом.") from None
    if not 5 <= interval <= 1440:
        raise UpdateError("UPDATE_INTERVAL_MIN: допустимо от 5 до 1440 минут.")
    return enabled in {"true", "1"}, interval


def pm2_path():
    """Находит глобальный или локальный PM2."""
    local = ROOT / ".pm2-runtime/node_modules/.bin/pm2"
    path = shutil.which("pm2") or (str(local) if local.is_file() else None)
    if not path:
        raise UpdateError("PM2 не найден. Для ручного запуска используй --no-pm2.")
    return path


def restart_bot():
    """Перезапускает только бота, не прерывая процесс автообновления."""
    run(pm2_path(), "restart", "blur-photo")
    run(pm2_path(), "save")


def check_installation():
    """Проверяет зависимости, импорт бота и локальные настройки без запроса к Telegram."""
    run(sys.executable, "-m", "pip", "check")
    run(sys.executable, "-c", "import bot; from settings import read_config; read_config()")


def update_dependencies(changed):
    """Обновляет только изменившиеся списки зависимостей."""
    if "requirements.txt" in changed:
        run(sys.executable, "-m", "pip", "install", "-r", "requirements.txt", timeout=900)
    if "requirements-opencv.txt" in changed and importlib.util.find_spec("cv2") is not None:
        run(sys.executable, "-m", "pip", "install", "--only-binary=:all:",
            "-r", "requirements-opencv.txt", timeout=900)


def restore_dependencies(snapshot):
    """Пытается восстановить версии пакетов из снимка перед обновлением."""
    if snapshot is None:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".txt") as temp:
        temp.write(snapshot + "\n")
        temp.flush()
        run(sys.executable, "-m", "pip", "install", "-r", temp.name, timeout=900)


def apply_update(restart=True):
    """Обновляет только чистую ветку main и откатывает неудачную проверку."""
    if git("branch", "--show-current") != "main":
        raise UpdateError("Автообновление разрешено только в ветке main.")
    if git("remote", "get-url", "origin") not in ORIGIN_URLS:
        raise UpdateError("origin не соответствует официальному репозиторию Blur Photo.")
    if not clean_tree():
        raise UpdateError("Есть локальные изменения или новые файлы. Обновление пропущено.")
    old = git("rev-parse", "HEAD")
    git("fetch", "--no-tags", "--no-recurse-submodules", "origin", "main")
    target = git("rev-parse", "FETCH_HEAD")
    if target == old:
        LOG.info("Уже установлена актуальная версия.")
        return False
    git("merge-base", "--is-ancestor", old, target)
    if not clean_tree() or git("rev-parse", "HEAD") != old:
        raise UpdateError("Рабочая копия изменилась во время проверки.")
    if restart:
        pm2_path()
    changed = set(git("diff", "--name-only", old, target).splitlines())
    snapshot = run(sys.executable, "-m", "pip", "freeze") if changed & DEPENDENCIES else None
    LOG.info("Обновление %s → %s.", old[:8], target[:8])
    git("merge", "--ff-only", "--no-overwrite-ignore", target)
    try:
        update_dependencies(changed)
        check_installation()
        if restart:
            restart_bot()
    except Exception as exc:
        LOG.error("Новая версия не прошла проверку: %s", type(exc).__name__)
        # Не уничтожаем правки, сделанные другим процессом или пользователем.
        if git("rev-parse", "HEAD") != target or not clean_tree():
            raise UpdateError("Автоматический откат остановлен: обнаружены новые изменения.") from None
        git("reset", "--keep", old)
        try:
            restore_dependencies(snapshot)
            check_installation()
            if restart:
                restart_bot()
        except UpdateError:
            raise UpdateError("Код возвращён, но восстановление зависимостей или PM2 требует ручной проверки.") from None
        raise UpdateError("Обновление отменено, предыдущая версия восстановлена.") from None
    LOG.info("Обновление завершено: %s.", target[:8])
    return True


def update_once(restart=True):
    """Не допускает одновременного ручного и автоматического обновления."""
    with (ROOT / ".update.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise UpdateError("Другое обновление уже выполняется.") from None
        return apply_update(restart)


def watch():
    """Проверяет GitHub с заданным интервалом; настройки перечитываются каждую минуту."""
    next_check = 0.0
    last_interval = None
    while True:
        try:
            enabled, interval = update_options()
            if not enabled:
                next_check = 0.0
            elif time.monotonic() >= next_check or interval != last_interval:
                try:
                    updated = update_once()
                    if updated:
                        # Загружаем новую версию самого автообновлятора без перезапуска PM2.
                        os.execv(sys.executable, [sys.executable, str(ROOT / "update.py"), "--watch"])
                finally:
                    next_check = time.monotonic() + interval * 60
                    last_interval = interval
        except UpdateError as exc:
            LOG.warning("%s", exc)
        except Exception as exc:
            LOG.warning("Ошибка автообновления: %s.", type(exc).__name__)
        time.sleep(60)


def main():
    """Запускает ручную проверку или фоновый режим PM2."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
    parser = argparse.ArgumentParser(description="Обновление Blur Photo из GitHub")
    parser.add_argument("--watch", action="store_true", help="Фоновое автообновление")
    parser.add_argument("--no-pm2", action="store_true", help="Не перезапускать бота")
    args = parser.parse_args()
    if args.watch:
        watch()
    else:
        try:
            update_once(restart=not args.no_pm2)
        except UpdateError as exc:
            LOG.error("%s", exc)
            return 1
        except Exception as exc:
            LOG.error("Ошибка обновления: %s.", type(exc).__name__)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
