# Notification Helper

Use `send_notification(user_id, message, channel="email", retries=5)` to deliver alerts to a user over a specific channel.

```python
from docstale.demo_utils import send_notification

send_notification("usr_42", "Build finished", channel="email", retries=5)
```

By default, `send_notification` uses the `"email"` channel and retries up to `5` times before giving up.
