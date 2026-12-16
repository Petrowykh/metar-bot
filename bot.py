"""Telegram-бот: расшифровка METAR на русском (вариант A)."""

import asyncio
import logging
import sys
from os import getenv

from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message
from dotenv import load_dotenv

from metar_ru import decode_to_russian

load_dotenv()

TOKEN = getenv("BOT_TOKEN")
dp = Dispatcher()


@dp.message()
async def handle_message(message: Message) -> None:
    text = (message.text or "").strip()

    if "METAR" not in text.upper() and "SPECI" not in text.upper():
        await message.answer(
            "Отправьте строку METAR, например:\n"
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