"""One way to create a notification, used by every feature."""
from app.models import Notification


async def notify(user_id: str, type: str, actor_id: str | None = None,
                 list_id: str | None = None, item_id: str | None = None,
                 group_id: str | None = None, url: str | None = None,
                 text: str = "") -> Notification | None:
    """Save a notification for user_id. Returns None when people act on their own things."""
    if actor_id is not None and actor_id == user_id:
        return None
    notification = Notification(userId=user_id, type=type, actorId=actor_id,
                                listId=list_id, itemId=item_id, groupId=group_id, url=url,
                                text=text)
    await notification.insert()
    return notification
