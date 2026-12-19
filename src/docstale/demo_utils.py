"""Temporary demo module for testing DocStale PR detection."""


def send_notification(
    user_id: str,
    message: str,
    channel: str = "email",
    retries: int = 5,
) -> dict[str, object]:
    """Send a notification to a user over the specified channel."""
    return {
        "user_id": user_id,
        "message": message,
        "channel": channel,
        "retries": retries,
        "sent": True,
    }
