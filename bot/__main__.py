"""Запуск: python -m bot"""

import asyncio
import logging
import sys

from .app import create_bot, create_dispatcher
from .config import get_settings
from .db import Database
from .salon import SALON


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,  # Railway помечает stderr как ошибки
    )
    settings = get_settings()
    db = Database(settings.db_path)
    await db.connect()
    bot = create_bot(settings)
    dp = create_dispatcher(db, settings, SALON)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
