"""counters: one document per running number, e.g. {"_id": "lists", "seq": 3}."""
from beanie import Document
from pymongo import ReturnDocument


class Counter(Document):
    id: str
    seq: int = 0

    class Settings:
        name = "counters"

    @classmethod
    async def next(cls, name: str) -> int:
        """Add 1 to the counter and return the new value (1, 2, 3, ...).

        One atomic find_one_and_update, so two requests never get the same number.
        """
        doc = await cls.get_motor_collection().find_one_and_update(
            {"_id": name}, {"$inc": {"seq": 1}},
            upsert=True, return_document=ReturnDocument.AFTER)
        return doc["seq"]
