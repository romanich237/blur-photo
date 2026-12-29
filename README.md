<div align="center">

# Blur Photo

**Telegram-бот для локального улучшения фотографий**

[![Версия](https://img.shields.io/badge/version-1.0.0-2563eb)](VERSION)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?logo=telegram&logoColor=white)](https://core.telegram.org/bots)
[![Linux](https://img.shields.io/badge/Linux-no%20Docker-FCC624?logo=linux&logoColor=black)](#установка)

[Возможности](#возможности) • [Установка](#установка) • [Настройки](#настройки) • [Запуск](#запуск)

</div>

---

## О проекте

Blur Photo принимает изображения через Telegram и обрабатывает их непосредственно на твоём сервере. Платные ИИ-сервисы и отдельные ключи API не требуются — достаточно токена Telegram-бота.

> [!IMPORTANT]
> Проект повышает качество сохранившихся деталей, но не восстанавливает достоверно содержимое под непрозрачной замазкой, стикером или сильной пикселизацией. Используй его для собственных материалов или с разрешения владельца.

## Возможности

| Режим | Команда | Что делает |
| :--- | :--- | :--- |
| Автоматический | `/auto` | Улучшает контраст и резкость |
| Резкость | `/sharp` | Подчёркивает сохранившиеся детали |
| Удаление шума | `/noise` | Сглаживает шум |
| Контраст | `/contrast` | Улучшает локальный контраст (OpenCV) или общий (Pillow) |
| Увеличение | `/upscale` | Увеличивает ширину и высоту вдвое |

- Принимает фотографии и файлы JPEG, PNG, WebP в личных сообщениях.
- Возвращает результат JPEG документом, чтобы Telegram не сжимал его повторно как фотографию.
- Поддерживает ограничение доступа по Telegram ID, размера файла и числа параллельных обработок.
- Не записывает полученные изображения на диск; данные обрабатываются в памяти.
- Работает на CPU. OpenCV используется при наличии, иначе доступна базовая обработка Pillow.

## Установка

### Поддерживаемые семейства Linux

| Семейство | Примеры | Менеджер пакетов |
| :--- | :--- | :--- |
| Debian | Ubuntu, Mint, Kali, Raspberry Pi OS, Astra Linux | `apt-get` |
| Red Hat | Fedora, RHEL, Rocky, AlmaLinux, CentOS Stream | `dnf` / `yum` |
| Arch | Manjaro, EndeavourOS | `pacman` |
| SUSE | openSUSE Leap, Tumbleweed | `zypper` |
| Alpine | Alpine Linux | `apk` |
| Void | Void Linux | `xbps-install` |
| Solus | Solus | `eopkg` |
| Gentoo | Gentoo, Calculate Linux | `emerge` |
| Mageia | Mageia | `urpmi` |
| Остальные | NixOS, экзотические и минимальные системы | `--skip-system` |

Установщик определяет менеджер пакетов автоматически. Нужен **Python 3.10+**, поддерживаемая версия дистрибутива, интернет для загрузки зависимостей и Bash. На старых системах или архитектурах без подходящих Python-пакетов понадобится установить зависимости вручную. Полная совместимость всех выпусков Linux не гарантируется.

### Быстрый старт

```bash
git clone https://github.com/romanich237/blur-photo.git
cd blur-photo
bash install.sh
```

Установщик создаёт изолированное окружение `.venv` и копирует пример конфигурации, не перезаписывая существующий файл.

Для систем, где Python уже установлен, или без прав root:

```bash
bash install.sh --skip-system
```

Если OpenCV недоступен или не нужен:

```bash
bash install.sh --without-opencv
```

На Arch перед установкой желательно иметь полностью обновлённую систему. На NixOS можно подготовить окружение через `nix shell nixpkgs#python312 nixpkgs#python312Packages.pip` и затем использовать `--skip-system --without-opencv` (в отдельных окружениях может понадобиться настройка нативных библиотек).

## Настройки

1. Создай бота через [@BotFather](https://t.me/BotFather).
2. Открой `config.json` и укажи токен:

```json
{
  "bot_token": "TOKEN_FROM_BOTFATHER",
  "allowed_user_ids": [],
  "max_file_mb": 10,
  "max_image_pixels": 16000000,
  "workers": 2
}
```

| Параметр | Значение |
| :--- | :--- |
| `bot_token` | Токен бота. Переменная окружения `BOT_TOKEN` имеет приоритет |
| `allowed_user_ids` | Список разрешённых Telegram ID; пустой список — доступ для всех |
| `max_file_mb` | Лимит загрузки, от 1 до 19 МБ |
| `max_image_pixels` | Лимит количества пикселей исходника и результата, от 10 000 до 25 000 000 |
| `workers` | Число одновременных обработчиков, от 1 до 4 |

Конфигурация, токены, фотографии в локальных служебных папках и папка `tests/` исключены из Git.

## Запуск

Вручную:

```bash
.venv/bin/python bot.py
```

Если на сервере уже установлен PM2:

```bash
pm2 start bot.py --name blur-photo --interpreter "$(pwd)/.venv/bin/python"
pm2 save
pm2 logs blur-photo
```

Открой бота в Telegram, отправь `/start`, выбери режим и пришли фото. Для сохранения максимума исходных деталей загружай его **файлом**, а не обычной фотографией.

### Обновление

```bash
git pull --ff-only
bash install.sh --skip-system
pm2 restart blur-photo
```

Если PM2 не используется, останови текущий процесс и запусти бота вручную заново.

## Структура

```text
blur-photo/
├── bot.py                    # Telegram-бот
├── image_processing.py        # Локальная обработка изображений
├── config.example.json        # Пример настроек
├── requirements.txt           # Основные зависимости
├── requirements-opencv.txt    # Дополнительный OpenCV
├── install.sh                 # Установщик Linux
├── VERSION                    # Версия проекта
└── .gitignore                 # Исключения из репозитория
```

## Обратная связь

Нашёл ошибку или хочешь предложить улучшение? Создай [Issue](https://github.com/romanich237/blur-photo/issues).

<div align="center">

Разработчик — [Роман](https://github.com/romanich237)

</div>
