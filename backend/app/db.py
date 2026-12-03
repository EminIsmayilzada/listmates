"""MongoDB connection: init_db() connects and registers the Beanie models."""
import asyncio

from beanie import init_beanie

from app.config import settings
from app.models import ALL_MODELS

# Every Beanie document class; add new ones to ALL_MODELS in app/models/__init__.py.
DOCUMENT_MODELS = ALL_MODELS

client = None


def _make_client():
    if settings.APP_ENV == "test":
        from mongomock_motor import AsyncMongoMockClient

        return AsyncMongoMockClient(tz_aware=True)
    from motor.motor_asyncio import AsyncIOMotorClient

    return AsyncIOMotorClient(settings.MONGODB_URI, tz_aware=True)  # dates come back in UTC


async def init_db(drop_collections: bool = False) -> None:
    """Connect and register the models (Beanie creates missing indexes).

    drop_collections=True drops every collection first, so old indexes go too and are made again
    from the models. Only app.seed uses it.
    """
    global client
    client = _make_client()
    if drop_collections:
        database = client[settings.MONGODB_DB]
        for name in await database.list_collection_names():
            await database.drop_collection(name)
    await init_beanie(database=client[settings.MONGODB_DB], document_models=DOCUMENT_MODELS)


# The first ping to a remote cluster (Atlas) also opens the connection (DNS, TLS), which can take
# a few seconds; 2 seconds was too short and made the first /health after startup answer 503.
PING_TIMEOUT_SECONDS = 5


async def ping_db() -> None:
    """Run MongoDB's "ping" command on the client init_db() connected (never a new one).

    Raises if init_db() has not run yet, or if there is no answer within PING_TIMEOUT_SECONDS.
    """
    if client is None:
        raise RuntimeError("The database is not connected.")
    await asyncio.wait_for(client.admin.command("ping"), timeout=PING_TIMEOUT_SECONDS)


def close_db() -> None:
    global client
    if client is not None:
        client.close()
        client = None
