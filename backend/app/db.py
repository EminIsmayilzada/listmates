"""MongoDB connection: init_db() connects and registers the Beanie models."""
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


async def init_db() -> None:
    global client
    client = _make_client()
    await init_beanie(database=client[settings.MONGODB_DB], document_models=DOCUMENT_MODELS)


def close_db() -> None:
    global client
    if client is not None:
        client.close()
        client = None
