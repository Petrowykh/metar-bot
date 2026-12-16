# METAR Bot (RU)

Telegram-бот для расшифровки METAR на русском языке.

## Запуск

1. Создайте виртуальное окружение:
   python3 -m venv .venv
   source .venv/bin/activate

2. Установите зависимости:
   pip install -r requirements.txt

3. Создайте `.env` и укажите `BOT_TOKEN` (получить у @BotFather).

4. Запустите:
   python bot.py

## Текущий этап

Вариант A: пользователь отправляет строку METAR — бот возвращает русское описание.
Следующий шаг: вариант B (ввод кода ICAO → запрос METAR из API).