import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.app import create_bot, create_dispatcher  # noqa: E402
from bot.config import Settings  # noqa: E402
from bot.db import Database  # noqa: E402
from aiogram.fsm.storage.memory import MemoryStorage  # noqa: E402

from bot.salon import SALON  # noqa: E402
from bot.web import create_web_app  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402
from tests.fake import Client, FakeSession  # noqa: E402

MASTER_ID = 1000
_DISPATCHER = None


def get_dispatcher(db, settings):
    """Роутеры aiogram можно подключить только один раз — диспетчер общий, данные свои для каждого теста."""
    global _DISPATCHER
    if _DISPATCHER is None:
        _DISPATCHER = create_dispatcher(db, settings, SALON)
    dp = _DISPATCHER
    dp["db"], dp["settings"], dp["salon"] = db, settings, SALON
    dp.fsm.storage = MemoryStorage()
    return dp


@pytest.fixture
def settings() -> Settings:
    return Settings(
        bot_token="42:TEST",
        admin_ids=frozenset({MASTER_ID}),
        demo_mode=True,
        demo_seed=False,
        premium_emoji=True,
        setup_bot_profile=False,
        tz=ZoneInfo("Europe/Moscow"),
        db_path=":memory:",
        accounts=True,
    )


@pytest_asyncio.fixture
async def env(settings):
    db = Database(":memory:")
    await db.connect()
    session = FakeSession()
    bot = create_bot(settings, session=session)
    dp = get_dispatcher(db, settings)
    yield {"db": db, "session": session, "bot": bot, "dp": dp, "settings": settings}
    await db.close()


@pytest.fixture
def client(env):
    return Client(env["dp"], env["bot"], env["session"], user_id=42, name="Анна", username="anna")


@pytest.fixture
def master(env):
    return Client(env["dp"], env["bot"], env["session"], user_id=MASTER_ID, name="Мастер", username="master")


@pytest_asyncio.fixture
async def web(env):
    async def make(settings=None):
        app = create_web_app(env["bot"], env["db"], settings or env["settings"], SALON)
        http = TestClient(TestServer(app))
        await http.start_server()
        clients.append(http)
        return http

    clients: list[TestClient] = []
    yield make
    for http in clients:
        await http.close()
