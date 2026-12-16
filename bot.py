"""Telegram-бот: расшифровка METAR/TAF на русском (варианты A + B) + статистика."""

import asyncio
import logging
import re
import sys, os
from os import getenv
from pathlib import Path

from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message
from dotenv import load_dotenv

from metar_ru import decode_to_html, fetch_metar, fetch_taf, format_taf_html
from stats import get_stats, init_db, log_request, register_user

load_dotenv()

TOKEN = os.environ.get("TOKEN")
dp = Dispatcher()

BANNER_PATH = Path(__file__).parent / "banner.jpg"

WELCOME_TEXT = (
    "👋 <b>Привет! Я — METAR-бот.</b>\n\n"
    "Помогу быстро расшифровать сводку погоды на русском языке.\n\n"
    "<b>Что я умею:</b>\n"
    "• <b>Ввод кода ICAO</b> — отправьте 4-буквенный код (например, <code>URMM</code>), "
    "и я запрошу актуальный METAR.\n"
    "• <b>Готовая строка METAR</b> — вставьте сводку (например, "
    "<code>METAR KJFK 061751Z 28008KT 10SM FEW250 22/18 A2992</code>), и я её расшифрую.\n"
    "• <b>TAF по коду ICAO</b> — отправьте <code>TAF URMM</code>, и я покажу прогноз.\n\n"
    "<blockquote>⚠️ <b>Бот в стадии тестирования</b>\n"
    "Возможны ошибки. Буду рад вашим пожеланиям и критике:\n"
    "💬 Обсуждение и баги: <a href=\"https://t.me/MetarRuBotChat\"><b>@MetarRuBotChat</b></a>\n"
    "✉️ Личные вопросы: <a href=\"https://t.me/a_petruha\"><b>@a_petruha</b></a></blockquote>\n\n"
    "<i>Просто отправьте код ICAO, строку METAR или TAF код 👇</i>"
)


async def send_welcome(message: Message) -> None:
    if BANNER_PATH.exists():
        await message.answer_photo(
            photo=FSInputFile(BANNER_PATH),
            caption=WELCOME_TEXT,
            parse_mode=ParseMode.HTML,
        )
    else:
        await message.answer(WELCOME_TEXT, parse_mode=ParseMode.HTML)


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    user = message.from_user
    if user:
        register_user(user.id, user.username, user.first_name)
    await send_welcome(message)


@dp.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    s = get_stats()
    top = "\n".join(
        f"• {u['username'] or u['first_name'] or 'без имени'} — {u['messages']}"
        for u in s["top_users"]
    ) or "—"
    kinds = "\n".join(
        f"• {k}: {v}" for k, v in s["by_kind"].items()
    ) or "—"
    text = (
        "📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей: <b>{s['total_users']}</b>\n"
        f"💬 Сообщений: <b>{s['total_messages']}</b>\n"
        f"📨 Запросов: <b>{s['total_requests']}</b> (сегодня: {s['today_requests']})\n\n"
        f"<b>По типу запросов:</b>\n{kinds}\n\n"
        f"<b>Топ пользователей:</b>\n{top}"
    )
    await message.answer(text, parse_mode=ParseMode.HTML)


@dp.message()
async def handle_message(message: Message) -> None:
    text = (message.text or "").strip()
    user = message.from_user
    if user:
        register_user(user.id, user.username, user.first_name)

    # TAF по коду ICAO: "TAF URMM"
    m = re.fullmatch(r"TAF\s+([A-Za-z]{4})", text, re.IGNORECASE)
    if m:
        icao = m.group(1).upper()
        await message.answer(f"Запрашиваю TAF для {icao}…")
        raw, station_name, err = await fetch_taf(icao)
        if not raw:
            await message.answer(err or f"Не удалось получить TAF для {icao}.")
            return
        if user:
            log_request(user.id, "taf", icao)
        result = format_taf_html(raw, station_name)
        await message.answer(
            f"{result}\n\n"
            f"<i>Сырой TAF:</i>\n<code>{html.quote(raw)}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Вариант B: 4-буквенный код ICAO
    if re.fullmatch(r"[A-Za-z]{4}", text):
        icao = text.upper()
        await message.answer(f"Запрашиваю METAR для {icao}…")
        raw, station_name, err = await fetch_metar(icao)
        if not raw:
            await message.answer(err or f"Не удалось получить METAR для {icao}.")
            return
        if user:
            log_request(user.id, "icao", icao)
        result = decode_to_html(raw, station_name)
        await message.answer(
            f"{result}\n\n"
            f"<i>Сырая сводка:</i>\n<code>{html.quote(raw)}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Вариант A: строка METAR/SPECI
    if "METAR" not in text.upper() and "SPECI" not in text.upper():
        await send_welcome(message)
        return

    if user:
        log_request(user.id, "metar", text[:100])

    # Извлекаем ICAO из строки и пробуем получить название станции
    station_name = None
    m = re.search(r"(?:METAR|SPECI)\s+([A-Z]{4})\b", text.upper())
    if m:
        icao = m.group(1)
        # запрос только названия; можно использовать fetch_metar
        raw_from_api, name, _ = await fetch_metar(icao)
        if name:
            station_name = name

    result = decode_to_html(text, station_name)
    await message.answer(
        f"{result}\n\n"
        f"<i>Сырая сводка:</i>\n<code>{html.quote(text)}</code>",
        parse_mode=ParseMode.HTML,
    )


async def main() -> None:
    init_db()
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())