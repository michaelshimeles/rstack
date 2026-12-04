"""Client for the email provider's HTTP API."""

import json
import urllib.error
import urllib.request


class ProviderError(Exception):
    """The provider did not accept the message."""


class TransientError(ProviderError):
    """The provider is temporarily unavailable. Retrying may succeed."""


class PermanentError(ProviderError):
    """The provider rejected the message. Retrying will not help."""


class EmailClient:
    def __init__(self, api_key, base_url="https://api.mailer.example/v1"):
        self.api_key = api_key
        self.base_url = base_url

    def send(self, to, subject, body):
        payload = json.dumps({"to": to, "subject": subject, "text": body}).encode()
        request = urllib.request.Request(
            f"{self.base_url}/messages",
            data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10):
                return
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:
                raise TransientError(f"provider returned {exc.code}") from exc
            raise PermanentError(f"provider returned {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise TransientError(str(exc.reason)) from exc
