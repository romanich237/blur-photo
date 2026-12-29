"""Blur Photo Telegram bot."""
import asyncio
from contextlib import suppress
import json
import logging
import os
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from telegram import BotCommand, InputFile, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from image_processing import MODES, process

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
LOG = logging.getLogger("blur-photo")


def read_config() -> dict:
    path = ROOT / "config.json"
    cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    cfg["bot_token"] = os.environ.get("BOT_TOKEN") or cfg.get("bot_token")
    if not isinstance(cfg["bot_token"], str) or not cfg["bot_token"].strip() or cfg["bot_token"] == "TOKEN_FROM_BOTFATHER":
        raise ValueError("Укажи bot_token в config.json или переменную BOT_TOKEN.")
    cfg.setdefault("allowed_user_ids", [])
    cfg.setdefault("max_file_mb", 10)
    cfg.setdefault("max_image_pixels", 16000000)
    cfg.setdefault("workers", 2)
    if (not isinstance(cfg["allowed_user_ids"], list)
            or any(type(uid) is not int or uid <= 0 for uid in cfg["allowed_user_ids"])):
        raise ValueError("allowed_user_ids должен быть списком положительных целых ID.")
    for key, low, high in (("max_file_mb", 1, 19), ("max_image_pixels", 10000, 25000000), ("workers", 1, 4)):
        if type(cfg[key]) is not int or not low <= cfg[key] <= high:
            raise ValueError(f"{key}: допустимое значение от {low} до {high}.")
    return cfg


def allowed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    cfg = context.application.bot_data["config"]
    user, chat = update.effective_user, update.effective_chat
    return bool(user and chat and chat.type == ChatType.PRIVATE and
                (not cfg["allowed_user_ids"] or user.id in cfg["allowed_user_ids"]))


def help_text(mode: str = "auto") -> str:
    return (f"Blur Photo {VERSION}\n\n"
            "Отправь фотографию или изображение файлом. Обработка выполняется локально.\n"
            f"Текущий режим: {MODES[mode]}\n\n"
            "/auto — автоматическое улучшение\n"
            "/sharp — повышение резкости\n"
            "/noise — удаление шума\n"
            "/contrast — улучшение контраста\n"
            "/upscale — увеличение ×2\n"
            "/help — помощь\n\n"
            "Непрозрачную замазку, уничтоженные пиксели и закрытые области достоверно восстановить нельзя. "
            "Используй бот только для собственных изображений или с разрешения владельца.")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update, context):
        return
    await update.effective_message.reply_text(help_text(context.user_data.get("mode", "auto")))


async def change_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update, context):
        return
    mode = update.effective_message.text.split()[0].split("@")[0].removeprefix("/")
    context.user_data["mode"] = mode
    await update.effective_message.reply_text(f"Режим: {MODES[mode]}. Отправь фото.")


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update, context):
        return
    msg = update.effective_message
    cfg = context.application.bot_data["config"]
    source = msg.photo[-1] if msg.photo else msg.document
    max_bytes = cfg["max_file_mb"] * 1024 * 1024
    if source.file_size is None or source.file_size > max_bytes:
        await msg.reply_text(f"Размер файла должен быть известен и не превышать {cfg['max_file_mb']} МБ.")
        return
    mode = context.user_data.get("mode", "auto")
    state = await msg.reply_text("Обрабатываю изображение…")
    try:
        # Concurrency is bounded by the application's concurrent_updates setting.
        remote = await context.bot.get_file(source.file_id)
        data = await remote.download_as_bytearray()
        if len(data) > max_bytes:
            raise ValueError("Превышен размер файла.")
        result = await asyncio.to_thread(process, bytes(data), mode, cfg["max_image_pixels"])
        with result:
            await msg.reply_document(InputFile(result, filename="blur-photo.jpg"),
                caption=f"Готово: {MODES[mode]}. Улучшение не гарантирует восстановление исходных деталей.")
        with suppress(TelegramError):
            await state.delete()
    except (ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        await state.edit_text("Не удалось обработать файл. Проверь формат (JPG, PNG, WebP), размер и разрешение.")
    except Exception as exc:
        # Never log exception text or request URLs that could contain a bot token.
        LOG.warning("Обработка не завершена: %s", type(exc).__name__)
        await state.edit_text("Ошибка обработки или отправки. Попробуй ещё раз.")


async def post_init(app: Application) -> None:
    await app.bot.set_my_commands([
        BotCommand("start", "Запустить бота"),
        *(BotCommand(key, label) for key, label in MODES.items()),
        BotCommand("help", "Помощь"),
    ])


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    LOG.warning("Ошибка Telegram: %s", type(context.error).__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    # HTTP client logs may include Telegram API credentials in URLs.
    for name in ("httpx", "httpcore", "telegram", "telegram.ext"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    try:
        cfg = read_config()
    except (OSError, ValueError, TypeError) as exc:
        raise SystemExit(f"Ошибка конфигурации: {type(exc).__name__}. Проверь config.json и config.example.json.") from None
    try:
        app = (Application.builder().token(cfg["bot_token"]).concurrent_updates(cfg["workers"])
               .post_init(post_init).build())
        app.bot_data["config"] = cfg
        app.add_handler(CommandHandler(["start", "help"], start))
        app.add_handler(CommandHandler(list(MODES), change_mode))
        app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_image))
        app.add_error_handler(handle_error)
        LOG.info("Blur Photo %s запущен", VERSION)
        app.run_polling(allowed_updates=["message"])
    except Exception as exc:
        raise SystemExit(f"Бот не запустился: {type(exc).__name__}. Проверь токен и подключение к Telegram.") from None


if __name__ == "__main__":
    main()
