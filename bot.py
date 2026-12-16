"""Telegram-бот: расшифровка METAR на русском (варианты A + B)."""

import asyncio
import logging
import re
import sys
from os import getenv

from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message
from dotenv import load_dotenv

from metar_ru import decode_to_russian, fetch_metar

load_dotenv()

TOKEN = getenv("BOT_TOKEN")
dp = Dispatcher()


@dp.message()
async def handle_message(message: Message) -> None:
    text = (message.text or "").strip()

    # Вариант B: 4-буквенный код ICAO
    if re.fullmatch(r"[A-Za-z]{4}", text):
        icao = text.upper()
        await message.answer(f"Запрашиваю METAR для {icao}…")
        raw, station_name = await fetch_metar(icao)
        if not raw:
            await message.answer(
                f"Не удалось получить METAR для {icao}.\n"
                "Проверьте код аэродрома или попробуйте позже."
            )
            return
        result = decode_to_russian(raw, station_name)
        await message.answer(
            f"<pre>{html.quote(result)}</pre>\n"
            f"<i>Сырая сводка:</i>\n<code>{html.quote(raw)}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Вариант A: строка METAR/SPECI
    if "METAR" not in text.upper() and "SPECI" not in text.upper():
        await message.answer(
            "Отправьте код ICAO (например, <code>URMM</code>) "
            "или строку METAR:\n"
            "<code>METAR KJFK 061751Z 28008KT 10SM FEW250 22/18 A2992</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    result = decode_to_russian(text)
    await message.answer(
        f"<pre>{html.quote(result)}</pre>",
        parse_mode=ParseMode.HTML,
    )


async def main() -> None:
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())