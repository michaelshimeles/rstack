class FakeClient:
    """Records sent messages. Raises queued errors first, one per send call."""

    def __init__(self, errors=()):
        self.errors = list(errors)
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, subject, body))
        if self.errors:
            raise self.errors.pop(0)
