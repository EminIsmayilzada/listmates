"""Small helpers shared by the models.

Field names are camelCase (ownerId, dueDate) so documents in MongoDB look
exactly like the JSON the API sends and receives.
"""
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
