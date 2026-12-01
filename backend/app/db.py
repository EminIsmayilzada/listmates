"""MongoDB connection: init_db() connects and registers the Beanie models."""
from beanie import init_beanie

from app.config import settings

# Beanie document classes go here as they are added in app/models/.
DOCUMENT_MODELS: list = []

client = None


def _make_client():
    if settings.APP_ENV == "test":
        from mongomock_motor import AsyncMongoMockClient

        return AsyncMongoMockClient()
    from motor.motor_asyncio import AsyncIOMotorClient

    return AsyncIOMotorClient(settings.MONGODB_URI)


async def init_db() -> None:
    global client
    client = _make_client()
    await init_beanie(database=client[settings.MONGODB_DB], document_models=DOCUMENT_MODELS)


def close_db() -> None:
    global client
    if client is not None:
        client.close()
        client = None
