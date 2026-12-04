"""Welcome email sent after signup."""

import time

from ..provider import TransientError


def send_welcome(client, user, sleep=time.sleep):
    subject = "Welcome to Courier"
    body = f"Hi {user.name},\n\nThanks for signing up."
    for attempt in range(3):
        try:
            client.send(user.email, subject, body)
            return True
        except TransientError:
            if attempt == 2:
                raise
            sleep(2 ** attempt)
