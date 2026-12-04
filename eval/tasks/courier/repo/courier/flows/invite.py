"""Invitation to join someone's workspace."""

import time


def send_invite(client, inviter, email, sleep=time.sleep):
    subject = f"{inviter.name} invited you to Courier"
    body = f"{inviter.name} ({inviter.email}) invited you to their workspace."
    for attempt in range(5):
        try:
            client.send(email, subject, body)
            return True
        except Exception:
            sleep(1)
    return False
