# Notification Helper

Use `send_notification(user_id, message, retries=3)` to deliver alerts to a user.

```python
from docstale.demo_utils import send_notification

send_notification("usr_42", "Build finished", retries=3)
```

By default, `send_notification` retries up to `3` times before giving up.
