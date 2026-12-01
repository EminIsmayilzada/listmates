"""counters: one document per running number, e.g. {"_id": "lists", "seq": 3}."""
from beanie import Document
from pymongo import ReturnDocument


class Counter(Document):
    id: str
    seq: int = 0

    class Settings:
        name = "counters"

    @classmethod
    async def next(cls, name: str, count: int = 1) -> int:
        """Add `count` to the counter and return the new value (1, 2, 3, ...).

        With count=3 the caller owns the 3 numbers ending at the returned value.
        One atomic find_one_and_update, so two requests never get the same number.
        """
        doc = await cls.get_motor_collection().find_one_and_update(
            {"_id": name}, {"$inc": {"seq": count}},
            upsert=True, return_document=ReturnDocument.AFTER)
        return doc["seq"]
