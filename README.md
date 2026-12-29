<div align="center">

# Blur Photo

**Telegram-бот для улучшения фотографий**

[![Версия](https://img.shields.io/badge/version-1.0.4-2563eb)](VERSION)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?logo=telegram&logoColor=white)](https://core.telegram.org/bots)

</div>

## Возможности

- `/auto` — автоматическое улучшение.
- `/sharp` — повышение резкости.
- `/noise` — удаление шума.
- `/contrast` — коррекция контраста.
- `/upscale` — увеличение разрешения ×2.

Поддерживаются JPEG, PNG и WebP. Обработка выполняется локально через Pillow и OpenCV, без хранения фотографий на диске и платных API.

> [!NOTE]
> Непрозрачную замазку и утраченные детали достоверно восстановить невозможно. Обрабатывай собственные изображения или изображения с разрешения владельца.

## Установка

```bash
git clone https://github.com/romanich237/blur-photo.git
cd blur-photo
bash install.sh
```

Требуется Linux, Bash и Python 3.10+. Установщик запросит токен от [@BotFather](https://t.me/BotFather) и Telegram ID, сохранит их в `.env` и запустит бота через PM2.

| Параметр установки | Назначение |
|---|---|
| `--skip-system` | Пропустить установку системных пакетов |
| `--without-opencv` | Пропустить установку OpenCV |
| `--no-pm2` | Установка без запуска PM2 |

## Настройки

```dotenv
BOT_TOKEN=TOKEN_FROM_BOTFATHER
ALLOWED_USER_IDS=123456789
MAX_FILE_MB=10
MAX_IMAGE_PIXELS=16000000
WORKERS=2
AUTO_UPDATE=true
UPDATE_INTERVAL_MIN=60
```

`ALLOWED_USER_IDS` — ID через запятую или `*` для общего доступа. Файл `.env` не попадает в Git и сохраняется при обновлении. Настройки из старого `config.json` переносятся при первом запуске установщика.

## Управление

```bash
pm2 status
pm2 logs blur-photo
pm2 restart blur-photo
pm2 stop blur-photo
```

При локальной установке PM2 используй `./.pm2-runtime/node_modules/.bin/pm2` вместо `pm2`.

Для автозапуска после перезагрузки: `pm2 startup` (выполни выведенную команду), затем `pm2 save`.

Ручной запуск без PM2:

```bash
.venv/bin/python bot.py
```

## Обновление

По умолчанию процесс `blur-photo-update` проверяет ветку `main` на GitHub каждые 60 минут. Интервал задаётся в `UPDATE_INTERVAL_MIN` (5–1440 минут). Для отключения установи `AUTO_UPDATE=false` в `.env`.

Ручная проверка:

```bash
bash update.sh
pm2 logs blur-photo-update
```

Обновление пропускается при локальных изменениях; при ошибке проверки выполняется попытка отката к предыдущей версии. `.env` не перезаписывается.

Для обновления без PM2: `bash update.sh --no-pm2` (перезапусти бота вручную).

---

Разработчик — [Роман](https://github.com/romanich237) · [Сообщить об ошибке](https://github.com/romanich237/blur-photo/issues)
